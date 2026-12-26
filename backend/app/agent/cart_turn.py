"""Explicit user commands only. No LLM output enters the write path."""
import re

import jwt
from fastapi import HTTPException
from sqlalchemy import select

from app.agent.browse import AUDIENCE, ORDINALS, TTL, now
from app.agent.discovery import ChatReply, describe
from app.core.security import ALGORITHM, ISSUER, get_secret_key
from app.models import Cart, Dish
from app.schemas.cart import CartView
from app.schemas.mcp_tools import MenuResult
from app.services import cart, restaurant

GROUP = re.compile(r"add ([0-9]+) portions? of (d[0-9]+)")
ADD = re.compile(
    r"add (?:the )?(?:dish )?#?(first|second|third|fourth|fifth|[0-9]{1,2}|d[0-9]+)"
    r"(?: dish| one| item)?(?: to (?:my |the )?cart)?"
)
SET = re.compile(r"make (it|that|d[0-9]+) (one|two|three|four|five|[0-9]{1,3})")
REMOVE = re.compile(r"remove (it|that|d[0-9]+)(?: from (?:my |the )?cart)?")
SWAP = re.compile(r"(?:swap|replace) (?:the )?([a-z]+|d[0-9]+) (?:for|with) something less spicy")
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
TOTAL = {"view cart", "show cart", "show my cart", "my cart", "what's my total",
         "what is my total", "cart total", "total"}


def _version(db, user_id):
    return db.scalar(select(Cart.version).where(Cart.user_id == user_id)) or 0


def _context(user_id, state, version, focus=None):
    issued = now()
    return jwt.encode({
        "ids": [], "filters": {}, "next": 0, "total": 0, **(state or {}),
        "iss": ISSUER, "aud": AUDIENCE, "type": "browse", "sub": str(user_id),
        "iat": issued, "exp": issued + TTL, "focus": focus,
        **({"version": version} if version is not None else {}),
    }, get_secret_key(), algorithm=ALGORITHM)


def remember_choices(db, user_id, reply, state):
    if isinstance(reply.data, MenuResult):
        menu = reply.data
        prior = state if state and menu.restaurant_id in state["ids"] else {}
        filters = dict(prior.get("filters", {}))
        for key in ("max_price", "max_eta", "max_spice", "min_spice"):
            if reply.arguments.get(key) is not None:
                combine = max if key == "min_spice" else min
                value = reply.arguments[key]
                filters[key] = combine(filters.get(key, value), value)
        updated = {
            **prior, "filters": filters, "restaurant": menu.restaurant_id,
            "choices": [[d.dish_id, d.price] for d in menu.dishes[:5]],
        }
        reply.context_token = _context(user_id, updated, _version(db, user_id))
    elif isinstance(reply.data, CartView):
        view = reply.data
        same = state and state.get("version") == view.version
        focus = state.get("focus") if same else None
        if len(view.items) == 1:
            focus = view.items[0].dish_id
        reply.context_token = _context(user_id, state if same else None, view.version, focus)
    return reply


def _reply(action, data, token, args, calls, question=None):
    return ChatReply(action=action, data=data, context_token=token, arguments=args,
                     tool_calls=calls, prompt_tokens=0, completion_tokens=0,
                     reply=question or describe(data))


def _eligible(db, user_id, state, restaurant_id):
    filters = state.get("filters", {})
    options = {k: filters[k] for k in ("max_price", "max_eta", "min_spice", "max_spice")
               if filters.get(k) is not None}
    menu = restaurant.get_menu(db, user_id, restaurant_id, **options)
    return [d for d in menu["dishes"]
            if (not filters.get("veg_only") or d["veg_type"] == "veg")
            and (not filters.get("nonveg_only") or d["veg_type"] == "nonveg")]


def _target(view, ref, focus):
    if ref not in ("it", "that") and ref.isalpha():
        candidates = [i for i in view.items if ref in i.dish_name.casefold().split()]
    else:
        target = focus if ref in ("it", "that") else ref.upper()
        candidates = [i for i in view.items if i.dish_id == target]
    return candidates[0] if len(candidates) == 1 else None


def cart_turn(db, user_id, message, state, token):
    text = " ".join(message.casefold().replace("’", "'").split()).strip(" .!?")
    text = text.removeprefix("please ").removesuffix(" please")
    # Only a signed quantity prompt can turn a bare number into a cart edit.
    if state and state.get("pending_quantity"):
        state = dict(state)
        target = state.pop("pending_quantity")
        if re.fullmatch(r"[0-9]{1,3}", text) or text in NUMBERS:
            text = f"make {target.lower()} {text}"
        token = _context(user_id, state, state["version"], state.get("focus"))
    if text in TOTAL:
        view = cart.view_cart(db, user_id)
        return remember_choices(db, user_id, _reply("view_cart", view, None, {}, 1), state)

    group = GROUP.fullmatch(text)
    if group:
        text = "add " + group[2]
    add, change, remove, swap = [pattern.fullmatch(text) for pattern in (ADD, SET, REMOVE, SWAP)]
    if not any((add, change, remove, swap)):
        return None

    def ask(question, calls=0):
        return _reply("clarify", None, token, {}, calls, question)

    if not state or "version" not in state:
        return ask("Which restaurant menu should I open?" if add else "Can you show your cart first?")
    cart.lock_owner(db, user_id)
    if _version(db, user_id) != state["version"]:
        raise HTTPException(409, "Cart changed. View your cart or reopen the menu first.")

    if add:
        choices = state.get("choices", [])
        word = add[1]
        if word.isdigit() and re.fullmatch(r"add [0-9]+", text):
            return ask("Do you mean a dish number or a quantity? Try 'add dish #2'.")
        if word.startswith("d"):
            choice = next((c for c in choices if c[0] == word.upper()), None)
        else:
            n = int(word) if word.isdigit() else ORDINALS[word]
            choice = choices[n - 1] if 1 <= n <= len(choices) else None
        if not choice:
            return ask("Which dish number or ID from the displayed menu should I add?")
        dish_id, price = choice
        dishes = _eligible(db, user_id, state, state["restaurant"])
        if not any(d["dish_id"] == dish_id and d["price"] == price for d in dishes):
            raise HTTPException(409, "Dish or price changed. Reopen the menu.")
        qty = 1
        if group:
            advice = state.get("advice", {})
            qty = advice.get("portions", 1)
            if qty < 2 or group[1] != str(qty) or price * qty > advice.get("budget", 0):
                return ask("Choose the group size and budget first, then reopen the menu.")
        view = cart.edit_cart(db, user_id, "add", dish_id, qty)
        action, focus, args, calls = "add_to_cart", dish_id, {"dish_id": dish_id, "quantity": qty}, 2
    else:
        current = cart.view_cart(db, user_id)
        ref = (change or remove or swap)[1]
        line = _target(current, ref, state.get("focus"))
        if not line:
            return ask("Which cart item do you mean? Please specify its dish ID.", 1)
        dish_id = line.dish_id
        args = {"dish_id": dish_id}
        calls = 2
        if change:
            qty = int(change[2]) if change[2].isdigit() else NUMBERS[change[2]]
            if not 1 <= qty <= 100:
                token = _context(user_id, {**state, "pending_quantity": dish_id},
                                 current.version, dish_id)
                return ask(f"How many portions of {line.dish_name}? Reply with 1 to 100.", 1)
            view = cart.edit_cart(db, user_id, "set", dish_id, qty)
            args["quantity"] = qty
            action, focus = "set_quantity", dish_id
        elif remove:
            view = cart.edit_cart(db, user_id, "remove", dish_id)
            action, focus = "remove_item", None
        else:
            original = db.get(Dish, dish_id)
            dishes = _eligible(db, user_id, state, line.restaurant_id)
            candidates = [d for d in dishes if d["spice_level"] < original.spice_level
                          and d["price"] <= line.unit_price and d["veg_type"] == original.veg_type
                          and (not original.jain_friendly or d["jain_friendly"])
                          and (ref in ("it", "that") or not ref.isalpha()
                               or ref not in d["dish_name"].casefold().split())]
            if not candidates:
                return ask("No milder match at this price. Would you like to see the menu?", 2)
            best = min(candidates, key=lambda d: (d["spice_level"], d["price"], d["dish_id"]))
            focus = best["dish_id"]
            # Both changes share one transaction. Failure rolls back the entire swap.
            cart.edit_cart(db, user_id, "remove", dish_id)
            view = cart.edit_cart(db, user_id, "add", focus, line.quantity)
            args["replacement_id"] = focus
            action, calls = "swap_item", 4

    context = _context(user_id, state, view.version, focus)
    return _reply(action, view, context, args, calls)
