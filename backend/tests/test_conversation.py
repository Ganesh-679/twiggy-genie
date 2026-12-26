import json
from unittest.mock import Mock

import httpx
import pytest

from app.agent import conversation as support
from app.agent.read_only import ProviderLimit, plan_read


@pytest.mark.parametrize("message", ["Hi", "Hey Genie!", "Good evening", "How can you help me?"])
def test_greeting_is_local(message):
    plan = support.small_talk(message)
    assert plan.name == "clarify" and plan.prompt_tokens == 0


def test_cooldown(monkeypatch):
    clock = Mock(return_value=50)
    monkeypatch.setattr(support, "monotonic", clock)
    monkeypatch.setattr(support, "_paused_until", {})
    planner = Mock(side_effect=[ProviderLimit(864), "resumed"])
    for _ in range(2):
        with pytest.raises(ProviderLimit):
            support.available_plan(planner, "some food", "test", "example", {})
    assert planner.call_count == 1
    clock.return_value = 915
    assert support.available_plan(planner, "more food", "test", "example", {}) == "resumed"


def test_model_refinement():
    prior = dict(veg_only=True, query="noodles", max_price=250)

    def fake(request):
        data = json.loads(request.content)
        assert "noodles" in data["messages"][-2]["content"]
        assert any(t["function"]["name"] == "refine_search" for t in data["tools"])
        call = {"function": {"name": "refine_search", "arguments": '{"max_eta":25}'}}
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [call]}}]})

    result = plan_read("Can I get those in 25 minutes?", api_key="test", filters=prior,
                       transport=httpx.MockTransport(fake))
    assert result.arguments == {**prior, "max_eta": 25}


@pytest.mark.parametrize("text", [
    "no peanuts please", "chicken without dairy", "buy it for 300", "cancel my order",
    "make it 4", "pay 300", "add a dosa", "not spicy", "hello, place my order",
])
def test_no_unsafe_guess(text):
    assert support.small_talk(text) is None
    result = support.catalogue_plan(Mock(), None, text, {})
    assert result is None or result.name == "clarify"


def test_no_private_history():
    state = {"search_page": True, "filters": {"query": "idli", "offset": 9},
             "sub": "private", "ids": ["R001"], "order": "private"}
    assert support.previous_search(state) == {"query": "idli"}
    assert not support.previous_search({**state, "version": 10})
