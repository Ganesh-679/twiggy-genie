"""Simulate elapsed delivery time using persisted placement timestamps."""
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Order, OrderEvent, OrderItem
from app.schemas.tracking import OrderDetails, OrderSummary, PurchasedItem, TimelineEntry

# Accelerated demo clock. The original distance-based ETA stays on the receipt.
STAGES = (
    ("PLACED", 0),
    ("ACCEPTED", 15),
    ("PREPARING", 45),
    ("OUT_FOR_DELIVERY", 90),
    ("DELIVERED", 120),
)
CANCELLABLE = {"PLACED", "ACCEPTED"}


def now_utc():
    return datetime.now(UTC)


def _record(db, order, status, timestamp):
    order.status = status
    db.add(OrderEvent(order_id=order.id, status=status, created_at=timestamp))


def _advance(db, order, now):
    # Caller holds the order row lock. Backfill every missed step once.
    if order.status in ("CANCELLED", "DELIVERED"):
        return
    current = next(i for i, stage in enumerate(STAGES) if stage[0] == order.status)
    for status, seconds in STAGES[current + 1:]:
        due = order.created_at + timedelta(seconds=seconds)
        if due > now:
            break
        _record(db, order, status, due)


def _summary(order):
    return OrderSummary(
        order_id=order.id, status=order.status, created_at=order.created_at,
        total_amount=order.total_amount, eta_minutes=order.eta_minutes,
        can_cancel=order.status in CANCELLABLE,
    )


def list_orders(db: Session, user_id: UUID, limit: int, offset: int):
    orders = db.scalars(
        select(Order).where(Order.user_id == user_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit).offset(offset).with_for_update()
    ).all()
    now = now_utc()
    for order in orders:
        _advance(db, order, now)
    db.flush()
    return [_summary(order) for order in orders]


def _owned_order(db, user_id, order_id):
    order = db.scalar(select(Order).where(
        Order.id == order_id, Order.user_id == user_id
    ).with_for_update().execution_options(populate_existing=True))
    if order is None:
        raise HTTPException(404, "Order not found")
    return order


def _details(db, order):
    db.flush()
    events = db.scalars(select(OrderEvent).where(
        OrderEvent.order_id == order.id
    ).order_by(OrderEvent.created_at, OrderEvent.id)).all()
    # An immediate cancellation can share the placement timestamp.
    events.sort(key=lambda e: (e.created_at, e.status == "CANCELLED"))
    items = db.scalars(select(OrderItem).where(
        OrderItem.order_id == order.id
    ).order_by(OrderItem.dish_id))
    return OrderDetails(
        **_summary(order).model_dump(),
        items=[PurchasedItem.model_validate(i, from_attributes=True) for i in items],
        timeline=[TimelineEntry.model_validate(e, from_attributes=True) for e in events],
    )


def track_order(db: Session, user_id: UUID, order_id: UUID) -> OrderDetails:
    order = _owned_order(db, user_id, order_id)
    _advance(db, order, now_utc())
    return _details(db, order)


def cancel_order(db: Session, user_id: UUID, order_id: UUID) -> OrderDetails:
    order = _owned_order(db, user_id, order_id)
    now = now_utc()
    _advance(db, order, now)
    if order.status in CANCELLABLE:
        _record(db, order, "CANCELLED", max(now, order.created_at))
    elif order.status != "CANCELLED":
        raise HTTPException(409, f"Cannot cancel an order in {order.status}")
    return _details(db, order)
