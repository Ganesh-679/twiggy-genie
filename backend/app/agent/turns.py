"""Resolve the scope of a request before search, menu and cart routing."""
import re
from app.agent.conversation import question
from app.agent.meal_request import compose, normalize
from app.agent.read_only import Plan

# A reference to a future list cannot authorise a mutation on an older menu.
NEXT = re.compile(
    r"\b(?:show (?:me )?(?:the )?(?:first|second|third|next|best) (?:one|option|dish)|"
    r"which (?:one |dish )?is (?:best|better)|add (?:it|that|the first|first dish)|"
    r"(?:view|show|check) (?:my |the )?cart|confirm (?:my )?order|place (?:my )?order|checkout)\b"
)
WRITE = re.compile(r"\b(?:add|remove|swap|pay|confirm|checkout|cancel|place|buy)\b")
HEAT = re.compile(
    r"(?:(?:na+ku|i want|i need|make it|please) )?"
    r"(konch[ae]m|a little|slightly|medium|very|extra|ekkuva|takkuva) "
    r"(?:spicy|ka+ram|hot)(?: ga)?(?: kavali| kaavali| undali| please)?"
)


def bundled(db, user_id, text):
    """Only the initial read can run. Never pass a shortened request to a write handler."""
    phrase = " ".join(text.casefold().split())
    if re.fullmatch(r"(?:please )?cancel (?:my )?checkout[.!]?", phrase):
        return None
    boundary = NEXT.search(phrase)
    if not boundary or not WRITE.search(phrase):
        return None
    commands = list(WRITE.finditer(phrase))
    if not boundary.start() and len(commands) == 1 and not re.search(
            r"\b(?:and|then|next|after|also)\b|[;\n]", text.casefold()):
        return None
    prefix = phrase[:boundary.start()].strip(" .,!?:;")
    if not prefix and len(commands) < 2:
        return None
    if re.search(r"\b(?:allerg\w*|without|except|avoid|exclude|no|don't|not|under|below|within|only)\b|[₹0-9]",
                 phrase[boundary.end():]):
        return question("Please send the dish and all your filters together first. Your cart and orders haven’t changed.")
    prefix = re.sub(r"^(?:hey|hello|hi)\b(?: (?:bro|buddy|genie|there))?[,! ]*", "", prefix)
    prefix = re.sub(r"\b(?:and then|and|then)$", "", prefix).strip()
    if prefix and not WRITE.search(prefix):
        plan = compose(db, user_id, prefix, None, None, offline=True)
        if isinstance(plan, Plan) and plan.name == "search_restaurants":
            return plan
    if len(commands) > 1 or (prefix and len(phrase.split()) >= 6):
        return question("Let’s take one step at a time. Which dish should I check first? Your cart and orders haven’t changed.")
    return None


def menu_heat(message, state):
    if not state or not state.get("restaurant") or state.get("checkout") or state.get("pending_quantity"):
        return None
    heat = HEAT.fullmatch(normalize(message))
    if not heat:
        return None
    low, high = (2, 3)
    if heat[1] in {"very", "extra", "ekkuva"}:
        low, high = 4, 5
    elif heat[1] == "takkuva":
        low, high = 0, 2
    filters = {**state["filters"], "min_spice": low, "max_spice": high}
    state["filters"] = filters
    args = {k: v for k, v in filters.items() if k in {"max_price", "max_eta", "min_spice", "max_spice"}}
    return Plan("get_menu", {**args, "restaurant_id": state["restaurant"]}, 0, 0)


def widen_menu(message, state):
    """Accept only a pending read-only offer, never a checkout confirmation."""
    if not state.get("heat_retry") or state.get("checkout") or state.get("choices"):
        return None
    if normalize(message) not in {"yes", "yes please", "show other restaurants", "show alternatives"}:
        return None
    args = {k: v for k, v in state["filters"].items() if k not in {"limit", "offset"}}
    return Plan("search_restaurants", args, 0, 0)
