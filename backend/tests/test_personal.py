"""Phase 3 ranking and API checks using the existing rollback fixtures."""
from types import SimpleNamespace

from app.agent.personal import choose

# pytest imports the neighbouring module as a package or a top-level file.
if __package__:
    from . import test_auth as auth
else:
    import test_auth as auth

client = auth.client
cart_headers = auth.cart_headers
chat_plan = auth.chat_plan
turn_menu = auth.turn_menu
tracked_order = auth.tracked_order
send_turn = auth.send_turn
browse_message = auth.browse_message
eval_headers = auth.eval_headers
create_eval_user = auth.create_eval_user
sample_evaluation_profile = auth.sample_evaluation_profile


def test_phase_three_ranking():
    fast = SimpleNamespace(dish_id="A", dish_rating=4.9, price=350, eta_minutes=20, spice_level=4)
    mild = SimpleNamespace(dish_id="B", dish_rating=4.5, price=200, eta_minutes=31, spice_level=1)
    options = [fast, mild]
    assert choose(options, {}, "balanced", False, 1, 500) == fast
    assert choose(options, {}, "balanced", True, 1, 500, previous="A") == mild
    assert choose(options, {"A": 4}, "speed", False, 2, 500) == mild
    assert choose(options, {"B": 2}, "speed", False, 1, 500) == fast
    assert choose(options, {"A": 4}, "mild", False, 1, None) == mild
    assert choose(options, {"B": 1}, "balanced", False, 1, 500) == mild
    assert choose(options, {"B": 1}, "balanced", True, 1, 500) == fast


def test_phase_three_personal_pick(client, cart_headers, turn_menu):
    picked = send_turn(client, cart_headers, turn_menu, "Pick for me")
    menu = picked["data"]
    assert menu["pick_id"] in {d["dish_id"] for d in turn_menu["data"]["dishes"]}
    assert "saved budget" in picked["reply"]
    assert "recent delivered" not in picked["reply"]
    assert not client.get("/api/cart", headers=cart_headers).json()["items"]
    added = send_turn(client, cart_headers, picked, "add it")
    assert added["arguments"] == {"dish_id": menu["pick_id"], "quantity": 1}
    stale = send_turn(client, cart_headers, turn_menu, "Pick for me")
    assert stale["action"] == "clarify" and not stale["context_token"]


def test_phase_three_group(client, cart_headers, monkeypatch):
    from app.api import chat
    from unittest.mock import Mock
    monkeypatch.setattr(chat, "plan_read", Mock(side_effect=AssertionError("expected local route")))
    page = browse_message(client, cart_headers, "Dinner for 4 under 1200").json()
    menu = send_turn(client, cart_headers, page, "Show option 1")
    assert menu["data"]["portions"] == 4
    picked = send_turn(client, cart_headers, menu, "Try something new")
    key = picked["data"]["pick_id"]
    assert picked["data"]["portions"] == 4 and "4 ×" in picked["reply"]
    ambiguous = send_turn(client, cart_headers, picked, "add it")
    assert ambiguous["action"] == "clarify"
    refused = send_turn(client, cart_headers, picked, f"Add 5 portions of {key}")
    assert refused["action"] == "clarify"
    assert not client.get("/api/cart", headers=cart_headers).json()["items"]
    cmd = f"Add 4 portions of {key}"
    added = send_turn(client, cart_headers, picked, cmd)
    assert added["action"] == "add_to_cart"
    assert added["data"]["total_quantity"] == 4
    assert added["data"]["total_amount"] <= 1200
    assert browse_message(client, cart_headers, cmd, picked["context_token"]).status_code == 409
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 4


def test_phase_three_no_implicit_group(client, cart_headers, turn_menu):
    result = send_turn(client, cart_headers, turn_menu, "Add 4 portions of D1884")
    assert result["action"] == "clarify"
    assert not client.get("/api/cart", headers=cart_headers).json()["items"]


def test_phase_three_history(client, cart_headers, tracked_order, chat_plan):
    path, advance = tracked_order
    def recommend(headers, **limits):
        chat_plan("get_menu", restaurant_id="R010", **limits)
        menu = browse_message(client, headers, "Menu R010").json()
        return send_turn(client, headers, menu, "Pick for me")
    assert "recent delivered" not in recommend(cart_headers)["reply"]
    advance(130)
    assert client.get(path, headers=cart_headers).json()["status"] == "DELIVERED"
    assert recommend(cart_headers)["data"]["pick_id"] != "D0226"
    result = recommend(cart_headers, max_price=300)
    alternate = send_turn(client, cart_headers, result, "Try something new")
    assert alternate["data"]["pick_id"] != "D0226"
    assert result["data"]["pick_id"] == "D0226"
    assert "1 recent delivered order" in result["reply"]
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    assert "recent delivered" not in recommend(other, max_price=300)["reply"]
