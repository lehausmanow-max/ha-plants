"""Settings, read once at import from the environment and the app's options file."""

import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

VERSION = os.environ.get("PLANTS_VERSION") or "dev"

# /data under Home Assistant; dev/data on the Legion; a temporary folder in tests.
DATA_DIR = Path(os.environ.get("PLANTS_DATA_DIR", "/data"))
# Home Assistant writes the app's options here.
OPTIONS_FILE = DATA_DIR / "options.json"

# Under the Supervisor, only the Ingress proxy may reach the app.
INGRESS_ONLY = os.environ.get("PLANTS_INGRESS_ONLY", "0") == "1"
INGRESS_PROXY_IP = "172.30.32.2"

# Set by the Supervisor when the app runs inside Home Assistant.
RUNNING_IN_HA = bool(os.environ.get("SUPERVISOR_TOKEN"))


def load_options() -> dict:
    """The app's options from Home Assistant, or an empty dict outside it."""
    try:
        return json.loads(OPTIONS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.warning("Could not read %s; using defaults", OPTIONS_FILE)
        return {}


OPTIONS = load_options()

# The key comes from the app's options in Home Assistant, or from dev/.env on the Legion.
# Never log it, and never send it to the page.
CLAUDE_API_KEY = str(OPTIONS.get("claude_api_key") or os.environ.get("PLANTS_CLAUDE_API_KEY") or "").strip()
CLAUDE_MODEL = str(OPTIONS.get("claude_model") or "").strip() or "claude-opus-5-6"
