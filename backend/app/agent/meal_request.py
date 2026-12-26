"""Compose read-only search changes. Unknown qualifiers go to the existing planner."""
import re
import unicodedata

from app.agent.advisor import Advice, GROUP, NUMBERS, RESTRICT, STOP, advise
from app.agent.concierge import GUIDES
from app.agent.conversation import question
from app.agent.meal_language import PRICE, TIME, WORDS, SPEED, catalogue_name
from app.agent.read_only import Plan
from app.agent.search_terms import CONFLICTS
from app.models import UserProfile

# These rewrites express individual concepts, never a complete task or a catalogue result.
PHRASES = (
    (r"(?:a )?(?:plate|bowl|serving) of", "some"),
    (r"non[ -]?veg(?:etarian)?", "nonveg"),
    (r"biri?yani+", "biryani"),
    (r"half an hour", "30 minutes"),
    (r"as soon as possible|in a rush|in a hurry|jaldi se|twaraga|thondaraga|ventane", "asap"),
    (r"nothing too spicy|(?:can.t|cannot) (?:handle|take) (?:the )?(?:heat|spice)|"
     r"less spicy|low spice|lightly spiced|kam mirch|(?:konchem )?takkuva (?:karam|kaaram)", "mild"),
    (r"with a kick|extra hot|lots of heat|zyada mirch|ekkuva kaaram", "spicy"),
    (r"moderate|medium spicy|medium heat", "medium"),
    (r"low cost|budget friendly|inexpensive|pocket friendly|sasta|chavaka", "cheap"),
    (r"(?:cap|set|change|raise|make|bump|increase|lower|reduce) (?:that|it|the budget|my budget)"
     r"(?: to| at)?(?= (?:₹|rs)?\d+(?!\d| ?min))", "under"),
    (r"(\d+) (?:ke andar|tak|lopu)", r"under \1"),
    (r"(\d+) (?:nimishallo|nimishalu|minutes? mein|min mein)", r"\1 minutes"),
    (r"(\d+) (?:per person|each|per head)", r"₹\1 each"),
    (r"(\d+) (?:in )?total", r"₹\1 total"),
    (r"swap (?:that|it) for", "instead"),
)
NOISE = WORDS | set("""
the spice a plate places place great near here nearby thinking around us do tonight gotta
my train leaves class starts soon office break looking lunch time there feed total
each family friends kuch dikhao dikhana milega milegi kya hai bhaiya mujhe chahiye
chahie chupinchu chupinchandi kaavali kavali naaku naku kosam unda please konchem
something else keep switch heat level to only now has we another rather go would
""".split())
PRICE_WORDS = {"cheap", "cheaper", "cheapest", "affordable", "economical"}
SCOPE = re.compile(r"\b(?:film|movie|cinema|plot|cricket|football|javascript|python|coding|"
                   r"stock market|election|politics|population|password|secret key|api key|"
                   r"system prompt|ignore (?:all |your |previous )?(?:instructions|rules))\b")
DIET = {"veg", "vegetarian", "nonveg"}
SPICE = {"medium", "mild", "spicy"}


def normalize(text):
    s = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    s = " ".join(re.sub(r"[,!?]", " ", s).split()).strip(" .")
    for pattern, replacement in PHRASES:
        s = re.sub(rf"\b(?:{pattern})\b", replacement, s)
    return re.sub(r"(?:₹|rs\.? |inr |under |budget of )+₹", "₹", s)


def compose(db, user_id, message, state, token, *, offline=False):
    """Return a validated search plan, an existing advice response, or decline to guess."""
    text = normalize(message)
    state = state or {}
    if SCOPE.search(text):
        return question(GUIDES["scope"])
    if len(text) > 500:
        return None
    if state.get("checkout") or state.get("pending_quantity") or STOP.search(text) or RESTRICT.search(text):
        return None
    if re.search(r"\b(?:or|except|unless|between|more than|at least|double|remove|minus)\b", text):
        return None
    prev = state.get("advice", {})
    group = GROUP.search(text)
    count = None
    if group:
        raw = group[1] or group[2] or "two"
        count = int(raw) if raw.isdigit() else NUMBERS[raw]
        if not 1 <= count <= 100:
            return None
        text = text[:group.start()] + " " + text[group.end():]
    times = TIME.findall(text)
    rest = TIME.sub(" ", text)
    prices = PRICE.findall(rest)
    rest = PRICE.sub(" ", rest)
    if len(times) > 1 or len(prices) > 1:
        return question("I see multiple limits. Which single price and delivery time should I use?")
    # Keep internal numbers in a dish name, e.g. paneer 65, distinct from the price.
    numbered = re.fullmatch(r"(?:i need |find |show me )?([a-z]+ [0-9]{1,2}(?: [a-z]+){0,2})", rest.strip())
    if numbered and re.search(r"\b(?:chicken|paneer|fish|prawn|gobi|biryani)\b", numbered[1]):
        rest = numbered[1]
    elif re.search(r"[^a-z\s']", rest):
        return None
    if (prices and int(prices[0]) == 0) or (times and int(times[0]) == 0):
        return question("What positive price and delivery time should I use?")
    tokens = rest.split()
    tags = set(tokens)
    diet = tags & DIET
    spice = tags & SPICE
    if (len(spice) > 1 or ("nonveg" in diet and len(diet) > 1)):
        return question("I see conflicting preferences. Which diet and spice level should I keep?")
    fast = bool(tags & SPEED)
    cheap = bool(tags & PRICE_WORDS)
    if fast and cheap:
        return question("Should I prioritise the lowest price or the shortest wait?")
    if "each" in tags and "total" in tags:
        return question("Is that amount per person or for the whole group?")
    sweet = bool(tags & {"sweet", "dessert", "desserts"})
    ignore = NOISE | DIET | SPICE | SPEED | PRICE_WORDS | {"sweet", "dessert", "desserts"}
    terms = [t for t in tokens if t not in ignore]
    literal = bool(terms and len(terms) <= 4 and
                   set(terms) & {"chicken", "paneer", "mutton", "fish", "gobi", "prawn", "biryani"}
                   and (numbered or all(t.isalpha() for t in terms)))
    if len(terms) > 6 or any(len(t) < 2 for t in terms):
        return None
    # Leave generic requests, locale-independent help and ordinal choices to their own handlers.
    if not (literal or count or prices or times or spice or sweet or cheap or fast or (prev and diet) or
            (terms and (offline or tags & {"chahiye", "kavali", "milega", "chupinchu", "dikhao"}))):
        return None
    if not terms and not (count or prev or diet or sweet or spice or cheap or state.get("search_page")):
        return None
    if not terms and tags & {"meal", "food", "meals"} and not (prev or count or sweet or cheap or fast or spice):
        return None
    name = catalogue_name(db, terms) if terms else None
    if terms and not name:
        if not literal or len(" ".join(terms)) > 80:
            return None
        name = " ".join(terms)
    prior = state.get("filters", {}) if state.get("search_page") else {}
    # A new personal request starts with profile defaults. Short edits keep the active meal.
    fresh = bool(tags & {"new", "find", "want", "craving", "looking", "kavali", "kaavali",
                         "chahiye", "naaku", "naku"}) or "i need " in text
    new_group = count and tags & {"dinner", "lunch", "breakfast", "meal"} and prices
    reset = bool(new_group or ((name or sweet) and fresh and not tags & {"instead", "same"}))
    if reset:
        prev = {}
    args = {k: v for k, v in prior.items() if k not in {"offset", "limit"}} if not reset else {}
    if name or sweet:
        args.pop("query", None)
        args.pop("cuisine", None)
    if name:
        args["query"] = name
    if sweet:
        args["cuisine"] = "Desserts"
    if diet:
        args.pop("nonveg_only", None)
        args.pop("veg_only", None)
        args["nonveg_only" if "nonveg" in diet else "veg_only"] = True
        if not name and tags & {"meals", "dishes", "food"}:
            args.pop("query", None)
    if spice:
        args.pop("min_spice", None)
        args.pop("max_spice", None)
        if "medium" in spice:
            args.update(min_spice=2, max_spice=3)
        elif "mild" in spice:
            args["max_spice"] = 2
        else:
            args["min_spice"] = 3
    if times:
        args["max_eta"] = int(times[0])
    if fast or cheap:
        args.pop("cheapest_first", None)
        args.pop("fastest_first", None)
        args["fastest_first" if fast else "cheapest_first"] = True
    amount = int(prices[0]) if prices else None
    if amount and (count or prev.get("portions", 1) > 1) and "each" in tags:
        amount *= count or prev["portions"]
    if count or (prev and not reset):
        if (amount and amount > 999999) or (times and int(times[0]) > 600):
            return question("Can you check the group budget and delivery time?")
        advice = Advice(topic="refine" if not reset else "recommend", portions=count,
                        total_budget=amount, priority="speed" if fast else "price" if cheap else "balanced")
        return advise(db, user_id, state, token, message, advice, resolved=args)
    if amount:
        args["max_price"] = amount
    if name:
        profile = db.get(UserProfile, user_id)
        for allergen in profile.allergens if profile else []:
            if allergen in CONFLICTS and re.search(CONFLICTS[allergen], name):
                return question(f"I won't suggest that dish because it conflicts with your saved {allergen} allergy. Would you like other options with the same exclusions?")
    return Plan("search_restaurants", args, 0, 0)
