"""Short-lived browsing context. Never use this token to authorise a write."""
import re
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException

from app.agent.discovery import describe, run_read
from app.agent.read_only import Plan
from app.core.security import ALGORITHM, ISSUER, get_secret_key
from app.schemas.mcp_tools import Matches, MenuResult, Search

AUDIENCE = "twiggy-browse"
TTL = timedelta(minutes=15)
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
POSITION = re.compile(
    r"(?:(?:show|open|view|see)(?: me)? )?(?:the )?(?:menu (?:of|for) (?:the )?)?"
    r"(?:(?:option|restaurant|number) )?#?(first|second|third|fourth|fifth|[0-9]{1,3})"
    r"(?:st|nd|rd|th)?(?: one| restaurant| option)?(?:'s)?(?: menu)?(?: please)?"
)


def now():
    return datetime.now(UTC)


def remember(user_id, reply, advice=None, previous=None):
    if not isinstance(reply.data, Matches):
        return
    page = reply.data
    if advice:
        page.portions = advice["portions"]
    ids = [r.restaurant_id for r in page.restaurants[:3]]
    issued = now()
    reply.context_token = jwt.encode({
        "iss": ISSUER, "aud": AUDIENCE, "sub": str(user_id),
        "iat": issued, "exp": issued + TTL, "type": "browse",
        **({"advice": advice} if advice else {}),
        **({"previous_filters": previous} if previous is not None else {}),
        "dish_query": page.dish_query,
        "search_page": True, "ids": ids, "filters": reply.arguments,
        "next": page.offset + len(ids), "total": page.total,
    }, get_secret_key(), algorithm=ALGORITHM)


def restore(user_id, token):
    if not token:
        return None
    try:
        state = jwt.decode(
            token, get_secret_key(), algorithms=[ALGORITHM], issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["sub", "iat", "exp", "type", "ids", "filters", "next", "total"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(409, "Search expired. Please search again.") from None
    except jwt.InvalidTokenError:
        raise HTTPException(400, "Invalid browsing context") from None
    if state["sub"] != str(user_id) or state["type"] != "browse":
        raise HTTPException(403, "Browsing context unavailable")
    return state


def follow_up(message, state):
    text = " ".join(message.casefold().split()).strip(" .!?")
    budget = re.fullmatch(
        r"(?:(?:ok|okay)[, ]+)?(?:my |change (?:my |the )?)?budget"
        r"(?: is| to)?\s*:?\s*(?:₹|rs\.?|inr)?\s*([1-9][0-9]{0,5})(?: rupees)?", text
    )
    if budget:
        if not state or not state.get("search_page") or "version" in state:
            return Plan("clarify", {"question": "What should I search for with that budget?"}, 0, 0)
        args = {**state["filters"], "max_price": int(budget[1]), "offset": 0}
        return Plan("search_restaurants", args, 0, 0)
    position = POSITION.fullmatch(text)
    more = text in {"more", "show more", "show me more", "next", "next page", "more options"}
    if not position and not more:
        return None
    if not state:
        return Plan("clarify", {"question": "Which food or restaurant should I search for first?"}, 0, 0)
    filters = Search.model_validate(state["filters"])
    if more:
        if state["next"] >= state["total"]:
            return Plan("clarify", {"question": "No more matches. Which filter should I change?"}, 0, 0)
        args = {**state["filters"], "offset": state["next"], "limit": min(3, filters.limit)}
        return Plan("search_restaurants", args, 0, 0)
    word = position.group(1)
    index = int(word) if word.isdigit() else ORDINALS[word]
    if not 1 <= index <= len(state["ids"]):
        return Plan("clarify", {"question": "Which of the listed restaurants do you mean?"}, 0, 0)
    args = filters.model_dump(include={"max_price", "max_eta", "min_spice", "max_spice"},
                              exclude_none=True)
    args["restaurant_id"] = state["ids"][index - 1]
    return Plan("get_menu", args, 0, 0)


def browse(db, user_id, plan, state, token):
    reply = run_read(db, user_id, plan)
    if isinstance(reply.data, Matches):
        previous = None
        if state and state.get("search_page"):
            previous = state["filters"] if state["ids"] else state.get("previous_filters")
        advice = (state or {}).get("advice") if plan.arguments.get("offset") else None
        remember(user_id, reply, advice, previous)
    elif isinstance(reply.data, MenuResult):
        menu = reply.data
        if state and menu.restaurant_id in state["ids"]:
            menu.portions = state.get("advice", {}).get("portions", 1)
            filters = Search.model_validate(state["filters"])
            # A nonvegetarian profile can still request a vegetarian-only search.
            menu.dishes = [
                dish for dish in menu.dishes
                if (not filters.veg_only or dish.veg_type == "veg")
                and (not filters.nonveg_only or dish.veg_type == "nonveg")
                and (filters.max_price is None or dish.price <= filters.max_price)
                and (filters.max_eta is None or dish.eta_minutes <= filters.max_eta)
                and filters.min_spice <= dish.spice_level <= filters.max_spice
            ]
            keyword = (filters.query or "").strip().casefold()
            if keyword and (state.get("dish_query") or
                            (keyword not in menu.restaurant_name.casefold()
                             and keyword not in menu.cuisine.casefold())):
                menu.dishes = [dish for dish in menu.dishes if keyword in dish.dish_name.casefold()]
            if filters.fastest_first:
                menu.dishes.sort(key=lambda dish: (dish.eta_minutes, dish.price))
            elif filters.cheapest_first:
                menu.dishes.sort(key=lambda dish: (dish.price, dish.eta_minutes))
            menu.total_dishes = len(menu.dishes)
            reply.reply = describe(menu)
            reply.context_token = token
    elif plan.name == "clarify":
        reply.context_token = token
    return reply
