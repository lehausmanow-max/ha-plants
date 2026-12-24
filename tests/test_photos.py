"""Photos are cleaned and made smaller, and a saved copy brings everything along."""

import io
import json
import zipfile
from datetime import date

import pytest
from PIL import Image

from plants import photos

SECRET = b"SECRET-PLACE"


def jpeg(size=(3000, 2000), orientation=1, mode="RGB", fmt="JPEG", taken=None):
    """A photo like a phone makes, with a location and other hidden text in it."""
    img = Image.new(mode, size, "red")
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010E] = SECRET.decode()
    if taken:
        exif.get_ifd(0x8769)[0x9003] = taken
    exif.get_ifd(0x8825).update({1: "N", 2: (52.0, 5.0, 1.0), 3: "E", 4: (5.0, 1.0, 1.0), 29: SECRET.decode()})
    out = io.BytesIO()
    extra = {"comment": SECRET, "xmp": b"<x>" + SECRET + b"</x>"} if fmt == "JPEG" else {}
    img.save(out, fmt, exif=exif, **extra)
    return out.getvalue()


@pytest.fixture
def plant(client):
    place = client.post("/api/places", json={"kind": "room", "name": "Hall", "floor": 0}).json()["id"]
    return client.post("/api/plants", json={"name": "Fern", "place_id": place}).json()["id"]


def upload(client, plant, data):
    return client.post(f"/api/plants/{plant}/photo", content=data)


def files():
    return sorted(p.name for p in photos.PHOTO_DIR.iterdir()), sorted(p.name for p in photos.THUMB_DIR.iterdir())


def assert_clean(data):
    assert SECRET not in data
    img = Image.open(io.BytesIO(data))
    assert not img.getexif()
    assert not {"exif", "xmp", "comment"} & set(img.info)
    return img


def test_location_is_removed_and_photo_is_smaller(client, plant):
    original = jpeg()
    assert SECRET in original and Image.open(io.BytesIO(original)).getexif().get_ifd(0x8825)
    name = upload(client, plant, original).json()["plants"][0]["photo"]
    assert assert_clean(client.get(f"/photos/{name}").content).size == (1600, 1067)
    assert max(assert_clean(client.get(f"/thumbs/{name}").content).size) == photos.THUMB_SIDE


def test_sideways_photo_is_turned_upright(client, plant):
    name = upload(client, plant, jpeg((400, 200), orientation=6)).json()["plants"][0]["photo"]
    assert Image.open(io.BytesIO(client.get(f"/photos/{name}").content)).size == (200, 400)


def test_png_with_transparency(client, plant):
    assert upload(client, plant, jpeg((50, 50), mode="RGBA", fmt="PNG")).status_code == 200


def test_new_photo_goes_on_top_and_the_old_one_stays(client, plant):
    first = upload(client, plant, jpeg((100, 100))).json()["plants"][0]["photo"]
    got = upload(client, plant, jpeg((100, 100))).json()["plants"][0]
    assert first != got["photo"]
    assert [(p["file"], p["taken_on"]) for p in got["photos"]] == [(f, date.today().isoformat()) for f in (first, got["photo"])]
    assert len(files()[0]) == len(files()[1]) == 2


def test_older_photo_gets_its_own_day_and_does_not_go_on_top(client, plant):
    top = upload(client, plant, jpeg((100, 100))).json()["plants"][0]["photo"]
    got = upload(client, plant, jpeg((90, 90), taken="2026-05-03 10:00:00".replace("-", ":"))).json()
    old = got["added"]
    assert_clean(client.get(f"/photos/{old}").content)
    got = got["plants"][0]
    assert got["photo"] == top
    assert [(p["file"], p["taken_on"]) for p in got["photos"]] == [(old, "2026-05-03"), (top, date.today().isoformat())]


@pytest.mark.parametrize("silly", ["0000:00:00 00:00:00", "2999:01:01 00:00:00", "1970:01:01 00:00:00", "hello"])
def test_silly_camera_dates_count_as_today(client, plant, silly):
    got = upload(client, plant, jpeg((90, 90), taken=silly)).json()["plants"][0]
    assert got["photos"][0]["taken_on"] == date.today().isoformat()


def test_choosing_and_removing_photos(client, plant):
    first, second, third = (upload(client, plant, jpeg((100, 100))).json()["added"] for _ in range(3))
    assert client.post(f"/api/plants/{plant}/photos/{first}/top").json()["plants"][0]["photo"] == first
    got = client.post(f"/api/plants/{plant}/photos/{first}/remove").json()["plants"][0]
    assert got["photo"] == third and [p["file"] for p in got["photos"]] == [second, third]
    assert first not in files()[0] + files()[1]
    for name in (second, third):
        got = client.post(f"/api/plants/{plant}/photos/{name}/remove").json()["plants"][0]
    assert got["photo"] is None and got["photos"] == [] and files() == ([], [])


def test_photo_of_another_plant_is_left_alone(client, plant):
    name = upload(client, plant, jpeg((50, 50))).json()["added"]
    other = client.post("/api/plants", json={"name": "Other", "place_id": "hall"}).json()["id"]
    for what in ("top", "remove"):
        assert client.post(f"/api/plants/{other}/photos/{name}/{what}").status_code == 404
    assert files() == ([name], [name])


def test_not_a_photo(client, plant):
    r = upload(client, plant, b"hello")
    assert r.status_code == 400 and "photo" in r.json()["error"]
    assert files() == ([], [])


def test_photo_for_unknown_plant(client):
    assert upload(client, "nobody", jpeg((10, 10))).status_code == 404


def test_copy_moves_everything_to_an_empty_app(client, plant):
    upload(client, plant, jpeg((100, 100)))
    client.post("/api/plants", json={"name": "Gone", "place_id": "hall"})
    client.post("/api/plants/gone_hall/remove")
    client.post(f"/api/plants/{plant}/care/water", json={"every_days": 4, "last_done": "2026-02-03"})
    before = client.get("/api/register").json()
    assert before["plants"][0]["care"]["jobs"][0]["every_days"] == 4
    copy = client.get("/api/copy").content

    # Refused while there are plants, so nothing gets overwritten.
    assert client.post("/api/copy", content=copy).status_code == 400

    client.post(f"/api/plants/{plant}/remove")
    after = client.post("/api/copy", content=copy)
    assert after.status_code == 200, after.text
    after = after.json()
    photo = after["plants"][0].pop("photo")
    before["plants"][0].pop("photo")
    # Files get new names; everything else is the same.
    assert [p.pop("file") for p in after["plants"][0]["photos"]] == [photo]
    before["plants"][0]["photos"][0].pop("file")
    assert after == before
    assert files() == ([photo], [photo])
    # IDs of removed plants stay taken.
    again = client.post("/api/plants", json={"name": "Gone", "place_id": "hall"}).json()["id"]
    assert again == "gone_hall_2"


def zipped(data):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("plants.json", json.dumps(data))
    return out.getvalue()


PLACE = {"id": "hall", "kind": "room", "name": "Hall", "floor": 0, "created_at": "2026-01-01"}
PLANT = {"id": "x", "name": "X", "species_sure": 1, "place_id": "hall", "created_at": "2026-01-01"}


def test_copy_saved_by_0_3_0_still_loads(client):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("plants.json", json.dumps({"format": 1, "places": [PLACE], "plants": [{**PLANT, "photo": "x-1.jpg"}], "care": []}))
        z.writestr("photos/x-1.jpg", jpeg((60, 60)))
    got = client.post("/api/copy", content=out.getvalue()).json()["plants"][0]
    assert got["photos"] == [{"file": got["photo"], "taken_on": "2026-01-01", "health_id": None}]
    assert files() == ([got["photo"]], [got["photo"]])


@pytest.mark.parametrize(
    "bad",
    [
        b"nothing",
        zipped([]),
        zipped({"format": 99, "places": [], "plants": [], "care": []}),
        zipped({"format": 1, "places": [PLACE], "plants": [{**PLANT, "id": "../../x"}], "care": []}),
        zipped({"format": 1, "places": [], "plants": [PLANT], "care": []}),
        zipped({"format": 1, "places": [PLACE], "plants": [{**PLANT, "created_at": "long ago"}], "care": []}),
        zipped({"format": 1, "places": [PLACE], "plants": [PLANT], "care": [{"plant_id": "y", "job": "water"}]}),
        zipped({"format": 1, "places": [PLACE, PLACE], "plants": [], "care": []}),
    ],
)
def test_broken_copy_changes_nothing(client, bad):
    client.post("/api/places", json={"kind": "bed", "name": "Border"})
    r = client.post("/api/copy", content=bad)
    assert r.status_code == 400 and r.json()["error"]
    assert [p["id"] for p in client.get("/api/register").json()["places"]] == ["border"]
