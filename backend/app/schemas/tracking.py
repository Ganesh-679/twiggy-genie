from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class OrderSummary(BaseModel):
    order_id: UUID
    status: str
    created_at: datetime
    total_amount: int
    eta_minutes: int
    can_cancel: bool


class TimelineEntry(BaseModel):
    status: str
    created_at: datetime


class PurchasedItem(BaseModel):
    dish_id: str
    restaurant_id: str
    dish_name: str
    restaurant_name: str
    quantity: int
    unit_price: int


class OrderDetails(OrderSummary):
    items: list[PurchasedItem]
    timeline: list[TimelineEntry]
