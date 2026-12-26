from uuid import UUID

import jwt

from fastapi import Depends, HTTPException, status

from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, PendingRollbackError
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

    # Retry only the initial read, never the operation being authorised.
    for attempt in range(2):
        try:
            payload = decode_access_token(credentials.credentials)
            token_id = UUID(payload["jti"])
        except (jwt.InvalidTokenError, ValueError):
            raise unauthorized_exception()

        try:
            revoked = db.get(RevokedToken, token_id)
        except PendingRollbackError as exc:
            # The connection owner must end the outer transaction.
            raise _auth_unavailable() from exc
        except DBAPIError as exc:
            if not _connection_failure(exc):
                raise
            db.invalidate()
            # A connection-bound session cannot recover its caller's savepoint.
            # A new connection would also lose the caller's uncommitted data.
            if attempt or isinstance(db.bind, Connection):
                raise _auth_unavailable() from exc
            continue

        if revoked is not None:
            raise unauthorized_exception()
        return payload


def _connection_failure(exc: DBAPIError) -> bool:
    if exc.connection_invalidated:
        return True
    if not isinstance(exc, (InterfaceError, OperationalError)):
        return False
    cause = exc.orig
    return (
        isinstance(cause, OSError)
        or isinstance(cause.__cause__, OSError)
        or str(cause).lower() == "network error"
    )


def _auth_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Database temporarily unavailable. Please try again in a few seconds.",
        headers={"Retry-After": "5", "Cache-Control": "no-store"},
    )


def get_current_user(
    payload: dict = Depends(get_access_claims),
    db: Session = Depends(get_db)
) -> User:

    user_id = UUID(payload["sub"])

    try:
        user = db.get(User, user_id)
    except PendingRollbackError as exc:
        raise _auth_unavailable() from exc
    except DBAPIError as exc:
        if not _connection_failure(exc):
            raise
        db.invalidate()
        raise _auth_unavailable() from exc

    if user is None or not user.is_active:
        raise unauthorized_exception()

    return user