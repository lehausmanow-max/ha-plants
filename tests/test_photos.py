"""Photos are cleaned and made smaller, and a saved copy brings everything along."""

import io
import json
import zipfile

import pytest
from PIL import Image

from plants import photos

SECRET = b"SECRET-PLACE"


def jpeg(size=(3000, 2000), orientation=1, mode="RGB", fmt="JPEG"):
    """A photo like a phone makes, with a location and other hidden text in it."""
    img = Image.new(mode, size, "red")
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010E] = SECRET.decode()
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


def test_new_photo_replaces_the_old_one(client, plant):
    first = upload(client, plant, jpeg((100, 100))).json()["plants"][0]["photo"]
    second = upload(client, plant, jpeg((100, 100))).json()["plants"][0]["photo"]
    assert first != second
    assert files() == ([second], [second])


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
