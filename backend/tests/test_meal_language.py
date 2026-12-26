import json
from unittest.mock import Mock

import httpx
import pytest

from app.agent.meal_language import meal_turn
from app.agent.read_only import PlanningError, plan_read


@pytest.fixture
def catalogue():
    db = Mock()
    db.scalars.return_value = ["Chicken Biryani (Large)", "Pav Bhaji", "Masala Dosa", "Kadai Paneer",
                               "Grilled Chicken Bowl", "Veg Hakka Noodles", "Prawn Curry"]
    db.get.return_value = None
    return db


@pytest.mark.parametrize("message,query,price,eta,speed", [
    ("bro I wanna eat some chicken biriyani under 380 coming fast", "chicken biryani", 380, None, True),
    ("under 250 please get me pav bhaji in 20 mins", "pav bhaji", 250, 20, False),
    ("I need chicken biryani ASAP", "chicken biryani", None, None, True),
    ("masala dosas below 220 rupees please", "masala dosa", 220, None, False),
    ("I want to eat a non veg biryani", "biryani", None, None, False),
    ("can i get a grilled chicken bowl within half an hour?", "grilled chicken bowl", None, 30, False),
    ("mujhe paneer kadai chahiye jaldi", "kadai paneer", None, None, True),
    ("naaku masala dosa kavali", "masala dosa", None, None, False),
    ("chiken biryani within 29 minutes", "chicken biryani", None, 29, False),
])
def test_composed_requests(catalogue, message, query, price, eta, speed):
    args = meal_turn(catalogue, None, message, None).arguments
    assert args["query"] == query
    assert args.get("max_price") == price
    assert args.get("max_eta") == eta
    assert args.get("fastest_first", False) is speed


@pytest.mark.parametrize("message", [
    "confirm order", "no chicken biryani under 400", "don't deliver it in 20 min",
    "under 300 without soy", "pay 400", "make it 3", "I need dosa or biryani",
    "I want to eat dosa without onions", "order 5 chicken biryanis under 400",
])
def test_unsupported_requests_not_silently_broadened(catalogue, message):
    assert meal_turn(catalogue, None, message, None) is None


def test_refines_after_menu(catalogue):
    state = {"filters": {"query": "biryani", "nonveg_only": True, "offset": 4},
             "version": 2, "search_page": True}
    plan = meal_turn(catalogue, None, "price below 400 and it should deliver in 30 min", state)
    assert plan.arguments == {"query": "biryani", "nonveg_only": True, "max_price": 400, "max_eta": 30}


def test_grounding_checks_allergies(catalogue):
    catalogue.get.return_value = Mock(allergens=["shellfish"])
    plan = meal_turn(catalogue, None, "I want prawn curry under ₹450", None)
    assert plan.name == "clarify" and "shellfish" in plan.arguments["question"]


@pytest.mark.parametrize("metric", ["speed", "place_order"])
def test_model_comparison_is_scoped(metric):
    def fake(request):
        tools = json.loads(request.content)["tools"]
        assert any(t["function"]["name"] == "compare_shown" for t in tools)
        call = {"function": {"name": "compare_shown", "arguments": json.dumps({"metric": metric})}}
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [call]}}]})
    def ask():
        return plan_read("Which has the shortest wait?", api_key="fake", filters={"query": "biryani"},
                         transport=httpx.MockTransport(fake))
    if metric == "speed":
        assert ask().arguments == {"metric": "speed"}
    else:
        with pytest.raises(PlanningError):
            ask()
