"""Phase 7. Propose one read-only action. Never execute model output here."""
from dataclasses import dataclass
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.schemas.mcp_tools import Empty, Menu, Search

ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"


class PlanningError(Exception):
    pass


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=220)


ACTIONS = {
    "search_restaurants": (Search, "Find restaurants. Use max_price in INR and max_eta in minutes."),
    "get_menu": (Menu, "Get eligible dishes using a known restaurant ID."),
    "view_cart": (Empty, "Read the current cart."),
    "clarify": (Question, "Ask one short question when a key detail is missing."),
}
TOOLS = [
    {"type": "function", "function": {
        "name": name, "description": description, "parameters": schema.model_json_schema()
    }}
    for name, (schema, description) in ACTIONS.items()
]
SYSTEM = (
    "You are Twiggy Genie, a food discovery planner. Select one function. "
    "Respect explicit limits and vegetarian requests. Put food names in query. "
    "Never invent IDs or claim an action was completed. If ambiguous, ask one "
    "question with clarify. You cannot place, cancel or modify orders."
)


@dataclass(frozen=True)
class Plan:
    name: Literal["search_restaurants", "get_menu", "view_cart", "clarify"]
    arguments: dict
    prompt_tokens: int | None
    completion_tokens: int | None


def parse_plan(data):
    try:
        calls = data["choices"][0]["message"]["tool_calls"]
        if not isinstance(calls, list) or len(calls) != 1:
            raise PlanningError("Expected exactly one tool call.")
        fn = calls[0]["function"]
        name = fn["name"]
        if name not in ACTIONS:
            raise PlanningError("Requested action is unavailable.")
        schema = ACTIONS[name][0]
        args = schema.model_validate_json(fn["arguments"], strict=True)
        if isinstance(args, (Search, Menu)) and args.min_spice > args.max_spice:
            raise PlanningError("Invalid spice range.")
        usage = data.get("usage") or {}
        return Plan(name, args.model_dump(exclude_unset=True, exclude_none=True),
                    usage.get("prompt_tokens"), usage.get("completion_tokens"))
    except (KeyError, TypeError, AttributeError, IndexError, ValidationError):
        raise PlanningError("Model returned an invalid tool call.") from None


def plan_read(text, *, api_key, model=DEFAULT_MODEL, transport=None):
    if not api_key or not api_key.strip():
        raise PlanningError("GROQ_API_KEY is missing.")
    if not 1 <= len(text.strip()) <= 2000:
        raise PlanningError("Enter a request of 1 to 2000 characters.")
    body = {
        "model": model, "temperature": 0, "tools": TOOLS, "tool_choice": "required",
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}],
    }
    try:
        with httpx.Client(timeout=30, transport=transport) as client:
            response = client.post(ENDPOINT, json=body,
                                   headers={"Authorization": "Bearer " + api_key.strip()})
        if response.status_code != 200:
            reason = {401: "Check the API key.", 403: "Check model permissions.",
                      429: "Rate limit reached. Wait before retrying.",
                      400: "Check the model and tool format."}
            raise PlanningError(f"Groq HTTP {response.status_code}. " +
                                reason.get(response.status_code, "Check provider availability."))
        return parse_plan(response.json())
    except httpx.RequestError:
        raise PlanningError("Network error reaching Groq.") from None
    except (ValueError, UnicodeError):
        raise PlanningError("Invalid provider response or key encoding.") from None
