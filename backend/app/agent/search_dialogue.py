"""Read-only routing for incomplete searches, catalogue names and diet changes."""
import re

from app.agent.conversation import catalogue_plan, question
from app.agent.read_only import Plan
from app.agent.search_terms import PRICE, TIME, constrained_meal
from app.models import UserProfile

REQUEST = re.compile(
    r"(?:(?:hey|hi|hello)(?: bro| genie)?[, ]+)?(?:please )?"
    r"(?:(?:can|could|would|will) (?:you|u) (?:please )?)?"
    r"(?:help me )?(?:search(?: for)?|look (?:up|for)|find|recommend|suggest|show|get|order)"
    r"(?: me)? (?:an? |some |any |the )?(?:food items?|items?|dishes|dish|meal|meals|"
    r"something to eat|restaurant|restaurants|food options)(?: for me)?(?: please)?"
)
NONVEG = re.compile(r"\bnon[\s‐‑–-]*veg(?:etarian)?\b")
VEG = re.compile(r"\bveg(?:etarian)?\b")
PREFIX = re.compile(
    r"^(?:(?:actually|okay|ok|no thanks|please|bro|hey|now|instead|but|just|only|"
    r"can you|could you|can i get|can i have|i(?:'d| would) like|i (?:need|want|prefer)|we (?:want|need)|"
    r"make (?:it|that)|change my preference to|switch(?: me)? to|change (?:it )?to|what about|how about|"
    r"show(?: me)?|find(?: me)?|give me|some|something|the|try|suggest) )+"
)
# Single names can be dishes, cuisines or unrelated references. Leave action words
# and qualifiers for their respective handlers instead of searching them as names.
RESERVED = set("order orders cart checkout cancel confirm pay add remove swap replace yes no "
               "avoid without allergy allergies allergic free not never stop clear undo "
               "first second third fourth fifth more next menu spicy mild hungry help "
               "jain vegan cheap cheaper faster fastest dinner lunch breakfast snacks "
               "food meals meal dishes dish restaurants restaurant snack healthy".split())


def direct_search(db, user_id, message, state):
    text = " ".join(message.casefold().replace("’", "'").replace(",", " ").split()).strip(" .!?")
    if REQUEST.fullmatch(text) or re.fullmatch(
        r"(?:(?:can|could|would) (?:you|u) |please |i (?:need|want) )"
        r"(?:please )?(?:(?:find|search(?: for)?|suggest|show|get)(?: me)? )?(?:some )?food(?: please)?",
        text,
    ):
        return question("Sure! Which dish or cuisine should I look for? If you’re undecided, tell me veg or non-veg and your budget.")
    meat = NONVEG.search(text)
    prior = (state or {}).get("filters", {}) if (state or {}).get("search_page") else {}
    if meat or VEG.search(text):
        # Consume the entire request. Never drop negation, allergy terms or dish names.
        remainder = NONVEG.sub("nonveg", text)
        remainder = PREFIX.sub("", remainder)
        remainder = re.sub(r" (?:please|instead|only|now)$", "", remainder)
        if meat and (VEG.search(remainder) or re.search(r"\b(?:not|no|avoid|without|except|exclude) nonveg\b", remainder)):
            return question("Should I show vegetarian dishes only, non-veg dishes only, or all dishes allowed by your profile?")
        stripped = TIME.sub(" ", remainder)
        words = set(PRICE.sub(" ", stripped).split())
        basic = {"veg", "vegetarian", "nonveg", "only", "food", "options", "meal", "meals",
                 "dish", "dishes", "items", "instead", "please", "restaurants", "one", "ones"}
        if (meat or prior or words <= {"veg", "vegetarian", "only"}) and words <= basic:
            args = {k: v for k, v in prior.items() if k not in {"veg_only", "nonveg_only", "offset", "limit"}}
            # Opening a menu materialises both spice defaults, which are not user filters.
            if args.get("min_spice") == 0:
                args.pop("min_spice")
            if args.get("max_spice") == 5:
                args.pop("max_spice")
            if any(t in words for t in ("food", "meals", "meal", "dishes")):
                args.pop("query", None)
            times = TIME.findall(remainder)
            prices = PRICE.findall(stripped)
            if times:
                args["max_eta"] = min(map(int, times))
            if prices:
                args["max_price"] = min(map(int, prices))
            if args.get("max_eta") == 0 or args.get("max_price") == 0:
                return question("What positive price or delivery time should I use?")
            args["nonveg_only" if meat else "veg_only"] = True
            return Plan("search_restaurants", args, 0, 0)
        if meat:
            plain = remainder.replace("nonveg", "food")
            limits = constrained_meal(plain, db.get(UserProfile, user_id))
            if isinstance(limits, str):
                return question(limits)
            if limits is not None:
                return Plan("search_restaurants", {**limits, "nonveg_only": True}, 0, 0)
            local = catalogue_plan(db, user_id, plain, {})
            if local and local.name == "search_restaurants":
                return Plan(local.name, {**local.arguments, "nonveg_only": True}, 0, 0)
            if local:
                return local
            return question("Which non-veg dish or cuisine should I check? You can include a price and delivery time.")
    # A short dish follow-up after a diet switch should keep price and ETA.
    if prior and re.fullmatch(r"[a-z]{3,32}(?: [a-z]{2,32}){0,2}", text) and not (
        set(text.split()) & (RESERVED | {"veg", "vegetarian", "new", "instead", "different"})
    ):
        local = catalogue_plan(db, user_id, text, {})
        if local and local.name == "search_restaurants" and local.arguments.get("query"):
            args = {k: v for k, v in prior.items() if k not in {"limit", "offset", "query", "cuisine"}}
            return Plan(local.name, {**args, **local.arguments}, 0, 0)
        if local:
            return local
    if text not in RESERVED and re.fullmatch(r"[a-z]{3,64}", text):
        local = catalogue_plan(db, user_id, text, {})
        if local:
            return local
        return question("Did you mean a dish or a restaurant? I couldn’t match that name in the catalogue. I can help with food and orders on Twiggy.")
    return None


def validate_diet(db, user_id, plan):
    if plan.name != "search_restaurants" or not plan.arguments.get("nonveg_only"):
        return plan
    if plan.arguments.get("veg_only"):
        return question("Do you want vegetarian or non-veg options?")
    profile = db.get(UserProfile, user_id)
    if not profile or profile.diet != "nonveg":
        return question("Your saved diet excludes non-veg dishes. I’ll keep that restriction. Would you like vegetarian options instead?")
    return plan


def explain_filter(reply, state):
    if reply.action != "search_restaurants":
        return
    args = reply.arguments
    if args.get("nonveg_only"):
        diet = "Non-veg only"
    elif args.get("veg_only") and (state or {}).get("filters", {}).get("nonveg_only"):
        diet = "Vegetarian only"
    else:
        return
    limits = [diet]
    if args.get("max_price"):
        limits.append(f"up to ₹{args['max_price']}")
    if args.get("max_eta"):
        limits.append(f"within {args['max_eta']} min")
    reply.reply = " · ".join(limits) + "\n" + reply.reply
