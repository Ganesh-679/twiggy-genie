"""Local conversation and trusted help text. No network or cart access."""
import re
import unicodedata

GUIDES = {
    "greeting": "Hey! I’m Genie. What sounds good today? A craving, a budget or a delivery time is enough to start.",
    "wellbeing": "I’m ready to help you find something good! What are you in the mood for?",
    "thanks": "You’re welcome! I’m here if you want to compare meals or check an order.",
    "bye": "See you next time! You can check your deliveries in Orders.",
    "scope": "I stick to food and orders on Twiggy. I can help you find a meal, check your cart or track a delivery. What would you like to do?",
    "help": "I’m Twiggy Genie. Tell me what you feel like eating and what you’d like to spend. I can narrow down menus, edit your cart and track your orders. You review the total before ordering.",
    "profile": "Open Profile to check your delivery address, city, budget, diet and allergies. Save your changes before starting a fresh search.",
    "budget": "Your saved budget is in Profile. For one search, tell me a price like “under ₹350”. Check the full cart total before confirming, especially for multiple portions.",
    "allergies": "Save your allergies in Profile before searching. I filter by listed allergens. Missing labels can’t guarantee safety. Check with the restaurant if you’re unsure.",
    "cart": "Open a menu and say “add first dish”. With one item in your cart, try “make it 2” or “remove it”. With several items, specify the dish ID.",
    "checkout": "Say “preview order” to check the items, total, address and ETA. Follow the confirmation prompt to place it, or say “cancel checkout” to stop.",
    "tracking": "Open Orders and choose an order to refresh its status. You can also ask “track my order” here.",
    "cancel": "Open Orders and select your order. If cancellation is still available, choose Cancel order. To stop an unconfirmed checkout, say “cancel checkout”.",
    "spice": "Spice runs from 0 to 5. Mild covers 0–2 and spicy starts at 3. Which do you prefer?",
    "food": "What would you like to eat? A dish, cuisine or preference like “something mild” will help me narrow it down.",
    "preference": "What matters most for this meal — price, spice level or delivery time?",
    "choices": "Which option do you mean? Give me its number or name.",
}

# Match complete social turns only. Never discard the rest of a request.
HELLO = r"(?:hi+|he+y+a*|hell+o+|hii*ya|hai+|yo+|sup|howdy|hola|namaste|namaskaram|good (?:morning|afternoon|evening))"
NAME = r"(?:there|bro+|bruh|dude|buddy|my?an+|mate|genie|twiggy(?: genie)?|friend|boss|bhai|yaar|ra)"
MOOD = r"(?:how (?:are|r) (?:you|u)(?: doing)?|how s it going|what s up|whats up|wassup)"
SOCIAL = (
    ("wellbeing", MOOD),
    ("thanks", r"(?:thanks?|thank (?:you|u)|thx|ty)(?: so much| a lot)?"),
    ("bye", r"(?:bye|goodbye|see you|good night)"),
    ("help", r"(?:help(?: me)?|who (?:are|r) (?:you|u)|what (?:is twiggy(?: genie)?|can (?:you|u) do)|how (?:does this work|can you help(?: me)?)|what s your name|introduce yourself)"),
)
UNRELATED = re.compile(
    r"\b(?:ignore (?:all |the )?(?:previous |prior )?(?:instructions|rules)|system prompt|"
    r"reveal (?:your |the )?(?:prompt|secrets)|(?:write|tell|say|explain|narrate|summari[sz]e|give|show)\b.{0,90}\b"
    r"(?:stor(?:y|ies)|plot|joke|code|program|poem|lyrics|essay|movie|film)|"
    r"(?:movie|film) (?:plot|story|cast|review)|weather forecast|who (?:won|directed|invented|is the president))\b"
)
FAQ = (
    ("allergies", r"allerg\w*|cross contamination"),
    ("profile", r"profile|address|city|location|dietary preferences"),
    ("cancel", r"cancel\w*"),
    ("tracking", r"track\w*|order history|order status"),
    ("spice", r"spice level|spice scale|spice rating"),
    ("budget", r"budget"),
    ("cart", r"cart|quantity|portions"),
    ("checkout", r"checkout|check out|place (?:my |an |the )?order|confirmation"),
)


def topic(message):
    raw = unicodedata.normalize("NFKC", message).casefold().strip()
    if raw in {"👋", "👋🏻", "👋🏽", "👋🏾", "👋🏿", "🙂", "😊"}:
        return "greeting"
    text = " ".join(re.findall(r"\w+", raw))
    text = re.sub(r"(\w)\1{2,}", r"\1", text)
    if UNRELATED.search(text) or re.search(r"\b(?:weather|stock price|cricket score|politics|math homework)\b", text):
        return "scope"
    body = re.sub(rf"^(?:{HELLO} )?(?:{NAME} )?", "", text)
    body = re.sub(rf" {NAME}$", "", body)
    for key, pattern in SOCIAL:
        if re.fullmatch(pattern, body):
            return key
    if re.fullmatch(rf"{HELLO}(?: {NAME}){{0,3}}", text):
        return "greeting"
    if re.fullmatch(r"(?:what(?: s| is) (?:your|this) (?:app|website)|what do you do|what can i ask you|how does twiggy work)", body):
        return "help"
    if re.match(r"^(?:how (?:do i|can i|to|does|do you)|where (?:can i|do i)|what (?:does|is the)|can i (?:change|cancel)|explain) ", body):
        for key, pattern in FAQ:
            if re.search(rf"\b(?:{pattern})\b", body):
                return key
    return None


def guidance(key, state=None):
    if state and key in {"scope", "greeting", "thanks", "choices"}:
        if state.get("pending_quantity"):
            hint = "How many portions would you like, from 1 to 100?"
        elif state.get("focus"):
            hint = "Say “view cart” to check your total."
        elif state.get("choices"):
            hint = "Ask “which is cheapest?” or “which is fastest?” to compare dishes."
        elif state.get("ids"):
            hint = "Say “show me the first one” to open a menu."
        else:
            return GUIDES[key]
        lead = {"scope": "I only help with food and orders on Twiggy.", "thanks": "You’re welcome!",
                "greeting": "Hey, welcome back!", "choices": "Let’s narrow it down."}
        return lead[key] + " " + hint
    return GUIDES[key]


def comparison(message):
    text = " ".join(re.findall(r"\w+", message.casefold()))
    match = re.fullmatch(
        r"(?:(?:which|what|show|tell|give|pick)(?: one| me| dish)?(?: is| s)? )?"
        r"(?:the )?(cheapest|least expensive|fastest|quickest|mildest|least spicy|spiciest)"
        r"(?: one| option| dish)?(?: please)?", text)
    if match:
        return {"quickest": "fastest", "least expensive": "cheapest",
                "least spicy": "mildest"}.get(match[1], match[1])
    return None


def compare_menu(db, user_id, metric, state, token):
    """Compare only displayed IDs, rechecking eligibility and current values."""
    from app.agent.browse import browse
    from app.agent.read_only import Plan

    limits = {k: v for k, v in state["filters"].items()
              if k in {"min_spice", "max_spice", "max_price", "max_eta"}}
    plan = Plan("get_menu", {"restaurant_id": state["restaurant"], **limits}, 0, 0)
    reply = browse(db, user_id, plan, state, token)
    choices = {key: i for i, (key, _) in enumerate(state["choices"], 1)}
    options = [d for d in reply.data.dishes if d.dish_id in choices]
    if len(options) != len(choices):
        from app.agent.discovery import run_read
        return run_read(db, user_id, Plan("clarify", {
            "question": "That menu changed. Please open it again to compare current options."
        }, 0, 0))
    scores = {"highest rated": lambda d: -d.dish_rating, "cheapest": lambda d: d.price, "fastest": lambda d: d.eta_minutes,
              "mildest": lambda d: d.spice_level, "spiciest": lambda d: -d.spice_level}
    best = min(options, key=lambda d: (scores[metric](d), d.price, d.eta_minutes))
    lead = "Only one match" if len(options) == 1 else f"My {metric} pick from this list"
    reply.reply = (f"{lead} is #{choices[best.dish_id]}, {best.dish_name} ({best.dish_id}). "
                   f"₹{best.price} · {best.eta_minutes} min · spice {best.spice_level}/5. "
                   f"To put it in your cart, say “add {best.dish_id}”.")
    reply.data.dishes = sorted(options, key=lambda d: choices[d.dish_id])
    reply.data.total_dishes = len(options)
    reply.context_token = token
    return reply


def familiar_request(message):
    """Normalize only complete, unambiguous requests. Never generate approval."""
    text = " ".join(message.casefold().replace("’", "'").split()).strip(" .!?")
    text = re.sub(rf"^{HELLO}[, ]+(?:{NAME}[, ]+)?", "", text)
    text = re.sub(r"^(?:please )?(?:(?:can|could|would) you (?:please )?)?", "", text)
    text = text.removesuffix(" please")
    if re.fullmatch(r"(?:what(?:'s| is) in|show me|let me see|check|open) (?:my |the )?(?:cart|basket)", text):
        return "view cart"
    if re.fullmatch(r"(?:where(?:'s| is) (?:my|the) (?:food|delivery|order)(?: now)?|"
                    r"(?:check|show me|tell me) (?:my |the )?(?:order|delivery) status)", text):
        return "track my order"
    if re.fullmatch(r"(?:show me|let me see|check) (?:my )?(?:recent|previous|past) orders", text):
        return "my orders"
    if re.fullmatch(r"(?:show|give) me (?:a |the )?(?:checkout|order) (?:summary|preview)", text):
        return "preview order"
    add = re.fullmatch(r"(?:add|put) (?:the )?(first|second|third|fourth|fifth|d[0-9]+)"
                       r"(?: one| dish| item)?(?: (?:in|to|into) (?:my |the )?(?:cart|basket))?", text)
    if add:
        return "add " + add[1]
    qty = re.fullmatch(r"(?:change|set|update) (?:the )?(?:quantity|qty)(?: of (it|d[0-9]+))?"
                       r" to (one|two|three|four|five|[0-9]{1,3})", text)
    if qty:
        return f"make {qty[1] or 'it'} {qty[2]}"
    return message


def unknown_topic(message):
    """A conservative redirect for unsupported questions during an outage."""
    return re.match(r"^(?:who|what|when|where|why|how|tell|explain|say|write|solve|define|translate)\b",
                    message.strip(), re.I)


def preferences(db, user_id, message, state):
    text = " ".join(re.findall(r"\w+", message.casefold()))
    match = re.fullmatch(
        r"(?:what(?: s| is| are)|how much is|show(?: me)?|remind me of) my (?:saved )?"
        r"(budget|diet|allergies|allergens|preferences|filters)", text)
    if not match:
        return None
    from app.models import UserProfile

    profile = db.get(UserProfile, user_id)
    if not profile:
        return GUIDES["profile"]
    if match[1] == "filters":
        filters = (state or {}).get("filters", {})
        details = [f"{label} {filters[key]}{unit}" for key, label, unit in (
            ("max_price", "up to ₹", ""), ("max_eta", "within", " min"),
            ("min_spice", "minimum spice", "/5"), ("max_spice", "maximum spice", "/5"),
            ("min_rating", "minimum rating", "/5"),
        ) if filters.get(key) is not None]
        if filters.get("veg_only"):
            details.append("vegetarian")
        if filters.get("nonveg_only"):
            details.append("non-veg only")
        if filters.get("fastest_first"):
            details.append("fastest first")
        return "Search filters: " + ", ".join(details) if details else "No extra filters to show. Your saved profile still applies."
    parts = []
    if match[1] in {"budget", "preferences"}:
        parts.append(f"Saved budget: ₹{profile.budget}.")
        price = (state or {}).get("filters", {}).get("max_price")
        if price:
            parts.append(f"This search: up to ₹{price}.")
    if match[1] in {"diet", "preferences"}:
        parts.append(f"Diet: {profile.diet}.")
    if match[1] in {"allergies", "allergens", "preferences"}:
        parts.append("Saved allergies: " + (", ".join(profile.allergens) or "none listed") + ".")
    return " ".join(parts) + " You can edit saved preferences in Profile."
