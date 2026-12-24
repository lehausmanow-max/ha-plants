"""Light suggestions: the estimate, what a plant needs, the pets, and accepting or dismissing. Made-up rooms only."""

from datetime import date

import pytest
from test_health import ANSWER

from plants import light
from plants import register as store

WINTER, SPRING, SUMMER = date(2026, 1, 10), date(2026, 4, 10), date(2026, 7, 10)
SUN_UP = {"id": "attic", "kind": "room", "name": "Attic", "floor": 2, "window": "sw"}
SUN_DOWN = {"id": "hall", "kind": "room", "name": "Hall", "floor": 0, "window": "s"}
DIM_UP = {"id": "study", "kind": "room", "name": "Study", "floor": 1, "window": "ne"}
DIM_DOWN = {"id": "porch", "kind": "room", "name": "Porch", "floor": 0, "window": "n"}
CELLAR = {"id": "nook", "kind": "room", "name": "Nook", "floor": 1, "window": "none"}
BED = {"id": "border", "kind": "bed", "name": "Border", "floor": None, "window": None}


def assess(here, places=(), species="Monstera", sure=1, cats="none", dogs="none", distance="at", advice="", health=None,
           dismissed=None, today=WINTER):  # fmt: skip
    plant = {"species": species, "species_sure": sure, "risk_cats": cats, "risk_dogs": dogs}
    return light.assess(plant, here, [here, *places], distance, advice, health, dismissed, today)


def goes_to(result):
    s = result["suggestion"]
    return (s["place_id"], s["distance"]) if s else None


def seen(note="", cause="", sign="growth", state="problem", sure="likely", id="c1"):
    signs = {k: {"look": "fine", "note": ""} for k in ("leaf_colour", "spots", "pests", "wilting", "growth")}
    if note:
        signs[sign] = {"look": "problem", "note": note}
    causes = [{"name": cause, "sure": sure, "why": ""}] if cause else []
    return {"id": id, "state": state, "signs": signs, "causes": causes}


# --- The estimate -----------------------------------------------------------


def test_light_falls_with_distance_and_in_winter():
    for window in light.WINDOW_LIGHT:
        for column in range(3):
            at, near, far = (light.score(window, d, column) for d in ("at", "near", "far"))
            assert 0 <= far <= near <= at <= 4
        assert light.score(window, "at", 0) >= light.score(window, "at", 1) >= light.score(window, "at", 2)
    assert light.score("sw", "at", 2) > light.score("ne", "at", 2)
    assert light.score("none", "at", 0) < light.score("open", "at", 0) < light.score("n", "at", 0)


@pytest.mark.parametrize(
    "spot, distance",
    [("Window sill", "at"), ("On the floor, next to the window", "at"), ("Near the window", "near"),
     ("Corner of the room, window side", "near"), ("On the counter, mid room", "far"), ("Far from the window", "far"),
     ("Middle shelf by the window", "at"), ("Shelf along the wall", None), ("", None)],
)  # fmt: skip
def test_distance_from_the_words_for_the_spot(spot, distance):
    assert light.distance_from(spot) == distance


@pytest.mark.parametrize(
    "species, kind",
    [("Monstera deliciosa", "bright"), ("Christmas cactus", "bright"), ("Golden barrel cactus", "sun"), ("Jade pothos", "shade"),
     ("Jade plant", "sun"), ("Snake plant (Dracaena trifasciata)", "any"), ("Boston fern", "medium"), ("Mystery", None), ("", None)],
)  # fmt: skip
def test_need_by_plant_type(species, kind):
    assert light.need(species) == kind


@pytest.mark.parametrize(
    "advice, kind",
    [("Give it bright light near a window, but keep it out of harsh midday sun.", "bright"),
     ("Bright, indirect light. Avoid direct sun.", "bright"), ("Bright light out of direct sun.", "bright"),
     ("Full sun, at least six hours of direct sun.", "sun"), ("A sunny window sill.", "sun"), ("Low light or shade.", "shade"),
     ("Medium, filtered light; direct sun burns the leaves.", "medium"), ("Direct sun is not good for it.", None),
     ("Tolerates low light.", None), ("Bright light is best, tolerates low light.", "bright"), ("", None)],
)  # fmt: skip
def test_need_from_the_care_advice(advice, kind):
    assert light.need("Mystery plant", advice) == kind


# --- When there is a suggestion ---------------------------------------------


def test_too_dark_suggests_a_brighter_room_and_says_why():
    s = assess(DIM_UP, [SUN_UP])["suggestion"]
    assert (s["place_id"], s["distance"]) == ("attic", "at")
    assert "bright light" in s["why"] and "in winter" in s["why"] and "south-west" in s["why"]


def test_same_room_comes_first():
    assert goes_to(assess(SUN_UP, [SUN_DOWN], distance="far")) == ("attic", "at")
    assert goes_to(assess(SUN_DOWN, [DIM_UP], species="Boston fern", today=SUMMER)) == ("hall", "far")


def test_nothing_when_the_light_fits_or_nothing_is_better():
    assert goes_to(assess(SUN_UP, [SUN_DOWN])) is None
    assert goes_to(assess(DIM_UP, [DIM_DOWN, CELLAR, {**SUN_UP, "window": None}])) is None


def test_a_clearly_better_spot_is_offered_even_when_not_ideal():
    s = assess(CELLAR, [DIM_UP])["suggestion"]
    assert s["place_id"] == "study" and "Still not ideal" in s["why"]


def test_nothing_without_a_known_and_confirmed_type():
    for unknown in ({"species": ""}, {"sure": 0}, {"species": "Mystery"}):
        out = assess(DIM_UP, [SUN_UP], **unknown)
        assert (out["suggestion"], out["missing"], out["text"]) == (None, None, "")


def test_garden_beds_are_left_alone():
    assert goes_to(assess(BED, [SUN_UP])) is None
    assert goes_to(assess(CELLAR, [BED])) is None


def test_missing_facts_are_asked_for():
    assert assess({**DIM_UP, "window": None}, [SUN_UP])["missing"] == "window"
    out = assess(SUN_UP, [SUN_DOWN], distance=None)
    assert (out["missing"], out["suggestion"]) == ("distance", None)
    # Too dark in every spot of the room: no need to know the distance.
    assert goes_to(assess(DIM_UP, [SUN_UP], distance=None)) == ("attic", "at")


def test_accepting_never_leads_to_another_suggestion():
    places = [SUN_UP, SUN_DOWN, DIM_UP, DIM_DOWN, CELLAR, {**CELLAR, "id": "open", "window": "open"}]
    for today in (WINTER, SPRING, SUMMER):
        for species in ("Monstera", "Cactus", "Boston fern", "Pothos", "Snake plant"):
            for here in places:
                for distance in light.DISTANCES:
                    to = goes_to(assess(here, places, species=species, distance=distance, today=today))
                    if to:
                        there = next(p for p in places if p["id"] == to[0])
                        again = assess(there, places, species=species, distance=to[1], today=today)
                        assert again["suggestion"] is None, (species, here["id"], distance, today)


# --- The pets ---------------------------------------------------------------


@pytest.mark.parametrize("risk", ["mild", "serious"])
@pytest.mark.parametrize("here", [CELLAR, {**CELLAR, "floor": 0}])
def test_dog_toxic_plants_are_never_sent_to_the_ground_floor(risk, here):
    assert goes_to(assess(here, [SUN_DOWN], dogs=risk)) is None
    assert goes_to(assess(here, [SUN_DOWN, SUN_UP], dogs=risk)) == ("attic", "at")


def test_unknown_risk_is_not_sent_where_more_pets_reach():
    assert goes_to(assess(CELLAR, [SUN_DOWN], dogs="unknown")) is None
    assert goes_to(assess({**CELLAR, "floor": 0}, [SUN_DOWN], dogs="unknown")) == ("hall", "near")
    assert goes_to(assess(CELLAR, [SUN_DOWN], dogs="none", cats="serious")) == ("hall", "near")  # the cat is everywhere


def test_dog_toxic_plant_on_the_ground_floor_may_move_within_its_room():
    assert goes_to(assess(SUN_DOWN, [], dogs="serious", distance="far")) == ("hall", "near")


# --- The health check -------------------------------------------------------


def test_leaning_plant_goes_closer_although_the_estimate_is_fine():
    assert goes_to(assess(SUN_UP, distance="near")) is None
    out = assess(SUN_UP, distance="near", health=seen("It leans to one side."))
    assert goes_to(out) == ("attic", "at") and "too little light" in out["suggestion"]["why"]


def test_scorched_leaves_go_further_from_the_window():
    out = assess(SUN_UP, health=seen(cause="Sunburn"), today=SPRING)
    assert goes_to(out) == ("attic", "near") and "too much sun" in out["suggestion"]["why"]


def test_signs_against_the_estimate_mean_no_suggestion():
    assert goes_to(assess(DIM_UP, [SUN_UP], health=seen("Scorched patches.", sign="spots"))) is None


@pytest.mark.parametrize(
    "health", [seen("It leans.", state="healthy"), seen(cause="Too little light", sure="possible"), seen("Pale dots.", sign="spots"),
               seen("It leans.", cause="Sunburn"), seen("Clean cut on one side.")],
)  # fmt: skip
def test_weak_or_mixed_signs_do_not_count(health):
    assert light.evidence(health) is None


# --- Through the app --------------------------------------------------------


@pytest.fixture
def plant(client):
    for name, floor, window in (("Nook", 1, "none"), ("Attic", 2, "sw")):
        client.post("/api/places", json={"kind": "room", "name": name, "floor": floor, "window": window})
    data = {"name": "Leafy", "place_id": "nook", "species": "Monstera", "risk_cats": "mild", "risk_dogs": "mild"}
    return client.post("/api/plants", json=data).json()["id"]


def shown(answer, plant_id):
    return next(p for p in answer.json()["plants"] if p["id"] == plant_id)["light"]


def saved(plant_id):
    with store.connect() as db:
        row = db.execute("SELECT distance, old_health, dismissed FROM light WHERE plant_id = ?", (plant_id,)).fetchone()
    return tuple(row) if row else None


def test_accept_is_a_move(client, plant):
    s = shown(client.get("/api/register"), plant)["suggestion"]
    assert s["place_id"] == "attic"
    after = client.post(f"/api/plants/{plant}", json={"place_id": s["place_id"], "distance": s["distance"], "spot": ""})
    assert shown(after, plant)["suggestion"] is None
    assert shown(after, plant)["distance"] == s["distance"]


def test_dismissed_stays_away_until_something_changes(client, plant):
    url = f"/api/plants/{plant}/light"
    assert shown(client.post(url, json={"dismiss": True}), plant)["suggestion"] is None
    client.post("/api/places", json={"kind": "room", "name": "Loft", "floor": 2, "window": "s"})
    assert shown(client.post(f"/api/plants/{plant}", json={"name": "Other", "notes": "x"}), plant)["suggestion"] is None
    assert shown(client.post(url, json={"dismiss": True}), plant)["suggestion"] is None  # twice changes nothing
    assert shown(client.post(url, json={"dismiss": False}), plant)["suggestion"]
    client.post(url, json={"dismiss": True})
    assert shown(client.post(f"/api/plants/{plant}", json={"species": "Jade plant"}), plant)["suggestion"]


def test_filling_in_the_distance_does_not_bring_a_dismissed_one_back():
    room = assess(DIM_UP, [SUN_UP], distance=None)
    after = assess(DIM_UP, [SUN_UP], distance=None, dismissed=room["key"])
    assert (after["suggestion"], after["missing"]) == (None, None) and "Little light" in after["text"]
    assert goes_to(assess(DIM_UP, [SUN_UP], distance="at", dismissed=room["key"])) is None
    # In a room with better spots, another spot is a change.
    far = assess(SUN_UP, distance="far")
    assert goes_to(assess(SUN_UP, distance="far", dismissed=far["key"])) is None
    assert goes_to(assess({**SUN_UP, "window": "s"}, distance="far", dismissed=far["key"]))


def test_another_room_forgets_the_distance(client, plant):
    client.post(f"/api/plants/{plant}", json={"place_id": "attic", "distance": "near"})
    assert saved(plant)[0] == "near"
    client.post(f"/api/plants/{plant}", json={"notes": "still there"})
    assert saved(plant)[0] == "near"
    client.post(f"/api/plants/{plant}", json={"place_id": "nook"})
    assert saved(plant)[0] is None


def test_signs_from_before_a_move_do_not_count(client, plant):
    client.post(f"/api/plants/{plant}", json={"place_id": "attic"})
    result = {k: v for k, v in ANSWER.items() if k in ("state", "confidence", "summary", "changes", "better_photo", "signs", "causes", "steps", "look_for")}
    with store.connect() as db:
        store._insert(db, "health", {
            "id": "c1", "plant_id": plant, "checked_on": "2026-01-01", "result": store.json.dumps({**result, "pets": ["cat"]}),
        })  # fmt: skip
    # Filling in where it stands isn't a move, choosing another spot is.
    client.post(f"/api/plants/{plant}", json={"distance": "near"})
    assert saved(plant)[1] is None
    client.post(f"/api/plants/{plant}", json={"distance": "at"})
    assert saved(plant)[1] == "c1"


def test_bad_distance_and_unknown_plant(client, plant):
    assert client.post(f"/api/plants/{plant}/light", json={"distance": "close"}).status_code == 400
    assert client.post(f"/api/plants/{plant}", json={"distance": "close"}).status_code == 400
    assert client.post("/api/plants/none/light", json={"distance": "at"}).status_code == 404


def test_a_saved_copy_keeps_distance_and_dismissal(client, plant):
    client.post(f"/api/plants/{plant}/light", json={"dismiss": True})
    client.post(f"/api/plants/{plant}/light", json={"distance": "far"})
    before = saved(plant)
    copy = client.get("/api/copy").content
    client.post(f"/api/plants/{plant}/remove")
    assert client.post("/api/copy", content=copy).status_code == 200
    assert saved(plant) == before and before[2]
