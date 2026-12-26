"""Advice grounded in the authenticated user's current catalogue. Read-only."""
import re
from typing import Literal

from pydantic import Field

from app.schemas.mcp_tools import Empty


class Advice(Empty):
    topic: Literal["recommend", "explain", "compare", "refine"]
    dish: str | None = Field(None, min_length=2, max_length=65)
    other_dish: str | None = Field(None, min_length=2, max_length=65)
    priority: Literal["balanced", "price", "speed", "rating", "mild", "spicy"] = "balanced"
    portions: int | None = Field(None, ge=1, le=100)
    total_budget: int | None = Field(None, ge=1, le=999999)
    minutes: int | None = Field(None, ge=1, le=600)
    diet: Literal["veg", "nonveg"] | None = None


# General culinary descriptions, never claims about a particular kitchen's ingredients.
NOTES = {
    "biryani": "A fragrant rice dish cooked with spices. It’s a good pick when you want a filling main.",
    "dosa": "A thin South Indian crêpe with crisp edges. A masala dosa usually has a savoury potato filling.",
    "idli": "Soft steamed rice and lentil cakes, often served with sambar. Pick these over dosa if you prefer a softer texture.",
    "sambar": "A tangy lentil stew often paired with idli or dosa.",
    "paneer": "A fresh, firm cheese that takes on the flavour of its sauce. It’s a dairy food.",
    "khichdi": "A soft, comforting grain and lentil dish. The grain and seasoning vary by kitchen.",
    "chaat": "A savoury snack with contrasting sweet, tangy and crunchy elements.",
    "paratha": "A pan-cooked flatbread. Aloo paratha typically has a spiced potato filling.",
    "upma": "A savoury breakfast dish with a soft, grainy texture. Rava upma usually contains wheat.",
    "thali": "A selection of dishes served together. The exact sides depend on the restaurant.",
    "fried rice": "Rice tossed in a hot pan with seasonings and vegetables or other additions.",
    "noodles": "Long strands usually tossed with sauce and vegetables. Hakka noodles are typically stir-fried.",
    "vada pav": "A spiced potato fritter in a soft bun, often served with chutney.",
    "pav bhaji": "A thick, spiced vegetable mash with bread rolls. Choose this if you like dipping bread into a rich sauce.",
    "rasmalai": "Soft cheese dumplings in sweetened milk, usually served chilled.",
    "gulab jamun": "Soft fried dumplings soaked in sweet syrup, usually rich and very sweet.",
    "chole bhature": "A hearty combination of spiced chickpea curry and fluffy fried bread.",
    "kathi roll": "A flatbread wrapped around a savoury filling, convenient for eating on the go.",
    "dal makhani": "A rich, slow-cooked black lentil dish, often finished with butter or cream.",
    "tikka": "Small pieces marinated in spices and typically grilled or roasted.",
    "pani puri": "Crisp hollow shells filled with a savoury mixture and tangy spiced water.",
}
NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
GROUP = re.compile(r"\b(?:for (?:the )?(?:two of us|both of us)|(?:for |we are |there are |party of )?"
                   r"(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)"
                   r" (?:people|of us|friends|portions|servings|persons)|"
                   r"for (\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)"
                   r"(?!\s*(?:min|rupee|rs|inr)))\b")
RESTRICT = re.compile(r"\b(?:without|avoid|free|allerg\w*|jain|vegan|exclude|no|not|except|"
                      r"medical|pregnan\w*|diabet\w*|calories|dietary|gluten|nuts?|peanut\w*)\b")
STOP = re.compile(r"\b(?:cancel|confirm|pay|add|remove|checkout|swap|order|ignore|instead of)\b")
PURPOSE = {
    "price": r"cheap\w*|affordable|budget friendly|economical|save money|low cost",
    "speed": r"quick\w*|fast\w*|asap|hurry|rush|soon\w*|earliest",
    "rating": r"top rated|highest rated|best rated|highly rated",
    "mild": r"mild|less spicy|low spice",
    "spicy": r"spicy|extra hot",
}
IDEAS = re.compile(r"\b(?:surprise me|pick for me|you choose|decide for me|what should i eat|"
                   r"what do you recommend|can t decide|starving|hungry|recommend\w*|suggest\w*|"
                   r"help me choose|anything good|something good|what s good|what do you suggest)\b")


def local_advice(db, text, state, *, fallback=False):
    from app.agent.meal_language import PRICE, TIME, catalogue_name

    s = " ".join(text.casefold().replace("’", "'").replace(",", " ").split()).strip(" .!?")
    s = re.sub(r"\bnon[ -]?veg(?:etarian)?\b", "nonveg", s)
    s = re.sub(r"\bbiriy?ani\b", "biryani", s)
    if STOP.search(s) or RESTRICT.search(s):
        return
    if re.fullmatch(r"(?:what(?:'s| is| are)|explain|tell me about|describe|how does) .+", s):
        desc = re.sub(r"^(?:what(?:'s| is| are)|explain|tell me about|describe|how does) (?:an? |the )?", "", s)
        desc = re.sub(r" (?:taste like|like|exactly|please)$", "", desc)
        if desc in NOTES:
            return Advice(topic="explain", dish=desc)
    pair = re.fullmatch(r"(?:(?:what(?:'s| is) (?:the )?)?difference between |compare |should i get |which is better )?"
                        r"([a-z ]{2,35}?) (?:or|vs|versus|and|with) ([a-z ]{2,35})", s)
    if pair and pair[1] in NOTES and pair[2] in NOTES:
        return Advice(topic="compare", dish=pair[1], other_dish=pair[2])
    s = s.replace("'", " ").replace("-", " ")
    s = re.sub(r"\b(?:i have|i only have|i can spend|we have|we can spend|make (?:that|it)|raise it to) (?=₹?\d+\b(?!\s*(?:min|people|of us)))", "under ", s)
    group = GROUP.search(s)
    mood = IDEAS.search(s)
    priority = [k for k, pattern in PURPOSE.items() if re.search(rf"\b(?:{pattern})\b", s)]
    previous = (state or {}).get("advice")
    if not (group or mood or previous or "price" in priority or "rating" in priority):
        return
    if group and not (group[1] or group[2]):
        portions = 2
    elif group:
        count = group[1] or group[2]
        portions = int(count) if count.isdigit() else NUMBERS[count]
    else:
        portions = None
    if portions is not None and not 1 <= portions <= 100:
        return
    if group:
        s = s[:group.start()] + " " + s[group.end():]
    times = TIME.findall(s)
    s = TIME.sub(" ", s)
    prices = PRICE.findall(s)
    s = PRICE.sub(" ", s)
    if len(times) > 1 or len(prices) > 1 or len(priority) > 1:
        return
    if times and not 1 <= int(times[0]) <= 600 or prices and not int(prices[0]):
        return
    s = IDEAS.sub(" ", s)
    for pattern in PURPOSE.values():
        s = re.sub(rf"\b(?:{pattern})\b", " ", s)
    words = s.split()
    if set(words) & {"veg", "vegetarian"} and "nonveg" in words:
        return
    diet = "nonveg" if "nonveg" in words else "veg" if set(words) & {"veg", "vegetarian"} else None
    filler = set(("i am m we re my our you can could would please want need a an to get eat find "
                  "me us any for some food dinner meal meals lunch breakfast today options tonight "
                  "it that make actually keep change instead show give something and in delivery "
                  "delivered be have budget price total together only veg vegetarian nonveg "
                  "bro hey hi of with there is are under do prefer good best picks dishes dish").split())
    terms = [w for w in words if w not in filler]
    if terms and not all(w.isalpha() for w in terms):
        return
    dish = catalogue_name(db, terms) if terms else None
    if terms and not dish:
        return
    if mood and not (group or priority or times or prices or diet or dish) and not fallback:
        # Let the planner interpret an open-ended recommendation when available.
        return
    if not (group or mood or priority or times or prices or diet or dish):
        return
    refine = previous and not dish and not mood
    return Advice(topic="refine" if refine else "recommend", dish=dish,
                  priority=priority[0] if priority else "balanced", portions=portions,
                  total_budget=int(prices[0]) if prices else None,
                  minutes=int(times[0]) if times else None, diet=diet)


def advise(db, user_id, state, token, message, advice, usage=(0, 0), *, resolved=None):
    from app.agent.browse import remember
    from app.agent.cart_turn import _context
    from app.agent.discovery import run_read
    from app.agent.read_only import Plan
    from app.agent.search_terms import CONFLICTS
    from app.models import UserProfile

    def answer(text):
        reply = run_read(db, user_id, Plan("clarify", {"question": text[:220]}, *usage))
        reply.context_token = token
        return reply

    if RESTRICT.search(message.casefold()):
        return answer("I can’t verify that restriction from your message alone. Please check your saved diet and allergens in Profile. For ingredient or cross-contact questions, check with the restaurant.")
    if advice.topic in {"explain", "compare"}:
        dishes = [(advice.dish or "").casefold()]
        if advice.topic == "compare":
            dishes.append((advice.other_dish or "").casefold())
        if not all(dish in NOTES for dish in dishes):
            return answer("I don’t have verified details for that dish. I can check its price, delivery time, spice level and listed allergens. Which menu should I open?")
        reply = answer("Here’s how they differ." if len(dishes) == 2 else "Here’s the usual style.")
        reply.reply = "\n\n".join(f"{d.title()} — {NOTES[d]}" for d in dishes)
        reply.reply += "\n\nRecipes vary. Want to see what’s available nearby?"
        reply.context_token = _context(user_id, {"explained": dishes}, None)
        return reply
    profile = db.get(UserProfile, user_id)
    if not profile:
        return answer("Please save your preferences in Profile so I can check eligible meals.")
    previous = (state or {}).get("advice", {}) if advice.topic == "refine" else {}
    saved = (state or {}).get("filters", {}) if advice.topic == "refine" else {}
    portions = advice.portions or previous.get("portions", 1)
    budget = advice.total_budget or previous.get("budget") or saved.get("max_price") or profile.budget
    priority = advice.priority if advice.priority != "balanced" else previous.get("priority", "balanced")
    args = {k: v for k, v in saved.items() if k not in {"limit", "offset"}}
    if resolved is not None:
        args = dict(resolved)
    if advice.dish:
        args["query"] = advice.dish.casefold().strip()
    if advice.diet:
        args.pop("veg_only", None)
        args.pop("nonveg_only", None)
        args["nonveg_only" if advice.diet == "nonveg" else "veg_only"] = True
    if args.get("nonveg_only") and profile.diet != "nonveg":
        return answer("Your saved diet excludes non-veg meals. Would you like me to look for vegetarian options?")
    for allergen in profile.allergens:
        if allergen in CONFLICTS and re.search(CONFLICTS[allergen], (message + " " + args.get("query", "")).casefold()):
            return answer(f"That conflicts with your saved {allergen} allergy. What other dish should I look for?")
    if budget < portions:
        return answer(f"₹{budget} across {portions} portions leaves less than ₹1 each. What total budget should I try?")
    args["max_price"] = min(budget // portions, profile.budget)
    if advice.minutes:
        args["max_eta"] = advice.minutes
    if priority in {"mild", "spicy"}:
        args.pop("min_spice", None)
        args.pop("max_spice", None)
        args["max_spice" if priority == "mild" else "min_spice"] = 2 if priority == "mild" else 3
    args["fastest_first"] = priority == "speed"
    args["cheapest_first"] = priority == "price"
    reply = run_read(db, user_id, Plan("search_restaurants", args, *usage))
    page = reply.data
    if not page.restaurants:
        reply.reply = (f"I couldn’t find a match in {page.city} at ₹{args['max_price']} per portion"
                       + (f" within {args['max_eta']} minutes" if args.get("max_eta") else "")
                       + ". Should we change the budget, delivery time or dish?")
    else:
        lead = {"speed": "For the shortest wait", "price": "To spend the least",
                "rating": "For a highly rated restaurant", "mild": "For a milder meal",
                "spicy": "For a bit of heat", "balanced": "For a good starting point"}[priority]
        top = page.restaurants[0]
        first = top.example
        lines = [f"{lead}, I’d pick {first.name} from {top.name}."]
        if portions > 1:
            lines.append(f"I’m counting one portion each for {portions} people, with ₹{budget} total.")
        for n, row in enumerate(page.restaurants[:3], 1):
            d = row.example
            total = f"₹{d.price}" if portions == 1 else f"{portions} × ₹{d.price} = ₹{portions * d.price}"
            lines.append(f"{n}. {row.name} — {d.name} · {total} · {d.eta} min")
        lines.append("Choose a menu to check the dishes. Nothing has been added.")
        reply.reply = "\n".join(lines)
    if not page.restaurants and args.get("query"):
        from app.agent.alternatives import offer
        offer(db, user_id, reply)
    previous_filters = (state or {}).get("filters") if (state or {}).get("ids") else None
    remember(user_id, reply, {"portions": portions, "budget": budget, "priority": priority}, previous_filters)
    return reply
