from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.cart import AddItem, CartView, SetQuantity
from app.services.cart import edit_cart, view_cart

router = APIRouter(prefix="/api/cart", tags=["Cart"])
Account = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


def _save(db, user, action, dish_id=None, quantity=None):
    try:
        result = edit_cart(db, user.id, action, dish_id, quantity)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.get("")
def get_cart(user: Account, db: Database) -> CartView:
    return view_cart(db, user.id)


@router.post("/items")
def add_item(body: AddItem, user: Account, db: Database) -> CartView:
    return _save(db, user, "add", body.dish_id, body.quantity)


@router.patch("/items/{dish_id}")
def change_quantity(dish_id: str, body: SetQuantity, user: Account, db: Database) -> CartView:
    return _save(db, user, "set", dish_id, body.quantity)


@router.delete("/items/{dish_id}")
def remove_item(dish_id: str, user: Account, db: Database) -> CartView:
    return _save(db, user, "remove", dish_id)


@router.delete("")
def clear_cart(user: Account, db: Database) -> CartView:
    return _save(db, user, "clear")
