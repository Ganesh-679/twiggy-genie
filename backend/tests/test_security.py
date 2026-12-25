import secrets
from uuid import uuid4

import jwt
import pytest

from app.core import security


@pytest.fixture(autouse=True)
def test_secret(monkeypatch):

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        secrets.token_hex(32)
    )


def test_password_hashing():

    password = "Example@12345"

    hashed = security.hash_password(password)

    assert hashed != password
    assert hashed.startswith("$argon2")


def test_correct_password():

    hashed = security.hash_password("Example@12345")

    assert security.verify_password(
        "Example@12345",
        hashed
    )


def test_wrong_password():

    hashed = security.hash_password("Example@12345")

    assert not security.verify_password(
        "WrongPassword",
        hashed
    )


def test_unique_password_hashes():

    first = security.hash_password("Example@12345")
    second = security.hash_password("Example@12345")

    assert first != second


def test_token_creation():

    user_id = uuid4()

    token = security.create_access_token(user_id)

    assert isinstance(token, str)
    assert len(token.split(".")) == 3


def test_token_decoding():

    user_id = uuid4()

    token = security.create_access_token(user_id)

    payload = security.decode_access_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert payload["iss"] == "twiggy-genie"
    assert payload["aud"] == "twiggy-api"


def test_invalid_token():

    with pytest.raises(jwt.InvalidTokenError):

        security.decode_access_token(
            "invalid.token.value"
        )


def test_expired_token(monkeypatch):

    monkeypatch.setattr(
        security,
        "ACCESS_TOKEN_MINUTES",
        -1
    )

    token = security.create_access_token(uuid4())

    with pytest.raises(jwt.ExpiredSignatureError):

        security.decode_access_token(token)


def test_unique_token_ids():

    user_id = uuid4()

    token1 = security.create_access_token(user_id)
    token2 = security.create_access_token(user_id)

    payload1 = security.decode_access_token(token1)
    payload2 = security.decode_access_token(token2)

    assert payload1["jti"] != payload2["jti"]


def test_missing_secret(monkeypatch):

    monkeypatch.delenv(
        "JWT_SECRET_KEY",
        raising=False
    )

    with pytest.raises(RuntimeError):

        security.get_secret_key()


def test_short_secret(monkeypatch):

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "short"
    )

    with pytest.raises(RuntimeError):

        security.get_secret_key()


def test_wrong_signing_key(monkeypatch):

    token = security.create_access_token(uuid4())

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        secrets.token_hex(32)
    )

    with pytest.raises(jwt.InvalidSignatureError):

        security.decode_access_token(token)