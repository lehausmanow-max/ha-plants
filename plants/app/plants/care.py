"""When each plant needs its next care job.

How often comes from the first of these that is there: the number someone set, what the app learned
from "still damp" (watering only), the plant's saved care advice, an estimate by plant type. A job nobody has recorded yet is never called late,
because nobody knows when it was last done.
"""

from datetime import date, timedelta

JOBS = ("water", "feed", "repot")
# Days between waterings, feedings and repottings. The first match wins, so the narrower names
# come first. General rules of thumb for indoor plants, not exact advice.
ESTIMATES = (
    (("orchid", "phalaenopsis"), (7, 30, 730)),
    (("cactus", "cacti"), (28, 60, 1095)),
    (("jade", "crassula", "succulent", "aloe", "echeveria", "haworthia"), (21, 60, 1095)),
    (("snake plant", "sansevieria", "zz plant", "zamioculcas"), (21, 60, 1095)),
    (("kalanchoe", "money tree", "pachira"), (14, 30, 730)),
    (("fern", "calathea", "maranta"), (5, 30, 730)),
    (("peace lily", "spathiphyllum", "ivy", "hedera", "pilea", "friendship", "coleus"), (7, 30, 730)),
)
DEFAULT = (10, 30, 730)
# Months in which a job makes sense. Outside them it waits for the first of the next season.
SEASONS = {"feed": range(3, 10), "repot": range(3, 9)}
BED_SEASONS = {"water": range(4, 10), "feed": range(3, 9)}
# Counts as "due soon" this many days ahead.
SOON = {"water": 1, "feed": 3, "repot": 14, "health": 1}
VERBS = {"water": "Water", "feed": "Feed", "repot": "Repot"}


def estimates(species: str, name: str) -> dict:
    """Usual days between jobs; the plant type counts first, then what the plant is called."""
    for text in (species.lower(), name.lower()):
        for words, days in ESTIMATES:
            if any(w in text for w in words):
                return dict(zip(JOBS, days))
    return dict(zip(JOBS, DEFAULT))


def in_season(day: date, months: range | None) -> date:
    if months is None or day.month in months:
        return day
    year = day.year if day.month < months[0] else day.year + 1
    return date(year, months[0], 1)


def half_year(day: date) -> str:
    """Soil dries slower in winter, so what is learned from damp soil counts for one half of the year."""
    return "summer" if day.month in range(4, 10) else "winter"


def damp_wait(every: int) -> int:
    """How many days to wait when the soil is still damp: about a quarter of the usual time, at least 2."""
    return max(2, round(every / 4))


def when(due: date, today: date) -> str:
    days = (due - today).days
    if days <= -60:
        return f"{-days // 30} months late"
    if days < -1:
        return f"{-days} days late"
    if days < 15:
        return {-1: "1 day late", 0: "today", 1: "tomorrow"}.get(days, f"in {days} days")
    return f"on {due.day} {due:%B}" + (f" {due.year}" if due.year != today.year else "")


def job_state(
    job: str, every: int, last: date | None, added: date, bed: bool, today: date, wait_until: date | None = None
) -> dict:
    """One job's due date, urgency (late, soon or later) and words for the page."""
    if last:
        due = last + timedelta(days=every)
    elif job == "water":
        due = added
    elif job == "feed":
        due = added + timedelta(days=every)
    else:  # nobody knows when it was last repotted: look at it next spring
        due = date(added.year + 1, 3, 1)
    if wait_until:
        due = max(due, wait_until)
    due = in_season(due, (BED_SEASONS if bed else SEASONS).get(job))
    ahead = (due - today).days
    if ahead < 0 and last:
        level = "late"
    else:
        level = "soon" if ahead <= SOON[job] else "later"
    if not last and ahead <= 0:
        text = {"water": "Water check", "feed": "Feed today", "repot": "Repot check"}[job]
    else:
        text = f"{VERBS[job]} {when(due, today)}"
    return {"due": due.isoformat(), "level": level, "text": text}


def follow_up_job(day: str, today: date) -> dict:
    """The next look at a plant that isn't well, on the date someone accepted."""
    ahead = (date.fromisoformat(day) - today).days
    level = "late" if ahead < 0 else "soon" if ahead <= SOON["health"] else "later"
    return {"job": "health", "due": day, "level": level, "text": f"Check health {when(date.fromisoformat(day), today)}"}


def schedule(
    plant: dict, saved: dict, bed: bool, today: date, advice: dict | None = None, follow_up: str | None = None,
    damp: dict | None = None,
) -> dict:  # fmt: skip
    """Every job of a plant, and the one to show first.

    saved: {job: {"every_days": number, 0 for never, None for the usual; "last_done": date text}}
    advice: the plant's saved care advice, with water_days, feed_days and repot_days (0 for never)
    follow_up: the day to check the plant's health again, if there is one
    damp: what "still damp" left behind: wait_until (date text), summer_days and winter_days
    """
    usual = {job: advice[f"{job}_days"] for job in JOBS} if advice else estimates(plant["species"], plant["name"])
    added = date.fromisoformat(plant["created_at"][:10])
    jobs = []
    for job in JOBS:
        row = saved.get(job) or {}
        own, last = row.get("every_days"), row.get("last_done")
        # Plants in a garden bed aren't repotted, unless someone sets it.
        every = own if own is not None else (0 if bed and job == "repot" else usual[job])
        learned = damp[f"{half_year(today)}_days"] if damp and job == "water" and usual[job] else None
        if learned and own is None:
            every = learned
        wait = date.fromisoformat(damp["wait_until"]) if damp and job == "water" and damp["wait_until"] else None
        out = {"job": job, "every_days": own, "estimate": usual[job], "last_done": last, "level": "off"}
        out.update(advised=bool(advice), every=every, learned=learned, wait_until=wait and wait.isoformat())
        if every:
            out.update(job_state(job, every, date.fromisoformat(last) if last else None, added, bed, today, wait))
        jobs.append(out)
    if follow_up:
        jobs.append(follow_up_job(follow_up, today))
    active = [j for j in jobs if j["level"] != "off"]
    # Urgent jobs in the order of JOBS, so an old repotting never hides a dry plant. A health check
    # goes before care that's equally urgent, but never hides care that is due sooner.
    order = {"late": 0, "soon": 1, "later": 2}
    active.sort(key=lambda j: (order[j["level"]], j["job"] != "health", j["due"] if j["level"] == "later" else ""))
    return {"jobs": jobs, "next": active[0]["job"] if active else None}
