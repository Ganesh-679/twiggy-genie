from unittest.mock import Mock

import httpx
import pytest

from app.agent import read_only as planner
from app.api import chat
from fastapi import HTTPException


def run(monkeypatch, responses):
    wait = Mock()
    monkeypatch.setattr(planner, "sleep", wait)
    transport = httpx.MockTransport(lambda req: responses.pop(0))
    return wait, lambda: planner.plan_read("show cart", api_key="fake", transport=transport)


def limited(delay):
    headers = {} if delay is None else {"Retry-After": delay}
    return httpx.Response(429, headers=headers, text="sensitive upstream content")


def test_short_delay_then_success(monkeypatch):
    call = {"function": {"name": "view_cart", "arguments": "{}"}}
    ok = httpx.Response(200, json={"choices": [{"message": {"tool_calls": [call]}}]})
    wait, request = run(monkeypatch, [limited("1.4"), ok])
    assert request().name == "view_cart"
    wait.assert_called_once_with(2)


def test_retry_once(monkeypatch):
    wait, request = run(monkeypatch, [limited("2"), limited("8")])
    with pytest.raises(planner.ProviderLimit) as err:
        request()
    wait.assert_called_once_with(2)
    assert err.value.delay == 8
    assert "sensitive" not in str(err.value)


@pytest.mark.parametrize("header", [None, "bad", "-1", "nan", "inf", "300"])
def test_no_blind_retry(monkeypatch, header):
    wait, request = run(monkeypatch, [limited(header)])
    with pytest.raises(planner.ProviderLimit):
        request()
    wait.assert_not_called()


def test_limit_reaches_api(monkeypatch):
    from app.agent import conversation

    # This simulated 429 must not put subsequent chat tests into catalogue mode.
    monkeypatch.setattr(conversation, "_paused_until", {})
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setattr(chat, "chat_limit", Mock())
    monkeypatch.setattr(chat, "plan_read", Mock(side_effect=planner.ProviderLimit(90)))
    db = Mock()
    with pytest.raises(HTTPException) as err:
        chat.chat(chat.ChatRequest(message="Find food"), Mock(), Mock(headers={}), Mock(), db)
    assert err.value.status_code == 429
    assert err.value.headers["Retry-After"] == "90"
    assert err.value.headers["X-Twiggy-Limit"] == "provider"
    db.commit.assert_not_called()
