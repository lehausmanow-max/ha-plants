"""The care schedule: what is due, how urgent it is, and which job comes first."""

from datetime import date, timedelta

import pytest

from plants import care

JUNE = date(2026, 6, 10)


def plan(today=JUNE, species="", name="X", added="2026-06-10", bed=False, **saved):
    return care.schedule({"species": species, "name": name, "created_at": added}, saved, bed, today)


def job(result, name):
    return next(j for j in result["jobs"] if j["job"] == name)


def done(days_ago, today=JUNE, every=None):
    return {"every_days": every, "last_done": (today - timedelta(days=days_ago)).isoformat()}


@pytest.mark.parametrize(
    "days_ago, level, text",
    [
        (0, "later", "Water in 10 days"),
        (8, "later", "Water in 2 days"),
        (9, "soon", "Water tomorrow"),
        (10, "soon", "Water today"),
        (11, "late", "Water 1 day late"),
        (15, "late", "Water 5 days late"),
        (100, "late", "Water 3 months late"),
    ],
)
def test_urgency(days_ago, level, text):
    got = job(plan(water=done(days_ago)), "water")
    assert (got["level"], got["text"]) == (level, text)


def test_never_recorded_is_yellow_and_never_late():
    got = job(plan(added="2026-01-01"), "water")
    assert (got["level"], got["text"]) == ("soon", "Water check")


def test_own_number_replaces_the_estimate_and_zero_means_never():
    result = plan(water=done(3, every=3), feed={"every_days": 0, "last_done": None})
    assert job(result, "water")["text"] == "Water today"
    assert job(result, "feed")["level"] == "off"


def test_nothing_planned():
    never = {"every_days": 0, "last_done": None}
    assert plan(water=never, feed=never, repot=never)["next"] is None


def test_estimate_follows_the_plant_type_then_the_name():
    assert care.estimates("Kalanchoe", "White orchid")["water"] == 14
    assert care.estimates("", "White orchid")["water"] == 7
    assert care.estimates("Ficus", "Big one")["water"] == 10


def follow(day, **saved):
    return care.schedule({"species": "", "name": "X", "created_at": "2026-06-10"}, saved, False, JUNE, None, day)


@pytest.mark.parametrize(
    "day, level, text",
    [
        ("2026-06-17", "later", "Check health in 7 days"),
        ("2026-06-11", "soon", "Check health tomorrow"),
        ("2026-06-10", "soon", "Check health today"),
        ("2026-06-08", "late", "Check health 2 days late"),
    ],
)
def test_follow_up_is_the_next_job(day, level, text):
    result = follow(day, water=done(1))
    assert result["next"] == "health"
    assert (job(result, "health")["level"], job(result, "health")["text"]) == (level, text)


def test_follow_up_never_hides_care_that_is_due_sooner():
    assert follow("2026-06-17", water=done(10))["next"] == "water"  # water today, check next week
    assert follow("2026-06-10", water=done(12))["next"] == "water"  # water late, check today
    assert follow("2026-06-08", water=done(12))["next"] == "health"  # both late


def test_no_feeding_or_repotting_in_winter():
    winter = date(2026, 12, 24)
    result = plan(today=winter, added="2026-12-24", feed=done(40, winter))
    assert job(result, "feed")["due"] == "2027-03-01"
    assert job(result, "feed")["text"] == "Feed on 1 March 2027"
    assert job(result, "repot")["due"] == "2027-03-01"


def test_garden_bed_is_not_repotted_and_not_watered_in_winter():
    winter = date(2026, 12, 24)
    result = plan(today=winter, added="2026-12-24", bed=True)
    assert job(result, "repot")["level"] == "off"
    assert job(result, "water")["due"] == "2027-04-01"


def test_watering_comes_before_an_older_late_repotting():
    result = plan(water=done(12), repot=done(1000))
    assert job(result, "repot")["level"] == "late"
    assert result["next"] == "water"
    assert plan(water=done(1), repot=done(1000))["next"] == "repot"
