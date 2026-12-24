"""Photo checks: started by a person, done in the background, collected by the page.

In the background, because a check can take a minute and a phone may drop a request that long; the
answer is paid for by then. Nothing here changes the plant list: the page shows the answer, and only
saving it does. A health check keeps its photos here until then, in memory only.
"""

import logging
import secrets
import threading

from . import ai, photos, register

log = logging.getLogger(__name__)

MAX_PHOTOS = 4
MAX_RUNNING = 2
KEEP = 10
_checks: dict[str, dict] = {}
_lock = threading.Lock()


def start(blobs: list[bytes], known: str, place: dict | None) -> str:
    """Start a check and return its ID. known: what the person says the plant is, or empty."""
    if not blobs and not known:
        raise register.Problem("Add a photo first.")
    if len(blobs) > MAX_PHOTOS:
        raise register.Problem(f"Use up to {MAX_PHOTOS} photos.")
    cleaned = [photos.for_check(b) for b in blobs]
    return begin(lambda: _out(ai.provider().suggest(cleaned, known, place)))


def begin(work, case: dict | None = None) -> str:
    """Run work() in the background. case: what a health check needs again when it's answered or saved."""
    with _lock:
        if sum(c["status"] == "working" for c in _checks.values()) >= MAX_RUNNING:
            raise register.Problem("Other photo checks are still running. Try again in a minute.")
        for old in [k for k, c in _checks.items() if c["status"] != "working"][:-KEEP]:
            del _checks[old]
        check_id = secrets.token_hex(8)
        _checks[check_id] = {"status": "working", "case": case}
    threading.Thread(target=_run, args=(check_id, work, case), daemon=True).start()
    return check_id


def _run(check_id: str, work, case: dict | None) -> None:
    try:
        done = {"status": "done", "suggestion": work()}
    except ai.Unavailable as exc:
        done = {"status": "failed", "error": str(exc)}
    except Exception as exc:
        # Only the type: the text of an unexpected error could hold part of the request.
        log.error("Photo check broke: %s", type(exc).__name__)
        done = {"status": "failed", "error": "The check didn't work. Try again in a moment."}
    _checks[check_id] = {**done, "case": case if done["status"] == "done" else None}


def get(check_id: str) -> dict:
    lost = {"status": "failed", "error": "The app restarted during the check. Start it again."}
    return {k: v for k, v in _checks.get(check_id, lost).items() if k != "case"}


def finished_case(check_id: str) -> tuple[dict, dict]:
    """The case and the answer of a finished health check."""
    check = _checks.get(check_id)
    if not check or not check["case"] or check["status"] != "done":
        raise register.Problem("That health check isn't there any more. Start a new one.")
    return check["case"], check["suggestion"]


def waiting() -> dict:
    """Health checks nobody has saved or thrown away yet: {plant ID: check ID}, the newest for each plant."""
    with _lock:
        return {
            c["case"]["plant_id"]: k for k, c in _checks.items()
            if c.get("case") and c["status"] == "done" and c["suggestion"]["usable"]
        }  # fmt: skip


def forget(plant_id: str) -> None:
    """Drop a plant's finished health checks, with their photos."""
    with _lock:
        for k in [k for k, c in _checks.items() if c["status"] != "working" and c.get("case")]:
            if _checks[k]["case"]["plant_id"] == plant_id:
                del _checks[k]


def clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _out(s: ai.Suggestion) -> dict:
    """The answer in the shape the form uses, always short enough to save."""
    common, latin = clip(s.common_name, 60), clip(s.scientific_name, 55)
    if not s.recognised or not (common or latin):
        return {
            "species": "",
            "better_photo": s.better_photo or "Try a sharp photo of a leaf close up, in daylight.",
            "reason": s.reason,
        }
    same = common.casefold() == latin.casefold()
    profile = None
    if s.profile:
        profile = s.profile.model_dump()
        for k in register.ADVICE:
            profile[k] = clip(profile[k], register.ADVICE_LENGTH)
        for k in register.ADVICE_DAYS:
            profile[k] = min(max(profile[k], 0), register.MAX_DAYS)
        profile["water_days"] = max(profile["water_days"], 1)
    return {
        "species": f"{common} ({latin})" if common and latin and not same else common or latin,
        "name": common or latin,
        "confidence": s.confidence,
        "reason": s.reason,
        "lookalike": s.lookalike.model_dump() if s.lookalike else None,
        "better_photo": s.better_photo if s.confidence != "high" else None,
        "risk_cats": s.risk_cats,
        "risk_dogs": s.risk_dogs,
        "profile": profile,
    }
