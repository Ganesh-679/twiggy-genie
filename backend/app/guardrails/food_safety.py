def matches_diet(
    diet: str,
    veg_type: str,
    jain_friendly: bool
) -> bool:

    if diet == "veg":
        return veg_type == "veg"

    if diet == "jain":
        return (
            veg_type == "veg"
            and jain_friendly
        )

    if diet == "eggetarian":
        return veg_type in {"veg", "egg"}

    if diet == "nonveg":
        return veg_type in {
            "veg",
            "egg",
            "nonveg"
        }

    return False


def has_allergen_conflict(
    user_allergens: list[str],
    dish_allergens: list[str]
) -> bool:

    if user_allergens is None or dish_allergens is None:
        return True

    user_set = {
        item.strip().lower()
        for item in user_allergens
    }

    dish_set = {
        item.strip().lower()
        for item in dish_allergens
    }

    return bool(
        user_set.intersection(dish_set)
    )


def is_dish_allowed(
    dish,
    profile
) -> bool:

    if not matches_diet(
        profile.diet,
        dish.veg_type,
        dish.jain_friendly
    ):
        return False

    if has_allergen_conflict(
        profile.allergens,
        dish.allergens
    ):
        return False

    return True