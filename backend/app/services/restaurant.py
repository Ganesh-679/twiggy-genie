from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Restaurant, Address
from app.services.search import search_food


def search_restaurants(
    db: Session,
    user_id: UUID,
    query: str | None = None,
    cuisine: str | None = None,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    min_spice: int = 0,
    max_spice: int = 5,
    veg_only: bool = False,
    limit: int = 20,
    offset: int = 0
):

    food = search_food(
        db=db,
        user_id=user_id,
        query=query,
        cuisine=cuisine,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        min_spice=min_spice,
        max_spice=max_spice,
        veg_only=veg_only,
        limit=None
    )

    restaurants = {}

    for item in food["results"]:

        restaurant_id = item["restaurant_id"]

        if restaurant_id not in restaurants:

            restaurants[restaurant_id] = {
                "restaurant_id": restaurant_id,
                "name": item["restaurant_name"],
                "city": item["city"],
                "cuisine": item["cuisine"],
                "rating": item["restaurant_rating"],
                "distance_km": item["distance_km"],
                "minimum_price": item["price"],
                "fastest_eta": item["eta_minutes"],
                "matching_dishes": 0,
                "is_open": True
            }

        current = restaurants[restaurant_id]

        current["matching_dishes"] += 1

        current["minimum_price"] = min(
            current["minimum_price"],
            item["price"]
        )

        current["fastest_eta"] = min(
            current["fastest_eta"],
            item["eta_minutes"]
        )

    results = list(restaurants.values())

    results.sort(
        key=lambda item: (
            -item["rating"],
            item["fastest_eta"],
            item["minimum_price"],
            item["restaurant_id"]
        )
    )

    return {
        "city": food["city"],
        "total": len(results),
        "limit": limit,
        "offset": offset,
        "restaurants": results[offset:offset + limit]
    }


def get_menu(
    db: Session,
    user_id: UUID,
    restaurant_id: str,
    max_price: int | None = None,
    max_eta: int | None = None,
    min_spice: int = 0,
    max_spice: int = 5
):

    restaurant = db.get(
        Restaurant,
        restaurant_id
    )

    if restaurant is None:
        raise LookupError("Restaurant not found")

    address = db.scalar(
        select(Address).where(
            Address.user_id == user_id,
            Address.is_default.is_(True)
        )
    )

    if address is None:
        raise ValueError("Please add a delivery address")

    if restaurant.city != address.city:
        raise ValueError(
            "Restaurant is outside your delivery city"
        )

    if not restaurant.is_open:
        raise ValueError("Restaurant is closed")

    food = search_food(
        db=db,
        user_id=user_id,
        restaurant_id=restaurant_id,
        max_price=max_price,
        max_eta=max_eta,
        min_spice=min_spice,
        max_spice=max_spice,
        limit=None
    )

    return {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "rating": restaurant.rating,
        "is_open": restaurant.is_open,
        "total_dishes": food["total"],
        "dishes": food["results"]
    }