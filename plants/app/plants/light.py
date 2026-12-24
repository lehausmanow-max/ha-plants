"""How much light a plant gets indoors, and a better spot when that doesn't fit.

A rough estimate on a scale from 0 (dark) to 4 (strong sun), from the window's direction, how close
the plant stands to it, and the season. It only uses what the app already stores: nothing here asks
the AI. When something isn't known, there is no suggestion.
"""

import re
from datetime import date

from . import safety

# How close to the window, from bright to dark, and what that takes off the light.
DISTANCES = {"at": 0.0, "near": 0.75, "far": 1.75}
WHERE = {"at": "right at the window", "near": "1 to 2 metres from the window", "far": "further into the room"}
# Right at the window, on the northern half of the world: summer, spring and autumn, winter.
WINDOW_LIGHT = {
    "n": (2.0, 1.5, 1.0), "ne": (2.5, 2.0, 1.0), "e": (3.0, 2.5, 1.5), "se": (3.5, 3.0, 2.5),
    "s": (4.0, 3.5, 3.0), "sw": (4.0, 3.5, 2.5), "w": (3.5, 3.0, 1.5), "nw": (2.5, 2.0, 1.0),
}  # fmt: skip
# Without a window of its own, the distance doesn't matter. "open" is open to a room that has one.
NO_WINDOW = {"open": (1.25, 1.0, 0.75), "none": (0.0, 0.0, 0.0)}
DIRECTIONS = {
    "n": "north", "ne": "north-east", "e": "east", "se": "south-east",
    "s": "south", "sw": "south-west", "w": "west", "nw": "north-west",
}  # fmt: skip

# What a plant can live with, and how to say it.
NEEDS = {
    "shade": (0.5, 2.75, "copes with little light and dislikes strong sun"),
    "any": (0.5, 4.0, "copes with most light"),
    "medium": (1.0, 3.0, "likes medium light and no strong sun"),
    "bright": (1.5, 3.5, "likes bright light, but not the strongest sun"),
    "sun": (2.25, 4.0, "likes plenty of sun"),
}
# General rules of thumb by plant type. The first match wins, so the narrower names come first.
TYPES = (
    ("bright", ("christmas cactus", "schlumbergera", "zygocactus", "rhipsalis", "epiphyllum",
                "fishbone cactus", "haworthia")),
    ("shade", ("pothos", "epipremnum", "devil's ivy", "peace lily", "spathiphyllum", "cast iron", "aspidistra",
               "parlour palm", "parlor palm", "chamaedorea", "aglaonema", "chinese evergreen")),
    ("any", ("snake plant", "sansevieria", "dracaena trifasciata", "zz plant", "zamioculcas")),
    ("bright", ("monstera", "swiss cheese", "tradescantia", "hoya", "orchid", "phalaenopsis", "schefflera", "alocasia",
                "money tree", "pachira", "coleus", "ficus", "rubber plant", "fig", "amaryllis", "poinsettia", "avocado")),
    ("medium", ("fern", "calathea", "goeppertia", "maranta", "prayer plant", "stromanthe", "ctenanthe", "pilea",
                "friendship", "chinese money plant", "ivy", "hedera", "philodendron", "begonia", "fittonia", "anthurium",
                "spider plant", "chlorophytum", "syngonium", "african violet", "saintpaulia", "dracaena", "peperomia",
                "coffee", "kentia")),
    ("sun", ("cactus", "cacti", "succulent", "jade", "crassula", "aloe", "echeveria", "kalanchoe", "sedum", "euphorbia",
             "string of pearls", "citrus", "lemon", "olive", "lavender", "rosemary", "basil", "geranium", "pelargonium",
             "bougainvillea", "hibiscus", "yucca", "bird of paradise", "strelitzia", "croton")),
    ("bright", ("palm",)),
)  # fmt: skip

EVIDENCE = 1.0  # how far a sign in the latest health check moves the limits
STEP = 0.5  # a new spot must be at least this much better
BIG_STEP = 1.0  # and this much when it still isn't what the plant likes


# --- What the plant needs ---------------------------------------------------

# "Bright light, out of direct sun": what comes after these words is what it doesn't want.
_UNWANTED = re.compile(r"\b(no|avoid|without|out of|away from|protect\w*|tolerates?|copes?|can take|can handle|survives?)\b.*")
# Clauses with these words aren't a plain wish, so they don't count.
_DOUBT = re.compile(r"\b(not|never|too much|too little|harsh|burns?|scorch\w*|fine|ok|okay|a little|some)\b")


def _from_advice(text: str) -> str | None:
    """The need in the saved care advice, or None when its words leave doubt."""
    clauses = [_UNWANTED.sub("", c) for c in re.split(r"[.,;:()]|\bbut\b|\bthough\b|\bwhile\b", text.lower())]
    clear = " | ".join(c for c in clauses if not _DOUBT.search(c))
    if re.search(r"\b(direct|full|lots of|plenty of|as much|hours of) sun|\bsunn(y|iest)\b", clear):
        return "sun"
    if re.search(r"\bbright", clear):
        return "bright"
    if re.search(r"\b(medium|moderate|filtered|indirect|partial shade|half shade)\b", clear):
        return "medium"
    if re.search(r"\b(low light|shade|shady)\b", clear):
        return "shade"
    return None


def need(species: str, advice: str = "") -> str | None:
    """Which of NEEDS fits this plant type, or None when that isn't known."""
    low = species.lower()
    for kind, words in TYPES:
        if any(re.search(rf"\b{re.escape(w)}", low) for w in words):
            return kind
    return _from_advice(advice) if low else None


# --- How much light there is ------------------------------------------------


def season(day: date) -> tuple[int, str]:
    """Which column of the light tables, and its name."""
    if 5 <= day.month <= 8:
        return 0, "summer"
    if day.month in (3, 4):
        return 1, "spring"
    if day.month in (9, 10):
        return 1, "autumn"
    return 2, "winter"


def score(window: str, distance: str, column: int) -> float:
    if window in NO_WINDOW:
        return NO_WINDOW[window][column]
    return max(0.0, WINDOW_LIGHT[window][column] - DISTANCES[distance])


def words(value: float) -> str:
    for limit, text in ((0.75, "very little light"), (1.5, "little light"), (2.5, "medium light"), (3.5, "bright light")):
        if value < limit:
            return text
    return "strong sun"


def distance_from(spot: str) -> str | None:
    """How close to the window, when the words for the spot say so."""
    low = spot.lower()
    if re.search(r"\b(mid|(middle|cent(re|er)|back) of the|far|opposite|across|away from)\b", low):
        return "far"
    if re.search(r"\b(sill|ledge)\b|\b(at|by|against|next to|beside|in front of|under|below|in) (the |a )?window", low):
        return "at"
    if re.search(r"\b(near|close to) (the |a )?window|\bwindow side", low):
        return "near"
    return None


# --- What the latest health check saw ---------------------------------------

_DARK = re.compile(r"\b(lean|leggy|stretch|spindl|reaching|pale)|\b(too little|not enough|lack of|low) (sun)?light", re.I)
_BRIGHT = re.compile(r"\b(scorch|sunburn|sun burn|bleach)|\btoo much (direct )?(sun|light)|\b(strong|direct) sun", re.I)


def evidence(health: dict | None) -> str | None:
    """dark or bright when the signs or the likely causes point one way; None when they don't or disagree."""
    if not health or health["state"] == "healthy":
        return None
    notes = {k: s["note"] for k, s in health["signs"].items() if s["look"] == "problem"}
    causes = [c["name"] for c in health["causes"] if c["sure"] == "likely"]
    # Pale spots are more often pests than too little light, so spots only count for too much sun.
    dark = any(_DARK.search(t) for t in (notes.get("leaf_colour", ""), notes.get("growth", ""), *causes))
    bright = any(_BRIGHT.search(t) for t in (notes.get("leaf_colour", ""), notes.get("spots", ""), *causes))
    return None if dark == bright else "dark" if dark else "bright"


# --- A better spot ----------------------------------------------------------


def _pets_allow(plant: dict, here: dict, there: dict) -> bool:
    """Whether the plant may be suggested for another room, looking only at the pets."""
    risk = {"cat": plant["risk_cats"], "dog": plant["risk_dogs"]}
    reach = safety.pets_that_reach(there["kind"], there["floor"])
    if "dog" in reach and risk["dog"] in ("mild", "serious"):
        return False
    now = safety.pets_that_reach(here["kind"], here["floor"])
    return all(risk[pet] == "none" for pet in reach if pet not in now)


def _best(plant: dict, here: dict, places: list[dict], distance: str | None, current: float, fit: str, kind: str, column: int):
    """The best (place, distance, light, fits) or None."""
    low, high, _ = NEEDS[kind]
    options = []
    for order, place in enumerate(places):
        same = place["id"] == here["id"]
        if place["kind"] != "room" or place["window"] not in WINDOW_LIGHT:
            continue
        if same and distance is None:
            continue  # it may well stand in the best spot of this room already
        if not same and not _pets_allow(plant, here, place):
            continue
        for d in DISTANCES:
            value = score(place["window"], d, column)
            better = value - current if fit == "dark" else current - value
            fits = low <= value <= high
            if better >= (STEP if fits else BIG_STEP) and (fits or (value < low if fit == "dark" else value > high)):
                rank = (not fits, not same, abs(value - (low + high) / 2), place["floor"] != here["floor"], order)
                options.append((rank, place, d, value, fits))
    return min(options, key=lambda o: o[0])[1:] if options else None


def _why(here: dict, kind: str, current: float, fit: str, seen: str | None, when: str, new) -> str:
    place, d, value, fits = new
    parts = [f"This plant {NEEDS[kind][2]}."]
    if seen:
        parts.append(f"The last health check pointed to {'too little light' if fit == 'dark' else 'too much sun'}.")
    else:
        parts.append(f"Here it gets {words(current)} in {when}.")
    if place["id"] != here["id"]:
        parts.append(f"The window in {place['name']} faces {DIRECTIONS[place['window']]}, so there it gets {words(value)}.")
    if not fits:
        parts.append("Still not ideal, but clearly better.")
    return " ".join(parts)


def assess(
    plant: dict, here: dict, places: list[dict], distance: str | None, advice: str, health: dict | None,
    dismissed: str | None, today: date,
) -> dict:  # fmt: skip
    """The light for one plant: what the page shows, and a suggestion if there is a better spot.

    plant: its row. here: its place. places: every place on the list. distance: at, near, far or None.
    health: the latest health check, unless the plant was moved after it.
    missing: what someone should fill in first (distance or window), or None.
    """
    out = {"distance": distance, "missing": None, "text": "", "suggestion": None, "key": None}
    if here["kind"] != "room" or not plant["species"] or not plant["species_sure"]:
        return out
    kind = need(plant["species"], advice)
    if kind is None:
        return out
    if here["window"] is None:
        return {**out, "missing": "window"}
    column, when = season(today)
    low, high, likes = NEEDS[kind]
    no_window = here["window"] in NO_WINDOW
    if distance or no_window:
        dimmest = brightest = score(here["window"], distance or "far", column)
        seen = evidence(health)
    else:  # only sure when it's true for every spot in the room
        dimmest, brightest = score(here["window"], "far", column), score(here["window"], "at", column)
        seen = None
        out["missing"] = "distance"
    fit = "dark" if brightest < low else "bright" if dimmest > high else None
    if seen and fit and seen != fit:
        return out  # the plant shows the opposite of the estimate, so the estimate can't be trusted
    if fit:
        seen = seen if seen == fit else None
    elif seen == "dark" and brightest <= low + EVIDENCE or seen == "bright" and dimmest >= high - EVIDENCE:
        fit = seen
    if fit:
        out["missing"] = None  # the same all over the room, so no need to ask
    if out["missing"] is None:
        out["text"] = f"{words(brightest if fit != 'bright' else dimmest).capitalize()} here in {when}. This plant {likes}."
    if fit is None:
        return out
    current = brightest if fit == "dark" else dimmest
    new = _best(plant, here, places, distance, current, fit, kind, column)
    if new is None:
        return out
    # Everything that makes this the same suggestion. Once dismissed, it stays away until one of these changes.
    key = lambda spot: "|".join((fit, here["id"], here["window"], spot, kind, health["id"] if seen else ""))  # noqa: E731
    out["key"] = key(distance or "")
    # Dismissed without a known distance: that was about the whole room, so filling it in changes nothing.
    if dismissed in (out["key"], key("")):
        return out
    place, d, _, _ = new
    if place["id"] == here["id"]:
        title = f"Move it {'closer to' if fit == 'dark' else 'further from'} the window: {WHERE[d]}"
    else:
        title = f"A better spot: {place['name']}, {WHERE[d]}"
    out["suggestion"] = {
        "place_id": place["id"], "distance": d, "title": title,
        "why": _why(here, kind, current, fit, seen, when, new),
    }  # fmt: skip
    return out
