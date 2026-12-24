"""Which pets can reach a plant, and how risky it is for them.

This is the only place that decides it. It is worked out fresh from the plant's place each
time, so a move, or a room that changes floor, is always checked again.
"""

RISKS = ("none", "mild", "serious", "unknown")


def pets_that_reach(kind: str, floor: int | None) -> list[str]:
    """The cat reaches every floor and the garden; the dog only the ground floor and the garden."""
    if kind == "bed" or floor == 0:
        return ["cat", "dog"]
    return ["cat"]


def _names(pets: list[str]) -> str:
    return " and ".join(pets)


def assess(kind: str, floor: int | None, risk_cats: str, risk_dogs: str) -> dict:
    """The answer for one plant in one place.

    level: high or mid (shown as a red or yellow icon), unknown or none (no icon).
    """
    risk = {"cat": risk_cats, "dog": risk_dogs}
    reach = pets_that_reach(kind, floor)
    serious, mild, unknown = ([p for p in reach if risk[p] == r] for r in ("serious", "mild", "unknown"))
    parts = []
    if serious:
        parts.append(f"High risk for the {_names(serious)} if eaten.")
    if mild:
        parts.append(f"Mild risk for the {_names(mild)} if chewed.")
    if unknown:
        parts.append(f"Not known yet for the {_names(unknown)}.")
    if not parts:
        parts.append(f"Safe for the {_names(reach)}.")
    # Upstairs the dog can't reach it, but moving the plant down would change that.
    if "dog" not in reach and risk_dogs in ("mild", "serious"):
        parts.append("Also a risk for dogs, so keep it off the ground floor and out of the garden.")
    level = "high" if serious else "mid" if mild else "unknown" if unknown else "none"
    return {"level": level, "text": " ".join(parts)}


# A safety net under the AI, which is told never to suggest these. (words, pets at risk, what to say)
UNSAFE = (
    (("permethrin", "pyrethr", "cypermethrin", "deltamethrin", "bifenthrin"), ("cat",), "can be deadly for cats"),
    (("essential oil", "tea tree", "eucalyptus oil", "peppermint oil", "citronella", "clove oil"),
     ("cat", "dog"), "can poison pets"),
    (("metaldehyde", "slug pellet", "snail pellet"), ("cat", "dog"), "can be deadly for pets"),
    (("cocoa", "bone meal", "bonemeal", "blood meal"), ("cat", "dog"), "is harmful when a pet eats it"),
)  # fmt: skip


def treatment_warning(text: str, reach: list[str]) -> str:
    """A warning when a treatment names something dangerous for a pet that can reach the plant, or empty."""
    low = text.lower()
    for words, pets, why in UNSAFE:
        for word in words:
            if word in low and any(p in reach for p in pets):
                name = "Pyrethrin" if word == "pyrethr" else word.capitalize()
                return f"{name} {why}. Don't use it here."
    return ""
