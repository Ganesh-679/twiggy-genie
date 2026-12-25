from uuid import UUID

import jwt

from fastapi import Depends, HTTPException, status

from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import User, RevokedToken


bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized_exception():

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )


def get_access_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db)
) -> dict:

    if credentials is None:
        raise unauthorized_exception()

    try:

        payload = decode_access_token(
            credentials.credentials
        )

        token_id = UUID(payload["jti"])

    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized_exception()

    revoked = db.get(
        RevokedToken,
        token_id
    )

    if revoked is not None:
        raise unauthorized_exception()

    return payload


def get_current_user(
    payload: dict = Depends(get_access_claims),
    db: Session = Depends(get_db)
) -> User:

    user_id = UUID(payload["sub"])

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise unauthorized_exception()

    return user