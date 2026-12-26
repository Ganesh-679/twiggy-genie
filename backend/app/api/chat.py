import os
import re
from functools import partial

from app.agent.meal_request import compose
from app.agent.personal import personal_pick
from app.agent.turns import bundled, menu_heat, widen_menu
from app.agent.alternatives import alternative_request, offer
from app.agent.refinement import refinement
from app.agent.selection import selection, consume_suggestion
from app.agent.advisor import Advice, advise, local_advice

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.agent.browse import browse, follow_up, restore, remember
from app.agent.concierge import (
    GUIDES, comparison, compare_menu, familiar_request, preferences, unknown_topic,
)
from app.agent.conversation import (
    available_plan, catalogue_plan, change_limits, previous_search, small_talk,
)
from app.agent.discovery import ChatReply
from app.agent.meal_language import (
    compare_shown, comparison_request, describe_matches, meal_turn,
)
from app.agent.search_dialogue import direct_search, explain_filter, validate_diet
from app.agent.search_terms import constrained_meal, ground_search, missing_match
from app.agent.checkout_turn import checkout_turn
from app.agent.order_turn import order_turn
from app.agent.cart_turn import cart_turn, remember_choices
from app.agent.read_only import DEFAULT_MODEL, Plan, PlanningError, ProviderLimit, plan_read
from app.core.dependencies import get_current_user
from app.core.rate_limit import RateLimiter
from app.database.session import get_db
from app.models import User, UserProfile

router = APIRouter(tags=["Genie"])
chat_limit = RateLimiter()
chat_limit.limits = {"/api/chat": 30}


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    context_token: str | None = Field(None, min_length=1, max_length=8192)
    message: str = Field(min_length=1, max_length=2000)


NAMED_MEAL = re.compile(
    r"(?:find|show|get|suggest)(?: me)? (?:the )?(?P<first>fastest |quickest )?"
    r"(?P<dish>(?:(?:chicken|paneer|veg|mutton|egg|vegetable|masala|dum) ){0,2}"
    r"(?:biriy?ani|biryani|fried rice|noodles|dosa|idli|chaat))"
    r"(?P<speed> (?:which |that )?(?:comes |arrives )?(?:more )?(?:fastest|faster|quickest))?"
    r"(?: and)? (?:under|within|up to|(?:my )?budget(?: is)?)\s*:?\s*"
    r"(?:₹|rs\.?|inr)?\s*(?P<price>[1-9][0-9]{0,5})(?: rupees)?"
)


def local_meal_plan(db, user_id, message):
    """Only handle fully recognised, read-only meal searches with numeric limits."""
    text = " ".join(message.casefold().split()).strip(" .!?")
    if not any(ch.isdigit() for ch in text):
        return None
    if set(text.replace(",", " ").split()) & {"order", "bring"}:
        return None
    match = NAMED_MEAL.fullmatch(text)
    if match:
        dish = re.sub(r"\bbiriy?ani\b", "biryani", match["dish"])
        args = {"query": dish, "max_price": int(match["price"])}
        if match["first"] or match["speed"]:
            args["fastest_first"] = True
        if dish.startswith(("veg ", "vegetable ")):
            args["veg_only"] = True
        return ground_search(db, user_id, text, Plan("search_restaurants", args, 0, 0))
    constraints = constrained_meal(text, db.get(UserProfile, user_id))
    if isinstance(constraints, str):
        return Plan("clarify", {"question": constraints}, 0, 0)
    if constraints is None:
        return None
    return Plan("search_restaurants", constraints, 0, 0)


@router.post("/api/chat")
def chat(body: ChatRequest, request: Request, response: Response,
         user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ChatReply:
    chat_limit.check(request.client.host if request.client else "unknown", "/api/chat")
    response.headers["Cache-Control"] = "no-store"
    user_id = user.id
    # End the authentication read transaction before waiting for the provider.
    db.rollback()
    state = restore(user_id, body.context_token)
    try:
        suggested, body.context_token = consume_suggestion(state, body.context_token)
        picked = personal_pick(db, user_id, body.message, state, body.context_token, suggested)
        if picked is not None:
            return picked
        # A signed, focused cart edit takes precedence over a previous group search.
        if (state and state.get("focus") and not state.get("checkout") and
                re.fullmatch(r"make (?:it|that|d[0-9]+) (?:[0-9]{1,3}|one|two|three|four|five)",
                             familiar_request(body.message).casefold())):
            edit = cart_turn(db, user_id, familiar_request(body.message), state, body.context_token)
            if edit is not None:
                db.commit()
                return edit
        lookup_state = dict(state or {})
        alternative = alternative_request(body.message, state)
        batch = bundled(db, user_id, body.message)
        if batch and batch.name == "clarify":
            return browse(db, user_id, batch, state, body.context_token)
        heat = menu_heat(body.message, lookup_state)
        if heat:
            state = lookup_state
        wider = widen_menu(body.message, lookup_state)
        selected = batch or heat or wider or alternative
        if selected is None and lookup_state.get("advice"):
            selected = compose(db, user_id, body.message, state, body.context_token)
        if selected is None:
            selected = refinement(db, user_id, body.message, lookup_state)
        named_lookup = lookup_state.pop("venue_lookup", False)
        if named_lookup:
            state = lookup_state
        if selected is None:
            selected = selection(db, user_id, body.message, state, body.context_token)
        if isinstance(selected, ChatReply):
            return selected
        command = "" if batch or heat or wider else familiar_request(body.message)
        if suggested and re.fullmatch(
                r"(?:please )?add (?:it|that|that one)(?: to my cart)?[.!]?", body.message.strip().lower()):
            size = state.get("advice", {}).get("portions", 1)
            if size > 1:
                return ChatReply(action="clarify", arguments={}, context_token=body.context_token,
                                 data=None, prompt_tokens=0, completion_tokens=0,
                                 tool_calls=0, reply=f"One portion or {size}? Say “add {suggested}” "
                                 f"for one or “add {size} portions of {suggested}” for the group.")
            command = "add " + suggested
        if (state or {}).get("explained") and command == "yes":
            command = "yes please"
        turn = order_turn(db, user_id, command, state, body.context_token)
        if turn is None:
            turn = checkout_turn(db, user_id, command, state, body.context_token)
        if turn is None:
            if state and "checkout" in state:
                state.pop("checkout")
            turn = cart_turn(db, user_id, command, state, body.context_token)
        if turn is not None:
            db.commit()
            return turn
        filters = previous_search(state)
        metric = comparison(body.message)
        if metric and state and state.get("choices"):
            return compare_menu(db, user_id, metric, state, body.context_token)
        plan = selected or follow_up(body.message, state) or small_talk(body.message, state)
        basic = " ".join(body.message.lower().split()).strip(" .!?")
        explained = (state or {}).get("explained", [])
        if explained and basic in {"yes", "yes please", "show me", "show options", "show me options"}:
            if len(explained) == 1:
                plan = Plan("search_restaurants", {"query": explained[0]}, 0, 0)
            else:
                plan = Plan("clarify", {"question": f"Which should I look up, {explained[0]} or {explained[1]}?"}, 0, 0)
        if plan is None:
            preference = comparison_request(body.message, state)
            if preference:
                plan = Plan("compare_shown", {"metric": preference}, 0, 0)
        if plan is None:
            plan = compose(db, user_id, body.message, state, body.context_token)
            if isinstance(plan, ChatReply):
                return plan
        if plan is None or (state and state.get("advice") and plan.name == "search_restaurants" and "budget" in basic):
            request_advice = local_advice(db, body.message, state)
            if request_advice:
                return advise(db, user_id, state, body.context_token, body.message, request_advice)
        if plan is None:
            plan = meal_turn(db, user_id, body.message, state)
        if plan is None:
            plan = direct_search(db, user_id, body.message, state)
        if plan is None:
            plan = change_limits(body.message, filters)
        if plan is None:
            info = preferences(db, user_id, body.message, state)
            if info:
                plan = Plan("clarify", {"question": info}, 0, 0)
        if plan is None and metric and not filters:
            plan = Plan("clarify", {"question": "Which restaurant’s menu should we compare?"}, 0, 0)
        if plan is None and metric == "fastest" and filters:
            plan = Plan("search_restaurants", {**filters, "fastest_first": True}, 0, 0)
        if plan is None:
            plan = local_meal_plan(db, user_id, body.message)
        if plan is None:
            # Release any profile read before making the network request.
            db.rollback()
            key = os.getenv("GROQ_API_KEY")
            try:
                if not key:
                    raise PlanningError("Chat provider is not configured")
                model = os.getenv("GROQ_MODEL") or DEFAULT_MODEL
                # Only the signed recommendation summary is sent. No address, token or raw history.
                summary = dict((state or {}).get("advice", {}))
                if (state or {}).get("choices"):
                    summary["menu_count"] = len(state["choices"])
                planner = partial(plan_read, advice_context=summary)
                plan = available_plan(planner, body.message, key, model, filters)
            except PlanningError as failure:
                response.headers["X-Twiggy-Planner"] = "catalogue"
                # Reuse the same constraint parser in limited mode. Only read plans qualify.
                fallback = None
                if (not state and len(basic.split()) >= 3 and
                        not re.search(r"\b(?:confirm|checkout|cancel|remove|pay|add|swap)\b", basic)):
                    draft = Plan("clarify", {"question": "Which dish or cuisine would you like?"}, 0, 0)
                    local = ground_search(db, user_id, body.message, draft)
                    if local != draft:
                        fallback = local
                if fallback is None:
                    fallback = compose(db, user_id, body.message, state, body.context_token, offline=True)
                if isinstance(fallback, ChatReply):
                    return fallback
                offline_advice = None if fallback else local_advice(db, body.message, state, fallback=True)
                if offline_advice:
                    return advise(db, user_id, state, body.context_token, body.message, offline_advice)
                plan = fallback or (meal_turn(db, user_id, body.message, state, offline=True)
                        or catalogue_plan(db, user_id, body.message, filters))
                if plan is None and unknown_topic(body.message):
                    plan = Plan("clarify", {"question": GUIDES["scope"]}, 0, 0)
                if (plan is None and isinstance(failure, ProviderLimit) and
                        (state or len(body.message.split()) >= 3)):
                    # No tool was executed. Never retry a cart or checkout message.
                    if failure.delay:
                        response.headers["Retry-After"] = str(failure.delay)
                    plan = Plan("clarify", {"question": (
                        "I’m using catalogue search right now. I didn’t change your cart or order. "
                        "What dish, budget or delivery time should I look for?"
                    )}, 0, 0)
                if plan is None:
                    if not key:
                        plan = Plan("clarify", {"question": (
                            "I’m using the local menu. Which dish, budget or delivery time should I check?"
                        )}, 0, 0)
                    else:
                        raise
            else:
                if plan.name == "get_menu":
                    rid = plan.arguments.get("restaurant_id", "")
                    if rid not in (state or {}).get("ids", []) and not re.search(
                            rf"\b{re.escape(rid)}\b", body.message, re.I):
                        plan = Plan("clarify", {"question": "Which restaurant from the list should I open?"},
                                    plan.prompt_tokens, plan.completion_tokens)
                if plan.name == "menu_comparison":
                    if not (state or {}).get("choices"):
                        return browse(db, user_id, Plan("clarify", {"question": "Which menu should we open?"},
                                      plan.prompt_tokens, plan.completion_tokens), state, body.context_token)
                    match = compare_menu(db, user_id, plan.arguments["metric"], state, body.context_token)
                    match.prompt_tokens, match.completion_tokens = plan.prompt_tokens, plan.completion_tokens
                    return match
                if plan.name == "meal_advice":
                    return advise(db, user_id, state, body.context_token, body.message,
                                  Advice.model_validate(plan.arguments, strict=True),
                                  (plan.prompt_tokens, plan.completion_tokens))
                plan = ground_search(db, user_id, body.message, plan)
        if plan.name == "compare_shown" and filters:
            if state.get("ids"):
                return compare_shown(db, user_id, state, body.context_token, plan)
            plan = Plan("clarify", {"question": "I need matching dishes to compare. Which filter can we change?"}, 0, 0)
        plan = validate_diet(db, user_id, plan)
        reply = browse(db, user_id, plan, state, body.context_token)
        if named_lookup:
            reply.tool_calls += 1
        if reply.action == "get_menu" and reply.data.dishes:
            lines = [f"Here’s what matches at {reply.data.restaurant_name}."]
            for number, dish in enumerate(reply.data.dishes[:5], 1):
                lines.append(f"{number}. {dish.dish_name} ({dish.dish_id}) — ₹{dish.price} · "
                             f"{dish.eta_minutes} min · {dish.veg_type} · spice {dish.spice_level}/5")
                if dish.allergens:
                    lines.append("Listed allergens: " + ", ".join(dish.allergens))
            lines.append("Say “add first dish” or ask me to compare options.")
            reply.reply = "\n".join(lines)
        if state and reply.action == "get_menu":
            state.pop("heat_retry", None)
        if heat and not reply.data.dishes:
            state["heat_retry"] = True
            if (state["filters"].get("query") or "").casefold() == reply.data.restaurant_name.casefold():
                state["filters"].pop("query", None)
            reply.reply = (f"No dishes at {reply.data.restaurant_name} match all your filters. "
                           "Would you like to see other restaurants with the same spice level?")
        reply = missing_match(reply, db, user_id)
        offer(db, user_id, reply)
        explain_filter(reply, state)
        describe_matches(reply)
        if alternative and state.get("advice") and reply.action == "search_restaurants":
            remember(user_id, reply, state["advice"], state.get("previous_filters"))
        if reply.action in {"search_restaurants", "get_menu"}:
            active = reply.arguments if reply.action == "search_restaurants" else (state or {}).get("filters", {})
            if (active.get("min_spice"), active.get("max_spice")) == (2, 3):
                label = "Medium spice (2–3/5)"
                if active.get("fastest_first"):
                    label += " · fastest first"
                reply.reply = label + "\n" + reply.reply
            if (reply.action == "search_restaurants" and state
                    and (state.get("ids") or "previous_filters" in state)
                    and not reply.data.restaurants):
                reply.reply += ' Say “show previous options” to go back.'
        if batch:
            reply.reply = "I ran the search only. Choose a dish before adding it. Your cart hasn’t changed.\n" + reply.reply
        return remember_choices(db, user_id, reply, state)
    except ProviderLimit as exc:
        headers = {"X-Twiggy-Limit": "provider", "Cache-Control": "no-store"}
        if exc.delay:
            headers["Retry-After"] = str(exc.delay)
        raise HTTPException(429, str(exc), headers=headers) from None
    except PlanningError as exc:
        raise HTTPException(502, str(exc)) from None
    except ValidationError:
        raise HTTPException(502, "Invalid tool response") from None
    except LookupError:
        raise HTTPException(404, "Restaurant not found") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
