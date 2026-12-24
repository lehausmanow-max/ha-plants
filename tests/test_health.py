"""Health checks, always with a fake AI: these tests must never reach the real Claude API."""

import io
import json
import sqlite3
from datetime import date, timedelta

import pytest
from PIL import Image
from test_checks import KEY, PROFILE, claude, finish, message  # noqa: F401
from test_photos import SECRET, files, jpeg

from plants import ai, checks, config, photos
from plants import register as store

TODAY = date.today()
FINE = {"look": "fine", "note": ""}
ANSWER = {
    "usable": True, "better_photo": "", "changes": "", "state": "problem", "confidence": "medium",
    "signs": {
        "leaf_colour": {"look": "problem", "note": "Lower leaves are yellow."}, "spots": FINE,
        "pests": {"look": "cannot_tell", "note": ""}, "wilting": {"look": "problem", "note": "It hangs."}, "growth": FINE,
    },
    "summary": "It hangs and turns yellow.",
    "causes": [
        {"name": "Too much water", "sure": "likely", "why": "Yellow and soft."},
        {"name": "Too little water", "sure": "possible", "why": "It hangs."},
    ],
    "question": {"text": "Is the soil wet or dry?", "options": ["Wet", "Dry"]},
    "steps": [{"text": "Don't water yet.", "product": "", "pets": ""}],
    "look_for": "New leaves stand up.", "follow_up_days": 5,
}  # fmt: skip


class Fake:
    def __init__(self):
        self.answer, self.error, self.calls = json.loads(json.dumps(ANSWER)), None, []

    def check_health(self, photos, facts, place):
        self.calls.append((photos, facts, place))
        if self.error:
            raise self.error
        return ai.Health(**self.answer)


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    checks._checks.clear()
    it = Fake()
    monkeypatch.setattr(ai, "provider", lambda: it)
    return it


@pytest.fixture
def plant(client):
    client.post("/api/places", json={"kind": "room", "name": "Hall", "floor": 0, "window": "sw"})
    client.post("/api/places", json={"kind": "room", "name": "Attic", "floor": 2})
    data = {"name": "Fern", "place_id": "hall", "species": "Boston fern", "profile": PROFILE, "notes": "PRIVATE NOTE"}
    return client.post("/api/plants", json=data).json()["id"]


def begin(client, plant, *shots, **query):
    query["sizes"] = ",".join(str(len(p)) for p in shots)
    return client.post(f"/api/plants/{plant}/health/start", params=query, content=b"".join(shots))


def run(client, plant, *shots, **query):
    r = begin(client, plant, *(shots or [jpeg((60, 40))]), **query)
    assert r.status_code == 200, r.text
    check = r.json()["check"]
    return check, finish(client, check)


def reply(client, check, answer):
    r = client.post(f"/api/checks/{check}/reply", json={"answer": answer})
    return r if r.status_code != 200 else (r.json()["check"], finish(client, r.json()["check"])["suggestion"])


def save(client, plant, check, **data):
    return client.post(f"/api/plants/{plant}/health", json={"check": check, **data})


def get(client):
    return client.get("/api/register").json()["plants"][0]


def test_only_cleaned_photos_and_useful_facts_are_sent(client, plant, fake):
    client.post(f"/api/plants/{plant}/care/water", json={"every_days": 4, "last_done": TODAY.isoformat()})
    run(client, plant, jpeg(taken="2026:05:03 10:00:00"), jpeg((300, 200)), soil="wet", note='Leaves "drop"')
    sent, facts, place = fake.calls[0]
    assert [label for label, _ in sent][0] == "New photo 1, from 3 May 2026"
    for (_, photo), size in zip(sent, [(1600, 1067), (300, 200)]):
        assert SECRET not in photo and not Image.open(io.BytesIO(photo)).getexif()
        assert Image.open(io.BytesIO(photo)).size == size
    assert place == {"kind": "room", "window": "sw"}
    for words in ("Boston fern", "cat and dog", "about every 4 days", "it is wet", "Leaves", "When the top is dry"):
        assert words in facts
    assert "PRIVATE NOTE" not in facts and "Fern" not in facts.replace("Boston fern", "")


def test_a_check_changes_nothing_until_it_is_saved(client, plant):
    before = get(client)
    check, got = run(client, plant)
    assert got["suggestion"]["causes"][0]["name"] == "Too much water"
    assert get(client) == before and files() == ([], [])
    assert client.get("/api/register").json()["waiting"] == {plant: check}
    assert client.post(f"/api/plants/{plant}/health/forget").json()["waiting"] == {}
    assert save(client, plant, check).status_code == 400
    assert get(client) == before


def test_saving_plans_the_follow_up_and_leaves_the_care_alone(client, plant):
    client.post(f"/api/plants/{plant}/care/water", json={"every_days": 4, "last_done": TODAY.isoformat()})
    client.post(f"/api/plants/{plant}/care/feed", json={"last_done": TODAY.isoformat()})
    before = get(client)
    check, got = run(client, plant, jpeg((60, 40), taken="2026:05:03 10:00:00"), jpeg((50, 40)))
    day = (TODAY + timedelta(days=5)).isoformat()
    assert got["suggestion"]["follow_up"] == day
    r = save(client, plant, check, follow_up=day)
    assert r.status_code == 200 and r.json()["waiting"] == {}
    now = get(client)
    assert [j for j in now["care"]["jobs"] if j["job"] != "health"] == before["care"]["jobs"]
    assert now["profile"] == before["profile"]
    assert now["care"]["next"] == "health" and now["care"]["jobs"][-1]["text"] == "Check health in 5 days"
    assert (now["health"]["id"], now["health"]["follow_up"], now["health"]["pets"]) == (check, day, ["cat", "dog"])
    assert [(p["taken_on"], p["health_id"]) for p in now["photos"]] == [("2026-05-03", check), (TODAY.isoformat(), check)]
    assert now["photo"] == now["photos"][0]["file"]  # it had no photo yet
    assert save(client, plant, check).status_code == 400 and get(client) == now  # a second tap


def test_close_ups_from_a_check_do_not_replace_the_photo_on_top(client, plant):
    top = client.post(f"/api/plants/{plant}/photo", content=jpeg((80, 40))).json()["added"]
    check, _ = run(client, plant)
    save(client, plant, check)
    assert get(client)["photo"] == top and len(get(client)["photos"]) == 2


def test_follow_up_done_undone_and_moved(client, plant):
    check, _ = run(client, plant)
    save(client, plant, check, follow_up=TODAY.isoformat())
    path = f"/api/plants/{plant}/health/{check}"
    done = client.post(path, json={"done": True}).json()["plants"][0]
    assert done["health"]["done_on"] == TODAY.isoformat() and "health" not in [j["job"] for j in done["care"]["jobs"]]
    assert client.post(path, json={"done": False}).json()["plants"][0]["care"]["next"] == "health"
    later = (TODAY + timedelta(days=9)).isoformat()
    assert client.post(path, json={"follow_up": later}).json()["plants"][0]["health"]["follow_up"] == later
    for bad in ("soon", "1999-01-01", "2999-01-01", 5):
        assert client.post(path, json={"follow_up": bad}).status_code == 400
    assert client.post(f"/api/plants/{plant}/health/nope", json={"done": True}).status_code == 404


def test_next_check_sees_earlier_photos_and_the_last_plan(client, plant, fake):
    for day in ("2026:01:01", "2026:02:01", "2026:03:01", "2026:04:01"):
        client.post(f"/api/plants/{plant}/photo", content=jpeg((1500, 1500), taken=f"{day} 10:00:00"))
    first, _ = run(client, plant)
    save(client, plant, first, follow_up=TODAY.isoformat())
    second, _ = run(client, plant)
    sent, facts, _ = fake.calls[0]
    assert [label for label, _ in sent][:3] == [f"Earlier photo, from 1 {m} 2026" for m in ("January", "March", "April")]
    assert Image.open(io.BytesIO(sent[0][1])).size == (1000, 1000)
    assert "Don't water yet." in fake.calls[1][1] and "Too much water (likely)" in fake.calls[1][1]
    save(client, plant, second)
    now = get(client)
    assert now["health"]["id"] == second and now["health_count"] == 2 and now["care"]["next"] != "health"
    history = client.get(f"/api/plants/{plant}/health").json()["checks"]
    assert [(c["id"], c["done_on"]) for c in history] == [(second, None), (first, TODAY.isoformat())]


def test_question_is_answered_with_the_same_photos(client, plant, fake):
    check, got = run(client, plant)
    assert got["suggestion"]["question"]["options"] == ["Wet", "Dry"]
    assert reply(client, check, "Purple").status_code == 400
    second, result = reply(client, check, "Wet")
    assert fake.calls[1][0] == fake.calls[0][0]
    assert "Is the soil wet or dry?" in fake.calls[1][1] and "answers: Wet" in fake.calls[1][1]
    assert result["question"] is None  # one question is enough
    assert client.get("/api/register").json()["waiting"] == {plant: second}
    assert save(client, plant, second).status_code == 200


def test_failed_second_look_keeps_the_first_answer(client, plant, fake):
    check, _ = run(client, plant)
    fake.error = ai.Unavailable("Plain words.")
    second = client.post(f"/api/checks/{check}/reply", json={"answer": "Wet"}).json()["check"]
    assert finish(client, second) == {"status": "failed", "error": "Plain words."}
    assert client.get("/api/register").json()["waiting"] == {plant: check}
    assert save(client, plant, check).status_code == 200


def test_unclear_photo_asks_for_a_better_one_and_cannot_be_saved(client, plant, fake):
    fake.answer.update(usable=False, summary="Too dark.", better_photo="")
    check, got = run(client, plant)
    assert set(got["suggestion"]) == {"usable", "summary", "better_photo"} and "photo" in got["suggestion"]["better_photo"]
    assert client.get("/api/register").json()["waiting"] == {}
    assert save(client, plant, check).status_code == 400 and files() == ([], [])


def test_healthy_plant_gets_no_plan(client, plant, fake):
    fake.answer.update(state="healthy", confidence="high")
    check, got = run(client, plant)
    got = got["suggestion"]
    assert (got["causes"], got["steps"], got["question"], got["follow_up"]) == ([], [], None, None)
    save(client, plant, check)
    assert get(client)["health"]["state"] == "healthy" and get(client)["care"]["next"] != "health"


@pytest.mark.parametrize("place, warned", [("hall", True), ("attic", False)])
def test_dangerous_product_is_flagged_for_the_pets_that_can_reach_it(client, plant, fake, place, warned):
    client.post(f"/api/plants/{plant}", json={"place_id": place})
    fake.answer["steps"] = [{"text": "Spray it.", "product": "Permethrin spray", "pets": "Keep the dog away."}]
    _, got = run(client, plant)
    assert "can be deadly for cats" in got["suggestion"]["steps"][0]["pets"]
    assert ("cat and dog" in fake.calls[0][1]) == warned
    assert got["suggestion"]["pets"] == (["cat", "dog"] if warned else ["cat"])


def test_strange_answers_always_fit(client, plant, fake):
    fake.answer.update(summary="x" * 9000, follow_up_days=-3, causes=ANSWER["causes"] * 9, steps=ANSWER["steps"] * 30)
    fake.answer["question"] = {"text": "?", "options": ["Only one"]}
    check, got = run(client, plant)
    got = got["suggestion"]
    assert len(got["summary"]) == 400 and len(got["causes"]) == 3 and len(got["steps"]) == 6 and got["question"] is None
    assert got["follow_up"] == (TODAY + timedelta(days=7)).isoformat()
    assert save(client, plant, check, follow_up=got["follow_up"]).status_code == 200


def test_nothing_is_sent_without_a_usable_photo(client, plant, fake):
    assert client.post(f"/api/plants/{plant}/health/start").status_code == 400
    assert begin(client, plant, b"not a photo").status_code == 400
    assert begin(client, plant, *[jpeg((9, 9))] * 5).status_code == 400
    assert begin(client, plant, jpeg((9, 9)), soil="muddy").status_code == 400
    assert begin(client, plant, jpeg((9, 9)), note="x" * 301).status_code == 400
    assert begin(client, "nobody", jpeg((9, 9))).status_code == 404
    assert fake.calls == []


def test_saving_that_fails_leaves_no_photos_and_can_be_repeated(client, plant, monkeypatch):
    check, _ = run(client, plant)
    before = get(client)
    with monkeypatch.context() as m:
        m.setattr(store, "_insert", lambda *a: (_ for _ in ()).throw(sqlite3.OperationalError("full")))
        with pytest.raises(sqlite3.OperationalError):
            save(client, plant, check)
    assert files() == ([], []) and get(client) == before
    assert save(client, plant, check).status_code == 200


def test_check_of_another_plant_cannot_be_saved_here(client, plant):
    other = client.post("/api/plants", json={"name": "Other", "place_id": "hall"}).json()["id"]
    check, _ = run(client, plant)
    assert save(client, other, check).status_code == 400


def test_copy_brings_photos_and_checks_along(client, plant):
    client.post(f"/api/plants/{plant}/photo", content=jpeg((80, 40), taken="2026:05:03 10:00:00"))
    check, _ = run(client, plant)
    save(client, plant, check, follow_up=TODAY.isoformat())
    before = get(client)
    copy = client.get("/api/copy").content
    client.post(f"/api/plants/{plant}/remove")
    r = client.post("/api/copy", content=copy)
    assert r.status_code == 200, r.text
    after = get(client)
    tops = [[p["file"] for p in x["photos"]].index(x["photo"]) for x in (before, after)]
    assert tops[0] == tops[1]
    assert files()[0] == sorted(p["file"] for p in after["photos"])
    for x in (before, after):
        x.pop("photo")
        for p in x["photos"]:
            p.pop("file")
    assert after == before


def test_request_to_claude(claude):  # noqa: F811
    claude.reply = lambda request: message(json.dumps(ANSWER))
    got = ai.Claude(KEY, config.CLAUDE_MODEL).check_health([("New photo 1", b"jpegdata")], "FACTS", {"kind": "bed", "window": None})
    assert got.causes[0].name == "Too much water"
    body = json.loads(claude.request.content)
    assert body["system"] == ai.HEALTH
    content = body["messages"][0]["content"]
    assert content[0]["text"] == "New photo 1:" and content[1]["type"] == "image"
    assert "garden bed" in content[2]["text"] and "FACTS" in content[2]["text"]
    assert KEY not in claude.request.content.decode()


def test_photo_folder_is_the_one_the_update_reads():
    assert photos.PHOTO_DIR == config.DATA_DIR / "photos"
