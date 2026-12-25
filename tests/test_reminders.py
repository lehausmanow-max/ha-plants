"""Phone reminders: what is sent when and to whom, what the buttons do, and "still damp"."""

import json
import threading
from datetime import date, datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from websockets.sync.server import serve

from plants import care, ha, register, reminders

TODAY = date.today()
EVENING = datetime.combine(TODAY, time(19, 0))
MORNING = datetime.combine(TODAY, time(9, 30))
FINE = {"look": "fine", "note": ""}
RESULT = {
    "state": "watch", "confidence": "low", "summary": "x", "changes": "", "better_photo": "", "causes": [], "steps": [],
    "look_for": "", "pets": ["cat"], "signs": {k: FINE for k in ("leaf_colour", "spots", "pests", "wilting", "growth")},
}  # fmt: skip


def days_ago(n):
    return (TODAY - timedelta(days=n)).isoformat()


class Phones:
    """Stands in for Home Assistant."""

    def __init__(self):
        self.sent, self.cleared, self.away, self.broken = [], [], False, False

    def notify(self, phone, title, message, data):
        if self.broken:
            raise ha.Unreachable("off")
        if message == "clear_notification":
            self.cleared.append((phone, data["tag"]))
        else:
            self.sent.append({"phone": phone, "title": title, "message": message, **data})

    def press(self, note, label):
        reminders.pressed(next(a["action"] for a in note["actions"] if a["title"] == label))


@pytest.fixture
def phones(client, monkeypatch):
    fake = Phones()
    monkeypatch.setattr(ha, "notify", fake.notify)
    monkeypatch.setattr(ha, "away", lambda person: fake.away)
    monkeypatch.setattr(ha, "page", lambda: "/x_plants")
    reminders.choose({"phone": "mobile_app_one"})
    return fake


@pytest.fixture
def home(client, phones):
    """Two rooms. Ivy and Fern share one; nothing is due yet."""
    for name in ("Hall", "Study"):
        client.post("/api/places", json={"kind": "room", "name": name, "floor": 1})
    for name, place in (("Ivy", "hall"), ("Fern", "hall"), ("Aloe", "study")):
        plant = client.post("/api/plants", json={"name": name, "place_id": place}).json()["id"]
        client.post(f"/api/plants/{plant}/care/water", json={"last_done": TODAY.isoformat()})
    return client


def water(client, plant, last, every=None):
    client.post(f"/api/plants/{plant}/care/water", json={"last_done": days_ago(last), "every_days": every})


def feed_is_due(client, plant):
    # Feeding waits for spring, so in winter a due feeding has to be made up.
    client.post(f"/api/plants/{plant}/care/feed", json={"last_done": days_ago(60), "every_days": 30})


def check_is_due(plant):
    with register.connect() as db:
        row = {"id": "c1", "plant_id": plant, "checked_on": days_ago(7), "result": json.dumps(RESULT), "follow_up": TODAY.isoformat()}
        register._insert(db, "health", row)


def job(client, plant, name="water"):
    found = next(p for p in client.get("/api/register").json()["plants"] if p["id"] == plant)
    return next((j for j in found["care"]["jobs"] if j["job"] == name), None)


# --- When and what ----------------------------------------------------------


def test_nothing_due_sends_nothing(home, phones):
    reminders.tick(MORNING)
    reminders.tick(EVENING)
    assert phones.sent == []


def test_one_notification_per_room_at_seven_and_only_once(home, phones):
    for plant in ("ivy_hall", "fern_hall", "aloe_study"):
        water(home, plant, 60)
    reminders.tick(EVENING - timedelta(minutes=1))
    assert phones.sent == []
    for minutes in (0, 1, 60):
        reminders.tick(EVENING + timedelta(minutes=minutes))
    assert [n["title"] for n in phones.sent] == ["Hall: 2 plant jobs", "Study: 1 plant job"]
    note = phones.sent[0]
    assert note["message"].startswith("Water: Ivy, Fern\n")
    assert [a["title"] for a in note["actions"]] == ["Done", "Tomorrow", "Still damp"]
    assert note["clickAction"] == "/x_plants" and note["phone"] == "mobile_app_one"
    assert len({a["action"] for n in phones.sent for a in n["actions"]}) == 6


def test_a_watering_that_is_only_due_tomorrow_waits(home, phones):
    water(home, "ivy_hall", 4, every=5)
    assert job(home, "ivy_hall")["level"] == "soon"
    reminders.tick(EVENING)
    assert phones.sent == []


def test_daylight_jobs_come_at_half_past_nine(home, phones):
    water(home, "ivy_hall", 60)
    check_is_due("ivy_hall")
    reminders.tick(MORNING - timedelta(minutes=1))
    assert phones.sent == []
    reminders.tick(MORNING)
    assert [(n["title"], n["message"]) for n in phones.sent] == [("Hall: 1 plant job", "Check the health of: Ivy")]
    assert [a["title"] for a in phones.sent[0]["actions"]] == ["Done", "Tomorrow"]
    phones.press(phones.sent[0], "Done")
    assert job(home, "ivy_hall", "health") is None
    assert job(home, "ivy_hall")["level"] == "late"


def test_not_done_comes_back_the_next_day(home, phones):
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING)
    phones.press(phones.sent[0], "Tomorrow")
    assert phones.cleared == [("mobile_app_one", "plants-evening-hall")]
    assert job(home, "ivy_hall")["level"] == "late"
    reminders.tick(EVENING + timedelta(hours=1))
    assert len(phones.sent) == 1
    reminders.tick(EVENING + timedelta(days=1))
    assert len(phones.sent) == 2


def test_yesterdays_jobs_dont_clear_todays_notification(home, phones):
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING - timedelta(days=1))
    water(home, "fern_hall", 60)
    reminders.tick(EVENING)
    assert len(phones.sent) == 2
    home.post("/api/plants/ivy_hall/care/water", json={"done": True})
    reminders.tick(EVENING + timedelta(minutes=5))
    assert phones.cleared == []  # Fern still needs water


def test_missed_time_is_made_up_for_two_hours(home, phones):
    water(home, "ivy_hall", 60)
    phones.broken = True
    with pytest.raises(ha.Unreachable):
        reminders.tick(EVENING)
    phones.broken = False
    reminders.tick(EVENING + timedelta(minutes=90))
    assert len(phones.sent) == 1


def test_too_late_waits_for_tomorrow(home, phones):
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING + timedelta(hours=2))
    assert phones.sent == []


# --- To whom ----------------------------------------------------------------


@pytest.mark.parametrize("switch, away, phone", [(False, True, "one"), (True, False, "one"), (True, True, "two")])
def test_second_phone_only_with_its_switch_on_and_the_person_away(home, phones, switch, away, phone):
    reminders.choose({"other_phone": "mobile_app_two", "person": "person.x", "other_on": switch})
    phones.away = away
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING)
    assert [n["phone"] for n in phones.sent] == [f"mobile_app_{phone}"]


def test_yesterdays_notification_leaves_the_other_phone(home, phones):
    reminders.choose({"other_phone": "mobile_app_two", "person": "person.x", "other_on": True})
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING)
    phones.away = True
    reminders.tick(EVENING + timedelta(days=1))
    assert [n["phone"] for n in phones.sent] == ["mobile_app_one", "mobile_app_two"]
    assert phones.cleared == [("mobile_app_one", "plants-evening-hall")]


def test_no_phone_means_off(home, phones):
    reminders.choose({"phone": ""})
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING)
    assert phones.sent == []


@pytest.mark.parametrize("bad", [{"phone": "../x"}, {"phone": 3}, {"person": "light.x"}, {"other_on": True}])
def test_bad_choices_are_refused(client, bad):
    assert client.post("/api/reminders", json=bad).status_code == 400


# --- Buttons ----------------------------------------------------------------


def test_done_marks_every_plant_in_the_notification(home, phones):
    water(home, "ivy_hall", 60)
    water(home, "fern_hall", 60)
    water(home, "aloe_study", 60)
    reminders.tick(EVENING)
    phones.press(phones.sent[0], "Done")
    assert [job(home, p)["last_done"] for p in ("ivy_hall", "fern_hall", "aloe_study")] == [TODAY.isoformat(), TODAY.isoformat(), days_ago(60)]
    assert phones.cleared == [("mobile_app_one", "plants-evening-hall")]


def test_done_in_the_app_puts_the_notification_away(home, phones):
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING)
    home.post("/api/plants/ivy_hall/care/water", json={"done": True})
    reminders.tick(EVENING + timedelta(minutes=5))
    assert phones.cleared == [("mobile_app_one", "plants-evening-hall")]


def test_a_late_press_skips_what_was_done_since(home, phones):
    water(home, "ivy_hall", 60)
    water(home, "fern_hall", 60)
    reminders.tick(EVENING)
    water(home, "ivy_hall", 1)
    phones.press(phones.sent[0], "Done")
    assert job(home, "ivy_hall")["last_done"] == days_ago(1)
    assert job(home, "fern_hall")["last_done"] == TODAY.isoformat()


def test_still_damp_skips_and_waits_longer_and_counts_once(home, phones):
    water(home, "ivy_hall", 60)
    usual = job(home, "ivy_hall")["estimate"]
    reminders.tick(EVENING)
    for _ in range(2):
        phones.press(phones.sent[0], "Still damp")
    now = job(home, "ivy_hall")
    assert now["last_done"] == days_ago(60)  # nothing was watered
    assert now["due"] == (TODAY + timedelta(days=care.damp_wait(usual))).isoformat()
    assert now["every"] == now["learned"] == usual + care.damp_wait(usual)
    home.post("/api/plants/ivy_hall/care/water", json={"done": True})
    assert job(home, "ivy_hall")["due"] == (TODAY + timedelta(days=now["every"])).isoformat()


def test_still_damp_keeps_the_feeding(home, phones, monkeypatch):
    monkeypatch.setattr(care, "SEASONS", {})
    water(home, "ivy_hall", 60)
    feed_is_due(home, "ivy_hall")
    reminders.tick(EVENING)
    phones.press(phones.sent[0], "Still damp")
    assert (phones.sent[1]["message"], phones.sent[1]["alert_once"]) == ("Feed: Ivy", True)
    assert [a["title"] for a in phones.sent[1]["actions"]] == ["Done", "Tomorrow"]
    phones.press(phones.sent[1], "Done")
    assert job(home, "ivy_hall", "feed")["last_done"] == TODAY.isoformat()
    assert job(home, "ivy_hall")["last_done"] == days_ago(60)


@pytest.mark.parametrize("action", ["PLANTS_DONE_0123456789abcdef", "PILLS_DONE", "", "PLANTS_DONE_x' OR 1=1"])
def test_other_buttons_are_ignored(home, phones, action):
    water(home, "ivy_hall", 60)
    reminders.tick(EVENING)
    reminders.pressed(action)
    assert job(home, "ivy_hall")["level"] == "late"


def test_the_test_reminder_changes_no_plant(home, phones):
    water(home, "ivy_hall", 60)
    assert home.post("/api/reminders/test", json={}).json()["test_pressed"] == ""
    phones.press(phones.sent[0], "Done")
    assert home.get("/api/reminders").json()["test_pressed"]
    assert job(home, "ivy_hall")["level"] == "late"


def test_the_preview_buttons_do_the_same(home):
    water(home, "ivy_hall", 60)
    shown = home.get("/api/reminders").json()["preview"]
    assert [(n["title"], n["at"], n["place"]) for n in shown] == [("Hall: 1 plant job", "19:00", "hall")]
    after = home.post("/api/reminders/try", json={"slot": "evening", "place": "hall", "do": "done"}).json()
    assert after["preview"] == []
    assert job(home, "ivy_hall")["last_done"] == TODAY.isoformat()
    assert home.post("/api/reminders/try", json={"slot": "x", "do": "done"}).status_code == 400


# --- Still damp in the app --------------------------------------------------


def test_damp_in_the_app_and_undo(home):
    water(home, "ivy_hall", 60)
    before = job(home, "ivy_hall")
    home.post("/api/plants/ivy_hall/damp", json={})
    assert job(home, "ivy_hall")["level"] == "later"
    home.post("/api/plants/ivy_hall/damp", json={"undo": True})
    assert job(home, "ivy_hall") == before


def test_a_number_set_by_hand_stays(home):
    water(home, "ivy_hall", 60, every=8)
    home.post("/api/plants/ivy_hall/damp", json={})
    now = job(home, "ivy_hall")
    assert (now["every_days"], now["every"], now["learned"]) == (8, 8, None)
    assert now["due"] == (TODAY + timedelta(days=2)).isoformat()


def test_learning_stops_at_three_times_the_usual(home):
    usual = job(home, "ivy_hall")["estimate"]
    for _ in range(12):
        with register.connect() as db:
            db.execute("UPDATE damp SET wait_until = NULL")
        water(home, "ivy_hall", 200)
        home.post("/api/plants/ivy_hall/damp", json={})
    assert job(home, "ivy_hall")["learned"] == 3 * usual


@pytest.mark.parametrize("change", [{"species": "Cactus"}, {"place_id": "study"}])
def test_another_type_or_room_forgets_what_was_learned(home, change):
    water(home, "ivy_hall", 60)
    home.post("/api/plants/ivy_hall/damp", json={})
    home.post("/api/plants/ivy_hall", json=change)
    assert job(home, "ivy_hall")["learned"] is None


def test_choosing_the_estimate_forgets_what_was_learned(home):
    water(home, "ivy_hall", 60)
    home.post("/api/plants/ivy_hall/damp", json={})
    home.post("/api/plants/ivy_hall/care/water", json={"every_days": None, "learned": False})
    assert job(home, "ivy_hall")["learned"] is None


def test_winter_and_summer_are_learned_apart():
    damp = {"wait_until": None, "summer_days": None, "winter_days": 20}
    plant = {"species": "", "name": "X", "created_at": "2026-01-01"}
    every = [care.schedule(plant, {}, False, day, damp=damp)["jobs"][0]["every"] for day in (date(2026, 1, 5), date(2026, 6, 5))]
    assert every == [20, 10]


def test_a_saved_copy_brings_what_was_learned(home):
    water(home, "ivy_hall", 60)
    home.post("/api/plants/ivy_hall/damp", json={})
    before, copy = job(home, "ivy_hall"), home.get("/api/copy").content
    for plant in ("ivy_hall", "fern_hall", "aloe_study"):
        home.post(f"/api/plants/{plant}/remove")
    assert home.post("/api/copy", content=copy).status_code == 200
    assert job(home, "ivy_hall") == before


# --- Photos -----------------------------------------------------------------


def make_old(days=40):
    with register.connect() as db:
        db.execute("UPDATE plants SET created_at = ?", (days_ago(days),))


def test_photo_reminder_once_a_month_for_the_whole_house(home, phones):
    reminders.tick(MORNING)
    assert phones.sent == []
    make_old()
    with register.connect() as db:
        register._insert(db, "photos", {"file": "f.jpg", "plant_id": "fern_hall", "taken_on": days_ago(5)})
    day = timedelta(days=1)
    reminders.tick(MORNING + day)
    assert phones.sent[0]["message"].splitlines()[1:3] == ["Hall: Ivy", "Study: Aloe"]
    for n in range(2, 8):  # nobody reacts: not every day again, but after a week
        reminders.tick(MORNING + n * day)
    assert len(phones.sent) == 1
    reminders.tick(MORNING + 8 * day)
    assert len(phones.sent) == 2


@pytest.mark.parametrize("label, days", [("Tomorrow", 1), ("Done", 30)])
def test_photo_buttons(home, phones, label, days):
    make_old()
    reminders.tick(MORNING)
    phones.press(phones.sent[0], label)
    assert register.settings()["photos_quiet_until"] == (TODAY + timedelta(days=days)).isoformat()
    assert phones.cleared == [("mobile_app_one", "plants-photos")]


# --- Holidays ---------------------------------------------------------------


def holiday(client, start, end):
    dates = {"from": days_ago(-start), "until": days_ago(-end)}
    return client.post("/api/holiday", json=dates)


def test_no_reminders_during_a_holiday(home, phones):
    water(home, "ivy_hall", 60)
    assert holiday(home, 0, 1).status_code == 200
    reminders.tick(EVENING)
    reminders.tick(EVENING + timedelta(days=1))
    assert phones.sent == []
    reminders.tick(EVENING + timedelta(days=2))
    assert len(phones.sent) == 1


def test_the_list_gathers_plants_into_few_visits(home):
    water(home, "ivy_hall", 0, every=10)
    water(home, "fern_hall", 0, every=12)
    home.post("/api/plants/aloe_study/care/water", json={"every_days": 0})
    visits = holiday(home, 1, 25).json()["visits"]
    assert [v["day"] for v in visits] == [days_ago(-10), days_ago(-20)]
    assert [[p["name"] for p in v["rooms"][0]["plants"]] for v in visits] == [["Ivy", "Fern"], ["Ivy", "Fern"]]


def test_damp_soil_gets_its_full_wait_on_the_list(home):
    water(home, "ivy_hall", 60)
    water(home, "fern_hall", 60)
    home.post("/api/plants/fern_hall/damp", json={})
    visits = holiday(home, 0, 5).json()["visits"]
    assert [(v["day"], [p["name"] for p in v["rooms"][0]["plants"]]) for v in visits] == [
        (TODAY.isoformat(), ["Ivy"]), (days_ago(-2), ["Fern"]),
    ]  # fmt: skip


def test_back_home_fills_in_the_dates(home):
    water(home, "ivy_hall", 60)
    water(home, "fern_hall", 0, every=100)
    holiday(home, 0, 20)
    after = home.post("/api/holiday/finish", json={"watered": True}).json()
    assert (after["holiday_from"], after["visits"]) == ("", [])
    assert job(home, "ivy_hall")["last_done"] == TODAY.isoformat()


def test_list_to_send_is_safe_and_complete(home):
    home.post("/api/plants/ivy_hall", json={"name": "<b>Ivy</b>", "spot": "Shelf"})
    water(home, "ivy_hall", 60)
    assert home.get("/api/holiday").status_code == 404
    text = holiday(home, 0, 3).json()["list_text"]
    assert "- Hall, first floor: <b>Ivy</b> (Shelf)" in text
    page = home.get("/api/holiday")
    assert "attachment" in page.headers["content-disposition"]
    assert "&lt;b&gt;Ivy&lt;/b&gt; (Shelf)" in page.text and "<b>Ivy" not in page.text


@pytest.mark.parametrize("start, end", [(3, 1), (-9, -5), (0, 200)])
def test_silly_holidays_are_refused(client, start, end):
    assert holiday(client, start, end).status_code == 400
    assert client.post("/api/holiday", json={}).status_code == 400


# --- Talking to Home Assistant ----------------------------------------------


@pytest.fixture
def server(monkeypatch):
    """A tiny Home Assistant on this computer."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, data, code=200):
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):
            states = [{"entity_id": "person.x", "state": "not_home", "attributes": {"friendly_name": "X"}}, {"entity_id": "sun.sun"}]
            actions = [{"domain": "light", "services": {}}, {"domain": "notify", "services": {"mobile_app_my_phone": {}, "notify": {}}}]
            answers = {
                "/api/services": actions, "/api/states": states, "/api/states/person.x": states[0],
                "/addons/self/info": {"data": {"slug": "abc_plants"}},
            }  # fmt: skip
            self.reply(answers.get(self.path, {}), 200 if self.path in answers else 404)

        def do_POST(self):
            seen.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.reply([])

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    for name in ("CORE", "SUPERVISOR"):
        monkeypatch.setattr(ha, name, f"http://127.0.0.1:{http.server_port}")
    monkeypatch.setattr(ha, "_page", None)
    yield seen
    http.shutdown()
    http.server_close()


def test_requests(server):
    ha.notify("mobile_app_my_phone", "T", "M", {"tag": "x"})
    assert server == [("/api/services/notify/mobile_app_my_phone", {"title": "T", "message": "M", "data": {"tag": "x"}})]
    assert ha.choices() == {"phones": [{"id": "mobile_app_my_phone", "name": "My phone"}], "people": [{"id": "person.x", "name": "X"}]}
    assert (ha.away("person.x"), ha.away("person.nobody"), ha.away("")) == (True, False, False)
    assert ha.page() == "/abc_plants"
    with pytest.raises(ha.Unreachable):
        ha.notify("../../x", "T", "M", {})


def test_button_presses_arrive_and_the_connection_comes_back(monkeypatch):
    got, stop, asked = [], threading.Event(), []

    def core(ws):
        ws.send('{"type": "auth_required"}')
        asked.append(json.loads(ws.recv())["type"])
        ws.send('{"type": "auth_ok"}')
        asked.append(json.loads(ws.recv())["event_type"])
        ws.send('{"id": 1, "type": "result", "success": true}')
        ws.send(json.dumps({"id": 1, "type": "event", "event": {"data": {"action": f"A{len(asked) // 2}", "tag": "t"}}}))
        # Then the connection drops.

    def pressed(action):
        got.append(action)
        if len(got) == 2:
            stop.set()
        raise ValueError("a broken press doesn't stop the listener")

    monkeypatch.setattr(stop, "wait", lambda seconds: None)  # no waiting before connecting again
    with serve(core, "127.0.0.1", 0) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        monkeypatch.setattr(ha, "CORE", f"http://127.0.0.1:{srv.socket.getsockname()[1]}")
        listener = threading.Thread(target=ha.listen, args=(pressed, stop), daemon=True)
        listener.start()
        listener.join(20)
        srv.shutdown()
    assert got == ["A1", "A2"]
    assert asked[:2] == ["auth", "mobile_app_notification_action"]
    assert ha.connected is False
