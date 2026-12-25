"""Chat checkout uses exact user replies and the existing transactional checkout service."""
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.agent.cart_turn import _context, _reply, _version
from app.agent.discovery import describe
from app.agent.order_turn import order_context
from app.models import OrderConfirmation
from app.schemas.checkout import AskAgain, PlaceRequest
from app.services import cart, checkout

PREVIEW = {"checkout", "check out", "preview order", "preview my order",
           "place order", "place my order", "order now"}
DECLINE = {"no", "no thanks", "stop", "cancel", "cancel checkout", "do not place the order"}
APPROVE = "confirm order"
OVER = "confirm over budget"
AGAIN = "confirm again"


def _instruction(pending):
    if pending.get("extra"):
        return AGAIN
    return OVER if pending["over"] else APPROVE


def checkout_turn(db, user_id, message, state, token):
    text = " ".join(message.casefold().split()).rstrip(".!")
    pending = (state or {}).get("checkout")
    if text in PREVIEW:
        cart.lock_owner(db, user_id)
        if state and "version" in state and _version(db, user_id) != state["version"]:
            raise HTTPException(409, "Cart changed. View your cart first.")
        quote = checkout.preview_order(db, user_id)
        view = quote.cart
        pending = {"id": str(quote.confirmation_id), "over": view.over_budget}
        focus = view.items[0].dish_id if len(view.items) == 1 else None
        context = _context(user_id, {"checkout": pending}, view.version, focus)
        address = quote.delivery_address
        summary = (f"{describe(view)}\nDeliver to {address.address_line}, {address.city}. "
                   f"ETA {quote.eta_minutes} min.\n")
        if view.requires_extra_confirmation:
            summary += "Totals above INR 2000 require a second confirmation.\n"
        summary += f"Reply '{_instruction(pending)}' within 5 minutes or 'cancel checkout'."
        return _reply("preview_order", quote, context, {}, 1, summary)

    if pending and text in DECLINE:
        cart.lock_owner(db, user_id)
        record = db.scalar(select(OrderConfirmation).where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.id == UUID(pending["id"]),
        ).with_for_update())
        if not record or record.used:
            raise HTTPException(409, "This preview is no longer active. Check order history.")
        record.expires_at = checkout.now_utc()
        return _reply("decline_checkout", None, None, {}, 0,
                      "Checkout stopped. Your cart is unchanged.")

    if not pending:
        if text in {APPROVE, OVER, AGAIN, "yes", "confirm"}:
            return _reply("clarify", None, token, {}, 0, "Please preview your order first.")
        return None

    required = _instruction(pending)
    if text != required:
        if text.startswith(("confirm", "yes", "ok", "sure", "go ahead", "place order")):
            return _reply("clarify", None, token, {}, 0,
                          f"No order placed. Reply '{required}' or 'cancel checkout'.")
        return None

    result = checkout.place_order(db, user_id, PlaceRequest(
        confirmation_id=pending["id"], confirmed=True,
        accept_over_budget=pending["over"], extra_confirmation_id=pending.get("extra"),
    ))
    if isinstance(result, AskAgain):
        updated = {**pending, "extra": str(result.extra_confirmation_id)}
        context = _context(user_id, {"checkout": updated}, state["version"], state.get("focus"))
        return _reply("confirm_again", result, context, {}, 1,
                      f"{result.message} Reply '{AGAIN}' or 'cancel checkout'.")
    return _reply("place_order", result, order_context(user_id, result.order_id), {}, 1,
                  f"Order {result.order_id} placed for INR {result.total_amount}. "
                  f"ETA {result.eta_minutes} min.")
