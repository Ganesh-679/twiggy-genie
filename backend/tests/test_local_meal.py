from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent.read_only import ProviderLimit
from app.api import chat


@pytest.fixture
def db():
    session = Mock()
    session.get.return_value = SimpleNamespace(diet="nonveg", allergens=[])
    return session


def test_search_during_quota_limit(db, monkeypatch):
    provider = Mock(side_effect=ProviderLimit(864))
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setattr(chat, "chat_limit", Mock())
    for handler in ("order_turn", "checkout_turn", "cart_turn"):
        monkeypatch.setattr(chat, handler, Mock(return_value=None))
    browse = Mock(return_value=SimpleNamespace(action="search_restaurants",
                  arguments={}, data=SimpleNamespace(total=2)))
    monkeypatch.setattr(chat, "browse", browse)
    monkeypatch.setattr(chat, "remember_choices", Mock())
    message = "Find me a spicy vegetarian meal under ₹300 that can be delivered within 30 minutes."
    chat.chat(chat.ChatRequest(message=message), Mock(), Mock(headers={}), Mock(), db)
    provider.assert_not_called()
    plan = browse.call_args.args[2]
    assert plan.name == "search_restaurants"
    assert plan.arguments == dict(min_spice=3, max_eta=30, max_price=300, veg_only=True)
    assert plan.prompt_tokens == plan.completion_tokens == 0
    db.commit.assert_not_called()


@pytest.mark.parametrize("message", [
    "Find mild food under 200 without peanuts",
    "Jain dinner under 350",
    "Find mild spicy meals within 10 minutes",
])
def test_local_restrictions(db, message):
    assert chat.local_meal_plan(db, None, message).name == "clarify"


@pytest.mark.parametrize("message", [
    "Order food within 30 min", "cancel order 12", "Show paneer tikka under 300",
    "Find me something", "Add 2 items to cart", "not spicy food under 300",
])
def test_no_local_guess(db, message):
    assert chat.local_meal_plan(db, None, message) is None


def test_other_limits(db):
    plan = chat.local_meal_plan(db, None, "Mild Chinese food within 24 mins below ₹450")
    assert plan.arguments == dict(max_spice=2, cuisine="Chinese", max_eta=24, max_price=450)
