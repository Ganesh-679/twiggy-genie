"""Read-only conversation support. No model or catalogue text can authorise a write."""
import re
from math import ceil
from time import monotonic

from sqlalchemy import select

from app.agent.concierge import guidance, topic
from app.agent.read_only import Plan, ProviderLimit
from app.agent.search_terms import PRICE, TIME, ground_search
from app.models import Dish, Restaurant

# Only store cooldowns for configured models, never user content or credentials.
_paused_until = {}


def available_plan(planner, message, key, model, filters):
    remaining = _paused_until.get(model, 0) - monotonic()
    if remaining > 0:
        raise ProviderLimit(ceil(remaining))
    try:
        return planner(message, api_key=key, model=model, filters=filters)
    except ProviderLimit as exc:
        if exc.delay:
            _paused_until[model] = monotonic() + exc.delay
        raise


def question(text):
    return Plan("clarify", {"question": text}, 0, 0)


def small_talk(message, state=None):
    key = topic(message)
    if key == "greeting" and not state and message.casefold().strip().startswith("hey"):
        return question("Hey! Shall we find a meal or check an order? You can give me a dish or a price range.")
    return question(guidance(key, state)) if key else None


def previous_search(state):
    if not state or not state.get("search_page") or "version" in state:
        return {}
    return {k: v for k, v in state["filters"].items() if k not in {"offset", "limit"}}


def change_limits(message, filters):
    """Apply an explicit follow-up to the last search without losing other constraints."""
    if not filters:
        return None
    text = " ".join(message.casefold().split()).strip(" .!?")
    text = re.sub(r"^(?:ok(?:ay)?[, ]+|actually[, ]+|(?:can|could) you )", "", text)
    text = re.sub(r"^(?:make (?:it|that)|keep it|show me those|same but|try|how about) ", "", text)
    text = re.sub(r" (?:instead|please|then)$", "", text)
    eta = TIME.fullmatch(text)
    if eta and int(eta[1]):
        return refine(filters, {"max_eta": int(eta[1])})
    cost = PRICE.fullmatch(text) or re.fullmatch(
        r"(?:(?:increase|raise|change|reduce|lower|set) (?:my |the )?budget to |₹)\s*"
        r"(?:₹|rs[.]?|inr)?\s*([1-9][0-9]{0,5})", text)
    if cost and int(cost[1]):
        return refine(filters, {"max_price": int(cost[1])})
    return None


def refine(filters, changes):
    args = {**filters, **changes}
    if filters.get("veg_only"):
        args["veg_only"] = True
    if filters.get("nonveg_only"):
        args["nonveg_only"] = True
    if args.get("min_spice", 0) > args.get("max_spice", 5):
        return question("Your spice limits conflict. Would you prefer mild or spicy food?")
    return Plan("search_restaurants", args, 0, 0)


# Unrecognised words must survive parsing. Avoid silently losing exclusions,
# compound requests, dish names or qualifiers when the model is unavailable.
FILLER = set("""
hi hey hello genie bro i im i'm am we are craving fancy hungry really very want love
looking feel having like to some something a an any for me us can could you would please find
suggest show recommend get give options available there is do have got nearby
around here food meal meals lunch dinner breakfast snacks snack dishes dish
with and which that arrives delivered delivery only in
instead same those ones them make it just now ok okay also how about my budget
""".split())
META = {"veg", "vegetarian", "mild", "spicy", "fastest", "quickest", "faster"}


def catalogue_plan(db, user_id, message, filters):
    """Conservative retrieval using actual catalogue names, never descriptions."""
    text = " ".join(message.casefold().replace("’", "'").split()).strip(" .!?")
    text = re.sub(r"\bbiriy?ani\b", "biryani", text)
    if re.search(r"\b(allerg\w*|without|avoid|exclude|free)\b", text):
        return question("I couldn't verify that restriction in limited mode. "
                        "Please check your saved allergies in Profile before choosing a dish.")
    if re.search(r"\b(no|not|without|avoid|except|allerg\w*|free|exclude|or|less spicy|"
                 r"order|cancel|remove|add|checkout|confirm|pay|swap|replace)\b", text):
        return None
    times = TIME.findall(text)
    rest = TIME.sub(" ", text)
    prices = PRICE.findall(rest)
    rest = PRICE.sub(" ", rest)
    if re.search(r"[^a-z\s,']", rest):
        return None
    words = re.findall("[a-z']+", rest)
    terms = set(words)
    changes = {}
    if times:
        changes["max_eta"] = min(map(int, times))
    if prices:
        changes["max_price"] = min(map(int, prices))
    if 0 in changes.values():
        return None
    if terms & {"veg", "vegetarian"}:
        changes["veg_only"] = True
    if terms & {"fastest", "quickest", "faster"}:
        changes["fastest_first"] = True
    if "mild" in terms:
        changes["max_spice"] = 2
    if "spicy" in terms:
        changes["min_spice"] = 3
    names = [word for word in words if word not in FILLER | META]
    if not names and filters and changes and not terms & {"lunch", "dinner", "breakfast", "meal"}:
        return refine(filters, changes)
    if not names and not terms & {"hungry", "breakfast", "lunch", "dinner", "snacks",
                                  "vegetarian", "veg", "spicy", "mild"}:
        return None
    if names:
        if len(names) > 6:
            return None
        # Test literal phrases against the full dataset, allowing simple plurals.
        phrase = " ".join(names)
        variants = [phrase]
        if phrase.endswith("s") and len(names[-1]) > 3:
            variants.append(phrase[:-1])
        for candidate in variants:
            if len(candidate) < 3 or len(candidate) > 100:
                continue
            columns = (Dish.name, Restaurant.cuisine, Restaurant.name)
            if any(db.scalar(select(col).where(col.icontains(candidate, autoescape=True))
                             .limit(1)) for col in columns):
                changes["query"] = candidate
                break
        else:
            return None
    plan = refine({}, changes)
    if plan.name == "clarify":
        return plan
    return ground_search(db, user_id, message, plan)
