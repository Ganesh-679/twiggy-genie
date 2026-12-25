from math import (
    radians,
    sin,
    cos,
    sqrt,
    asin,
    ceil,
    isfinite
)


EARTH_RADIUS_KM = 6371.0

DELIVERY_SPEED_KMPH = 20.0


def calculate_distance(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float
) -> float:

    if not (
        -90 <= lat1 <= 90
        and -90 <= lat2 <= 90
        and -180 <= lon1 <= 180
        and -180 <= lon2 <= 180
    ):
        raise ValueError("Invalid geographical coordinates")

    lat1 = radians(lat1)
    lon1 = radians(lon1)

    lat2 = radians(lat2)
    lon2 = radians(lon2)

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        sin(delta_lat / 2) ** 2
        + cos(lat1)
        * cos(lat2)
        * sin(delta_lon / 2) ** 2
    )

    c = 2 * asin(sqrt(min(1.0, a)))

    return EARTH_RADIUS_KM * c


def calculate_travel_time(
    distance_km: float
) -> int:

    if not isfinite(distance_km) or distance_km < 0:
        raise ValueError("Invalid distance")

    return ceil(
        (distance_km / DELIVERY_SPEED_KMPH) * 60
    )


def calculate_eta(
    prep_minutes: int,
    distance_km: float
) -> int:

    if prep_minutes <= 0:
        raise ValueError("Invalid preparation time")

    travel_minutes = calculate_travel_time(
        distance_km
    )

    return prep_minutes + travel_minutes