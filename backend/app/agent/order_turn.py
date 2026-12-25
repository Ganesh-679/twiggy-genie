"""Resolve order references locally. Only the exact approval can cancel an order."""
import re
from uuid import UUID

from app.agent.browse import ORDINALS
from app.agent.cart_turn import _context, _reply
from app.services import tracking

HISTORY = {"my orders", "show my orders", "order history", "show order history",
           "show my order history", "recent orders"}
TRACK = {"order status", "where is my order", "where's my order", "track my order",
         "track order", "track it", "track that", "status", "track my latest order"}
CANCEL = {"cancel order", "cancel my order", "cancel it", "cancel that", "cancel this order"}
REFERENCE = re.compile(
    r"(track|cancel) (?:the )?(?:order )?#?"
    r"(first|second|third|fourth|fifth|[0-9]{1,2}|[a-f0-9-]{36})(?: one| order)?"
)


def order_context(user_id, order_id, pending=False):
    return _context(user_id, {"order": str(order_id), "pending_cancel": pending}, None)


def _history(user_id, rows):
    ids = [str(row.order_id) for row in rows]
    context = _context(user_id, {"history": ids}, None)
    lines = ["Recent orders:"] if rows else ["You have no orders yet."]
    for i, row in enumerate(rows, 1):
        lines.append(f"{i}. {row.order_id} - {row.status}, INR {row.total_amount}")
    if rows:
        lines.append("Choose an order, for example 'track first' or 'cancel first'.")
    return _reply("order_history", rows, context, {}, 1, "\n".join(lines))


def order_turn(db, user_id, message, state, token):
    state = state or {}
    text = " ".join(message.casefold().replace("’", "'").split()).rstrip(".!")
    text = text.removeprefix("please ").removesuffix(" please")
    query = text.rstrip("?")
    selected = state.get("order")
    pending = state.get("pending_cancel")

    def clarify(prompt):
        return _reply("clarify", None, token, {}, 0, prompt)

    if query in HISTORY:
        return _history(user_id, tracking.list_orders(db, user_id, 5, 0))
    if text == "confirm cancellation":
        if not pending or not selected:
            return clarify("Choose an order to cancel first.")
        # The service rechecks ownership and the current stage under a row lock.
        order = tracking.cancel_order(db, user_id, UUID(selected))
        return _reply("cancel_order", order, order_context(user_id, selected),
                      {"order_id": selected}, 1, f"Order {selected} is cancelled.")
    if pending:
        if text in {"no", "no thanks", "keep it", "keep order", "keep my order"}:
            return _reply("keep_order", None, order_context(user_id, selected), {}, 0,
                          "No cancellation requested. Your order stays as it was.")
        if query in {"yes", "ok", "confirm", "confirm cancellation", "cancel"}:
            return clarify("Reply 'confirm cancellation' to cancel or 'keep it' to keep the order.")

    match = REFERENCE.fullmatch(query)
    cancel = query in CANCEL
    calls = 1
    if match:
        verb, ref = match.groups()
        cancel = verb == "cancel"
        if len(ref) == 36:
            try:
                selected = str(UUID(ref))
            except ValueError:
                return clarify("Check the order ID or say 'my orders'.")
        else:
            ids = state.get("history", [])
            n = int(ref) if ref.isdigit() else ORDINALS[ref]
            if not 1 <= n <= len(ids):
                return clarify("Say 'my orders' first, then choose a listed order number.")
            selected = ids[n - 1]
    elif query not in TRACK and not cancel:
        return None
    elif not selected or query == "track my latest order":
        if query in {"cancel it", "cancel that", "cancel this order", "track it", "track that"}:
            return clarify("Which order? Say 'my orders' to choose one.")
        rows = tracking.list_orders(db, user_id, 5, 0)
        if not rows or (len(rows) > 1 and query != "track my latest order"):
            return _history(user_id, rows)
        selected = str(rows[0].order_id)
        calls += 1

    order = tracking.track_order(db, user_id, UUID(selected))
    items = ", ".join(f"{i.quantity} x {i.dish_name}" for i in order.items)
    lines = [f"Order {selected} - {order.status}", items, f"Total INR {order.total_amount}."]
    if order.status not in {"DELIVERED", "CANCELLED"}:
        lines.append(f"Original delivery estimate: {order.eta_minutes} min.")
    ask = cancel and order.can_cancel
    if ask:
        lines.append("Reply 'confirm cancellation' before preparation starts or 'keep it'.")
    elif cancel:
        lines.append("This order can no longer be cancelled.")
    return _reply("review_cancellation" if ask else "track_order", order,
                  order_context(user_id, selected, ask), {"order_id": selected}, calls,
                  "\n".join(lines))
