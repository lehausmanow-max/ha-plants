"""Nothing private reaches this public repo: no photos, databases, keys or local data.

Checks the files git tracks or has staged. Run before every commit.
"""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PHOTO = (".jpg", ".jpeg", ".heic", ".webp")
MAX_BYTES = 1_000_000


def tracked_files():
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git working copy")
    return [line for line in out.splitlines() if line]


def test_no_photos_databases_or_secrets():
    bad = []
    for name in tracked_files():
        low = name.lower()
        base = Path(low).name
        if low.endswith(PHOTO) or low.startswith("dev/data/"):
            bad.append(name)
        elif any(s.startswith(".db") for s in Path(low).suffixes):
            bad.append(name)
        elif base.startswith(".env") and not base.endswith(".example"):
            bad.append(name)
    assert not bad, f"These must not be in the public repo: {bad}"


def test_no_large_files():
    big = [n for n in tracked_files() if (ROOT / n).is_file() and (ROOT / n).stat().st_size > MAX_BYTES]
    assert not big, f"Files over 1 MB don't belong in the repo: {big}"
