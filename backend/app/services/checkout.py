from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Address, Cart, CartItem, Dish, Order, OrderConfirmation,
    OrderEvent, OrderItem, Restaurant, UserProfile,
)
from app.schemas.cart import CartLine, CartView
from app.schemas.checkout import (
    AskAgain, Destination, PlaceRequest, Preview, Quote, Receipt,
)
from app.services.cart import blocked_reason, lock_owner
from app.services.delivery import calculate_distance, calculate_eta

PREVIEW_TTL = timedelta(minutes=5)


def now_utc():
    return datetime.now(UTC)


def _quote(db: Session, user_id: UUID) -> tuple[Cart, Quote]:
    # Caller holds the same owner lock used for all cart changes.
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id).with_for_update())
    if cart is None:
        raise HTTPException(409, "Cart is empty")
    profile = db.scalar(select(UserProfile).where(
        UserProfile.user_id == user_id
    ).with_for_update(read=True))
    address = db.scalar(select(Address).where(
        Address.user_id == user_id, Address.is_default.is_(True)
    ).with_for_update(read=True))
    if not profile or not address:
        raise HTTPException(409, "Complete your profile and delivery address")

    rows = db.execute(
        select(CartItem, Dish, Restaurant)
        .select_from(CartItem)
        .join(Dish, Dish.id == CartItem.dish_id)
        .join(Restaurant, Restaurant.id == Dish.restaurant_id)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.dish_id)
        .with_for_update(read=True)
    )
    lines = []
    eta = 0
    for item, dish, restaurant in rows:
        reason = blocked_reason(dish, restaurant, profile, address)
        if reason:
            raise HTTPException(409, reason)
        distance = calculate_distance(
            address.latitude, address.longitude, restaurant.lat, restaurant.lng
        )
        # Parallel preparation and delivery. Show when the last item arrives.
        eta = max(eta, calculate_eta(dish.prep_minutes, distance))
        lines.append(CartLine(
            dish_id=dish.id, dish_name=dish.name,
            restaurant_id=restaurant.id, restaurant_name=restaurant.name,
            quantity=item.quantity, unit_price=dish.price,
            subtotal=dish.price * item.quantity, blocked_reason=None,
        ))
    if not lines:
        raise HTTPException(409, "Cart is empty")
    total = sum(line.subtotal for line in lines)
    view = CartView(
        version=cart.version, items=lines,
        total_quantity=sum(line.quantity for line in lines),
        total_amount=total, budget=profile.budget,
        over_budget=total > profile.budget,
        requires_extra_confirmation=total > 2000,
    )
    return cart, Quote(
        cart=view, eta_minutes=eta,
        delivery_address=Destination.model_validate(address, from_attributes=True),
    )


def preview_order(db: Session, user_id: UUID) -> Preview:
    lock_owner(db, user_id)
    cart, quote = _quote(db, user_id)
    record = OrderConfirmation(
        user_id=user_id, cart_id=cart.id, cart_version=cart.version,
        total_amount=quote.cart.total_amount,
        requires_extra_confirmation=quote.cart.requires_extra_confirmation,
        snapshot={"quote": quote.model_dump(mode="json")},
        expires_at=now_utc() + PREVIEW_TTL,
    )
    db.add(record)
    db.flush()
    return Preview(
        **quote.model_dump(), confirmation_id=record.id, expires_at=record.expires_at
    )


def place_order(db: Session, user_id: UUID, request: PlaceRequest) -> Receipt | AskAgain:
    if not request.confirmed:
        raise HTTPException(409, "Explicit confirmation required")
    lock_owner(db, user_id)
    record = db.scalar(select(OrderConfirmation).where(
        OrderConfirmation.id == request.confirmation_id,
        OrderConfirmation.user_id == user_id,
    ).with_for_update())
    if record is None:
        raise HTTPException(404, "Confirmation not found")
    if record.used:
        raise HTTPException(409, "Confirmation already used")
    if record.expires_at <= now_utc():
        raise HTTPException(410, "Confirmation expired. Preview again")

    cart, quote = _quote(db, user_id)
    view = quote.cart
    if (
        cart.id != record.cart_id or cart.version != record.cart_version
        or view.total_amount != record.total_amount
        or view.requires_extra_confirmation != record.requires_extra_confirmation
        or quote.model_dump(mode="json") != record.snapshot.get("quote")
    ):
        raise HTTPException(409, "Order details changed. Preview again")
    if view.over_budget and not request.accept_over_budget:
        raise HTTPException(409, "Total exceeds your budget. Approve the higher total first")

    extra = request.extra_confirmation_id
    if view.requires_extra_confirmation:
        challenge = record.snapshot.get("challenge")
        if extra is None:
            # A retry of the first approval must never count as the second approval.
            if not challenge:
                challenge = str(uuid4())
                record.snapshot = {**record.snapshot, "challenge": challenge}
            return AskAgain(
                confirmation_id=record.id, extra_confirmation_id=UUID(challenge),
                total_amount=view.total_amount, expires_at=record.expires_at,
                message=f"Total is INR {view.total_amount}, above INR 2000. Confirm again?",
            )
        if str(extra) != challenge:
            raise HTTPException(409, "Invalid second confirmation")
        record.extra_confirmed = True
    elif extra is not None:
        raise HTTPException(422, "Unexpected second confirmation")

    # Check again after waiting for any catalogue or address locks.
    if record.expires_at <= now_utc():
        raise HTTPException(410, "Confirmation expired. Preview again")
    record.used = True
    order = Order(
        user_id=user_id, confirmation_id=record.id, total_amount=view.total_amount,
        status="PLACED", eta_minutes=quote.eta_minutes,
        delivery_address=quote.delivery_address.model_dump(mode="json"),
    )
    db.add(order)
    db.flush()
    for line in view.items:
        db.add(OrderItem(
            order_id=order.id, dish_id=line.dish_id, dish_name=line.dish_name,
            restaurant_id=line.restaurant_id, restaurant_name=line.restaurant_name,
            unit_price=line.unit_price, quantity=line.quantity,
        ))
    db.add(OrderEvent(order_id=order.id, status="PLACED"))
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.version += 1
    db.flush()
    return Receipt(
        order_id=order.id, total_amount=view.total_amount, eta_minutes=quote.eta_minutes
    )
