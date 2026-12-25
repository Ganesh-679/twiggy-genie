"""Run from backend with python -m scripts.check_groq."""
import os
from pathlib import Path

from dotenv import load_dotenv

from app.agent.read_only import DEFAULT_MODEL, PlanningError, plan_read


def main():
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    model = os.getenv("GROQ_MODEL") or DEFAULT_MODEL
    prompt = "Find vegetarian restaurants with meals costing at most 300 rupees and delivery within 30 minutes."
    try:
        plan = plan_read(prompt, api_key=os.getenv("GROQ_API_KEY"), model=model)
    except PlanningError as error:
        raise SystemExit(str(error)) from None
    print("Model:", model)
    print("Selected tool:", plan.name)
    print("Arguments:", plan.arguments)
    print("Prompt and completion tokens:", plan.prompt_tokens, plan.completion_tokens)
    expected = {"veg_only": True, "max_price": 300, "max_eta": 30}
    if plan.name != "search_restaurants" or not expected.items() <= plan.arguments.items():
        raise SystemExit("Model responded but missed a search constraint.")
    print("LIVE TOOL SELECTION PASSED")


if __name__ == "__main__":
    main()
