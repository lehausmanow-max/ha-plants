"""Holiday mode: no reminders while everyone is away, and a watering list for whoever looks after the plants.

The list is only about water. Feeding, repotting and photos can wait until the household is back.
"""

import base64
from datetime import date, timedelta
from html import escape

from . import care, photos, register

MAX_LENGTH = 90
TIPS = (
    "Feel the soil first, a finger deep. If it's still damp, skip that plant this time.",
    "Pour out any water left standing in the pot or saucer after half an hour.",
    "No need to feed, repot or prune anything.",
)
FLOORS = ("Ground floor", "First floor", "Second floor")


def clean(data: dict) -> tuple[date, date]:
    try:
        first, last = date.fromisoformat(data.get("from")), date.fromisoformat(data.get("until"))
    except (TypeError, ValueError):
        raise register.Problem("Fill in both days.") from None
    if last < first:
        raise register.Problem("The last day is before the first one.")
    if last < date.today() - timedelta(days=1):
        raise register.Problem("Those days are over already.")
    if (last - first).days >= MAX_LENGTH:
        raise register.Problem(f"Keep it under {MAX_LENGTH} days.")
    return first, last


def save(data: dict) -> None:
    first, last = clean(data)
    register.set_settings({"holiday_from": first.isoformat(), "holiday_until": last.isoformat()})


def dates() -> tuple[date, date] | None:
    settings = register.settings()
    if not settings.get("holiday_from"):
        return None
    return date.fromisoformat(settings["holiday_from"]), date.fromisoformat(settings["holiday_until"])


def finish(watered: bool) -> None:
    """End the holiday. watered: the list was followed, so each plant was last watered on its last day on it."""
    planned = dates()
    if planned and watered:
        last_time = {}
        for visit in visits(*planned):
            if visit["day"] <= date.today().isoformat():
                last_time.update({p["id"]: visit["day"] for room in visit["rooms"] for p in room["plants"]})
        for plant_id, day in last_time.items():
            register.set_care(plant_id, "water", {"last_done": day})
    register.set_settings({"holiday_from": "", "holiday_until": ""})


def visits(first: date, last: date) -> list[dict]:
    """The days to come by, and what to water then. A plant that's due a little later comes along, for fewer visits."""
    everything = register.everything()
    due, every, wait, bed = {}, {}, {}, {p["id"]: p["kind"] == "bed" for p in everything["places"]}
    for plant in everything["plants"]:
        job = next(j for j in plant["care"]["jobs"] if j["job"] == "water")
        if job["level"] != "off":
            due[plant["id"]] = max(date.fromisoformat(job["due"]), first)
            every[plant["id"]] = job["every"]
            wait[plant["id"]] = date.fromisoformat(job["wait_until"] or "2000-01-01")
    out = []
    while due and (day := min(due.values())) <= last:
        # Soil that was still damp gets its full wait: such a plant never comes along early.
        today = {k for k, d in due.items() if d == day or wait[k] <= day and (d - day).days <= min(every[k] // 5, 3)}
        rooms = []
        for place in everything["places"]:
            plants = [p for p in everything["plants"] if p["id"] in today and p["place_id"] == place["id"]]
            if plants:
                rooms.append({
                    "name": place["name"], "floor": "Garden" if bed[place["id"]] else FLOORS[place["floor"]],
                    "plants": [{k: p[k] for k in ("id", "name", "spot", "photo")} for p in plants],
                })  # fmt: skip
                months = care.BED_SEASONS["water"] if bed[place["id"]] else None
                for p in plants:
                    due[p["id"]] = care.in_season(day + timedelta(days=every[p["id"]]), months)
        out.append({"day": day.isoformat(), "rooms": rooms})
    return out


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%A} {d.day} {d:%B}"


def _plant(p: dict) -> str:
    return p["name"] + (f" ({p['spot']})" if p["spot"] else "")


def as_text(first: date, last: date) -> str:
    """The list as a plain message."""
    lines = [f"Plants to water, {_day(first.isoformat())} to {_day(last.isoformat())}", "", *TIPS]
    for visit in visits(first, last):
        lines += ["", _day(visit["day"])]
        lines += [f"- {r['name']}, {r['floor'].lower()}: {', '.join(_plant(p) for p in r['plants'])}" for r in visit["rooms"]]
    return "\n".join(lines)


def as_page(first: date, last: date) -> str:
    """The list as one file with small photos in it, to send or print. Opens without Plants or Home Assistant."""
    pictures, body = {}, []
    for visit in visits(first, last):
        rooms = ""
        for room in visit["rooms"]:
            items = ""
            for p in room["plants"]:
                file = photos.THUMB_DIR / p["photo"] if p["photo"] else None
                if file and file.is_file():
                    pictures[p["id"]] = base64.b64encode(file.read_bytes()).decode()
                    picture = f'<i class="p-{p["id"]}"></i>'
                else:
                    picture = "<i></i>"
                items += f"<li>{picture}<label><input type=checkbox> {escape(_plant(p))}</label></li>"
            rooms += f"<h3>{escape(room['name'])} <small>{room['floor']}</small></h3><ul>{items}</ul>"
        body.append(f"<section><h2>{_day(visit['day'])}</h2>{rooms}</section>")
    # Each photo is in the file once, however often its plant is on the list.
    css = "".join(f".p-{k}{{background-image:url(data:image/jpeg;base64,{v})}}" for k, v in pictures.items())
    tips = "".join(f"<li>{escape(t)}</li>" for t in TIPS)
    title = f"Plants to water, {_day(first.isoformat())} to {_day(last.isoformat())}"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><style>
body{{font:17px/1.5 system-ui,sans-serif;max-width:680px;margin:0 auto;padding:16px;color:#151816;background:#fff}}
h1{{font-size:25px;line-height:1.2}}h2{{margin:28px 0 0;padding-bottom:6px;border-bottom:2px solid #2f7d4a;font-size:20px}}
h3{{margin:14px 0 6px;font-size:17px}}small{{color:#566059;font-weight:400}}section ul{{margin:0;padding:0;list-style:none}}
section li{{display:flex;align-items:center;gap:12px;padding:5px 0;break-inside:avoid}}
i{{flex:none;width:64px;height:64px;border-radius:10px;background:#e3f0e6 center/cover;print-color-adjust:exact}}
label{{display:flex;align-items:center;gap:10px;min-height:44px}}input{{flex:none;width:22px;height:22px}}{css}
</style></head><body><h1>{title}</h1><ul>{tips}</ul>{"".join(body) or "<p>Nothing needs water in these days.</p>"}</body></html>"""
