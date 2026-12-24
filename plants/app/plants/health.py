"""Health checks: how a plant is doing, from new photos next to its earlier ones.

A check runs in the background (checks.py) and changes nothing. Saving it adds its photos to the
plant's timeline, keeps the answer, and plans the next check. The care someone set is never touched.
"""

import json
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ValidationError

from . import ai, care, checks, photos, register, safety

SOIL = {"wet": "wet", "damp": "damp", "dry": "dry"}
EARLIER_SIDE = 1000  # earlier photos are for comparing, so smaller and cheaper
MAX_AHEAD = 365
NOTE_LENGTH = 300
SIGNS = tuple(ai.Signs.model_fields)


# --- What is kept -----------------------------------------------------------


class SavedSign(BaseModel):
    look: Literal["fine", "problem", "cannot_tell"]
    note: str


class SavedCause(BaseModel):
    name: str
    sure: Literal["likely", "possible"]
    why: str


class SavedStep(BaseModel):
    text: str
    product: str
    pets: str


class Result(BaseModel):
    """A saved answer. Copies loaded from a file are checked against this too, so only add optional fields."""

    state: Literal["healthy", "watch", "problem"]
    confidence: Literal["high", "medium", "low"]
    summary: str
    changes: str
    better_photo: str
    signs: dict[str, SavedSign]
    causes: list[SavedCause]
    steps: list[SavedStep]
    look_for: str
    pets: list[Literal["cat", "dog"]]  # who could reach the plant when the plan was made


def clean_result(raw) -> dict:
    try:
        result = Result.model_validate(raw).model_dump()
    except ValidationError as exc:
        raise ValueError("not a health check") from exc
    if set(result["signs"]) != set(SIGNS):
        raise ValueError("not a health check")
    return result


def _shape(answer: ai.Health, reach: list[str], asked: bool) -> dict:
    """The AI's answer in the shape the page uses, short enough to read, with the pet check on top."""
    clip = checks.clip
    if not answer.usable:
        return {
            "usable": False,
            "summary": clip(answer.summary, 300),
            "better_photo": clip(answer.better_photo, 300) or "Try a sharp photo of the whole plant, in daylight.",
        }
    healthy = answer.state == "healthy"
    steps = []
    for s in [] if healthy else answer.steps[:6]:
        warning = safety.treatment_warning(f"{s.product} {s.text}", reach)
        steps.append(
            {"text": clip(s.text, 400), "product": clip(s.product, 80), "pets": f"{warning} {clip(s.pets, 300)}".strip()}
        )
    out = {
        "state": answer.state,
        "confidence": answer.confidence,
        "summary": clip(answer.summary, 400),
        "changes": clip(answer.changes, 400),
        "better_photo": clip(answer.better_photo, 300),
        "signs": {k: {"look": s.look, "note": clip(s.note, 250)} for k, s in answer.signs},
        "causes": []
        if healthy
        else [{"name": clip(c.name, 80), "sure": c.sure, "why": clip(c.why, 250)} for c in answer.causes[:3]],
        "steps": steps,
        "look_for": "" if healthy else clip(answer.look_for, 400),
        "pets": reach,
    }
    out = clean_result(out)
    question = None
    if answer.question and not asked and not healthy:
        options = [clip(o, 60) for o in answer.question.options if o.strip()][:4]
        if answer.question.text.strip() and len(options) > 1:
            question = {"text": clip(answer.question.text, 200), "options": options}
    days = 0 if healthy else min(max(answer.follow_up_days, 0), 60) or 7
    follow_up = (date.today() + timedelta(days=days)).isoformat() if days else None
    return {"usable": True, **out, "question": question, "follow_up": follow_up}


# --- Running a check --------------------------------------------------------


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def _earlier(db, plant_id: str) -> list[tuple[str, bytes]]:
    """The two newest photos and the very first one, as far as they are there."""
    rows = db.execute("SELECT * FROM photos WHERE plant_id = ? ORDER BY taken_on, rowid", (plant_id,)).fetchall()
    picked = [r for i, r in enumerate(rows) if i == 0 or i >= len(rows) - 2]
    return [
        (f"Earlier photo, from {_day(r['taken_on'])}", (photos.PHOTO_DIR / r["file"]).read_bytes())
        for r in picked if (photos.PHOTO_DIR / r["file"]).is_file()
    ]  # fmt: skip


def _facts(plant: dict, reach: list[str], soil: str, note: str) -> str:
    """What the app and the owner know, in words. The plant's own notes aren't sent."""
    lines = [f"Today is {_day(date.today().isoformat())}."]
    if plant["species"]:
        lines.append(f"The plant type: {plant['species']}" + ("" if plant["species_sure"] else " (a guess, not checked)"))
    else:
        lines.append("The plant type isn't known.")
    lines.append(f"Pets that can reach it: {' and '.join(reach)}.")
    for job in plant["care"]["jobs"]:
        if job["job"] == "health":
            continue
        if job["level"] == "off":
            lines.append(f"{care.VERBS[job['job']]}: not planned.")
            continue
        every = job["every_days"] or job["estimate"]
        last = f"last done on {_day(job['last_done'])}" if job["last_done"] else "nobody knows when it was last done"
        lines.append(f"{care.VERBS[job['job']]}: planned about every {every} days, {last}. The app now says: {job['text']}.")
    if plant["profile"]:
        lines += [f"Its light needs: {plant['profile']['light']}", f"Its water needs: {plant['profile']['water']}"]
    old = plant["health"]
    if old:
        lines.append(f"The last health check, on {_day(old['checked_on'])}, said: {old['summary']}")
        if old["causes"]:
            lines.append("Causes it named: " + "; ".join(f"{c['name']} ({c['sure']})" for c in old["causes"]))
        if old["steps"]:
            lines.append("Steps it gave: " + " ".join(s["text"] for s in old["steps"]))
    if soil:
        lines.append(f"The owner felt the soil today: it is {SOIL[soil]}.")
    if note:
        lines.append(f"The owner writes: {json.dumps(note, ensure_ascii=False)}")
    return "\n".join(lines)


def _begin(case: dict) -> str:
    facts = case["facts"]
    if case["asked"]:
        facts += f"\nYou asked the owner: {case['asked'][0]}\nThe owner answers: {case['asked'][1]}\nDon't ask anything else."
    new = [(f"New photo {n}, from {_day(day)}", photo) for n, (day, photo) in enumerate(case["new"], 1)]
    sent = [*case["earlier"], *new]
    return checks.begin(
        lambda: _shape(ai.provider().check_health(sent, facts, case["place"]), case["reach"], bool(case["asked"])), case
    )


def start(plant_id: str, blobs: list[bytes], soil: str = "", note: str = "") -> str:
    """Start a health check and return its ID."""
    plant = next((p for p in register.everything()["plants"] if p["id"] == plant_id), None)
    if plant is None:
        raise register.NotFound
    if not blobs:
        raise register.Problem("Add a new photo first.")
    if len(blobs) > checks.MAX_PHOTOS:
        raise register.Problem(f"Use up to {checks.MAX_PHOTOS} photos.")
    if soil and soil not in SOIL:
        raise register.Problem("Choose how the soil feels.")
    note = register._text(note, "What you noticed", NOTE_LENGTH)
    new = [(photos.taken_on(b).isoformat(), photos.for_check(b)) for b in blobs]
    with register.connect() as db:
        place = register._live(db, "places", plant["place_id"])
        earlier = [(label, photos.for_check(b, EARLIER_SIDE)) for label, b in _earlier(db, plant_id)]
    reach = safety.pets_that_reach(place["kind"], place["floor"])
    return _begin({
        "plant_id": plant_id, "new": new, "earlier": earlier, "reach": reach, "asked": None,
        "place": {"kind": place["kind"], "window": place["window"]}, "facts": _facts(plant, reach, soil, note),
    })  # fmt: skip


def reply(check_id: str, answer) -> str:
    """Answer the question a check asked: looks again at the same photos, as a new check."""
    case, result = checks.finished_case(check_id)
    if not result.get("question"):
        raise register.Problem("This check has no open question.")
    if answer not in result["question"]["options"]:
        raise register.Problem("Choose one of the answers.")
    return _begin({**case, "asked": (result["question"]["text"], answer)})


# --- Saving and following up ------------------------------------------------


def clean_day(value) -> str | None:
    """The day of the next check. Empty means no next check."""
    if value is None or value == "":
        return None
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise register.Problem("That date doesn't look right.") from None
    # One day of slack, for a phone in a different time zone than the app.
    if not date.today() - timedelta(days=1) <= day <= date.today() + timedelta(days=MAX_AHEAD):
        raise register.Problem("Choose a day between today and a year from now.")
    return day.isoformat()


def save(plant_id: str, data: dict) -> None:
    """Keep a check someone accepted: its photos, its answer and the day of the next check."""
    check_id = data.get("check")
    case, result = checks.finished_case(check_id if isinstance(check_id, str) else "")
    if case["plant_id"] != plant_id or not result["usable"]:
        raise register.Problem("That health check can't be saved. Start a new one.")
    follow_up = clean_day(data.get("follow_up"))
    kept = clean_result({k: v for k, v in result.items() if k in Result.model_fields})
    today = date.today().isoformat()
    stored = []
    try:
        for day, photo in case["new"]:
            stored.append((day, photos.store(plant_id, photo)))
        with register.connect() as db:
            plant = register._live(db, "plants", plant_id)
            if db.execute("SELECT 1 FROM health WHERE id = ?", (check_id,)).fetchone():
                raise register.Problem("That health check is saved already.")
            # The new check takes the place of an older one that was still open.
            db.execute("UPDATE health SET done_on = ? WHERE plant_id = ? AND done_on IS NULL", (today, plant_id))
            register._insert(db, "health", {
                "id": check_id, "plant_id": plant_id, "checked_on": today,
                "result": json.dumps(kept, ensure_ascii=False), "follow_up": follow_up, "done_on": None,
            })  # fmt: skip
            for day, name in stored:
                register._insert(db, "photos", {"file": name, "plant_id": plant_id, "taken_on": day, "health_id": check_id})
            if not plant["photo"]:
                register._update(db, "plants", plant_id, {"photo": stored[0][1]})
    except BaseException:
        for _, name in stored:
            photos.delete(name)
        raise
    checks.forget(plant_id)


def change(plant_id: str, health_id: str, data: dict) -> None:
    """Mark the next check as done or not done, or move it to another day."""
    row = {}
    if "done" in data:
        row["done_on"] = date.today().isoformat() if data["done"] is True else None
    if "follow_up" in data:
        row["follow_up"] = clean_day(data["follow_up"])
    with register.connect() as db:
        register._live(db, "plants", plant_id)
        if not db.execute("SELECT 1 FROM health WHERE id = ? AND plant_id = ?", (health_id, plant_id)).fetchone():
            raise register.NotFound
        if row:
            register._update(db, "health", health_id, row)


def history(plant_id: str) -> list[dict]:
    """Every saved check of a plant, the newest first."""
    with register.connect() as db:
        register._live(db, "plants", plant_id)
        rows = db.execute("SELECT * FROM health WHERE plant_id = ? ORDER BY checked_on DESC, rowid DESC", (plant_id,))
        return [register.health_out(r) for r in rows]
