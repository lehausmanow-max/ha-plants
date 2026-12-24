"""Updating keeps everything: the database as version 0.2.0 made it, opened by this version.

The table layout below is a frozen copy of 0.2.0's. Never change it.
"""

import sqlite3

import pytest

from plants import register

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


def rows():
    db = sqlite3.connect(register.DB_FILE)
    try:
        return {t: db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in ("places", "plants", "care")}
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
