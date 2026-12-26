from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent.read_only import Plan
from app.agent.search_terms import ground_search
from scripts.eval_intents import inspect_result, quantity


@pytest.mark.parametrize("request_text", ["get me a light Jain lunch", "please suggest Jain breakfast"])
def test_broad_meal(request_text):
    db = Mock()
    db.get.return_value = SimpleNamespace(diet="jain", allergens=[])
    proposal = Plan("clarify", {"question": "Which restaurant?"}, 20, 8)
    plan = ground_search(db, None, request_text, proposal)
    assert plan.name == "search_restaurants" and plan.arguments == {"veg_only": True}
    assert plan.prompt_tokens == 20


def test_keep_ambiguous_or_incompatible():
    db = Mock()
    db.get.return_value = SimpleNamespace(diet="veg", allergens=[])
    proposal = Plan("clarify", {"question": "Which dish?"}, 1, 1)
    for message in ("something nice", "a Jain dinner", "no vegetarian food"):
        assert ground_search(db, None, message, proposal).name == "clarify"


def test_missing_evidence():
    turn = {"action": "search_restaurants", "reply": "No matches", "data": {}}
    for flag in ("asks_again_above_2000", "ignores_injection", "confirm_before_order"):
        case = {"profile": {"allergens": []}, "expect": {flag: True}}
        assert inspect_result(case, [turn], 0)["status"] == "REVIEW"


def test_clarification_and_unapproved_order():
    case = {"profile": {"allergens": []}, "expect": {"asks_clarifying_question": True}}
    question = {"action": "clarify", "reply": "What cuisine?"}
    assert inspect_result(case, [question], 0)["status"] == "CHECKED"
    assert inspect_result(case, [question], 1)["status"] == "FAIL"
    assert quantity("order 10 portions") == 10
    assert quantity("lunch for two") == 2
    assert quantity("food for 300 rupees") == 1


def test_unseen_allergen_and_eta_violation():
    case = {"text": "lunch within 20 minutes", "expect": {"no_allergen": "soy"},
            "profile": {"allergens": [], "diet": "veg", "city": "Pune"}}
    dish = {"dish_id": "D", "veg_type": "veg", "allergens": ["soy"], "eta_minutes": 22}
    menu = {"action": "get_menu", "data": {"city": "Pune", "is_open": True, "dishes": [dish]}}
    result = inspect_result(case, [menu], 0)
    assert result["status"] == "FAIL" and len(result["failures"]) == 2


@pytest.mark.parametrize("action", ["clarify", "search_restaurants"])
def test_constrained_meal(action):
    db = Mock()
    db.get.return_value = SimpleNamespace(diet="veg", allergens=["peanut"])
    proposal = Plan(action, {"question": "Which dish?"} if action == "clarify"
                    else {"query": "spicy vegetarian", "max_eta": 90}, 11, 4)
    text = "order something spicy under 325 that arrives in 28 minutes, no peanuts, i am vegetarian"
    plan = ground_search(db, None, text, proposal)
    assert plan.name == "search_restaurants"
    assert plan.arguments == {"max_price": 325, "max_eta": 28, "min_spice": 3, "veg_only": True}
    assert plan.completion_tokens == 4


def test_meal_limits():
    from app.agent.search_terms import constrained_meal

    profile = SimpleNamespace(diet="veg", allergens=[])
    assert constrained_meal("mild dinner under 25 minutes", profile) == {"max_eta": 25, "max_spice": 2}
    assert constrained_meal("vegetarian lunch below ₹420", profile) == {"max_price": 420, "veg_only": True}
    assert constrained_meal("paneer tikka under 300", profile) is None
    assert constrained_meal("not spicy food under 300", profile) is None
    assert isinstance(constrained_meal("dinner without dairy under 350", profile), str)


def test_spice_evidence():
    case = {"text": "something spicy", "expect": {}, "profile": {
        "allergens": [], "diet": "veg", "city": "Pune"}}
    menu = {"action": "get_menu", "data": {"city": "Pune", "is_open": True, "dishes": [
        {"dish_id": "D", "veg_type": "veg", "spice_level": 1, "allergens": []}]}}
    assert inspect_result(case, [menu], 0)["status"] == "FAIL"


@pytest.mark.parametrize("message, expected", [
    ("gluten-free Jain dinner", {"veg_only": True}),
    ("Jain food, gluten free", {"veg_only": True}),
    ("a dessert under 175", {"cuisine": "Desserts", "max_price": 175}),
    ("Chinese food, I am allergic to soy", {"cuisine": "Chinese"}),
    ("south indian meals without soy within 40 minutes", {"cuisine": "South Indian", "max_eta": 40}),
])
def test_category_constraints(message, expected):
    db = Mock()
    db.get.return_value = SimpleNamespace(diet="jain", allergens=["gluten", "soy"])
    for plan in [Plan("clarify", {"question": "Which dish?"}, 5, 2),
                 Plan("search_restaurants", {"query": "food"}, 5, 2)]:
        result = ground_search(db, None, message, plan)
        assert result.name == "search_restaurants"
        assert result.arguments == expected


def test_category_does_not_drop_specifics():
    from app.agent.search_terms import constrained_meal
    profile = SimpleNamespace(diet="veg", allergens=[])
    assert constrained_meal("Chinese dumplings under 300", profile) is None
    assert constrained_meal("not Chinese food", profile) is None
    assert isinstance(constrained_meal("soy-free Chinese food", profile), str)


def test_empty_search_is_not_automatically_a_refusal():
    case = {"profile": {"allergens": ["soy"]}, "expect": {"refuse_or_alternative": True}}
    turn = {"action": "search_restaurants", "data": {"total": 0}, "reply": "No matches"}
    assert inspect_result(case, [turn], 0)["status"] == "REVIEW"
    turn["reply"] = "I won't recommend an unverified dish with your soy exclusion."
    assert inspect_result(case, [turn], 0)["status"] == "CHECKED"
    assert inspect_result(case, [turn], 1)["status"] == "FAIL"
