from uuid import UUID

from sqlalchemy import select, or_
from sqlalchemy.orm import Session

from app.models import (
    Restaurant,
    Dish,
    Address,
    UserProfile
)

from app.services.delivery import (
    calculate_distance,
    calculate_eta
)

from app.guardrails.food_safety import (
    is_dish_allowed
)


def search_food(
    db: Session,
    user_id: UUID,
    query: str | None = None,
    cuisine: str | None = None,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    min_spice: int = 0,
    max_spice: int = 5,
    restaurant_id: str | None = None,
    veg_only: bool = False,
    limit: int | None = 20,
    offset: int = 0
):

    profile = db.get(
        UserProfile,
        user_id
    )

    if profile is None:
        raise ValueError(
            "Please complete your food preferences"
        )

    address = db.scalar(
        select(Address).where(
            Address.user_id == user_id,
            Address.is_default.is_(True)
        )
    )

    if address is None:
        raise ValueError(
            "Please add a delivery address"
        )

    if min_spice > max_spice:
        raise ValueError(
            "Minimum spice cannot exceed maximum spice"
        )

    budget = profile.budget

    if max_price is not None:
        budget = min(budget, max_price)

    statement = (
        select(Dish, Restaurant)
        .join(
            Restaurant,
            Dish.restaurant_id == Restaurant.id
        )
        .where(
            Restaurant.city == address.city,
            Restaurant.is_open.is_(True),
            Dish.price <= budget,
            Restaurant.rating >= min_rating,
            Dish.spice_level >= min_spice,
            Dish.spice_level <= max_spice
        )
    )

    if query and query.strip():

        keyword = query.strip()

        statement = statement.where(
            or_(
                Dish.name.icontains(
                    keyword, autoescape=True
                ),
                Restaurant.name.icontains(
                    keyword, autoescape=True
                ),
                Restaurant.cuisine.icontains(
                    keyword, autoescape=True
                )
            )
        )

    if cuisine and cuisine.strip():

        statement = statement.where(
            Restaurant.cuisine.icontains(
                cuisine.strip(),
                autoescape=True
            )
        )

    if restaurant_id:

        statement = statement.where(
            Restaurant.id == restaurant_id
        )

    if veg_only:

        statement = statement.where(
            Dish.veg_type == "veg"
        )

    rows = db.execute(statement).all()

    results = []

    distance_cache = {}

    for dish, restaurant in rows:

        if not is_dish_allowed(dish, profile):
            continue

        if restaurant.id not in distance_cache:

            distance_cache[restaurant.id] = (
                calculate_distance(
                    address.latitude,
                    address.longitude,
                    restaurant.lat,
                    restaurant.lng
                )
            )

        distance = distance_cache[restaurant.id]

        eta = calculate_eta(
            dish.prep_minutes,
            distance
        )

        if max_eta is not None and eta > max_eta:
            continue

        results.append({
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "restaurant_rating": restaurant.rating,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "dish_id": dish.id,
            "dish_name": dish.name,
            "dish_rating": dish.rating,
            "price": dish.price,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "allergens": dish.allergens,
            "spice_level": dish.spice_level,
            "prep_minutes": dish.prep_minutes,
            "distance_km": round(distance, 2),
            "eta_minutes": eta
        })

    results.sort(
        key=lambda item: (
            -item["dish_rating"],
            item["eta_minutes"],
            item["price"],
            item["dish_id"]
        )
    )

    return {
        "city": address.city,
        "budget": budget,
        "total": len(results),
        "limit": limit,
        "offset": offset,
        "results": (
    results[offset:offset + limit]
    if limit is not None
    else results[offset:]
)
    }