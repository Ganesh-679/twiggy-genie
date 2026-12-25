import os

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import jwt

from dotenv import load_dotenv
from pwdlib import PasswordHash


ROOT_DIR = Path(__file__).resolve().parents[3]

load_dotenv(ROOT_DIR / ".env")


ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 60
ISSUER = "twiggy-genie"
AUDIENCE = "twiggy-api"

password_hasher = PasswordHash.recommended()


def get_secret_key() -> str:

    secret_key = os.getenv("JWT_SECRET_KEY")

    if not secret_key or len(secret_key) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY is missing or too short"
        )

    return secret_key


def hash_password(password: str) -> str:

    return password_hasher.hash(password)


def verify_password(
    password: str,
    hashed_password: str
) -> bool:

    return password_hasher.verify(
        password,
        hashed_password
    )


def create_access_token(user_id: UUID) -> str:

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(
            minutes=ACCESS_TOKEN_MINUTES
        ),
        "jti": str(uuid4()),
        "iss": ISSUER,
        "aud": AUDIENCE,
        "type": "access"
    }

    return jwt.encode(
        payload,
        get_secret_key(),
        algorithm=ALGORITHM
    )


def decode_access_token(token: str) -> dict:

    payload = jwt.decode(
        token,
        get_secret_key(),
        algorithms=[ALGORITHM],
        issuer=ISSUER,
        audience=AUDIENCE,
        options={
            "require": [
                "sub",
                "iat",
                "exp",
                "jti",
                "iss",
                "aud",
                "type"
            ]
        }
    )

    if payload["type"] != "access":
        raise jwt.InvalidTokenError(
            "Invalid token type"
        )

    try:
        UUID(payload["sub"])
        UUID(payload["jti"])

    except (ValueError, TypeError, AttributeError):
        raise jwt.InvalidTokenError(
            "Invalid token identifier"
        ) from None

    return payload