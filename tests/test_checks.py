"""Photo checks, always with a fake AI: these tests must never reach the real Claude API."""

import io
import json
import time

import anthropic
import httpx2
import pytest
from PIL import Image
from test_photos import SECRET, jpeg

from plants import ai, checks, config

KEY = "sk-test-SECRETKEY"
PROFILE = {
    "light": "Bright, no direct sun.", "water": "When the top is dry.", "humidity": "Normal.", "temperature": "15-27 °C.",
    "soil": "Potting soil.", "feeding": "Monthly in spring and summer.", "repotting": "Every two years.",
    "pruning": "Cut back in spring.", "water_days": 9, "feed_days": 30, "repot_days": 730,
}  # fmt: skip
ANSWER = {
    "recognised": True, "confidence": "medium", "common_name": "Rubber plant", "scientific_name": "Ficus elastica",
    "reason": "Large, thick, glossy leaves.", "lookalike": {"name": "Fiddle leaf fig", "difference": "Its leaves are wavy."},
    "better_photo": "A leaf close up.", "risk_cats": "mild", "risk_dogs": "mild", "profile": PROFILE,
}  # fmt: skip


class Fake:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = {**ANSWER, **(answer or {})}, error, []

    def suggest(self, photos, known, place):
        self.calls.append((photos, known, place))
        if self.error:
            raise self.error
        return ai.Suggestion(**self.answer)


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    checks._checks.clear()
    it = Fake()
    monkeypatch.setattr(ai, "provider", lambda: it)
    return it


@pytest.fixture
def plant(client):
    place = client.post("/api/places", json={"kind": "room", "name": "Hall", "floor": 0, "window": "sw"}).json()["id"]
    return client.post("/api/plants", json={"name": "Fern", "place_id": place}).json()["id"]


def start(client, *photos, **query):
    query["sizes"] = ",".join(str(len(p)) for p in photos)
    return client.post("/api/checks", params=query, content=b"".join(photos))


def finish(client, check):
    for _ in range(200):
        got = client.get(f"/api/checks/{check}").json()
        if got["status"] != "working":
            return got
        time.sleep(0.01)
    raise AssertionError("the check never finished")


def run(client, *photos, **query):
    r = start(client, *photos, **query)
    assert r.status_code == 200, r.text
    return finish(client, r.json()["check"])


def register(client):
    return client.get("/api/register").json()


def test_photos_are_cleaned_and_made_smaller_before_they_are_sent(client, fake):
    assert run(client, jpeg(), jpeg((300, 200)))["status"] == "done"
    sent, known, place = fake.calls[0]
    assert (len(sent), known, place) == (2, "", None)
    for photo, size in zip(sent, [(1600, 1067), (300, 200)]):
        assert SECRET not in photo
        img = Image.open(io.BytesIO(photo))
        assert img.format == "JPEG" and img.size == size and not img.getexif()


def test_a_check_changes_nothing(client, plant, fake):
    before = register(client)
    got = run(client, jpeg((50, 50)), plant=plant, place="hall")["suggestion"]
    assert got["species"] == "Rubber plant (Ficus elastica)"
    assert got["lookalike"]["name"] == "Fiddle leaf fig"
    assert (got["risk_cats"], got["profile"]["water_days"]) == ("mild", 9)
    assert register(client) == before
    assert fake.calls[0][2] == {"kind": "room", "window": "sw"}


def test_current_photo_can_be_used(client, plant, fake):
    client.post(f"/api/plants/{plant}/photo", content=jpeg((80, 40)))
    assert run(client, plant=plant)["status"] == "done"
    assert Image.open(io.BytesIO(fake.calls[0][0][0])).size == (80, 40)


def test_corrected_name_needs_no_photo(client, fake):
    assert run(client, known="Boston fern")["status"] == "done"
    assert fake.calls == [([], "Boston fern", None)]


def test_not_recognised_asks_for_a_better_photo(client, fake):
    fake.answer.update(recognised=False, common_name="", scientific_name="", better_photo=None, profile=None)
    got = run(client, jpeg((50, 50)))["suggestion"]
    assert got["species"] == "" and "photo" in got["better_photo"]
    assert "risk_cats" not in got and "profile" not in got


def test_strange_answers_always_fit_the_form(client, plant, fake):
    fake.answer.update(common_name="x" * 500, scientific_name="y" * 500)
    fake.answer["profile"] = {**PROFILE, "light": "z" * 5000, "water_days": -4, "feed_days": 99999}
    got = run(client, jpeg((50, 50)))["suggestion"]
    r = client.post(f"/api/plants/{plant}", json={"species": got["species"], "profile": got["profile"]})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("sizes", ["", "5", "-1,9", "x", "0"])
def test_incomplete_upload_costs_nothing(client, fake, sizes):
    assert client.post("/api/checks", params={"sizes": sizes}, content=b"12345678").status_code == 400
    assert fake.calls == []


def test_nothing_is_sent_without_a_usable_photo(client, fake):
    assert start(client).status_code == 400
    assert start(client, b"not a photo").status_code == 400
    assert start(client, *[jpeg((9, 9))] * 5).status_code == 400
    assert fake.calls == []


def test_problem_is_shown_and_unexpected_one_stays_private(client, fake, caplog):
    fake.error = ai.Unavailable("Plain words.")
    assert run(client, jpeg((9, 9))) == {"status": "failed", "error": "Plain words."}
    fake.error = RuntimeError(f"header {KEY}")
    got = run(client, jpeg((9, 9)))
    assert got["status"] == "failed" and KEY not in got["error"] + caplog.text


def test_check_from_before_a_restart(client):
    assert client.get("/api/checks/gone").json()["status"] == "failed"


# --- Saving what was confirmed ----------------------------------------------


def jobs(client):
    return {j["job"]: j for j in register(client)["plants"][0]["care"]["jobs"]}


def test_care_follows_the_confirmed_plant_but_not_over_your_own(client, plant):
    client.post(f"/api/plants/{plant}/care/feed", json={"every_days": 14, "last_done": "2026-05-01"})
    client.post(f"/api/plants/{plant}/care/repot", json={"every_days": 0})
    client.post(f"/api/plants/{plant}/care/water", json={"last_done": "2026-05-02"})
    client.post(f"/api/plants/{plant}", json={"species": "Rubber plant", "profile": PROFILE})
    got = jobs(client)
    assert (got["water"]["every_days"], got["water"]["estimate"], got["water"]["last_done"]) == (None, 9, "2026-05-02")
    assert (got["feed"]["every_days"], got["feed"]["last_done"]) == (14, "2026-05-01")
    assert (got["repot"]["every_days"], got["repot"]["level"]) == (0, "off")
    assert register(client)["plants"][0]["profile"] == PROFILE


def test_not_needed_in_the_advice_switches_a_job_off(client, plant):
    client.post(f"/api/plants/{plant}", json={"species": "Sundew", "profile": {**PROFILE, "feed_days": 0}})
    assert jobs(client)["feed"]["level"] == "off"


def test_advice_stays_until_the_plant_type_changes(client, plant):
    client.post(f"/api/plants/{plant}", json={"species": "Rubber plant", "profile": PROFILE})
    client.post(f"/api/plants/{plant}", json={"name": "Big one", "species_sure": False})
    assert register(client)["plants"][0]["profile"] == PROFILE
    client.post(f"/api/plants/{plant}", json={"species": "Ivy"})
    assert register(client)["plants"][0]["profile"] is None
    assert jobs(client)["water"]["estimate"] == 7


def test_new_plant_with_advice_and_a_saved_copy(client, plant):
    client.post(f"/api/plants/{plant}/remove")
    client.post("/api/plants", json={"name": "New", "place_id": "hall", "species": "Rubber plant", "profile": PROFILE})
    before = register(client)
    assert before["plants"][0]["profile"] == PROFILE
    copy = client.get("/api/copy").content
    client.post("/api/plants/new_hall/remove")
    assert client.post("/api/copy", content=copy).json() == before


@pytest.mark.parametrize("bad", ["x", {}, {**PROFILE, "water_days": "9"}, {**PROFILE, "light": "x" * 401}])
def test_bad_advice_is_refused(client, plant, bad):
    before = register(client)
    assert client.post(f"/api/plants/{plant}", json={"species": "Ivy", "profile": bad}).status_code == 400
    assert register(client) == before


# --- The Claude side, without the network -----------------------------------


@pytest.fixture
def claude(monkeypatch):
    """Claude with a fake network: set .reply to a function that gets the request."""

    class Net(httpx2.BaseTransport):
        def handle_request(self, request):
            request.read()
            self.request = request
            return self.reply(request)

    net, real = Net(), anthropic.Anthropic
    monkeypatch.setattr(
        anthropic, "Anthropic",
        lambda **kw: real(**{**kw, "max_retries": 0}, http_client=httpx2.Client(transport=net)),
    )  # fmt: skip
    net.ask = lambda key=KEY: ai.Claude(key, config.CLAUDE_MODEL).suggest([b"jpegdata"], "", {"kind": "room", "window": "n"})
    return net


def message(text, stop="end_turn"):
    return httpx2.Response(200, json={
        "id": "msg_1", "type": "message", "role": "assistant", "model": "m", "stop_reason": stop, "stop_sequence": None,
        "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1},
    })  # fmt: skip


def test_request_to_claude(claude):
    claude.reply = lambda request: message(json.dumps(ANSWER))
    assert claude.ask().common_name == "Rubber plant"
    assert str(claude.request.url) == "https://api.anthropic.com/v1/messages"
    body = json.loads(claude.request.content)
    assert body["model"] == "claude-opus-5-6"
    assert body["output_config"]["format"]["type"] == "json_schema"
    image = body["messages"][0]["content"][1]
    assert image["source"] == {"type": "base64", "media_type": "image/jpeg", "data": "anBlZ2RhdGE="}
    assert KEY not in claude.request.content.decode()


@pytest.mark.parametrize(
    "status, words",
    [(401, "key"), (403, "key"), (400, "credit"), (402, "credit"), (404, "model"), (429, "minute"), (500, "minutes"), (529, "minutes")],
)
def test_errors_from_claude_in_plain_words(claude, caplog, status, words):
    claude.reply = lambda request: httpx2.Response(
        status, json={"type": "error", "error": {"type": "x", "message": f"no {KEY}" if status == 401 else "no"}}
    )
    with pytest.raises(ai.Unavailable, match=words):
        claude.ask()
    assert KEY not in caplog.text


def test_no_internet(claude):
    def down(request):
        raise httpx2.ConnectError("down")

    claude.reply = down
    with pytest.raises(ai.Unavailable, match="internet"):
        claude.ask()


@pytest.mark.parametrize("reply", [message("{"), message("{}"), message("", "refusal"), message(json.dumps(ANSWER), "schema_enforcement_failed")])
def test_unusable_answers(claude, reply):
    claude.reply = lambda request: reply
    with pytest.raises(ai.Unavailable, match="usable"):
        claude.ask()


@pytest.mark.parametrize("key", ["", "sk-abc\ndef", "sk abc", "sk-é"])
def test_missing_or_broken_key_sends_nothing(claude, key):
    with pytest.raises(ai.Unavailable, match="key") as problem:
        claude.ask(key)
    assert not hasattr(claude, "request") and (not key or key not in str(problem.value))
