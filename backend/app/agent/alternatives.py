"""Offer a different catalogue item without silently changing a hard constraint."""
import re

from app.agent.discovery import run_read
from app.agent.read_only import Plan


def alternative_request(message, state):
    if not state or not state.get("search_page") or state["ids"] or state.get("checkout"):
        return None
    if not re.fullmatch(r"(?:(?:show|find|suggest)(?: me)? )?(?:other options|alternatives|something else|other dishes)",
                        message.lower().strip(" .!?")):
        return None
    args = state["filters"]
    if not (args.get("query") or args.get("cuisine")):
        return None
    return Plan("search_restaurants", broader(args), 0, 0)


def broader(args):
    result = {k: v for k, v in args.items() if k not in {"query", "cuisine", "limit", "offset"}}

    query = (args.get("query") or "").casefold()
    ingredient = re.search(r"\b(chicken|mutton|paneer|prawn|fish|egg)\b", query)
    if ingredient:
        result["query"] = ingredient[1] + (" biryani" if re.fullmatch(r"\w+ \d+ biryani", query) else "")
    return result


def offer(db, user_id, reply):
    if reply.action != "search_restaurants" or reply.data.total or not reply.arguments.get("query"):
        return
    # Keep explicit vegetarian, price, time, and spice constraints. Profile checks still run.
    args = broader(reply.arguments)
    result = run_read(db, user_id, Plan("search_restaurants", args, 0, 0))
    reply.tool_calls += result.tool_calls
    if not result.data.restaurants:
        reply.reply = (f"No matching dishes in {reply.data.city}, even with a different dish name. "
                       "Would you like to change the budget or delivery time?")
        return
    row = result.data.restaurants[0]
    d = row.example
    if d:
        reply.reply = (f"No exact match in {reply.data.city}. A different option is {d.name} "
                       f"({d.diet}) at {row.name} for ₹{d.price} per portion, about {d.eta} min "
                       f"and spice {d.spice}/5. Want to see other dishes? Say “show alternatives”.")
