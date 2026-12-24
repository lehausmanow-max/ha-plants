"""Places and plants through the API, the way the page uses it."""

import pytest


@pytest.fixture
def rooms(client):
    ids = {}
    for name, floor in (("Hall", 0), ("Study", 1)):
        r = client.post("/api/places", json={"kind": "room", "name": name, "floor": floor, "window": "sw"})
        ids[name] = r.json()["id"]
    ids["Bed"] = client.post("/api/places", json={"kind": "bed", "name": "Back border"}).json()["id"]
    return ids


def add(client, **data):
    r = client.post("/api/plants", json=data)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def plant(client, plant_id):
    return next(p for p in client.get("/api/register").json()["plants"] if p["id"] == plant_id)


def test_new_plant_defaults_to_not_known_yet(client, rooms):
    p = plant(client, add(client, name="Fern", place_id=rooms["Study"]))
    assert (p["risk_cats"], p["risk_dogs"]) == ("unknown", "unknown")
    assert p["safety"]["level"] == "unknown"


def test_id_survives_rename_and_move_and_is_never_reused(client, rooms):
    first = add(client, name="Test Fern", place_id=rooms["Study"])
    assert first == "test_fern_study"
    client.post(f"/api/plants/{first}", json={"name": "Other", "place_id": rooms["Hall"]})
    assert plant(client, first)["name"] == "Other"
    client.post(f"/api/plants/{first}/remove")
    assert add(client, name="Test Fern", place_id=rooms["Study"]) == "test_fern_study_2"


def test_names_in_other_alphabets_get_an_id(client, rooms):
    assert add(client, name="Фикус", place_id=rooms["Hall"]) == "plant_hall"
    assert add(client, name="Орхидея", place_id=rooms["Hall"]) == "plant_hall_2"


def test_moving_checks_the_pets_again(client, rooms):
    p = add(client, name="X", place_id=rooms["Study"], risk_cats="none", risk_dogs="mild")
    assert plant(client, p)["safety"]["level"] == "none"
    for place in ("Hall", "Bed"):
        preview = client.post("/api/check", json={"place_id": rooms[place], "risk_cats": "none", "risk_dogs": "mild"})
        assert preview.json()["level"] == "mid"
        client.post(f"/api/plants/{p}", json={"place_id": rooms[place]})
        assert plant(client, p)["safety"]["level"] == "mid"


def test_room_changing_floor_checks_the_pets_again(client, rooms):
    p = add(client, name="X", place_id=rooms["Study"], risk_cats="none", risk_dogs="mild")
    client.post(f"/api/places/{rooms['Study']}", json={"floor": 0})
    assert plant(client, p)["safety"]["level"] == "mid"


def test_edit_keeps_what_was_not_sent(client, rooms):
    p = add(client, name="X", place_id=rooms["Study"], species="Ivy", species_sure=False, spot="Shelf", notes="n")
    client.post(f"/api/plants/{p}", json={"species_sure": True})
    got = plant(client, p)
    assert (got["species"], got["species_sure"], got["spot"], got["notes"]) == ("Ivy", True, "Shelf", "n")


def test_remove_and_undo(client, rooms):
    p = add(client, name="X", place_id=rooms["Study"])
    assert client.post(f"/api/plants/{p}/remove").json()["plants"] == []
    client.post(f"/api/places/{rooms['Study']}/remove")
    assert client.post(f"/api/plants/{p}/restore").json()["plants"][0]["id"] == p


def test_room_with_plants_cannot_be_removed(client, rooms):
    add(client, name="X", place_id=rooms["Study"])
    r = client.post(f"/api/places/{rooms['Study']}/remove")
    assert r.status_code == 400 and "Move them" in r.json()["error"]


@pytest.mark.parametrize(
    "bad", [{"name": " "}, {"name": "x" * 81}, {"risk_cats": "maybe"}, {"place_id": "nowhere"}, {"species_sure": "no"}]
)
def test_bad_plants_are_refused_in_plain_words(client, rooms, bad):
    r = client.post("/api/plants", json={"name": "X", "place_id": rooms["Hall"], **bad})
    assert r.status_code == 400 and r.json()["error"]
    assert client.get("/api/register").json()["plants"] == []


@pytest.mark.parametrize("bad", [{"floor": None}, {"floor": 3}, {"floor": True}, {"window": "up"}, {"kind": "shed"}])
def test_bad_rooms_are_refused(client, bad):
    r = client.post("/api/places", json={"kind": "room", "name": "X", "floor": 1, **bad})
    assert r.status_code == 400 and r.json()["error"]


def test_garden_bed_has_no_floor_or_window(client):
    r = client.post("/api/places", json={"kind": "bed", "name": "B", "floor": 1, "window": "n"})
    bed = r.json()["places"][0]
    assert (bed["floor"], bed["window"], bed["pets"]) == (None, None, ["cat", "dog"])


def test_unknown_plant_and_broken_request(client):
    assert client.post("/api/plants/none", json={"name": "x"}).status_code == 404
    assert client.post("/api/plants", content=b"not json").status_code == 400


def test_other_websites_cannot_change_the_list(client):
    r = client.post("/api/places", json={"kind": "bed", "name": "B"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    assert client.get("/api/register").json()["places"] == []


def care(client, plant_id, job="water"):
    return next(j for j in plant(client, plant_id)["care"]["jobs"] if j["job"] == job)


def test_mark_done_and_undo(client, rooms):
    p = add(client, name="X", place_id=rooms["Study"])
    assert care(client, p)["level"] == "soon"
    client.post(f"/api/plants/{p}/care/water", json={"done": True})
    assert care(client, p)["level"] == "later"
    assert care(client, p)["last_done"]
    client.post(f"/api/plants/{p}/care/water", json={"last_done": None})
    assert care(client, p)["text"] == "Water check"


def test_changing_how_often_keeps_the_last_time(client, rooms):
    p = add(client, name="X", place_id=rooms["Study"])
    client.post(f"/api/plants/{p}/care/water", json={"last_done": "2026-01-02"})
    client.post(f"/api/plants/{p}/care/water", json={"every_days": 5})
    assert (care(client, p)["every_days"], care(client, p)["last_done"]) == (5, "2026-01-02")


@pytest.mark.parametrize(
    "bad", [{"every_days": -1}, {"every_days": 2.5}, {"every_days": True}, {"last_done": "soon"}, {"last_done": "2999-01-01"}]
)
def test_bad_care_is_refused(client, rooms, bad):
    p = add(client, name="X", place_id=rooms["Study"])
    r = client.post(f"/api/plants/{p}/care/water", json=bad)
    assert r.status_code == 400 and r.json()["error"]


def test_unknown_care_job_or_plant(client, rooms):
    p = add(client, name="X", place_id=rooms["Study"])
    assert client.post(f"/api/plants/{p}/care/dance", json={"done": True}).status_code == 404
    assert client.post("/api/plants/none/care/water", json={"done": True}).status_code == 404
