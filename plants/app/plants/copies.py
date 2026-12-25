"""Save the whole register to one file, and load it into an empty app.

This is how the list gets from the Legion into Home Assistant without passing through the
public repo. IDs come along unchanged.
"""

import io
import json
import re
import zipfile
from datetime import date

from . import health, photos, register

# 1: up to 0.3.0, without earlier photos and health checks. 2: 0.4.0, without light suggestions.
# 3: 0.5.0, without what was learned from damp soil. Reminder settings belong to one Home Assistant, so they stay out.
FORMAT = 4
MAX_UNPACKED = 200 * 1024 * 1024
ID = re.compile(r"[a-z0-9_]{1,140}")
NOT_A_COPY = "That file isn't a copy saved by Plants."


def save() -> bytes:
    with register.connect() as db:
        data = {
            "format": FORMAT,
            "places": [dict(r) for r in db.execute("SELECT * FROM places ORDER BY rowid")],
            "plants": [dict(r) for r in db.execute("SELECT * FROM plants ORDER BY rowid")],
            "care": [dict(r) for r in db.execute("SELECT * FROM care ORDER BY rowid")],
            "profiles": [dict(r) for r in db.execute("SELECT * FROM profiles ORDER BY rowid")],
            "health": [dict(r) for r in db.execute("SELECT * FROM health ORDER BY rowid")],
            "photos": [dict(r) for r in db.execute("SELECT * FROM photos ORDER BY rowid")],
            "light": [dict(r) for r in db.execute("SELECT * FROM light ORDER BY rowid")],
            "damp": [dict(r) for r in db.execute("SELECT * FROM damp ORDER BY rowid")],
        }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("plants.json", json.dumps(data, ensure_ascii=False, indent=1))
        for photo in data["photos"]:
            if (photos.PHOTO_DIR / photo["file"]).is_file():
                z.write(photos.PHOTO_DIR / photo["file"], f"photos/{photo['file']}")
    return out.getvalue()


def _row(raw: dict, cleaned: dict) -> dict:
    """A checked row that keeps its ID and dates."""
    if not ID.fullmatch(raw["id"]):
        raise ValueError("bad id")
    dates = {k: raw.get(k) for k in ("created_at", "removed_at")}
    date.fromisoformat(dates["created_at"][:10])  # the care schedule counts from it
    if not isinstance(dates["removed_at"], str | None):
        raise ValueError("bad date")
    return {"id": raw["id"], **cleaned, **dates}


def _day(value: str) -> str:
    return date.fromisoformat(value).isoformat()


def _health_row(raw: dict) -> dict:
    if not ID.fullmatch(raw["id"]):
        raise ValueError("bad id")
    return {
        "id": raw["id"],
        "plant_id": raw["plant_id"],
        "checked_on": _day(raw["checked_on"]),
        "result": json.dumps(health.clean_result(json.loads(raw["result"])), ensure_ascii=False),
        "follow_up": _day(raw["follow_up"]) if raw.get("follow_up") else None,
        "done_on": _day(raw["done_on"]) if raw.get("done_on") else None,
    }


def _light_row(raw: dict) -> dict:
    row = {"plant_id": raw["plant_id"], "distance": register.clean_distance(raw["distance"])}
    for k in ("old_health", "dismissed"):
        if raw[k] is not None and (not isinstance(raw[k], str) or len(raw[k]) > 300):
            raise ValueError("bad light")
        row[k] = raw[k]
    return row


def _damp_row(raw: dict) -> dict:
    row = {"plant_id": raw["plant_id"], "wait_until": _day(raw["wait_until"]) if raw["wait_until"] else None}
    for k in ("summer_days", "winter_days"):
        if raw[k] is not None and (type(raw[k]) is not int or not 1 <= raw[k] <= 3 * register.MAX_DAYS):
            raise ValueError("bad number of days")
        row[k] = raw[k]
    return row


def load(blob: bytes) -> None:
    """Replace the rooms here with the copy. Refused when there are plants, so nothing is lost."""
    if register.everything()["plants"]:
        raise register.Problem("There are plants on this list already. A copy can only be loaded into an empty list.")
    stored = []
    try:
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                    raise register.Problem("That file is too large.")
                data = json.loads(z.read("plants.json"))
                if data["format"] not in range(1, FORMAT + 1):
                    raise register.Problem("That copy was saved by a different version of Plants. Update Plants first.")
                places = [_row(p, register.clean_place(p)) for p in data["places"]]
                jobs = [
                    {"plant_id": c["plant_id"], "job": c["job"], **register.clean_care(c)} for c in data["care"]
                ]
                # Copies saved by 0.2.0 have no care advice yet.
                profiles = [
                    {"plant_id": p["plant_id"], **register.clean_profile(p)} for p in data.get("profiles", [])
                ]
                checked = [_health_row(c) for c in data.get("health", [])]
                lights = [_light_row(r) for r in data.get("light", [])]
                damp = [_damp_row(r) for r in data.get("damp", [])]
                pictures = data.get("photos")
                if pictures is None:
                    pictures = [
                        {"file": p["photo"], "plant_id": p["id"], "taken_on": p["created_at"][:10]}
                        for p in data["plants"] if p.get("photo")
                    ]  # fmt: skip
                plants = []
                for p in data["plants"]:
                    row = _row(p, register.clean_plant({**p, "species_sure": bool(p["species_sure"])}))
                    row["moisture_entity"] = p.get("moisture_entity")
                    row["photo"] = p.get("photo")
                    plants.append(row)
                new_names, timeline, inside = {}, [], set(z.namelist())
                known = {p["id"] for p in plants}
                for p in pictures:
                    if p["plant_id"] not in known:
                        raise ValueError("photo without a plant")
                    if f"photos/{p['file']}" not in inside:
                        continue
                    row = {"plant_id": p["plant_id"], "taken_on": _day(p["taken_on"]), "health_id": p.get("health_id")}
                    # Cleaned again, so a copy can't bring in a photo with location data.
                    row["file"] = photos.store(p["plant_id"], z.read(f"photos/{p['file']}"))
                    stored.append(row["file"])
                    new_names[p["file"]] = row["file"]
                    timeline.append(row)
                for row in plants:
                    row["photo"] = new_names.get(row["photo"])
        except register.Problem:
            raise
        except (zipfile.BadZipFile, KeyError, TypeError, ValueError, AttributeError) as exc:
            raise register.Problem(NOT_A_COPY) from exc

        with register.connect() as db:
            if db.execute("SELECT 1 FROM plants WHERE removed_at IS NULL").fetchone():
                raise register.Problem("There are plants on this list already.")
            old_photos = [r[0] for r in db.execute("SELECT file FROM photos")]
            db.execute("DELETE FROM damp")
            db.execute("DELETE FROM light")
            db.execute("DELETE FROM photos")
            db.execute("DELETE FROM health")
            db.execute("DELETE FROM care")
            db.execute("DELETE FROM profiles")
            db.execute("DELETE FROM plants")
            db.execute("DELETE FROM places")
            try:
                for row in places:
                    register._insert(db, "places", row)
                for row in plants:
                    register._insert(db, "plants", row)
                for row in jobs:
                    register._insert(db, "care", row)
                for row in profiles:
                    register._insert(db, "profiles", row)
                for row in checked:
                    register._insert(db, "health", row)
                for row in lights:
                    register._insert(db, "light", row)
                for row in damp:
                    register._insert(db, "damp", row)
                for row in timeline:
                    register._insert(db, "photos", row)
            except Exception as exc:
                raise register.Problem(NOT_A_COPY) from exc
    except BaseException:
        for name in stored:
            photos.delete(name)
        raise
    for name in old_photos:
        photos.delete(name)
