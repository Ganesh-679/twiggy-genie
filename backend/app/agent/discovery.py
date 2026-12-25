"""Execute one verified read using the same services as MCP."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.read_only import Plan, PlanningError, Question
from app.schemas.cart import CartView
from app.schemas.checkout import AskAgain, Preview, Receipt
from app.schemas.mcp_tools import Empty, Matches, Menu, MenuResult, Search
from app.schemas.tracking import OrderDetails, OrderSummary
from app.services import cart, restaurant


class ChatReply(BaseModel):
    context_token: str | None = None
    reply: str
    action: Literal["search_restaurants", "get_menu", "view_cart", "clarify",
                    "add_to_cart", "set_quantity", "remove_item", "swap_item",
                    "preview_order", "confirm_again", "decline_checkout", "place_order",
                    "track_order", "order_history", "review_cancellation", "keep_order", "cancel_order"]
    arguments: dict
    data: Matches | MenuResult | CartView | Preview | AskAgain | Receipt | OrderDetails | list[OrderSummary] | None
    tool_calls: int
    prompt_tokens: int | None
    completion_tokens: int | None


def describe(data):
    if isinstance(data, Matches):
        if not data.restaurants:
            if data.total:
                return "No more matches on this page. Try an earlier page."
            return f"No matching restaurants in {data.city}. Would you like to change a filter?"
        lines = [f"Found {data.total} matching restaurants in {data.city}."]
        for index, row in enumerate(data.restaurants[:3], 1):
            lines.append(f"{index}. {row.name} ({row.restaurant_id}) — from INR {row.minimum_price}, "
                         f"fastest delivery {row.fastest_eta} min.")
        return "\n".join(lines)
    if isinstance(data, MenuResult):
        if not data.dishes:
            return f"No dishes match your filters at {data.restaurant_name}."
        lines = [f"Here are some options at {data.restaurant_name}."]
        for index, dish in enumerate(data.dishes[:5], 1):
            lines.append(f"{index}. {dish.dish_name} ({dish.dish_id}) — INR {dish.price}, "
                         f"{dish.eta_minutes} min.")
        return "\n".join(lines)
    if not data.items:
        return "Your cart is empty."
    lines = [f"{i.quantity} x {i.dish_name} ({i.dish_id}) — INR {i.subtotal}"
             + (f" ({i.blocked_reason})" if i.blocked_reason else "") for i in data.items]
    lines.append(f"Total INR {data.total_amount}.")
    if data.over_budget:
        lines.append(f"This exceeds your INR {data.budget} budget.")
    return "\n".join(lines)


def run_read(db: Session, user_id: UUID, plan: Plan) -> ChatReply:
    # Explicit branches prevent dispatch to a mutating tool even with a forged plan.
    args = plan.arguments
    if plan.name == "search_restaurants":
        filters = Search.model_validate(args, strict=True)
        data = Matches.model_validate(
            restaurant.search_restaurants(db, user_id, **filters.model_dump())
        )
    elif plan.name == "get_menu":
        filters = Menu.model_validate(args, strict=True)
        data = MenuResult.model_validate(restaurant.get_menu(db, user_id, **filters.model_dump()))
    elif plan.name == "view_cart":
        Empty.model_validate(args)
        data = cart.view_cart(db, user_id)
    elif plan.name == "clarify":
        data = None
        question = Question.model_validate(args, strict=True).question
    else:
        raise PlanningError("Unsupported read action.")
    return ChatReply(
        reply=describe(data) if data is not None else question,
        action=plan.name, arguments=args, data=data, tool_calls=int(data is not None),
        prompt_tokens=plan.prompt_tokens, completion_tokens=plan.completion_tokens,
    )
