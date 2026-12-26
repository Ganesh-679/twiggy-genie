"""Read-only selection and filter changes before open-ended planning."""
import re

from sqlalchemy import func, select

from app.agent.browse import follow_up
from app.agent.discovery import run_read
from app.agent.conversation import question
from app.agent.meal_language import PRICE, TIME
from app.agent.read_only import Plan
from app.models import Restaurant

BACK = re.compile(
    r"(?:(?:ok|okay|please) )?(?:(?:show|go|bring|take)(?: me)? )?"
    r"(?:back(?: to)?|(?:the )?(?:previous|earlier|last) (?:options?|list|results?|restaurants?))"
    r"(?: (?:the )?(?:previous )?(?:options?|list|results?))?(?: please)?"
)
VENUE = re.compile(
    r"(?:(?:please|okay|ok) )?(?:(view|open|show|see)(?: me)? )?"
    r"(?:(?:the )?menu (?:for|of|at) )?([a-z][a-z ]{1,75} \d{1,4})"
    r"(?: (restaurant|menu))?(?: please)?"
)
FAST = re.compile(r"\b(?:as soon as possible|as fast as possible|asap|fastest|quickest|fast|quick)\b")
MEDIUM = re.compile(r"\b(?:medium|moderate)(?: spicy| spice(?: level)?)?\b")
FILL = set(("please i want need a an me for dish dishes food meal meals price budget should "
            "be with the and delivery deliver time spice level is it to my make keep just only "
            "find show give get something options in okay ok can you").split())


def normalize(s):
    return " ".join(s.casefold().replace(",", " ").split()).strip(" .!?")


def refinement(db, user_id, text, state):
    s = normalize(text)
    if state is None:
        state = {}
    if state.get("checkout") or state.get("pending_quantity"):
        return None
    filters = state.get("filters", {})
    limits = {k: v for k, v in filters.items() if k not in {"limit", "offset"}}
    if BACK.fullmatch(s) or s in {"show", "yes see", "show me", "show options"} and state.get("search_page"):
        if state.get("venue_parent") is not None:
            prior = state["venue_parent"]
        elif state.get("choices") or (state.get("ids") and s in {"show", "show options", "show me"}):
            prior = filters
        else:
            prior = state.get("previous_filters")
            if prior is None and state.get("ids"):
                prior = filters
        if prior is None:
            return question("There isn’t an earlier list in this chat. What would you like me to find?")
        return Plan("search_restaurants", dict(prior), 0, 0)

    match = VENUE.fullmatch(s)
    if match and not PRICE.search(s) and (match[1] or match[3] or s.startswith("menu ") or "biriyani" in s):
        name = re.sub(r"\bbiriyani\b", "biryani", match[2])
        venue = db.scalar(select(Restaurant).where(func.lower(Restaurant.name) == name).limit(1))
        if venue and venue.id in state.get("ids", []):
            return follow_up("show option " + str(state["ids"].index(venue.id) + 1), state)
        if venue:
            # A different delivery address may put this restaurant outside the visible three.
            # Verify eligibility using the same catalogue filters before opening a named venue.
            lookup = {**limits, "query": name}
            page = run_read(db, user_id, Plan("search_restaurants", lookup, 0, 0))
            if any(r.restaurant_id == venue.id for r in page.data.restaurants):
                parent = filters if state.get("ids") else state.get("previous_filters")
                state.clear()
                state.update(ids=[venue.id], filters=lookup, search_page=True,
                             total=1, next=1, venue_parent=parent, venue_lookup=True)
                return follow_up("show option 1", state)
            return question("That restaurant has no eligible dishes with your filters. "
                            "Try another restaurant or say “show previous options”.")
        if match[3]:
            return Plan("search_restaurants", {**limits, "query": name}, 0, 0)

    if re.search(r"\b(?:morning|breakfast)\b", s) and set(s.split()) <= set(
            "i am hungry starving very really and need want a dish which can feed me morning "
            "this for breakfast food something to eat suggest please filling in the some".split()):
        return question("For breakfast, would you prefer something light like idli or a filling dosa? "
                        "You can also give me a budget, spice level and delivery preference.")

    if not MEDIUM.search(s) or re.search(r"[-.]\d", s):
        return None
    times = TIME.findall(s)
    remainder = TIME.sub(" ", s)
    prices = PRICE.findall(remainder)
    remainder = PRICE.sub(" ", remainder)
    remainder = MEDIUM.sub(" ", FAST.sub(" ", remainder))
    remainder = re.sub(r"\bnon[ -]?veg(?:etarian)?\b", "nonveg", remainder)
    words = set(remainder.split()) - FILL
    if words - {"veg", "vegetarian", "nonveg"} or len(prices) > 1 or len(times) > 1:
        return None
    if "nonveg" in words and words & {"veg", "vegetarian"}:
        return question("Should I look for vegetarian or non-veg dishes?")
    if words:
        limits.pop("veg_only", None)
        limits.pop("nonveg_only", None)
        limits["nonveg_only" if "nonveg" in words else "veg_only"] = True
    if prices:
        price = int(prices[0]) - int(bool(re.search(r"\b(?:below|less than)\b", TIME.sub(" ", s))))
        if price < 1:
            return question("What budget should I use? I need at least ₹1 per dish.")
        limits["max_price"] = price
    if times:
        if not int(times[0]):
            return question("How many minutes can you wait for delivery?")
        limits["max_eta"] = int(times[0])
    if FAST.search(s):
        limits.pop("cheapest_first", None)
        limits["fastest_first"] = True
    return Plan("search_restaurants", {**limits, "min_spice": 2, "max_spice": 3}, 0, 0)
