"""The plant register: places and plants in SQLite.

IDs are readable slugs (monstera_bathroom), set once. They never change, even when a plant is
renamed or moved, and are never reused: removed plants and places keep their row.
"""

import json
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from . import care, config, light, safety

DB_FILE = config.DATA_DIR / "plants.db"
SCHEMA_VERSION = 5
KINDS = ("room", "bed")
FLOORS = (0, 1, 2)
# "none" is a room without a window, "open" one without a window that's open to a room with one.
# No value means not known yet.
WINDOWS = (*light.WINDOW_LIGHT, *light.NO_WINDOW)

SCHEMA = """
CREATE TABLE places (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('room', 'bed')),
    name TEXT NOT NULL,
    floor INTEGER,
    window TEXT,
    created_at TEXT NOT NULL,
    removed_at TEXT,
    CHECK ((kind = 'room') = (floor IS NOT NULL))
);
CREATE TABLE plants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    species TEXT NOT NULL DEFAULT '',
    species_sure INTEGER NOT NULL DEFAULT 1,
    place_id TEXT NOT NULL REFERENCES places(id),
    spot TEXT NOT NULL DEFAULT '',
    risk_cats TEXT NOT NULL DEFAULT 'unknown' CHECK (risk_cats IN ('none', 'mild', 'serious', 'unknown')),
    risk_dogs TEXT NOT NULL DEFAULT 'unknown' CHECK (risk_dogs IN ('none', 'mild', 'serious', 'unknown')),
    notes TEXT NOT NULL DEFAULT '',
    photo TEXT,
    moisture_entity TEXT,
    created_at TEXT NOT NULL,
    removed_at TEXT
);
-- Only what someone set or did. No number means the estimate for the plant type, 0 means never.
CREATE TABLE care (
    plant_id TEXT NOT NULL REFERENCES plants(id),
    job TEXT NOT NULL CHECK (job IN ('water', 'feed', 'repot')),
    every_days INTEGER,
    last_done TEXT,
    PRIMARY KEY (plant_id, job)
);
"""
# Added in version 2: the care advice someone confirmed for a plant. Days: 0 means not needed.
PROFILES = """
CREATE TABLE profiles (
    plant_id TEXT PRIMARY KEY REFERENCES plants(id),
    light TEXT NOT NULL,
    water TEXT NOT NULL,
    humidity TEXT NOT NULL,
    temperature TEXT NOT NULL,
    soil TEXT NOT NULL,
    feeding TEXT NOT NULL,
    repotting TEXT NOT NULL,
    pruning TEXT NOT NULL,
    water_days INTEGER NOT NULL,
    feed_days INTEGER NOT NULL,
    repot_days INTEGER NOT NULL
);
"""
# Added in version 3: every photo with its day, and the health checks someone saved.
# plants.photo stays the one on top; it's also in photos.
HISTORY = """
CREATE TABLE health (
    id TEXT PRIMARY KEY,
    plant_id TEXT NOT NULL REFERENCES plants(id),
    checked_on TEXT NOT NULL,
    result TEXT NOT NULL,
    follow_up TEXT,
    done_on TEXT
);
CREATE TABLE photos (
    file TEXT PRIMARY KEY,
    plant_id TEXT NOT NULL REFERENCES plants(id),
    taken_on TEXT NOT NULL,
    health_id TEXT REFERENCES health(id)
);
INSERT INTO photos SELECT photo, id, saved_on(photo, created_at), NULL FROM plants WHERE photo IS NOT NULL;
"""
# Added in version 4: what the light suggestions need to remember about a plant.
# distance: how close to the window (at, near, far), if someone said so.
# old_health: the newest health check at the last move; what it saw belongs to the old spot.
# dismissed: the suggestion someone doesn't want (light.assess's key).
LIGHT = """
CREATE TABLE light (
    plant_id TEXT PRIMARY KEY REFERENCES plants(id),
    distance TEXT CHECK (distance IN ('at', 'near', 'far')),
    old_health TEXT,
    dismissed TEXT
);
"""
# Added in version 5.
# damp: what "still damp" left behind for a plant: the day to look again, and how many days between
# waterings the app learned for each half of the year. before: the row as it was, for Undo.
# settings: the choices on the Reminders page, and what the reminders need to remember.
# reminders: every notification sent, so its buttons still work later. jobs: [[plant ID, job], ...].
REMINDERS = """
CREATE TABLE damp (
    plant_id TEXT PRIMARY KEY REFERENCES plants(id),
    wait_until TEXT,
    summer_days INTEGER,
    winter_days INTEGER,
    before TEXT
);
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE reminders (
    id TEXT PRIMARY KEY,
    slot TEXT NOT NULL,
    day TEXT NOT NULL,
    place_id TEXT,
    phone TEXT NOT NULL,
    jobs TEXT NOT NULL,
    open INTEGER NOT NULL DEFAULT 1
);
"""
ADVICE = ("light", "water", "humidity", "temperature", "soil", "feeding", "repotting", "pruning")
ADVICE_DAYS = tuple(f"{job}_days" for job in care.JOBS)
ADVICE_LENGTH = 400
MAX_DAYS = 3650

PLACE_COLUMNS = ("id", "kind", "name", "floor", "window", "created_at", "removed_at")
PLANT_COLUMNS = (
    "id", "name", "species", "species_sure", "place_id", "spot", "risk_cats", "risk_dogs",
    "notes", "photo", "moisture_entity", "created_at", "removed_at",
)  # fmt: skip


class Problem(ValueError):
    """Something the user can fix. The message is shown to them."""


class NotFound(Exception):
    pass


@contextmanager
def connect():
    """One connection per operation: saved if the block succeeds, undone if it fails."""
    db = sqlite3.connect(DB_FILE)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            yield db
    finally:
        db.close()


def _saved_on(file: str, created_at: str) -> str:
    """The day a photo from before version 3 was saved: the file's own date, if that can be right."""
    first = created_at[:10]
    try:
        day = date.fromtimestamp((config.DATA_DIR / "photos" / file).stat().st_mtime)
    except OSError:
        return first
    return day.isoformat() if first <= day.isoformat() and day <= date.today() else first


def init() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError("This database was made by a newer version of Plants.")
        # Only adds tables. What older versions made (1: 0.2.0, 2: 0.3.0, 3: 0.4.0, 4: 0.5.0) stays as it is.
        missing = " ".join((SCHEMA, PROFILES, HISTORY, LIGHT, REMINDERS)[version:])
        if missing:
            db.create_function("saved_on", 2, _saved_on)
            db.executescript(f"BEGIN; {missing} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:60].strip("_")


def _new_id(db, table: str, wanted: str) -> str:
    candidate, n = wanted, 1
    while db.execute(f"SELECT 1 FROM {table} WHERE id = ?", (candidate,)).fetchone():
        n += 1
        candidate = f"{wanted}_{n}"
    return candidate


# --- Checking what comes in -------------------------------------------------


def _text(value, label: str, limit: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise Problem(f"{label} should be text.")
    value = value.strip()
    if required and not value:
        raise Problem(f"{label} is missing.")
    if len(value) > limit:
        raise Problem(f"{label} is too long. Keep it under {limit} characters.")
    return value


def _choice(value, choices, label: str):
    # "type" matters: True would otherwise pass as floor 1.
    if not any(value == c and type(value) is type(c) for c in choices):
        raise Problem(f"Choose an answer for: {label}.")
    return value


def clean_place(data: dict) -> dict:
    kind = _choice(data.get("kind"), KINDS, "room or garden bed")
    is_room = kind == "room"
    window = data.get("window") or None
    return {
        "kind": kind,
        "name": _text(data.get("name"), "The name", 60, required=True),
        "floor": _choice(data.get("floor"), FLOORS, "floor") if is_room else None,
        "window": _choice(window, WINDOWS, "window direction") if is_room and window else None,
    }


def clean_plant(data: dict) -> dict:
    row = {
        "name": _text(data.get("name"), "The name", 80, required=True),
        "species": _text(data.get("species"), "The plant type", 120),
        "species_sure": int(_choice(data.get("species_sure", True), (True, False), "sure about the plant type")),
        "place_id": _text(data.get("place_id"), "The place", 80, required=True),
        "spot": _text(data.get("spot"), "The spot", 120),
        "risk_cats": _choice(data.get("risk_cats", "unknown"), safety.RISKS, "risk for cats"),
        "risk_dogs": _choice(data.get("risk_dogs", "unknown"), safety.RISKS, "risk for dogs"),
        "notes": _text(data.get("notes"), "The note", 1000),
    }
    if not row["species"]:
        row["species_sure"] = 1  # nothing to be unsure about
    return row


def clean_profile(data) -> dict:
    if not isinstance(data, dict):
        raise Problem("The care advice didn't come through. Try again.")
    row = {k: _text(data.get(k), f"The advice on {k}", ADVICE_LENGTH) for k in ADVICE}
    for k in ADVICE_DAYS:
        if type(data.get(k)) is not int or not 0 <= data[k] <= MAX_DAYS:
            raise Problem(f"Fill in a whole number of days, up to {MAX_DAYS}.")
        row[k] = data[k]
    return row


def clean_distance(value) -> str | None:
    """How close to the window. Empty means not known."""
    return _choice(value, tuple(light.DISTANCES), "how close to the window") if value else None


def clean_care(data: dict) -> dict:
    """How often and last done; only the parts that were sent."""
    row = {}
    if "every_days" in data:
        days = data["every_days"]
        if days is not None and (type(days) is not int or not 0 <= days <= MAX_DAYS):
            raise Problem(f"Fill in a whole number of days, up to {MAX_DAYS}.")
        row["every_days"] = days
    if "last_done" in data:
        day = data["last_done"]
        if day is not None:
            try:
                parsed = date.fromisoformat(day)
            except (TypeError, ValueError):
                raise Problem("That date doesn't look right.") from None
            # One day of slack, for a phone in a different time zone than the app.
            if parsed > date.today() + timedelta(days=1):
                raise Problem("The last time can't be in the future.")
            if parsed.year < 2000:
                raise Problem("That date is too long ago.")
            day = parsed.isoformat()
        row["last_done"] = day
    return row


# --- Reading ----------------------------------------------------------------


def _place_out(row) -> dict:
    out = {k: row[k] for k in ("id", "kind", "name", "floor", "window")}
    out["pets"] = safety.pets_that_reach(row["kind"], row["floor"])
    return out


def health_out(row) -> dict:
    return {**json.loads(row["result"]), **{k: row[k] for k in ("id", "checked_on", "follow_up", "done_on")}}


def _distance(spot: str, saved) -> str | None:
    """What someone said about the window, or else what the words for the spot say."""
    return (saved["distance"] if saved else None) or light.distance_from(spot)


def _light_of(plant, place, places: list, saved, profile: dict | None, newest: dict | None) -> dict:
    if newest and saved and saved["old_health"] == newest["id"]:
        newest = None
    return light.assess(
        dict(plant), dict(place), [dict(p) for p in places], _distance(plant["spot"], saved),
        profile["light"] if profile else "", newest, saved["dismissed"] if saved else None, date.today(),
    )  # fmt: skip


def _plant_out(
    row, place, places, saved_care: dict, profile: dict | None, pictures: list, checked: list, saved_light, damp
) -> dict:
    out = {k: row[k] for k in PLANT_COLUMNS if k not in ("created_at", "removed_at", "moisture_entity")}
    out["species_sure"], out["added"] = bool(row["species_sure"]), row["created_at"][:10]
    out["safety"] = safety.assess(place["kind"], place["floor"], row["risk_cats"], row["risk_dogs"])
    newest = health_out(checked[-1]) if checked else None
    follow_up = newest["follow_up"] if newest and not newest["done_on"] else None
    out["care"] = care.schedule(dict(row), saved_care, place["kind"] == "bed", date.today(), profile, follow_up, damp)
    out["profile"] = profile
    out["photos"] = [{k: p[k] for k in ("file", "taken_on", "health_id")} for p in pictures]
    out["health"], out["health_count"] = newest, len(checked)
    out["light"] = {k: v for k, v in _light_of(row, place, places, saved_light, profile, newest).items() if k != "key"}
    return out


def everything() -> dict:
    with connect() as db:
        places = db.execute(
            "SELECT * FROM places WHERE removed_at IS NULL ORDER BY kind = 'bed', floor, created_at, rowid"
        ).fetchall()
        plants = db.execute("SELECT * FROM plants WHERE removed_at IS NULL ORDER BY created_at, rowid").fetchall()
        saved = {}
        for r in db.execute("SELECT * FROM care"):
            saved.setdefault(r["plant_id"], {})[r["job"]] = dict(r)
        profiles = {
            r["plant_id"]: {k: r[k] for k in (*ADVICE, *ADVICE_DAYS)} for r in db.execute("SELECT * FROM profiles")
        }
        pictures, checked = {}, {}
        for r in db.execute("SELECT * FROM photos ORDER BY taken_on, rowid"):
            pictures.setdefault(r["plant_id"], []).append(r)
        for r in db.execute("SELECT * FROM health ORDER BY checked_on, rowid"):
            checked.setdefault(r["plant_id"], []).append(r)
        lights = {r["plant_id"]: r for r in db.execute("SELECT * FROM light")}
        damp = {r["plant_id"]: dict(r) for r in db.execute("SELECT * FROM damp")}
    by_id = {p["id"]: p for p in places}
    return {
        "places": [_place_out(p) for p in places],
        "plants": [
            _plant_out(
                p, by_id[p["place_id"]], places, saved.get(p["id"], {}), profiles.get(p["id"]),
                pictures.get(p["id"], []), checked.get(p["id"], []), lights.get(p["id"]), damp.get(p["id"]),
            )
            for p in plants
        ],  # fmt: skip
    }


def _live(db, table: str, row_id: str):
    row = db.execute(f"SELECT * FROM {table} WHERE id = ? AND removed_at IS NULL", (row_id,)).fetchone()
    if row is None:
        raise NotFound
    return row


def _live_place(db, place_id: str):
    try:
        return _live(db, "places", place_id)
    except NotFound:
        raise Problem("That room or bed isn't on the list any more. Choose another one.") from None


def check(data: dict) -> dict:
    """What the safety answer would be, before anything is saved."""
    plant = clean_plant({**data, "name": "check"})
    with connect() as db:
        place = _live_place(db, plant["place_id"])
    return safety.assess(place["kind"], place["floor"], plant["risk_cats"], plant["risk_dogs"])


# --- Changing ---------------------------------------------------------------


def _insert(db, table: str, row: dict) -> None:
    db.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))


def _update(db, table: str, row_id: str, row: dict) -> None:
    db.execute(f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in row)} WHERE id = ?", [*row.values(), row_id])


def _set_profile(db, plant_id: str, profile: dict | None) -> None:
    db.execute("DELETE FROM profiles WHERE plant_id = ?", (plant_id,))
    if profile:
        _insert(db, "profiles", {"plant_id": plant_id, **profile})


def _profile_in(data: dict) -> dict | None:
    return clean_profile(data["profile"]) if data.get("profile") is not None else None


def _set_light(db, plant_id: str, row: dict) -> None:
    db.execute("INSERT OR IGNORE INTO light (plant_id) VALUES (?)", (plant_id,))
    for column, value in row.items():
        db.execute(f"UPDATE light SET {column} = ? WHERE plant_id = ?", (value, plant_id))


def _saved_light(db, plant_id: str):
    return db.execute("SELECT * FROM light WHERE plant_id = ?", (plant_id,)).fetchone()


def _newest_health(db, plant_id: str):
    return db.execute(
        "SELECT * FROM health WHERE plant_id = ? ORDER BY checked_on DESC, rowid DESC", (plant_id,)
    ).fetchone()


def add_place(data: dict) -> str:
    row = clean_place(data)
    with connect() as db:
        new_id = _new_id(db, "places", slug(row["name"]) or row["kind"])
        _insert(db, "places", {"id": new_id, **row, "created_at": now()})
    return new_id


def edit_place(place_id: str, data: dict) -> None:
    with connect() as db:
        old = dict(_live(db, "places", place_id))
        _update(db, "places", place_id, clean_place({**old, **data}))


def remove_place(place_id: str) -> None:
    with connect() as db:
        _live(db, "places", place_id)
        n = db.execute(
            "SELECT count(*) FROM plants WHERE place_id = ? AND removed_at IS NULL", (place_id,)
        ).fetchone()[0]
        if n:
            raise Problem("There are still plants here. Move them somewhere else first.")
        _update(db, "places", place_id, {"removed_at": now()})


def add_plant(data: dict) -> str:
    row, profile = clean_plant(data), _profile_in(data)
    with connect() as db:
        place = _live_place(db, row["place_id"])
        wanted, where = slug(row["name"]) or "plant", slug(place["name"]) or place["kind"]
        if where not in wanted:  # "Bedroom plant" in the bedroom is just bedroom_plant
            wanted = f"{wanted}_{where}"
        new_id = _new_id(db, "plants", wanted)
        _insert(db, "plants", {"id": new_id, **row, "created_at": now()})
        _set_profile(db, new_id, profile)
    return new_id


def edit_plant(plant_id: str, data: dict) -> None:
    """Change some or all details. A move is an edit of place_id and spot.

    Care advice belongs to a plant type, so a new type without new advice removes the old advice.
    What someone set or did (the care table) is never touched here.
    """
    profile, distance = _profile_in(data), clean_distance(data.get("distance"))
    with connect() as db:
        old = dict(_live(db, "plants", plant_id))
        old["species_sure"] = bool(old["species_sure"])
        row = clean_plant({**old, **data})
        _live_place(db, row["place_id"])
        _update(db, "plants", plant_id, row)
        other_type = row["species"].casefold() != old["species"].casefold()
        if profile or other_type:
            _set_profile(db, plant_id, profile)
        other_place = row["place_id"] != old["place_id"]
        if other_type or other_place:  # how fast the soil dried says nothing about another plant or spot
            db.execute("DELETE FROM damp WHERE plant_id = ?", (plant_id,))
        if "distance" in data or other_place:  # in another room, the old distance means nothing
            before = _distance(old["spot"], _saved_light(db, plant_id))
            _set_light(db, plant_id, {"distance": distance})
            after = _distance(row["spot"], _saved_light(db, plant_id))
            # Filling in a distance that wasn't known isn't a move.
            if other_place or before and after != before:
                newest = _newest_health(db, plant_id)
                _set_light(db, plant_id, {"old_health": newest["id"] if newest else None})


def remove_plant(plant_id: str) -> None:
    with connect() as db:
        _live(db, "plants", plant_id)
        _update(db, "plants", plant_id, {"removed_at": now()})


def restore_plant(plant_id: str) -> None:
    with connect() as db:
        row = db.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
        if row is None:
            raise NotFound
        _update(db, "plants", plant_id, {"removed_at": None})
        _update(db, "places", row["place_id"], {"removed_at": None})


def require_plant(plant_id: str) -> None:
    with connect() as db:
        _live(db, "plants", plant_id)


def photo_of(plant_id: str) -> str | None:
    with connect() as db:
        return _live(db, "plants", plant_id)["photo"]


def place_for_check(place_id: str) -> dict | None:
    """Indoors or outside and the window's direction: all a photo check needs to know about a place."""
    with connect() as db:
        row = db.execute("SELECT kind, window FROM places WHERE id = ?", (place_id,)).fetchone()
    return dict(row) if row else None


def set_care(plant_id: str, job: str, data: dict) -> None:
    if job not in care.JOBS:
        raise NotFound
    if data.get("done") is True:
        data = {"last_done": date.today().isoformat()}
    row = clean_care(data)
    with connect() as db:
        _live(db, "plants", plant_id)
        if job == "water" and data.get("learned") is False:  # back to the usual number
            db.execute("DELETE FROM damp WHERE plant_id = ?", (plant_id,))
        db.execute("INSERT OR IGNORE INTO care (plant_id, job) VALUES (?, ?)", (plant_id, job))
        for column, value in row.items():
            db.execute(f"UPDATE care SET {column} = ? WHERE plant_id = ? AND job = ?", (value, plant_id, job))


def find_plant(plant_id: str) -> dict:
    plant = next((p for p in everything()["plants"] if p["id"] == plant_id), None)
    if plant is None:
        raise NotFound
    return plant


def still_damp(plant_id: str) -> bool:
    """Skip this watering and wait longer from now on. False when no watering is due, so twice counts once.

    A number someone set by hand stays: then only this watering moves.
    """
    job = next(j for j in find_plant(plant_id)["care"]["jobs"] if j["job"] == "water")
    if job["level"] not in ("late", "soon"):
        return False
    today, wait = date.today(), care.damp_wait(job["every"])
    row = {"wait_until": (today + timedelta(days=wait)).isoformat()}
    if job["every_days"] is None:
        row[f"{care.half_year(today)}_days"] = min(job["every"] + wait, 3 * job["estimate"])
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO damp (plant_id) VALUES (?)", (plant_id,))
        old = dict(db.execute("SELECT * FROM damp WHERE plant_id = ?", (plant_id,)).fetchone())
        row["before"] = json.dumps({k: old[k] for k in ("wait_until", "summer_days", "winter_days")})
        _set_damp(db, plant_id, row)
    return True


def undo_damp(plant_id: str) -> None:
    with connect() as db:
        _live(db, "plants", plant_id)
        old = db.execute("SELECT before FROM damp WHERE plant_id = ?", (plant_id,)).fetchone()
        if old and old["before"]:
            _set_damp(db, plant_id, {**json.loads(old["before"]), "before": None})


def _set_damp(db, plant_id: str, row: dict) -> None:
    db.execute(f"UPDATE damp SET {', '.join(f'{k} = ?' for k in row)} WHERE plant_id = ?", [*row.values(), plant_id])


def settings() -> dict:
    with connect() as db:
        return {r["key"]: json.loads(r["value"]) for r in db.execute("SELECT * FROM settings")}


def set_settings(row: dict) -> None:
    with connect() as db:
        for key, value in row.items():
            db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, json.dumps(value)))


def set_light(plant_id: str, data: dict) -> None:
    """Say how close to the window a plant stands, or dismiss its suggestion (False brings it back)."""
    row = {}
    if "distance" in data:
        row["distance"] = clean_distance(data["distance"])
    with connect() as db:
        plant = _live(db, "plants", plant_id)
        if data.get("dismiss") is False:
            row["dismissed"] = None
        elif data.get("dismiss") is True:
            places = db.execute("SELECT * FROM places WHERE removed_at IS NULL ORDER BY rowid").fetchall()
            profile = db.execute("SELECT light FROM profiles WHERE plant_id = ?", (plant_id,)).fetchone()
            newest = _newest_health(db, plant_id)
            now_shown = _light_of(
                plant, _live(db, "places", plant["place_id"]), places, _saved_light(db, plant_id), profile,
                health_out(newest) if newest else None,
            )  # fmt: skip
            if now_shown["suggestion"]:
                row["dismissed"] = now_shown["key"]
        if row:
            _set_light(db, plant_id, row)


def add_photo(plant_id: str, name: str, taken_on: str) -> None:
    """Add a photo to the plant's timeline. The newest goes on top; an older one only joins the row."""
    with connect() as db:
        plant = _live(db, "plants", plant_id)
        top = db.execute("SELECT taken_on FROM photos WHERE file = ?", (plant["photo"],)).fetchone()
        _insert(db, "photos", {"file": name, "plant_id": plant_id, "taken_on": taken_on})
        if top is None or taken_on >= top["taken_on"]:
            _update(db, "plants", plant_id, {"photo": name})


def _photo(db, plant_id: str, name: str):
    _live(db, "plants", plant_id)
    if not db.execute("SELECT 1 FROM photos WHERE file = ? AND plant_id = ?", (name, plant_id)).fetchone():
        raise NotFound


def top_photo(plant_id: str, name: str) -> None:
    with connect() as db:
        _photo(db, plant_id, name)
        _update(db, "plants", plant_id, {"photo": name})


def remove_photo(plant_id: str, name: str) -> None:
    """Take a photo off the timeline. When it was on top, the newest of the others takes over."""
    with connect() as db:
        _photo(db, plant_id, name)
        db.execute("DELETE FROM photos WHERE file = ?", (name,))
        if _live(db, "plants", plant_id)["photo"] == name:
            # Photos from a health check are often close-ups, so they come second.
            row = db.execute(
                "SELECT file FROM photos WHERE plant_id = ? ORDER BY health_id IS NULL DESC, taken_on DESC, rowid DESC",
                (plant_id,),
            ).fetchone()
            _update(db, "plants", plant_id, {"photo": row["file"] if row else None})
