"""Test setup: the app runs against a temporary data folder, outside Home Assistant."""

import os
import tempfile

# config.py reads these at import, so they must be set before the app is imported.
os.environ["PLANTS_DATA_DIR"] = tempfile.mkdtemp(prefix="plants-test-")
for name in ("PLANTS_INGRESS_ONLY", "SUPERVISOR_TOKEN", "PLANTS_CLAUDE_API_KEY"):
    os.environ.pop(name, None)

import pytest  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from plants import main  # noqa: E402


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c
