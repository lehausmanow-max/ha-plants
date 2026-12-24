"""Photo checks: started by a person, done in the background, collected by the page.

In the background, because a check can take a minute and a phone may drop a request that long; the
answer is paid for by then. Nothing here changes the plant list: the page shows the answer, and only
saving the form does.
"""

import logging
import secrets
import threading

from . import ai, photos, register

log = logging.getLogger(__name__)

MAX_PHOTOS = 4
MAX_RUNNING = 2
KEEP = 20
_checks: dict[str, dict] = {}
_lock = threading.Lock()


def start(blobs: list[bytes], known: str, place: dict | None) -> str:
    """Start a check and return its ID. known: what the person says the plant is, or empty."""
    if not blobs and not known:
        raise register.Problem("Add a photo first.")
    if len(blobs) > MAX_PHOTOS:
        raise register.Problem(f"Use up to {MAX_PHOTOS} photos.")
    cleaned = [photos.for_check(b) for b in blobs]
    with _lock:
        if sum(c["status"] == "working" for c in _checks.values()) >= MAX_RUNNING:
            raise register.Problem("Other photo checks are still running. Try again in a minute.")
        for old in [k for k, c in _checks.items() if c["status"] != "working"][:-KEEP]:
            del _checks[old]
        check_id = secrets.token_hex(8)
        _checks[check_id] = {"status": "working"}
    threading.Thread(target=_run, args=(check_id, cleaned, known, place), daemon=True).start()
    return check_id


def _run(check_id: str, cleaned: list[bytes], known: str, place: dict | None) -> None:
    try:
        done = {"status": "done", "suggestion": _out(ai.provider().suggest(cleaned, known, place))}
    except ai.Unavailable as exc:
        done = {"status": "failed", "error": str(exc)}
    except Exception as exc:
        # Only the type: the text of an unexpected error could hold part of the request.
        log.error("Photo check broke: %s", type(exc).__name__)
        done = {"status": "failed", "error": "The check didn't work. Try again in a moment."}
    _checks[check_id] = done


def get(check_id: str) -> dict:
    lost = {"status": "failed", "error": "The app restarted during the check. Start it again."}
    return _checks.get(check_id, lost)


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _out(s: ai.Suggestion) -> dict:
    """The answer in the shape the form uses, always short enough to save."""
    common, latin = _clip(s.common_name, 60), _clip(s.scientific_name, 55)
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
            profile[k] = _clip(profile[k], register.ADVICE_LENGTH)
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
