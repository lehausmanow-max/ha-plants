"""Reminders on the phone: what to send when, to whom, and what the buttons do.

One notification per room at 19:00, and at 9:30 for jobs that need daylight. Nothing is sent when
nothing is due, or during a holiday. A job that isn't done comes back the next day by itself, so
"Tomorrow" only has to put the notification away.
"""

import json
import logging
import re
import secrets
import threading
from datetime import date, datetime, time, timedelta

from . import care, ha, health, register

log = logging.getLogger(__name__)

DAYLIGHT, EVENING, PHOTOS = "daylight", "evening", "photos"
SLOTS = {DAYLIGHT: (time(9, 30), ("health", "repot")), EVENING: (time(19, 0), ("water", "feed"))}
LATE = timedelta(hours=2)  # when the app or Home Assistant was off at that time, still send this long after it
WORDS = {"water": "Water", "feed": "Feed", "repot": "Repot", "health": "Check the health of"}
BUTTONS = {"done": "Done", "later": "Tomorrow", "damp": "Still damp"}
ACTION = re.compile(r"PLANTS_(DONE|LATER|DAMP)_([0-9a-f]{16}|test)")
PHOTO_DAYS = 30  # a plant without a photo this new is asked for
PHOTO_AGAIN = 7  # and asked for again after this many days when nobody reacts
KEEP = 14  # days a sent notification's buttons keep working
CHOICES = ("phone", "person", "other_phone", "other_on")

_lock = threading.RLock()  # the clock and the buttons run in different threads


# --- What is due ------------------------------------------------------------


def due(slot: str, today: date) -> list[tuple[dict, list[tuple[dict, str]]]]:
    """Per room, in the order of the list: the plants and jobs that are due today or late."""
    everything = register.everything()
    out = []
    for place in everything["places"]:
        jobs = [
            (plant, job["job"])
            for plant in everything["plants"] if plant["place_id"] == place["id"]
            for job in plant["care"]["jobs"]
            if job["job"] in SLOTS[slot][1] and job["level"] != "off" and job["due"] <= today.isoformat()
        ]  # fmt: skip
        if jobs:
            out.append((place, sorted(jobs, key=lambda j: SLOTS[slot][1].index(j[1]))))
    return out


def old_photos(today: date) -> list[tuple[dict, list[dict]]]:
    """Per room, the plants without a photo from the last month. Garden beds only in the growing season."""
    everything = register.everything()
    limit = (today - timedelta(days=PHOTO_DAYS)).isoformat()
    out = []
    for place in everything["places"]:
        if place["kind"] == "bed" and today.month not in care.BED_SEASONS["water"]:
            continue
        plants = [
            p for p in everything["plants"]
            if p["place_id"] == place["id"] and (p["photos"][-1]["taken_on"] if p["photos"] else p["added"]) <= limit
        ]  # fmt: skip
        if plants:
            out.append((place, plants))
    return out


def _names(plants: list[dict]) -> str:
    return ", ".join(p["name"] for p in plants)


def words(place: dict, jobs: list[tuple[dict, str]]) -> dict:
    """The notification for one room."""
    lines = [f"{WORDS[k]}: {_names([p for p, job in jobs if job == k])}" for k in WORDS if any(j == k for _, j in jobs)]
    if len(jobs) > 1:
        lines.append("The buttons count for all of these. Tap here to do them one by one.")
    buttons = ["done", "later"] + (["damp"] if any(job == "water" for _, job in jobs) else [])
    return {"title": f"{place['name']}: {len(jobs)} plant {'job' if len(jobs) == 1 else 'jobs'}", "message": "\n".join(lines), "buttons": buttons}


def photo_words(rooms: list[tuple[dict, list[dict]]]) -> dict:
    lines = [f"{place['name']}: {_names(plants)}" for place, plants in rooms]
    return {
        "title": "Time for new plant photos",
        "message": "\n".join(["No photo from the last month:", *lines, "Tap here to add them."]),
        "buttons": ["done", "later"],
    }


def _photos_wanted(settings: dict, today: date) -> list:
    return old_photos(today) if settings.get("photos_quiet_until", "") <= today.isoformat() else []


def preview(today: date) -> list[dict]:
    """What today's notifications look like now. For the Reminders page."""
    out = []
    for slot, (at, _) in SLOTS.items():
        for place, jobs in due(slot, today):
            out.append({"slot": slot, "place": place["id"], "at": f"{at:%H:%M}", **words(place, jobs)})
        if slot == DAYLIGHT and (rooms := _photos_wanted(register.settings(), today)):
            out.append({"slot": PHOTOS, "place": None, "at": f"{at:%H:%M}", **photo_words(rooms)})
    return [{**n, "buttons": [{"do": b, "label": BUTTONS[b]} for b in n["buttons"]]} for n in out]


# --- Settings ---------------------------------------------------------------


def on_holiday(settings: dict, today: date) -> bool:
    return bool(settings.get("holiday_from")) and settings["holiday_from"] <= today.isoformat() <= settings["holiday_until"]


def choose(data: dict) -> None:
    """Which phones, whose home or away counts, and the second phone's switch. Only what was sent."""
    row = {}
    for key, pattern in (("phone", ha.PHONE), ("other_phone", ha.PHONE), ("person", ha.PERSON)):
        if key in data:
            value = data[key] or ""
            if not isinstance(value, str) or value and not pattern.fullmatch(value):
                raise register.Problem("Choose one from the list.")
            row[key] = value
    if "other_on" in data:
        row["other_on"] = data["other_on"] is True
    with _lock:
        now = {**register.settings(), **row}
        if now.get("other_on") and not (now.get("other_phone") and now.get("person")):
            raise register.Problem("Choose the second phone, and who has to be away.")
        register.set_settings(row)


def recipient(settings: dict) -> str:
    """The first phone. Or the second one, if its switch is on and the person is away."""
    if settings.get("other_on") and settings.get("other_phone") and ha.away(settings.get("person", "")):
        return settings["other_phone"]
    return settings.get("phone", "")


# --- Sending ----------------------------------------------------------------


def _tag(slot: str, place_id: str | None) -> str:
    # The same for a room every day, so a new notification takes the place of yesterday's.
    return f"plants-{slot}-{place_id}" if place_id else f"plants-{slot}"


def _send(phone: str, reminder_id: str, tag: str, note: dict, quiet: bool = False) -> None:
    data = {
        "tag": tag, "group": "plants", "channel": "Plants", "notification_icon": "mdi:sprout", "priority": "high",
        "clickAction": ha.page(), "url": ha.page(),
        "actions": [{"action": f"PLANTS_{b.upper()}_{reminder_id}", "title": BUTTONS[b]} for b in note["buttons"]],
    }  # fmt: skip
    if quiet:
        data["alert_once"] = True
    ha.notify(phone, note["title"], note["message"], data)


def _open(where: str = "", values: tuple = ()) -> list[dict]:
    with register.connect() as db:
        return [dict(r) for r in db.execute(f"SELECT * FROM reminders WHERE open = 1 {where}", values)]


def _close(reminder: dict) -> None:
    """Put a notification away. If the phone can't be reached, its buttons are harmless: they skip what's done."""
    with register.connect() as db:
        db.execute("UPDATE reminders SET open = 0 WHERE id = ?", (reminder["id"],))
    try:
        ha.clear(reminder["phone"], _tag(reminder["slot"], reminder["place_id"]))
    except ha.Unreachable:
        pass


def _deliver(slot: str, today: date, phone: str, place_id: str | None, jobs: list, note: dict) -> None:
    """Send one notification, once a day. Written down first, so a quick press on a button is understood."""
    day, reminder_id = today.isoformat(), secrets.token_hex(8)
    with register.connect() as db:
        if db.execute("SELECT 1 FROM reminders WHERE slot = ? AND day = ? AND place_id IS ?", (slot, day, place_id)).fetchone():
            return
        register._insert(db, "reminders", {
            "id": reminder_id, "slot": slot, "day": day, "place_id": place_id, "phone": phone, "jobs": json.dumps(jobs),
        })  # fmt: skip
    try:
        _send(phone, reminder_id, _tag(slot, place_id), note)
    except BaseException:
        with register.connect() as db:
            db.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        raise
    with register.connect() as db:  # an earlier one on this phone is covered now, so it mustn't clear this one later
        db.execute(
            "UPDATE reminders SET open = 0 WHERE slot = ? AND place_id IS ? AND phone = ? AND id != ?",
            (slot, place_id, phone, reminder_id),
        )


def _send_slot(slot: str, today: date, settings: dict) -> None:
    phone = recipient(settings)
    if not phone or on_holiday(settings, today):
        return
    rooms = due(slot, today)
    wanted = _photos_wanted(settings, today) if slot == DAYLIGHT else []
    # Yesterday's notifications go away, unless today's lands on top of them on the same phone.
    replaced = {(phone, slot, place["id"]) for place, _ in rooms} | ({(phone, PHOTOS, None)} if wanted else set())
    slots = (slot, PHOTOS) if slot == DAYLIGHT else (slot,)
    for old in _open("AND day < ?", (today.isoformat(),)):
        if old["slot"] in slots and (old["phone"], old["slot"], old["place_id"]) not in replaced:
            if old["slot"] != PHOTOS or old["phone"] != phone:
                _close(old)
    for place, jobs in rooms:
        _deliver(slot, today, phone, place["id"], [[p["id"], job] for p, job in jobs], words(place, jobs))
    if wanted:
        _deliver(PHOTOS, today, phone, None, [], photo_words(wanted))
        register.set_settings({"photos_quiet_until": (today + timedelta(days=PHOTO_AGAIN)).isoformat()})


def tick(now: datetime) -> None:
    """Runs every few seconds: sends what it's time for, and puts away what was done in the app."""
    with _lock:
        today = now.date()
        settings = register.settings()
        for slot, (at, _) in SLOTS.items():
            start = datetime.combine(today, at)
            if start <= now < start + LATE and settings.get(f"sent_{slot}") != today.isoformat():
                _send_slot(slot, today, settings)  # when this fails, the next tick tries again
                register.set_settings({f"sent_{slot}": today.isoformat()})
        for reminder in _open():
            if not _still_due(reminder, today):
                _close(reminder)
        with register.connect() as db:
            db.execute("DELETE FROM reminders WHERE day < ?", ((today - timedelta(days=KEEP)).isoformat(),))


def _still_due(reminder: dict, today: date) -> list:
    if reminder["slot"] == PHOTOS:
        return old_photos(today)
    mine = json.loads(reminder["jobs"])
    return [
        (place, [(p, job) for p, job in jobs if [p["id"], job] in mine])
        for place, jobs in due(reminder["slot"], today) if any([p["id"], job] in mine for p, job in jobs)
    ]  # fmt: skip


# --- The buttons ------------------------------------------------------------


def act(do: str, slot: str, rooms: list, today: date) -> None:
    """What a button does to the plants. rooms: only what's still due, so a second press changes nothing."""
    if slot == PHOTOS:
        days = {"done": PHOTO_DAYS, "later": 1}[do]
        register.set_settings({"photos_quiet_until": (today + timedelta(days=days)).isoformat()})
        return
    for plant, job in [j for _, jobs in rooms for j in jobs]:
        if do == "damp" and job == "water":
            register.still_damp(plant["id"])
        elif do == "done" and job == "health":
            health.change(plant["id"], plant["health"]["id"], {"done": True})
        elif do == "done":
            register.set_care(plant["id"], job, {"done": True})


def pressed(action: str) -> None:
    """A button on a phone. Every app's buttons arrive here, so anything else is ignored."""
    match = ACTION.fullmatch(action)
    if not match:
        return
    do, reminder_id = match[1].lower(), match[2]
    with _lock:
        if reminder_id == "test":
            register.set_settings({"test_pressed": datetime.now().isoformat(timespec="seconds")})
            return
        with register.connect() as db:
            row = db.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
        if row is None:
            return
        reminder, today = dict(row), date.today()
        act(do, reminder["slot"], _still_due(reminder, today), today)
        log.info("Notification button: %s", BUTTONS[do])
        left = _still_due(reminder, today) if do == "damp" else []
        if not left:
            _close(reminder)
            return
        # The soil is damp, but feeding is still to do: show only that. The press put the old one away.
        place, jobs = left[0]
        with register.connect() as db:
            db.execute("UPDATE reminders SET jobs = ? WHERE id = ?", (json.dumps([[p["id"], j] for p, j in jobs]), reminder_id))
        try:
            _send(reminder["phone"], reminder_id, _tag(reminder["slot"], reminder["place_id"]), words(place, jobs), quiet=True)
        except ha.Unreachable:
            pass


def try_button(data: dict) -> None:
    """A button on the page's preview. Does the same as the one on the phone."""
    today, slot, do = date.today(), data.get("slot"), data.get("do")
    if slot not in (*SLOTS, PHOTOS) or do not in BUTTONS or (slot == PHOTOS and do == "damp"):
        raise register.Problem("Reload the page and try again.")
    with _lock:
        rooms = [] if slot == PHOTOS else [r for r in due(slot, today) if r[0]["id"] == data.get("place")]
        act(do, slot, rooms, today)


def test(other: bool) -> None:
    """A made-up reminder, to see how it looks and whether the buttons arrive. Changes no plant."""
    phone = register.settings().get("other_phone" if other else "phone", "")
    if not phone:
        raise register.Problem("Choose a phone and save first.")
    note = {
        "title": "Test from Plants",
        "message": "This is how a reminder looks. Press a button to try it. Nothing changes on your plants.",
        "buttons": ["done", "later", "damp"],
    }
    register.set_settings({"test_pressed": ""})
    try:
        _send(phone, "test", "plants-test", note)
    except ha.Unreachable as exc:
        raise register.Problem(str(exc)) from exc


# --- Running ----------------------------------------------------------------


def _clock(stop: threading.Event) -> None:
    while not stop.wait(20):
        try:
            tick(datetime.now())
        except ha.Unreachable:
            pass  # logged there, and tried again
        except Exception:
            log.exception("The reminders didn't work this time")


def start() -> threading.Event:
    """Start the clock and the listener. Set the returned event to stop them."""
    stop = threading.Event()
    for name, run, args in (("clock", _clock, (stop,)), ("buttons", ha.listen, (pressed, stop))):
        threading.Thread(target=run, args=args, name=name, daemon=True).start()
    log.info("Reminders at %s, by the clock here it's %s", " and ".join(f"{at:%H:%M}" for at, _ in SLOTS.values()), f"{datetime.now():%H:%M}")
    return stop
