"""Pet safety, following the Pets table in docs/brief.md."""

import pytest

from plants import safety


@pytest.mark.parametrize(
    "kind, floor, pets",
    [("room", 0, ["cat", "dog"]), ("bed", None, ["cat", "dog"]), ("room", 1, ["cat"]), ("room", 2, ["cat"])],
)
def test_who_can_reach(kind, floor, pets):
    assert safety.pets_that_reach(kind, floor) == pets


@pytest.mark.parametrize(
    "floor, cats, dogs, level",
    [
        (0, "mild", "mild", "mid"),
        (0, "none", "serious", "high"),
        (0, "mild", "serious", "high"),
        (0, "mild", "unknown", "mid"),
        (0, "none", "unknown", "unknown"),
        (0, "none", "none", "none"),
        (1, "serious", "none", "high"),
        (1, "mild", "serious", "mid"),  # the dog can't get upstairs
        (1, "none", "serious", "none"),
        (1, "unknown", "none", "unknown"),
    ],
)
def test_levels(floor, cats, dogs, level):
    assert safety.assess("room", floor, cats, dogs)["level"] == level


def test_words():
    assert safety.assess("room", 0, "mild", "mild")["text"] == "Mild risk for the cat and dog if chewed."
    assert safety.assess("room", 0, "none", "unknown")["text"] == "Not known yet for the dog."


def test_dangerous_treatments_get_a_warning():
    assert "cats" in safety.treatment_warning("Spray with a permethrin spray", ["cat"])
    assert safety.treatment_warning("Spray with a permethrin spray", ["dog"]) == ""
    assert safety.treatment_warning("Scatter slug pellets", ["cat", "dog"])
    assert safety.treatment_warning("Wipe the leaves with soapy water", ["cat", "dog"]) == ""


def test_plant_that_is_a_risk_for_dogs_should_stay_upstairs():
    assert "keep it off the ground floor and out of the garden" in safety.assess("room", 2, "none", "mild")["text"]
    assert "ground floor" not in safety.assess("bed", None, "none", "mild")["text"]
