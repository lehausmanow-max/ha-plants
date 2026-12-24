"""Save the whole register to one file, and load it into an empty app.

This is how the list gets from the Legion into Home Assistant without passing through the
public repo. IDs come along unchanged.
"""

import io
import json
import re
import zipfile
from datetime import date

from . import photos, register

FORMAT = 1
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
        }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("plants.json", json.dumps(data, ensure_ascii=False, indent=1))
        for plant in data["plants"]:
            if plant["photo"] and (photos.PHOTO_DIR / plant["photo"]).is_file():
                z.write(photos.PHOTO_DIR / plant["photo"], f"photos/{plant['photo']}")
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
                if data["format"] != FORMAT:
                    raise register.Problem("That copy was saved by a different version of Plants. Update Plants first.")
                places = [_row(p, register.clean_place(p)) for p in data["places"]]
                jobs = [
                    {"plant_id": c["plant_id"], "job": c["job"], **register.clean_care(c)} for c in data["care"]
                ]
                # Copies saved by 0.2.0 have no care advice yet.
                profiles = [
                    {"plant_id": p["plant_id"], **register.clean_profile(p)} for p in data.get("profiles", [])
                ]
                plants = []
                for p in data["plants"]:
                    row = _row(p, register.clean_plant({**p, "species_sure": bool(p["species_sure"])}))
                    row["moisture_entity"] = p.get("moisture_entity")
                    row["photo"] = None
                    if p.get("photo") and f"photos/{p['photo']}" in z.namelist():
                        # Cleaned again, so a copy can't bring in a photo with location data.
                        row["photo"] = photos.store(row["id"], z.read(f"photos/{p['photo']}"))
                        stored.append(row["photo"])
                    plants.append(row)
        except register.Problem:
            raise
        except (zipfile.BadZipFile, KeyError, TypeError, ValueError, AttributeError) as exc:
            raise register.Problem(NOT_A_COPY) from exc

        with register.connect() as db:
            if db.execute("SELECT 1 FROM plants WHERE removed_at IS NULL").fetchone():
                raise register.Problem("There are plants on this list already.")
            old_photos = [r[0] for r in db.execute("SELECT photo FROM plants WHERE photo IS NOT NULL")]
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
            except Exception as exc:
                raise register.Problem(NOT_A_COPY) from exc
    except BaseException:
        for name in stored:
            photos.delete(name)
        raise
    for name in old_photos:
        photos.delete(name)
