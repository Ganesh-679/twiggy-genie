"""Regression coverage for delivery wording in broad meal searches."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent.read_only import Plan
from app.agent.search_terms import ground_search


def resolve(message, action="clarify"):
    db = Mock()
    db.get.return_value = SimpleNamespace(diet="nonveg", allergens=[])
    args = {"question": "Which dish?"} if action == "clarify" else {"query": "meal"}
    return ground_search(db, None, message, Plan(action, args, 5, 2))


@pytest.mark.parametrize("action", ["clarify", "search_restaurants"])
def test_spicy_veg_delivery(action):
    result = resolve(
        "Find me a spicy vegetarian meal under ₹300 that can be delivered within 30 minutes.",
        action,
    )
    assert result.name == "search_restaurants"
    assert result.arguments == {
        "veg_only": True, "min_spice": 3, "max_price": 300, "max_eta": 30,
    }


def test_delivery_with_different_limits():
    result = resolve("Suggest a mild lunch that could be delivered in 22 mins under Rs. 410")
    assert result.name == "search_restaurants"
    assert result.arguments == {"max_spice": 2, "max_price": 410, "max_eta": 22}


@pytest.mark.parametrize("message", [
    "Find me a dosa that can be delivered within 30 minutes",
    "Find food that cannot be delivered in 20 minutes",
    "Find a meal that can be delivered in 15 minutes without peanuts",
    "Cancel my meal that can be delivered within 30 minutes",
])
def test_delivery_preserves_clarification(message):
    assert resolve(message).name == "clarify"
