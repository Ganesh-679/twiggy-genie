"""Read-only ranking over the signed menu. No order history is sent to a model."""
import re
from collections import Counter

from sqlalchemy import select

from app.agent.browse import browse
from app.agent.cart_turn import _context, _reply
from app.agent.read_only import Plan
from app.models import Order, OrderItem
from app.services import cart

PICK = re.compile(
    r"(?:please )?(?:pick for me|choose for me|what would you (?:pick|recommend) for me|"
    r"recommend something for me|which (?:one|dish) suits me(?: best)?|"
    r"try something new|something new for me|surprise me)"
)


def recent_counts(db, user_id):
    recent = (select(Order.id).where(Order.user_id == user_id, Order.status == "DELIVERED")
              .order_by(Order.created_at.desc(), Order.id.desc()).limit(20))
    return Counter(db.scalars(select(OrderItem.dish_id).where(OrderItem.order_id.in_(recent))))


def choose(options, counts, priority, explore, portions, remaining, previous=None):
    def rank(dish):
        seen = counts.get(dish.dish_id, 0)
        preference = {"price": dish.price, "speed": dish.eta_minutes,
                      "mild": dish.spice_level, "spicy": -dish.spice_level,
                      "rating": -dish.dish_rating}.get(priority, 0)
        return (remaining is not None and portions * dish.price > remaining,
                explore and bool(seen), explore and dish.dish_id == previous,
                preference, 0 if explore else -seen,
                -dish.dish_rating, dish.eta_minutes, dish.price, dish.dish_id)
    return min(options, key=rank)


def personal_pick(db, user_id, message, state, token, previous):
    text = " ".join(message.casefold().split()).strip(" .!?")
    if not PICK.fullmatch(text) or not state or not state.get("choices"):
        return None
    if state.get("checkout") or state.get("pending_quantity"):
        return None
    view = cart.view_cart(db, user_id)
    if view.version != state.get("version"):
        return _reply("clarify", None, None, {}, 1, "Your cart changed. Please reopen the menu.")
    filters = state["filters"]
    args = {k: filters[k] for k in ("max_price", "max_eta", "min_spice", "max_spice") if k in filters}
    args["restaurant_id"] = state["restaurant"]
    result = browse(db, user_id, Plan("get_menu", args, 0, 0), state, token)
    current = {d.dish_id: d for d in result.data.dishes}
    if any(key not in current or current[key].price != price for key, price in state["choices"]):
        return _reply("clarify", None, None, {}, 2, "The menu changed. Please reopen it for current prices.")
    dishes = [current[key] for key, _ in state["choices"]]
    advice = state.get("advice", {})
    portions = advice.get("portions", 1)
    priority = advice.get("priority", "balanced")
    if filters.get("fastest_first"):
        priority = "speed"
    elif filters.get("cheapest_first"):
        priority = "price"
    remaining = view.budget - view.total_amount if view.budget is not None else None
    explore = "new" in text or "surprise" in text
    counts = recent_counts(db, user_id)
    pick = choose(dishes, counts, priority, explore, portions, remaining, previous)
    total = portions * pick.price
    reason = [f"I’d pick #{dishes.index(pick)+1}, {pick.dish_name} at {result.data.restaurant_name}."]
    metric = {"speed": "delivery time", "price": "price", "mild": "lower heat",
              "spicy": "higher heat", "rating": "rating"}.get(priority)
    if explore and previous == pick.dish_id:
        reason.append("This is still my closest match given your budget and recent orders.")
    if metric:
        reason.append(f"I prioritised {metric} among options in the same budget range.")
    elif not explore and not counts.get(pick.dish_id):
        reason.append("I compared ratings, then delivery times and prices after checking your remaining budget.")
    seen = counts[pick.dish_id]
    if seen:
        reason.append(f"You’ve had this dish in {seen} recent delivered order{'s' if seen != 1 else ''}.")
    elif explore:
        reason.append("I didn’t see this item in your recent deliveries.")
    reason.append(f"{pick.dish_rating}/5 rating · {pick.eta_minutes} min · {portions} × ₹{pick.price} = ₹{total}.")
    if remaining is not None:
        delta = remaining - total
        reason.append(f"That would leave ₹{delta} of your saved budget." if delta >= 0 else
                      f"That would put your cart ₹{-delta} over your saved budget.")
    if pick.allergens:
        reason.append("Listed allergens include " + ", ".join(pick.allergens) + ".")
    if portions > 1:
        reason.append(f"Choose one portion or add {portions} for the group.")
    result.reply = " ".join(reason) + "\n" + result.reply
    result.data.dishes = dishes
    result.data.total_dishes = len(dishes)
    result.data.pick_id = pick.dish_id
    result.data.portions = portions
    result.tool_calls += 1
    result.context_token = _context(user_id, {**state, "suggested": pick.dish_id},
                                    view.version, state.get("focus"))
    return result
