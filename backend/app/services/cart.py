from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.guardrails.food_safety import is_dish_allowed
from app.models import Address, Cart, CartItem, Dish, Restaurant, User, UserProfile
from app.schemas.cart import CartLine, CartView


def lock_owner(db: Session, user_id: UUID) -> None:
    # A cart may not exist yet. Lock the existing user row before creating it.
    owner = db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    if owner is None:
        raise HTTPException(401, "Account unavailable")


def blocked_reason(dish, restaurant, profile, address) -> str | None:
    if profile is None or address is None:
        return "Set your profile and default address first"
    if not is_dish_allowed(dish, profile):
        return "Dish conflicts with your diet or allergens"
    if not restaurant.is_open:
        return "Restaurant is closed"
    if restaurant.city.strip().casefold() != address.city.strip().casefold():
        return "Restaurant is outside your delivery city"
    return None


def _context(db, user_id):
    profile = db.get(UserProfile, user_id)
    address = db.scalar(select(Address).where(
        Address.user_id == user_id, Address.is_default.is_(True)
    ))
    return profile, address


def view_cart(db: Session, user_id: UUID) -> CartView:
    profile, address = _context(db, user_id)
    # One query keeps the version and line items in the same snapshot.
    rows = db.execute(
        select(Cart.version, CartItem, Dish, Restaurant)
        .select_from(Cart)
        .outerjoin(CartItem, CartItem.cart_id == Cart.id)
        .outerjoin(Dish, Dish.id == CartItem.dish_id)
        .outerjoin(Restaurant, Restaurant.id == Dish.restaurant_id)
        .where(Cart.user_id == user_id)
        .order_by(CartItem.dish_id)
    )
    version = 0
    items = []
    for version, item, dish, restaurant in rows:
        if item is None:
            continue
        items.append(CartLine(
            dish_id=dish.id, dish_name=dish.name,
            restaurant_id=restaurant.id, restaurant_name=restaurant.name,
            unit_price=dish.price, quantity=item.quantity,
            subtotal=item.quantity * dish.price,
            blocked_reason=blocked_reason(dish, restaurant, profile, address),
        ))
    total = sum(line.subtotal for line in items)
    budget = profile.budget if profile else None
    return CartView(
        version=version, items=items,
        total_quantity=sum(line.quantity for line in items),
        total_amount=total, budget=budget,
        over_budget=budget is not None and total > budget,
        requires_extra_confirmation=total > 2000,
    )


def edit_cart(
    db: Session, user_id: UUID,
    action: Literal["add", "set", "remove", "clear"],
    dish_id: str | None = None, quantity: int | None = None,
) -> CartView:
    if action not in ("add", "set", "remove", "clear"):
        raise HTTPException(422, "Unknown cart operation")
    if action in ("add", "set") and (
        type(quantity) is not int or not 1 <= quantity <= 100
    ):
        raise HTTPException(422, "Quantity must be an integer from 1 to 100")

    lock_owner(db, user_id)
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id))
    existing_cart = cart is not None
    lines = list(db.scalars(select(CartItem).where(
        CartItem.cart_id == cart.id
    ))) if cart else []
    item = next((line for line in lines if line.dish_id == dish_id), None)

    if action in ("remove", "set") and item is None:
        raise HTTPException(404, "Dish is not in your cart")

    if action == "clear":
        if not lines:
            return view_cart(db, user_id)
        for line in lines:
            db.delete(line)
    elif action == "remove":
        db.delete(item)
    else:
        dish = db.get(Dish, dish_id) if dish_id else None
        if dish is None:
            raise HTTPException(404, "Dish not found")
        restaurant = db.get(Restaurant, dish.restaurant_id)
        reason = blocked_reason(dish, restaurant, *_context(db, user_id))
        if reason:
            raise HTTPException(409, reason)
        new_qty = quantity + item.quantity if item and action == "add" else quantity
        if new_qty > 100:
            raise HTTPException(422, "Maximum 100 portions per dish")
        if item and new_qty == item.quantity:
            return view_cart(db, user_id)
        if cart is None:
            cart = Cart(user_id=user_id, version=1)
            db.add(cart)
            db.flush()
        if item:
            item.quantity = new_qty
        else:
            db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=new_qty))

    # The first addition creates version 1. Every subsequent change invalidates previews.
    if existing_cart:
        cart.version += 1
    db.flush()
    return view_cart(db, user_id)
