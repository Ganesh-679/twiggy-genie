from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent.search_dialogue import direct_search, validate_diet


@pytest.mark.parametrize("message", [
    "can u please search for a food item?", "Can you find food?", "recommend a meal",
    "help me find a restaurant", "could you please suggest something to eat?",
])
def test_incomplete_search(message):
    plan = direct_search(None, None, message, None)
    assert plan.name == "clarify" and "cuisine" in plan.arguments["question"]


@pytest.mark.parametrize("message", [
    "I need non veg", "nonveg", "switch me to non-vegetarian", "non veg only please",
    "Actually, can I get non-veg instead?", "I'd like non vegetarian food",
])
def test_switch(message):
    original = {"veg_only": True, "max_price": 330, "max_eta": 29, "min_spice": 3, "offset": 9}
    plan = direct_search(None, None, message, {"search_page": True, "filters": original})
    assert plan.arguments == {"nonveg_only": True, "max_price": 330, "max_eta": 29, "min_spice": 3}
    assert original["veg_only"]


@pytest.mark.parametrize("message", [
    "no non veg", "not nonveg", "non-veg or vegetarian", "nonveg without peanuts",
    "nonveg but not chicken", "order nonveg and confirm",
])
def test_no_unsafe_relaxation(message):
    db = Mock()
    db.get.return_value = SimpleNamespace(diet="nonveg", allergens=[])
    plan = direct_search(db, None, message, None)
    assert plan.name == "clarify"


@pytest.mark.parametrize("diet", ["jain", "veg", "eggetarian"])
def test_saved_diet_wins(diet):
    db = Mock()
    db.get.return_value = SimpleNamespace(diet=diet)
    plan = direct_search(db, None, "nonveg under ₹250", None)
    assert validate_diet(db, None, plan).name == "clarify"


def test_replace_limits():
    prior = {"search_page": True, "filters": {"veg_only": True, "max_price": 250}}
    result = direct_search(None, None, "non veg under 450 within 25 minutes", prior)
    assert result.arguments == {"nonveg_only": True, "max_price": 450, "max_eta": 25}
