"""Updating keeps everything: the databases as 0.2.0, 0.3.0, 0.4.0 and 0.5.0 made them, opened by this version.

The table layouts below are frozen copies of theirs. Never change them.
"""

import os
import sqlite3
from datetime import date, datetime

import pytest

from plants import photos, register

V1 = """
CREATE TABLE places (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('room', 'bed')), name TEXT NOT NULL, floor INTEGER,
    window TEXT, created_at TEXT NOT NULL, removed_at TEXT, CHECK ((kind = 'room') = (floor IS NOT NULL))
);
CREATE TABLE plants (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, species TEXT NOT NULL DEFAULT '', species_sure INTEGER NOT NULL DEFAULT 1,
    place_id TEXT NOT NULL REFERENCES places(id), spot TEXT NOT NULL DEFAULT '',
    risk_cats TEXT NOT NULL DEFAULT 'unknown' CHECK (risk_cats IN ('none', 'mild', 'serious', 'unknown')),
    risk_dogs TEXT NOT NULL DEFAULT 'unknown' CHECK (risk_dogs IN ('none', 'mild', 'serious', 'unknown')),
    notes TEXT NOT NULL DEFAULT '', photo TEXT, moisture_entity TEXT, created_at TEXT NOT NULL, removed_at TEXT
);
CREATE TABLE care (
    plant_id TEXT NOT NULL REFERENCES plants(id), job TEXT NOT NULL CHECK (job IN ('water', 'feed', 'repot')),
    every_days INTEGER, last_done TEXT, PRIMARY KEY (plant_id, job)
);
INSERT INTO places VALUES ('hall', 'room', 'Hall', 0, 'sw', '2026-12-01T10:00:00+00:00', NULL);
INSERT INTO places VALUES ('border', 'bed', 'Border', NULL, NULL, '2026-12-01T10:00:00+00:00', '2026-12-02T10:00:00+00:00');
INSERT INTO plants VALUES ('ivy_hall', 'Ivy', 'Ivy', 0, 'hall', 'Shelf', 'mild', 'serious', 'A note', 'ivy_hall-1.jpg',
    NULL, '2026-12-01T10:00:00+00:00', NULL);
INSERT INTO plants VALUES ('old_hall', 'Old', '', 1, 'hall', '', 'unknown', 'unknown', '', NULL, NULL,
    '2026-12-01T10:00:00+00:00', '2026-12-03T10:00:00+00:00');
INSERT INTO care VALUES ('ivy_hall', 'water', 5, '2026-12-20');
INSERT INTO care VALUES ('ivy_hall', 'feed', NULL, '2026-09-01');
INSERT INTO care VALUES ('ivy_hall', 'repot', 0, NULL);
PRAGMA user_version = 1;
"""

# What 0.3.0 added.
V2 = """
CREATE TABLE profiles (
    plant_id TEXT PRIMARY KEY REFERENCES plants(id), light TEXT NOT NULL, water TEXT NOT NULL, humidity TEXT NOT NULL,
    temperature TEXT NOT NULL, soil TEXT NOT NULL, feeding TEXT NOT NULL, repotting TEXT NOT NULL, pruning TEXT NOT NULL,
    water_days INTEGER NOT NULL, feed_days INTEGER NOT NULL, repot_days INTEGER NOT NULL
);
INSERT INTO profiles VALUES ('ivy_hall', 'a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 7, 30, 730);
UPDATE plants SET photo = 'old_hall-1.jpg' WHERE id = 'old_hall';
PRAGMA user_version = 2;
"""

# What 0.4.0 added.
V3 = """
CREATE TABLE health (
    id TEXT PRIMARY KEY, plant_id TEXT NOT NULL REFERENCES plants(id), checked_on TEXT NOT NULL, result TEXT NOT NULL,
    follow_up TEXT, done_on TEXT
);
CREATE TABLE photos (
    file TEXT PRIMARY KEY, plant_id TEXT NOT NULL REFERENCES plants(id), taken_on TEXT NOT NULL,
    health_id TEXT REFERENCES health(id)
);
INSERT INTO health VALUES ('c1', 'ivy_hall', '2026-12-20', '{"state": "watch", "confidence": "low", "summary": "It leans.",
    "changes": "", "better_photo": "", "signs": {"leaf_colour": {"look": "fine", "note": ""},
    "spots": {"look": "fine", "note": ""}, "pests": {"look": "fine", "note": ""}, "wilting": {"look": "fine", "note": ""},
    "growth": {"look": "problem", "note": "It leans."}}, "causes": [], "steps": [], "look_for": "", "pets": ["cat", "dog"]}',
    '2027-01-03', NULL);
INSERT INTO photos VALUES ('ivy_hall-1.jpg', 'ivy_hall', '2026-12-05', NULL);
INSERT INTO photos VALUES ('ivy_hall-2.jpg', 'ivy_hall', '2026-12-20', 'c1');
PRAGMA user_version = 3;
"""
V3_TABLES = ("profiles", "health", "photos")

# What 0.5.0 added.
V4 = """
CREATE TABLE light (
    plant_id TEXT PRIMARY KEY REFERENCES plants(id), distance TEXT CHECK (distance IN ('at', 'near', 'far')),
    old_health TEXT, dismissed TEXT
);
INSERT INTO light VALUES ('ivy_hall', 'near', 'c1', 'a suggestion');
PRAGMA user_version = 4;
"""
V4_TABLES = (*V3_TABLES, "light")


def rows(*more):
    db = sqlite3.connect(register.DB_FILE)
    try:
        return {t: db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in ("places", "plants", "care", *more)}
    finally:
        db.close()


@pytest.fixture
def old(client):
    register.DB_FILE.unlink()
    db = sqlite3.connect(register.DB_FILE)
    db.executescript(V1)
    db.close()
    return client


def test_list_from_0_2_0_is_kept(old):
    before = rows()
    assert [len(v) for v in before.values()] == [2, 2, 3]
    register.init()
    register.init()  # and a second start changes nothing either
    assert rows() == before
    plant = old.get("/api/register").json()["plants"][0]
    assert (plant["id"], plant["photo"], plant["species_sure"], plant["profile"]) == ("ivy_hall", "ivy_hall-1.jpg", False, None)
    assert [(j["every_days"], j["last_done"]) for j in plant["care"]["jobs"]] == [(5, "2026-12-20"), (None, "2026-09-01"), (0, None)]


def test_update_that_fails_halfway_leaves_the_old_list(old, monkeypatch):
    before = rows()
    monkeypatch.setattr(register, "PROFILES", register.PROFILES + "CREATE TABLE plants (broken);")
    with pytest.raises(sqlite3.Error):
        register.init()
    assert rows() == before
    monkeypatch.undo()
    register.init()
    assert rows() == before


@pytest.fixture
def v2(old):
    db = sqlite3.connect(register.DB_FILE)
    db.executescript(V2)
    db.close()
    return old


def test_list_from_0_3_0_is_kept_and_its_photos_start_the_timeline(v2):
    before = rows("profiles")
    saved = photos.PHOTO_DIR / "ivy_hall-1.jpg"
    saved.write_bytes(b"photo")
    day = datetime(2026, 12, 5, 12).timestamp()
    os.utime(saved, (day, day))
    register.init()
    register.init()
    assert rows("profiles") == before
    assert saved.read_bytes() == b"photo"
    # The file's own date; without a file, the day the plant was added. Removed plants keep theirs too.
    expected = "2026-12-05" if date.today() >= date(2026, 12, 5) else "2026-12-01"
    assert rows("photos", "health")["photos"] == [
        ("ivy_hall-1.jpg", "ivy_hall", expected, None), ("old_hall-1.jpg", "old_hall", "2026-12-01", None),
    ]  # fmt: skip
    plant = v2.get("/api/register").json()["plants"][0]
    assert (plant["health"], plant["health_count"], plant["profile"]["water_days"]) == (None, 0, 7)


def test_update_from_0_3_0_that_fails_halfway_leaves_the_old_list(v2, monkeypatch):
    before = rows("profiles")
    monkeypatch.setattr(register, "HISTORY", register.HISTORY + "CREATE TABLE plants (broken);")
    with pytest.raises(sqlite3.Error):
        register.init()
    assert rows("profiles") == before
    monkeypatch.undo()
    register.init()
    assert rows("profiles") == before


@pytest.fixture
def v3(v2):
    db = sqlite3.connect(register.DB_FILE)
    db.executescript(V3)
    db.close()
    return v2


def test_list_from_0_4_0_is_kept(v3):
    before = rows(*V3_TABLES)
    register.init()
    register.init()
    assert rows(*V3_TABLES) == before
    assert rows("light")["light"] == []
    plant = v3.get("/api/register").json()["plants"][0]
    assert (plant["health"]["id"], plant["health"]["follow_up"], len(plant["photos"])) == ("c1", "2027-01-03", 2)
    assert (plant["profile"]["water_days"], plant["care"]["jobs"][0]["last_done"]) == (7, "2026-12-20")


def test_update_from_0_4_0_that_fails_halfway_leaves_the_old_list(v3, monkeypatch):
    before = rows(*V3_TABLES)
    monkeypatch.setattr(register, "LIGHT", register.LIGHT + "CREATE TABLE plants (broken);")
    with pytest.raises(sqlite3.Error):
        register.init()
    assert rows(*V3_TABLES) == before
    monkeypatch.undo()
    register.init()
    assert rows(*V3_TABLES) == before


@pytest.fixture
def v4(v3):
    db = sqlite3.connect(register.DB_FILE)
    db.executescript(V4)
    db.close()
    return v3


def test_list_from_0_5_0_is_kept(v4):
    before = rows(*V4_TABLES)
    register.init()
    register.init()
    assert rows(*V4_TABLES) == before
    new = rows("damp", "settings", "reminders")
    assert new["damp"] == new["settings"] == new["reminders"] == []
    water = v4.get("/api/register").json()["plants"][0]["care"]["jobs"][0]
    assert (water["every_days"], water["last_done"], water["due"]) == (5, "2026-12-20", "2026-12-25")


def test_update_from_0_5_0_that_fails_halfway_leaves_the_old_list(v4, monkeypatch):
    before = rows(*V4_TABLES)
    monkeypatch.setattr(register, "REMINDERS", register.REMINDERS + "CREATE TABLE plants (broken);")
    with pytest.raises(sqlite3.Error):
        register.init()
    assert rows(*V4_TABLES) == before
    monkeypatch.undo()
    register.init()
    assert rows(*V4_TABLES) == before
