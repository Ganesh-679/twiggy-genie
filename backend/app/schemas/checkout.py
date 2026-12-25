from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictBool

from app.schemas.cart import CartView


class Destination(BaseModel):
    address_line: str
    city: str
    latitude: float
    longitude: float


class Quote(BaseModel):
    cart: CartView
    delivery_address: Destination
    eta_minutes: int


class Preview(Quote):
    confirmation_id: UUID
    expires_at: datetime


class PlaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation_id: UUID
    confirmed: StrictBool
    accept_over_budget: StrictBool = False
    extra_confirmation_id: UUID | None = None


class AskAgain(BaseModel):
    status: Literal["EXTRA_CONFIRMATION_REQUIRED"] = "EXTRA_CONFIRMATION_REQUIRED"
    confirmation_id: UUID
    extra_confirmation_id: UUID
    total_amount: int
    expires_at: datetime
    message: str


class Receipt(BaseModel):
    status: Literal["PLACED"] = "PLACED"
    order_id: UUID
    total_amount: int
    eta_minutes: int
