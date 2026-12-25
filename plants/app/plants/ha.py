"""The one place that talks to Home Assistant: send a notification, see who is home, hear a button press.

Everything goes through the Supervisor's proxy, which needs homeassistant_api in config.yaml.
Plants only calls notify actions and only reads people's home or away state.
"""

import json
import logging
import os
import re
import threading
import urllib.error
import urllib.request

from websockets.sync.client import connect

log = logging.getLogger(__name__)

CORE = "http://supervisor/core"
SUPERVISOR = "http://supervisor"
TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
PHONE = re.compile(r"mobile_app_[a-z0-9_]{1,100}")
PERSON = re.compile(r"person\.[a-z0-9_]{1,100}")
PRESSED = "mobile_app_notification_action"

connected = False  # whether button presses can be heard right now
_page = None


class Unreachable(Exception):
    """Home Assistant didn't do it. The message is shown to the user."""


def _request(url: str, body: dict | None = None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=10) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        log.warning("Home Assistant answered %s", exc.code)
        raise Unreachable(f"Home Assistant didn't accept it (error {exc.code}).") from exc
    except (OSError, ValueError) as exc:
        log.warning("Home Assistant can't be reached: %s", type(exc).__name__)
        raise Unreachable("Home Assistant can't be reached right now. Try again in a minute.") from exc


def notify(phone: str, title: str, message: str, data: dict) -> None:
    if not PHONE.fullmatch(phone):
        raise Unreachable("Choose a phone first.")
    _request(f"{CORE}/api/services/notify/{phone}", {"title": title, "message": message, "data": data})


def clear(phone: str, tag: str) -> None:
    notify(phone, "", "clear_notification", {"tag": tag})


def away(person: str) -> bool:
    """True only when Home Assistant is sure. Not knowing counts as home."""
    if not PERSON.fullmatch(person):
        return False
    try:
        return _request(f"{CORE}/api/states/{person}")["state"] not in ("home", "unknown", "unavailable")
    except (Unreachable, KeyError, TypeError):
        return False


def choices() -> dict:
    """The phones and people to choose from on the Reminders page."""
    actions = next((d["services"] for d in _request(f"{CORE}/api/services") if d["domain"] == "notify"), {})
    people = [s for s in _request(f"{CORE}/api/states") if PERSON.fullmatch(s["entity_id"])]
    return {
        "phones": [
            {"id": a, "name": a.removeprefix("mobile_app_").replace("_", " ").capitalize()}
            for a in sorted(actions) if PHONE.fullmatch(a)
        ],
        "people": [{"id": p["entity_id"], "name": p["attributes"].get("friendly_name") or p["entity_id"]} for p in people],
    }  # fmt: skip


def page() -> str:
    """Where Plants opens inside Home Assistant: its sidebar page has the app's full name as its address."""
    global _page
    if _page is None:
        try:
            _page = f"/{_request(f'{SUPERVISOR}/addons/self/info')['data']['slug']}"
        except (Unreachable, KeyError, TypeError):
            return "/"
    return _page


def listen(pressed, stop: threading.Event) -> None:
    """Call pressed(action) for every notification button, until stop is set. Reconnects by itself."""
    global connected
    wait = 5
    while not stop.is_set():
        try:
            with connect(CORE.replace("http", "ws", 1) + "/websocket", max_size=None) as ws:
                json.loads(ws.recv(timeout=10))  # auth_required
                ws.send(json.dumps({"type": "auth", "access_token": TOKEN}))
                if json.loads(ws.recv(timeout=10)).get("type") != "auth_ok":
                    raise ConnectionError("not allowed")
                ws.send(json.dumps({"id": 1, "type": "subscribe_events", "event_type": PRESSED}))
                if not json.loads(ws.recv(timeout=10)).get("success"):
                    raise ConnectionError("not allowed to listen")
                log.info("Listening for notification buttons")
                connected, wait = True, 5
                while not stop.is_set():
                    try:
                        message = json.loads(ws.recv(timeout=1))
                    except TimeoutError:
                        continue
                    action = message.get("event", {}).get("data", {}).get("action")
                    if isinstance(action, str):
                        try:
                            pressed(action)
                        except Exception:
                            log.exception("A notification button didn't work")
        except Exception as exc:  # Home Assistant restarts now and then
            log.warning("Not listening for notification buttons (%s). Trying again in %s seconds", type(exc).__name__, wait)
        finally:
            connected = False
        stop.wait(wait)
        wait = min(wait * 2, 60)
