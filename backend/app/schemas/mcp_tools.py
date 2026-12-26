from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.checkout import AskAgain, Receipt

Spice = Annotated[int, Field(ge=0, le=5)]
Rating = Annotated[float, Field(ge=0, le=5)]
Positive = Annotated[int, Field(gt=0)]
Text = Annotated[str, Field(max_length=100)]


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Filters(Empty):
    max_price: Positive | None = None
    max_eta: Positive | None = None
    min_spice: Spice = 0
    max_spice: Spice = 5


class Search(Filters):
    cheapest_first: bool = False
    fastest_first: bool = False
    query: Text | None = None
    cuisine: Text | None = None
    min_rating: Rating = 0
    veg_only: bool = False
    nonveg_only: bool = False
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


class Menu(Filters):
    restaurant_id: str = Field(min_length=1, max_length=10)


class OrderRef(Empty):
    order_id: UUID


class RestaurantInfo(BaseModel):
    restaurant_id: str
    city: str
    cuisine: str
    rating: float
    is_open: bool


class DishExample(BaseModel):
    name: str
    price: int
    eta: int
    diet: str
    spice: int


class Match(RestaurantInfo):
    example: DishExample | None = None
    name: str
    distance_km: float
    minimum_price: int
    fastest_eta: int
    matching_dishes: int


class Matches(BaseModel):
    portions: int = 1
    dish_query: bool = False
    city: str
    total: int
    limit: int
    offset: int
    restaurants: list[Match]


class MenuItem(BaseModel):
    dish_id: str
    dish_name: str
    dish_rating: float
    price: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    prep_minutes: int
    distance_km: float
    eta_minutes: int


class MenuResult(RestaurantInfo):
    portions: int = Field(1, ge=1, le=100)
    pick_id: str | None = None
    restaurant_name: str
    total_dishes: int
    dishes: list[MenuItem]


class Placement(BaseModel):
    # Use the two existing response types in an object-rooted output schema.
    result: Receipt | AskAgain
