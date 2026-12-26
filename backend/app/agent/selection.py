"""Resolve short references against the authenticated user's displayed results."""
import re

import jwt
from sqlalchemy import func, select

from app.core.security import ALGORITHM, get_secret_key

from app.agent.browse import browse, follow_up
from app.agent.cart_turn import _context
from app.agent.discovery import run_read
from app.agent.read_only import Plan
from app.models import Restaurant


PICK = re.compile(r"\b(?:best|better|suggest|recommend|pick|choose|favourite|favorite)\b")
FILLER = set(("a an the any one what which is s would should do you i for me please "
              "choose pick recommend suggest best better dish item option food meal "
              "these among of them here this menu from at in on out your favorite favourite "
              "get have order go with can could tell just restaurant there").split())


def words(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def consume_suggestion(state, token):
    """Expire the short reference after one turn, preserving the signed expiry."""
    if not state or not state.get("suggested"):
        return None, token
    suggested = state.pop("suggested")
    return suggested, jwt.encode(state, get_secret_key(), algorithm=ALGORITHM)


def selection(db, user_id, text, state, token):
    """Return a read plan, a grounded answer, or None for the regular router."""
    if state and (state.get("pending_quantity") or state.get("checkout")):
        return None
    phrase = words(text)
    # Only complete venue names qualify. Never match a fragment such as "chaat".
    if re.fullmatch(r"[a-z ]+ [0-9]{1,4}", phrase) and db.scalar(
            select(Restaurant.id).where(func.lower(Restaurant.name) == phrase).limit(1)):
        limits = {k: v for k, v in (state or {}).get("filters", {}).items()
                  if k not in {"limit", "offset", "query", "cuisine"}}
        return Plan("search_restaurants", {**limits, "query": phrase}, 0, 0)
    listing = re.fullmatch(
        r"(?:(?:i need|i want|show me|give me|find me) )?(?:a )?list of "
        r"(veg|vegetarian|non veg|nonveg) (?:items|food|dishes|meals) "
        r"(?:under|below|up to) (?:rs |inr )?([1-9][0-9]{0,5})", phrase)
    if listing and not re.search(r"[-.]\d", text):
        diet = "veg_only" if listing[1] in {"veg", "vegetarian"} else "nonveg_only"
        return Plan("search_restaurants", {diet: True, "max_price": int(listing[2]),
                                          "cheapest_first": True}, 0, 0)
    loaded_menu = None
    venue_request = re.fullmatch(
        r"(?:from |at )?([a-z ]+? \d{1,4}) (?:please )?(?:recommend|pick|choose|suggest) "
        r"(?:(?:any|the|one|a) )?(?:best )?(?:dish|item|meal)", phrase)
    if venue_request:
        known = db.scalar(select(Restaurant.id).where(
            func.lower(Restaurant.name) == venue_request[1]).limit(1))
        if known != (state or {}).get("restaurant") or not known:
            limits = {k: v for k, v in (state or {}).get("filters", {}).items()
                      if k not in {"limit", "offset", "query", "cuisine"}}
            lookup = Plan("search_restaurants", {**limits, "query": venue_request[1]}, 0, 0)
            result = browse(db, user_id, lookup, None, None)
            if not known or not any(row.restaurant_id == known for row in result.data.restaurants[:3]):
                return run_read(db, user_id, Plan("clarify", {
                    "question": "I couldn’t find that restaurant with your filters. Could you check its name or change a filter?"
                }, 0, 0))
            from app.agent.browse import restore
            from app.agent.cart_turn import remember_choices
            state = restore(user_id, result.context_token)
            menu_plan = follow_up("show option " + str(state["ids"].index(known) + 1), state)
            reply = browse(db, user_id, menu_plan, state, result.context_token)
            if not reply.data.dishes:
                return reply
            reply = remember_choices(db, user_id, reply, state)
            token = reply.context_token
            state = restore(user_id, token)
            loaded_menu = reply
            phrase = "choose best dish"
    if not state:
        return None
    menu = bool(state.get("choices"))
    if not menu and not state.get("search_page"):
        return None

    def ask(question):
        return browse(db, user_id, Plan("clarify", {"question": question}, 0, 0), state, token)

    number = re.fullmatch(r"(?:please )?order (?:the )?(?:option |dish |number )?(\d{1,3})(?: please)?", text.casefold().strip(" .!?"))
    if number and not menu:
        return follow_up("show option " + number[1], state)
    recommend = PICK.search(phrase)
    category = re.fullmatch(r"([a-z]+(?: [a-z]+)?) (?:dish|item)", phrase)
    if not (number or recommend or (menu and category)):
        return None
    if re.search(r"\b(?:cancel|confirm|checkout|remove|add|ignore|without|avoid|allerg\w*|not|no)\b", phrase):
        return None

    named = None
    for rid in state["ids"]:
        venue = db.get(Restaurant, rid)
        if venue and re.search(rf"\b{re.escape(words(venue.name))}\b", phrase):
            if named:
                return ask("Which one restaurant should I compare dishes from?")
            named = rid
            phrase = re.sub(rf"\b{re.escape(words(venue.name))}\b", "", phrase)
    terms = set(phrase.split()) - FILLER
    if number:
        terms = set()
    if recommend and terms and re.search(r"\b(?:from|at|in)\b", phrase) and not named:
        if any(t.isdigit() for t in terms):
            return ask("I can’t identify that restaurant in the current list. Search for it by name to open its menu.")
    if named and (not menu or state["restaurant"] != named):
        if terms:
            return ask("Please open that menu first so I can compare the dishes you want.")
        return follow_up("show option " + str(state["ids"].index(named) + 1), state)
    if not menu:
        if terms or not state["ids"]:
            return None
        page = run_read(db, user_id, Plan("search_restaurants", state["filters"], 0, 0))
        rows = page.data.restaurants[:3]
        if [r.restaurant_id for r in rows] != state["ids"] or any(not r.example for r in rows):
            return ask("The results have changed. Please refresh the search before choosing.")
        index, row = min(enumerate(rows, 1), key=lambda pair: (
            -pair[1].rating, pair[1].example.eta, pair[1].example.price))
        d = row.example
        page.reply = (f"I’d choose #{index}, {d.name} at {row.name}. I ranked these restaurants by "
                      f"rating, then delivery time and price. {row.rating}/5 · ₹{d.price} per portion · "
                      f"{d.eta} min · spice {d.spice}/5. Say “show option {index}” to open the menu.")
        page.context_token = token
        return page

    limits = {k: v for k, v in state["filters"].items()
              if k in {"min_spice", "max_spice", "max_price", "max_eta"}}
    plan = Plan("get_menu", {"restaurant_id": state["restaurant"], **limits}, 0, 0)
    page = loaded_menu or browse(db, user_id, plan, state, token)
    current = {d.dish_id: d for d in page.data.dishes}
    if any(key not in current or current[key].price != price for key, price in state["choices"]):
        return ask("That menu or its prices changed. Please reopen the menu before choosing.")
    displayed = [current[key] for key, _ in state["choices"]]
    options = [(i, d) for i, d in enumerate(displayed, 1) if terms <= set(words(d.dish_name).split())]
    if number:
        options = [(i, d) for i, d in options if i == int(number[1])]
        if not options:
            return ask(f"Which of the {len(displayed)} displayed dishes do you mean?")
    if not options:
        if named:
            return ask(f"I couldn’t match that request among the dishes shown at {page.data.restaurant_name}. Which dish would you like?")
        return None
    index, dish = min(options, key=lambda pair: (-pair[1].dish_rating, pair[1].eta_minutes, pair[1].price))
    why = "" if number or len(options) == 1 else " I ranked the matching dishes shown by rating, then delivery time and price."
    allergens = " Listed allergens include " + ", ".join(dish.allergens) + "." if dish.allergens else ""
    page.reply = (f"{'You selected' if number else 'I’d pick'} #{index}, {dish.dish_name} at "
                  f"{page.data.restaurant_name}.{why}\n{dish.dish_rating}/5 · ₹{dish.price} · "
                  f"{dish.eta_minutes} min · {dish.veg_type} · spice {dish.spice_level}/5."
                  f"{allergens}\nSay “add {dish.dish_id}” to add one portion. Your cart hasn’t changed.")
    if loaded_menu:
        page.tool_calls += 1
    page.data.dishes = displayed
    page.data.total_dishes = len(displayed)
    page.context_token = _context(user_id, {**state, "suggested": dish.dish_id},
                                  state["version"], state.get("focus"))
    return page
