import pytest

from app.services.delivery import (
    calculate_distance,
    calculate_eta,
    calculate_travel_time
)

from app.guardrails.food_safety import (
    matches_diet,
    has_allergen_conflict
)


def test_same_location():

    assert calculate_distance(
        17.3850,
        78.4867,
        17.3850,
        78.4867
    ) == 0


def test_known_distance():

    distance = calculate_distance(0, 0, 0, 1)

    assert distance == pytest.approx(
        111.195,
        abs=0.01
    )


def test_travel_time():

    assert calculate_travel_time(3) == 9


def test_delivery_eta():

    assert calculate_eta(15, 3) == 24


def test_invalid_distance():

    with pytest.raises(ValueError):
        calculate_travel_time(-10)


def test_vegetarian_restriction():

    assert not matches_diet(
        "veg",
        "nonveg",
        False
    )


def test_jain_restriction():

    assert not matches_diet(
        "jain",
        "veg",
        False
    )


def test_eggetarian_allowed():

    assert matches_diet(
        "eggetarian",
        "egg",
        False
    )


def test_allergen_conflict():

    assert has_allergen_conflict(
        ["peanut"],
        ["dairy", "peanut"]
    )


def test_no_allergen_conflict():

    assert not has_allergen_conflict(
        ["peanut"],
        ["gluten"]
    )