from unittest.mock import Mock, call
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from sqlalchemy.exc import InterfaceError, OperationalError

from app.core import dependencies as auth


@pytest.fixture
def claims(monkeypatch):
    value = {"jti": str(uuid4()), "sub": str(uuid4())}
    monkeypatch.setattr(auth, "decode_access_token", Mock(return_value=value))
    return value


def timeout():
    original = Exception("network error")
    original.__cause__ = TimeoutError("The read operation timed out")
    return InterfaceError(None, None, original)


def test_reconnect_and_recheck(claims):
    db = Mock()
    db.get.side_effect = [timeout(), None]
    assert auth.get_access_claims(Mock(), db) == claims
    lookup = call.get(auth.RevokedToken, auth.UUID(claims["jti"]))
    assert db.mock_calls == [lookup, call.invalidate(), lookup]


def test_outage_denies_access(claims):
    db = Mock()
    db.get.side_effect = [timeout(), OperationalError(None, None, ConnectionResetError())]
    with pytest.raises(HTTPException) as exc:
        auth.get_access_claims(Mock(), db)
    assert exc.value.status_code == 503
    assert exc.value.headers["Retry-After"] == "5"
    assert db.get.call_count == db.invalidate.call_count == 2
    db.commit.assert_not_called()


def test_revoked_after_timeout(claims):
    db = Mock()
    db.get.side_effect = [timeout(), object()]
    with pytest.raises(HTTPException) as exc:
        auth.get_access_claims(Mock(), db)
    assert exc.value.status_code == 401


def test_expired_before_retry(claims):
    db = Mock()
    db.get.side_effect = timeout()
    auth.decode_access_token.side_effect = [claims, jwt.ExpiredSignatureError()]
    with pytest.raises(HTTPException) as exc:
        auth.get_access_claims(Mock(), db)
    assert exc.value.status_code == 401
    assert db.get.call_count == 1


def test_unrelated_failure_propagates(claims):
    db = Mock()
    db.get.side_effect = InterfaceError(None, None, Exception("bad parameter"))
    with pytest.raises(InterfaceError):
        auth.get_access_claims(Mock(), db)
    db.invalidate.assert_not_called()


def test_user_lookup_outage(claims):
    db = Mock()
    db.get.side_effect = timeout()
    with pytest.raises(HTTPException) as exc:
        auth.get_current_user(claims, db)
    assert exc.value.status_code == 503
    db.invalidate.assert_called_once()


def test_lost_outer_transaction_does_not_retry(claims):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite://")
    with engine.connect() as connection:
        outer = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
                def disconnect(*args):
                    db.connection()
                    connection.invalidate()
                    raise timeout()

                db.get = Mock(side_effect=disconnect)
                with pytest.raises(HTTPException) as err:
                    auth.get_access_claims(Mock(), db)
                assert err.value.status_code == 503
                assert err.value.headers["Retry-After"] == "5"
                db.get.assert_called_once()
                assert outer.is_active
        finally:
            outer.rollback()
    engine.dispose()


def test_already_invalid_transaction_denies_access(claims):
    from sqlalchemy.exc import PendingRollbackError

    db = Mock()
    db.get.side_effect = PendingRollbackError("invalid transaction")
    with pytest.raises(HTTPException) as err:
        auth.get_access_claims(Mock(), db)
    assert err.value.status_code == 503
    db.get.assert_called_once()
    db.commit.assert_not_called()
