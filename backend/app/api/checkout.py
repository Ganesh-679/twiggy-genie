from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.checkout import AskAgain, PlaceRequest, Preview, Receipt
from app.services.checkout import place_order, preview_order

router = APIRouter(prefix="/api/orders", tags=["Checkout"])
Account = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


@router.post("/preview")
def preview(user: Account, db: Database, response: Response) -> Preview:
    response.headers["Cache-Control"] = "no-store"
    try:
        result = preview_order(db, user.id)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.post("/place")
def place(body: PlaceRequest, user: Account, db: Database, response: Response) -> Receipt | AskAgain:
    response.headers["Cache-Control"] = "no-store"
    try:
        result = place_order(db, user.id, body)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
