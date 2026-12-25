import pytest

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.rate_limit import RateLimiter
from app.main import app


def test_allowed_requests():

    limiter = RateLimiter()

    for _ in range(10):

        limiter.check(
            "127.0.0.1",
            "/api/auth/register"
        )


def test_registration_limit():

    limiter = RateLimiter()

    for _ in range(10):

        limiter.check(
            "127.0.0.1",
            "/api/auth/register"
        )

    with pytest.raises(HTTPException) as error:

        limiter.check(
            "127.0.0.1",
            "/api/auth/register"
        )

    assert error.value.status_code == 429


def test_login_limit():

    limiter = RateLimiter()

    for _ in range(20):

        limiter.check(
            "127.0.0.1",
            "/api/auth/login"
        )

    with pytest.raises(HTTPException) as error:

        limiter.check(
            "127.0.0.1",
            "/api/auth/login"
        )

    assert error.value.status_code == 429


def test_evaluation_limit():

    limiter = RateLimiter()

    for _ in range(120):

        limiter.check(
            "127.0.0.1",
            "/api/eval/token"
        )

    with pytest.raises(HTTPException) as error:

        limiter.check(
            "127.0.0.1",
            "/api/eval/token"
        )

    assert error.value.status_code == 429


def test_different_ips():

    limiter = RateLimiter()

    for _ in range(10):

        limiter.check(
            "192.168.1.1",
            "/api/auth/register"
        )

    limiter.check(
        "192.168.1.2",
        "/api/auth/register"
    )


def test_different_endpoints():

    limiter = RateLimiter()

    for _ in range(10):

        limiter.check(
            "127.0.0.1",
            "/api/auth/register"
        )

    limiter.check(
        "127.0.0.1",
        "/api/auth/login"
    )


def test_window_reset():

    limiter = RateLimiter()

    for _ in range(10):

        limiter.check(
            "127.0.0.1",
            "/api/auth/register"
        )

    limiter.window_start -= 61

    limiter.check(
        "127.0.0.1",
        "/api/auth/register"
    )

    assert limiter.requests[
        ("127.0.0.1", "/api/auth/register")
    ] == 1


def test_retry_after_header():

    limiter = RateLimiter()

    for _ in range(10):

        limiter.check(
            "127.0.0.1",
            "/api/auth/register"
        )

    with pytest.raises(HTTPException) as error:

        limiter.check(
            "127.0.0.1",
            "/api/auth/register"
        )

    assert "Retry-After" in error.value.headers

    assert int(error.value.headers["Retry-After"]) > 0


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/auth/register",
        "/api/auth/login",
        "/api/eval/token"
    ]
)
def test_api_rate_limit(monkeypatch, endpoint):

    limiter = RateLimiter()

    limiter.limits[endpoint] = 2

    monkeypatch.setattr(
        rate_limit,
        "limiter",
        limiter
    )

    with TestClient(app) as client:

        first = client.post(endpoint, json={})

        second = client.post(endpoint, json={})

        third = client.post(endpoint, json={})

        assert first.status_code == 422
        assert second.status_code == 422
        assert third.status_code == 429

        assert "retry-after" in third.headers