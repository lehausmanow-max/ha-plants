"""Plant photos: cleaned, made smaller and stored in the app's data folder.

A stored photo is redrawn onto a blank image, so nothing hidden in the original file
(location, camera, comments) can come along.
"""

import io
import secrets
from datetime import date, datetime

from PIL import Image, ImageOps

from . import config

PHOTO_DIR = config.DATA_DIR / "photos"
THUMB_DIR = config.DATA_DIR / "thumbs"
MAX_SIDE = 1600
THUMB_SIDE = 480
FORMATS = ("JPEG", "PNG", "WEBP")


class BadPhoto(ValueError):
    """The file can't be used. The message is shown to the user."""


def clean(data: bytes) -> Image.Image:
    """The picture alone: turned upright, at most MAX_SIDE long, without any metadata."""
    try:
        img = Image.open(io.BytesIO(data), formats=FORMATS)
        icc = img.info.get("icc_profile") if img.mode == "RGB" else None
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGBA")
        out = Image.new("RGB", img.size, "white")
        out.paste(img, mask=img if img.mode == "RGBA" else None)
    except Image.DecompressionBombError as exc:
        raise BadPhoto("That photo is too large. Try one taken at a normal size.") from exc
    except Exception as exc:  # Pillow raises many types for broken files
        raise BadPhoto("That file can't be read as a photo. Try a JPG or PNG, or take a new photo.") from exc
    if icc:
        out.info["icc_profile"] = icc  # colour description only; keeps phone colours right
    return out


def taken_on(data: bytes) -> date:
    """The day a photo was taken, from the camera's own note. Without one, or with a silly one, today.

    Only the day is kept. Everything else in the note is dropped when the photo is cleaned.
    """
    today = date.today()
    try:
        exif = Image.open(io.BytesIO(data), formats=FORMATS).getexif()
        note = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
        day = datetime.strptime(str(note)[:10], "%Y:%m:%d").date()
    except Exception:  # no note, or a broken one
        return today
    return day if date(2000, 1, 1) <= day <= today else today


def for_check(data: bytes, side: int = MAX_SIDE) -> bytes:
    """The cleaned photo as a JPEG, to send to the AI. Not saved anywhere."""
    img = clean(data)
    img.thumbnail((side, side), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, icc_profile=img.info.get("icc_profile"))
    return out.getvalue()


def store(plant_id: str, data: bytes) -> str:
    """Save a photo and its thumbnail; returns the file name."""
    img = clean(data)
    icc = img.info.get("icc_profile")
    name = f"{plant_id}-{secrets.token_hex(4)}.jpg"
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    try:
        img.save(PHOTO_DIR / name, "JPEG", quality=82, optimize=True, icc_profile=icc)
        img.thumbnail((THUMB_SIDE, THUMB_SIDE), Image.Resampling.LANCZOS)
        img.save(THUMB_DIR / name, "JPEG", quality=80, optimize=True, icc_profile=icc)
    except BaseException:
        delete(name)
        raise
    return name


def delete(name: str | None) -> None:
    if name:
        (PHOTO_DIR / name).unlink(missing_ok=True)
        (THUMB_DIR / name).unlink(missing_ok=True)
