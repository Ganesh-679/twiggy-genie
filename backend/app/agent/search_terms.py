"""Keep catalogue names separate from dietary and numeric constraints."""
import re

from app.agent.read_only import Plan
from app.models import UserProfile

GENERIC = frozenset("something anything some a an for me food meals meal breakfast lunch dinner "
                    "snack snacks restaurant restaurants dishes dish options light spicy mild "
                    "vegetarian veg jain".split())
CONFLICTS = {
    "shellfish": r"\b(?:prawns?|shrimp|lobsters?|crabs?)\b",
    "egg": r"\beggs?\b",
    "dairy": r"\b(?:paneer|cheese|butter|curd)\b",
}


TIME = re.compile(
    r"\b(?:in|within|under|at most|less than)\s+(\d{1,3})\s*(?:min(?:ute)?s?)\b"
)
PRICE = re.compile(
    r"\b(?:under|below|at most|up to|less than|within)\s*(?:₹|rs\.?|inr)?\s*"
    r"(\d{1,6})\b(?:\s*(?:rupees|inr|rs))?"
)
ALLERGEN = r"tree nuts?|peanuts?|soy|eggs?|gluten|shellfish|dairy"
EXCLUDE = re.compile(rf"\b(?:no|without|avoid|exclude|allergic to)\s+({ALLERGEN})\b")
FREE = re.compile(rf"\b({ALLERGEN})[ -]free\b")
CATEGORY = re.compile(
    r"\b(north indian|south indian|street food|chinese|healthy|seafood|desserts?)\b"
)
MEAL_WORDS = GENERIC | frozenset(
    "get give show find want i am please suggest recommend order bring that arrives "
    "delivered delivery with and costing costs in time".split()
)


def constrained_meal(text, profile):
    """Parse only complete, generic meal requests. Never drop an unknown dish name."""
    if not profile:
        return None
    remainder = text.casefold().replace(",", " ")
    # Match a delivery phrase as a unit so unrelated verbs still block fallback.
    remainder = re.sub(r"\b(?:can|could|will|must)\s+be\s+delivered\b", "delivered", remainder)
    times = TIME.findall(remainder)
    remainder = TIME.sub(" ", remainder)
    prices = PRICE.findall(remainder)
    remainder = PRICE.sub(" ", remainder)
    remainder = FREE.sub(r"without \1", remainder)
    excluded = {item.removesuffix("s").replace(" ", "_") for item in EXCLUDE.findall(remainder)}
    remainder = EXCLUDE.sub(" ", remainder)
    categories = set(CATEGORY.findall(remainder))
    if len(categories) > 1:
        return None
    terms = set(CATEGORY.sub(" ", remainder).split())
    if not terms <= MEAL_WORDS:
        return None
    if not categories and not (terms & (GENERIC - {"some", "a", "an", "for", "me"})):
        return None
    if not (prices or times or excluded or categories):
        return None
    if not excluded.issubset(set(profile.allergens)):
        return "Please add the requested exclusions to your allergy profile before searching. Can you update it?"
    if "jain" in terms and profile.diet != "jain":
        return "Can you set your dietary preference to Jain before searching?"
    args = {}
    if categories:
        category = categories.pop()
        args["cuisine"] = "Desserts" if category == "dessert" else category.title()
    if times:
        args["max_eta"] = min(map(int, times))
    if prices:
        args["max_price"] = min(map(int, prices))
    if 0 in args.values() or {"mild", "spicy"} <= terms:
        return "Could you clarify your delivery, price or spice limits?"
    if terms & {"veg", "vegetarian", "jain"}:
        args["veg_only"] = True
    if "spicy" in terms:
        args["min_spice"] = 3
    if "mild" in terms:
        args["max_spice"] = 2
    return args


def named_request(text):
    """Extract conservative fallback queries only for simple, explicit requests."""
    place = re.fullmatch(r"(?:order|get food) from ([\w &'-]{2,80})(?:,.*)?", text)
    if place:
        return place[1].strip()
    batch = re.fullmatch(r"(?:order|get|bring) (\d{1,3}) ([a-z -]{2,60}?)(?: for (?:the )?\w+)?", text)
    if batch and not set(batch[2].split()) <= GENERIC:
        name = batch[2].strip()
        return name[:-1] if name.endswith(("is", "as", "os")) else name
    return None


def ground_search(db, user_id, message, plan):
    if plan.name not in {"clarify", "search_restaurants"}:
        return plan
    text = " ".join(message.casefold().split()).strip(" .!?")
    def result(name, **args):
        return Plan(name, args, plan.prompt_tokens, plan.completion_tokens)

    profile = db.get(UserProfile, user_id)
    if profile:
        for allergen in profile.allergens:
            pattern = CONFLICTS.get(allergen)
            if pattern and re.search(pattern, text) and not re.search(
                r"\b(no|avoid|without|free|allergic|exclude)\b", text
            ):
                return result("clarify", question=(
                    f"I won't suggest that item because it conflicts with your {allergen} "
                    "allergy. Would you like another dish that excludes it?"))
    constraints = constrained_meal(text, profile)
    if isinstance(constraints, str):
        return result("clarify", question=constraints)
    if constraints is not None:
        return result("search_restaurants", **constraints)
    # Only resolve broad meals when every word is accounted for. Keep ambiguous
    # or negated requests with the planner, and never infer a Jain profile.
    terms = set(text.split())
    polite = {"get", "give", "show", "find", "want", "i", "please", "suggest", "recommend"}
    if (plan.name == "clarify" and terms <= GENERIC | polite and terms & {"jain", "veg", "vegetarian"}
            and terms & {"lunch", "meal", "breakfast", "dinner", "food", "snack"}
            and not terms & {"mild", "spicy"}):
        if "jain" in terms and (not profile or profile.diet != "jain"):
            return result("clarify", question="Can you set your dietary preference to Jain before searching?")
        return result("search_restaurants", veg_only=True)
    fallback = named_request(text)
    if plan.name == "clarify" and not fallback:
        return plan
    args = dict(plan.arguments) if plan.name == "search_restaurants" else {}
    if fallback:
        args["query"] = fallback
    query = (args.get("query") or "").strip().casefold()
    words = set(query.split())
    if words and words <= GENERIC:
        if "jain" in words and (not profile or profile.diet != "jain"):
            return result("clarify", question="Can you set your dietary preference to Jain before searching?")
        args.pop("query", None)
        if words & {"veg", "vegetarian", "jain"}:
            args["veg_only"] = True
    if re.search(r"\bspicy\b", text) and not re.search(r"\b(not|less|low|no|mild) (?:too |very )?spicy\b", text):
        if args.get("max_spice", 5) >= 3 and not re.search(r"\b(?:level|spice)\s*\d", text):
            args["min_spice"] = max(3, args.get("min_spice", 0))
    # Do not impose model defaults on a broad meal request without stated limits.
    broad = (not words or words <= GENERIC) and not fallback
    if broad and re.search(r"\b(lunch|dinner|breakfast|meal)\b", text) and not re.search(r"\d|₹|\b(?:under|below|within|above|least|most|less|more|hours?|minutes?|rupees?)\b", text):
        for key in ("max_price", "max_eta", "min_rating"):
            args.pop(key, None)
    if broad and args.get("cuisine") and args["cuisine"].casefold() not in text:
        args.pop("cuisine")
    return result("search_restaurants", **args)


def missing_match(reply, db, user_id):
    query = reply.arguments.get("query")
    if reply.action != "search_restaurants" or reply.data.total:
        return reply
    profile = db.get(UserProfile, user_id)
    cuisine = reply.arguments.get("cuisine")
    if cuisine and profile and profile.allergens:
        excluded = ", ".join(profile.allergens).replace("_", " ")
        reply.reply = (
            f"No matching restaurants for {cuisine} in {reply.data.city} with your filters "
            f"and listed exclusions ({excluded}). I won't recommend an unverified dish. "
            "Would you like another cuisine with the same restrictions?"
        )
    elif query:
        reply.reply = (f"No matching restaurants for '{query}' in {reply.data.city} "
                       "with your current filters. Would you like to search for another option?")
    return reply
