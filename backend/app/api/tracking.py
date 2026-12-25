from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.tracking import OrderDetails, OrderSummary
from app.services.tracking import cancel_order, list_orders, track_order

router = APIRouter(prefix="/api/orders", tags=["Order tracking"])
Account = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


def _run(db, response, operation, *args):
    response.headers["Cache-Control"] = "no-store"
    try:
        result = operation(db, *args)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.get("")
def history(
    user: Account, db: Database, response: Response,
    limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
) -> list[OrderSummary]:
    return _run(db, response, list_orders, user.id, limit, offset)


@router.get("/{order_id}")
def track(order_id: UUID, user: Account, db: Database, response: Response) -> OrderDetails:
    return _run(db, response, track_order, user.id, order_id)


@router.post("/{order_id}/cancel")
def cancel(order_id: UUID, user: Account, db: Database, response: Response) -> OrderDetails:
    return _run(db, response, cancel_order, user.id, order_id)
