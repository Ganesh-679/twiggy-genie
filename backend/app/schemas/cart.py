from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Quantity = Annotated[int, Field(strict=True, ge=1, le=100)]


class SetQuantity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: Quantity


class AddItem(SetQuantity):
    dish_id: str = Field(min_length=1, max_length=10)
    quantity: Quantity = 1


class CartLine(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    unit_price: int
    quantity: int
    subtotal: int
    blocked_reason: str | None


class CartView(BaseModel):
    version: int
    items: list[CartLine]
    total_quantity: int
    total_amount: int
    budget: int | None
    over_budget: bool
    requires_extra_confirmation: bool
