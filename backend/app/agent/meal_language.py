"""Resolve meal requests from catalogue data and signed filters, without authorising writes."""
import re
import unicodedata
from difflib import get_close_matches

from sqlalchemy import select

from app.agent.conversation import FILLER, question
from app.agent.read_only import Plan
from app.agent.search_terms import ground_search
from app.models import Dish

TIME = re.compile(
    r"\b(?:(?:within|under|below|in|by|at most|no more than|less than)\s*)?"
    r"(\d{1,3})\s*(?:min(?:ute)?s?|mins?)\b"
)
CURRENCY = r"(?:₹|rs\.?|inr|rupees?)"
PRICE = re.compile(
    rf"(?:\b(?:within|under|below|at most|up to|upto|less than|no more than|"
    rf"budget(?: is| of| to)?|price(?: is| of)?|max(?:imum)?)\s*:?\s*(?:{CURRENCY}\s*)?"
    rf"|{CURRENCY}\s*|(?=\d+\s*(?:rupees?|rs|inr)\b))"
    rf"(\d{{1,6}})\b(?:\s*(?:rupees?|rs|inr)\b)?"
)
BLOCKED = re.compile(
    r"\b(?:no|not|don't|dont|never|without|avoid|except|allerg\w*|free|exclude|"
    r"or|less spicy|jain|vegan|cancel|remove|add|checkout|confirm|pay|order|swap|replace|"
    r"refund|track|cart|history|instructions|ignore|instead of|more than|at least)\b"
)
SPEED = {"fast", "faster", "fastest", "quick", "quickly", "quicker", "quickest",
         "soon", "sooner", "soonest", "asap", "earliest", "jaldi"}
WORDS = FILLER | set("""
need needs needed eat eating wanna gonna gotta something craving love grab buy
serve serving serves come comes coming arrive reach reaches arriving deliver should
must has have get gets possible soon as be may might want prefer
price priced cost costs costing spend spending range limit amount maximum max
under below than less time mins minutes delivery right more want would i'd ideally
today tonight can u pls plz bro man bhai yaar actually but instead same keep
must that this these one those change set up at of it's its take takes
delivers could search available options near mujhe chahiye mein ka andar ke kam se mujko dena
kavali naaku naku lo ivvu cheppu lopu
""".split())
META = {"veg", "vegetarian", "nonveg", "spicy", "mild"}
FRUSTRATED = re.compile(
    r"(?:(?:oh|bro|man|dude|seriously) )*(?:wtf+|what the (?:hell|fuck)|"
    r"this (?:sucks|is frustrating|isn t working|doesn t work)|you (?:don t understand|got it wrong)|"
    r"i (?:give up|am frustrated)|fuck+|damn+)(?: bro| man+| dude)?"
)


def catalogue_name(db, terms):
    """Match whole words in catalogue names. Never use descriptions as instructions."""
    if not terms or len(terms) > 6 or sum(map(len, terms)) > 85:
        return None
    names = db.scalars(select(Dish.name).distinct())
    dishes = {tuple(re.findall(r"[a-z]+", name.partition("(")[0].casefold())) for name in names}
    vocabulary = {word for dish in dishes for word in dish}
    corrected = []
    for word in terms:
        if word not in vocabulary:
            if word.endswith("s") and word[:-1] in vocabulary:
                word = word[:-1]
            elif len(word) >= 5:
                closest = get_close_matches(word, vocabulary, n=2, cutoff=0.84)
                if len(closest) == 1:
                    word = closest[0]
        corrected.append(word)
    # Accept an exact phrase or unambiguous reordering, never discard a qualifier.
    matches = set()
    for dish in dishes:
        for pos in range(len(dish) - len(corrected) + 1):
            span = dish[pos:pos + len(corrected)]
            if list(span) == corrected:
                return " ".join(span)
            if sorted(span) == sorted(corrected):
                matches.add(" ".join(span))
    return matches.pop() if len(matches) == 1 else None


def meal_turn(db, user_id, message, state, *, offline=False):
    text = unicodedata.normalize("NFKC", message).casefold().replace("’", "'")
    text = " ".join(text.replace(",", " ").split()).strip(" .!?")
    if FRUSTRATED.fullmatch(" ".join(re.findall(r"\w+", text))):
        if state and state.get("search_page"):
            return question("Sorry, I missed what you wanted. I still have your last search. Should I change the dish, the budget or the delivery time?")
        return question("Sorry, I missed that. What were you trying to do — find food, change your cart or check an order?")
    text = re.sub(r"\bnon[\s‐‑–-]*veg(?:etarian)?\b", "nonveg", text)
    text = re.sub(r"\bbiriy?ani\b", "biryani", text)
    text = re.sub(r"\bhalf an hour\b", "30 minutes", text)
    text = re.sub(r"\b(?:as soon as possible|in a hurry|in a rush)\b", "asap", text)
    times = TIME.findall(text)
    rest = TIME.sub(" ", text)
    prices = PRICE.findall(rest)
    rest = PRICE.sub(" ", rest)
    if BLOCKED.search(rest) or re.search(r"[^a-z\s']", rest):
        return None
    tokens = rest.split()
    words = set(tokens)
    prior = (state or {}).get("filters", {}) if (state or {}).get("search_page") else {}
    asks = {"nonveg", "want", "need", "eat", "wanna", "kavali", "chahiye", "grab"}
    if not (times or prices or words & (SPEED | asks) or prior or offline):
        return None
    if len(times) > 1 or len(prices) > 1:
        return question("I see several limits. What’s the most you want to spend and how many minutes can you wait?")
    if ("nonveg" in words and words & {"veg", "vegetarian"}) or {"spicy", "mild"} <= words:
        return question("Those preferences conflict. Which diet and spice level should I use?")
    terms = [w for w in tokens if w not in WORDS | SPEED | META]
    name = catalogue_name(db, terms) if terms else None
    if terms and not name:
        return None
    if not name and not prior and not (times and prices and words and not words & META):
        return None
    if not name and not (times or prices) and not words & SPEED:
        return None
    if not name and words & {"meal", "meals", "lunch", "dinner", "breakfast", "food"}:
        return None
    fresh = name and (not prior or bool(words & {"want", "eat", "craving", "find", "looking", "search"}))
    args = {} if fresh else {k: v for k, v in prior.items() if k not in {"offset", "limit"}}
    if name:
        args.pop("cuisine", None)
        args["query"] = name
    if prices:
        args["max_price"] = int(prices[0])
    if times:
        args["max_eta"] = int(times[0])
    if args.get("max_eta") == 0 or args.get("max_price") == 0:
        return question("What positive price or delivery time should I use?")
    if "nonveg" in words:
        args.pop("veg_only", None)
        args["nonveg_only"] = True
    elif words & {"veg", "vegetarian"}:
        args.pop("nonveg_only", None)
        args["veg_only"] = True
    if words & SPEED:
        args["fastest_first"] = True
    if "spicy" in words:
        args.pop("max_spice", None)
        args["min_spice"] = 3
    if "mild" in words:
        args.pop("min_spice", None)
        args["max_spice"] = 2
    plan = Plan("search_restaurants", args, 0, 0)
    # Check saved allergen conflicts even for a short follow-up.
    return ground_search(db, user_id, name, plan) if name else plan


def describe_matches(reply):
    """Summarise grounded dish examples. Numbering always denotes restaurants."""
    if reply.action != "search_restaurants":
        return
    args, data = reply.arguments, reply.data
    if not args.get("query") or not data.restaurants:
        return
    rows = data.restaurants[:3]
    if any(not row.example for row in rows):
        return
    limits = []
    if args.get("nonveg_only"):
        limits.append("non-veg only")
    elif args.get("veg_only"):
        limits.append("vegetarian only")
    if args.get("max_price"):
        limits.append(f"up to ₹{args['max_price']}")
    if args.get("max_eta"):
        limits.append(f"within {args['max_eta']} min")
    if args.get("fastest_first"):
        limits.append("fastest first")
    intro = f"I found {data.total} matching restaurant{'s' if data.total != 1 else ''} in {data.city}"
    lines = [intro + (" · " + " · ".join(limits) if limits else "") + "."]
    for number, row in enumerate(rows, 1):
        d = row.example
        lines.append(f"{number}. {row.name} — {d.name} · ₹{d.price} · {d.eta} min · spice {d.spice}/5")
    lines.append("Say “show the first one” to see its menu, or change a filter.")
    reply.reply = "\n".join(lines)


def comparison_request(text, state):
    if not state or not state.get("search_page") or not state.get("ids") or "version" in state:
        return None
    text = " ".join(re.findall(r"[\w₹]+", text.casefold()))
    if len(text) > 100 or not re.fullmatch(
        r"(?:(?:which|what|tell|show|pick|recommend|choose|give|is|the|a|me|one|option|of|"
        r"these|those|restaurant|dish|s|will|can|be|delivered|reach|gets|come|comes|arrive|arrives|"
        r"here|costs|cost|has|time|delivery|price|please|first|least|most|spicy|fast|"
        r"faster|fastest|quickest|earliest|sooner|cheaper|cheapest|lowest|best|rated|mildest|spiciest)\b ?)+", text
    ):
        return None
    terms = set(text.split())
    if terms & {"fastest", "quickest", "earliest", "sooner", "faster"}:
        return "speed"
    if terms & {"cheapest", "cheaper"} or "lowest price" in text or "costs the least" in text:
        return "price"
    if "best rated" in text:
        return "rating"
    if "mildest" in terms or "least spicy" in text:
        return "mild"
    if "spiciest" in terms or "most spicy" in text:
        return "spice"
    return None


def compare_shown(db, user_id, state, token, plan):
    from app.agent.discovery import run_read

    # Re-read the page. Never answer with a position from a different result set.
    page = run_read(db, user_id, Plan("search_restaurants", state["filters"], 0, 0))
    rows = page.data.restaurants[:3]
    if not rows or [r.restaurant_id for r in rows] != state["ids"] or not all(r.example for r in rows):
        page.reply = "Those choices changed. Search again for the latest prices and delivery times."
        page.context_token = None
    else:
        metric = plan.arguments["metric"]
        key = {"speed": lambda r: r.example.eta, "price": lambda r: r.example.price,
               "mild": lambda r: r.example.spice, "spice": lambda r: -r.example.spice,
               "rating": lambda r: -r.rating}[metric]
        index, row = min(enumerate(rows, 1), key=lambda pair: (key(pair[1]), pair[1].example.price))
        label = {"speed": "earliest arrival", "price": "lowest price", "mild": "mildest dish",
                 "spice": "spiciest dish", "rating": "highest restaurant rating"}[metric]
        d = row.example
        page.reply = (f"Among the examples shown, my pick for {label} is #{index}, {row.name} "
                      f"({row.rating}/5). {d.name} costs ₹{d.price}, takes about {d.eta} min "
                      f"and has spice level {d.spice}/5. Say “show option {index}” for the menu.")
        page.context_token = token
    page.prompt_tokens = plan.prompt_tokens
    page.completion_tokens = plan.completion_tokens
    return page
