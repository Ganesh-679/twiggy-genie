import json

from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.database.session import get_engine
from app.models import Restaurant, Dish


ROOT_DIR = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT_DIR / "dataset"


def load_json(filename):

    file_path = DATASET_DIR / filename

    if not file_path.is_file():
        raise FileNotFoundError(
            f"Dataset file missing: {filename}"
        )

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def validate_dataset(restaurants, dishes):

    if len(restaurants) != 120:
        raise ValueError("Expected 120 restaurants")

    if len(dishes) != 3000:
        raise ValueError("Expected 3000 dishes")

    restaurant_ids = {
        restaurant["id"]
        for restaurant in restaurants
    }

    dish_ids = {
        dish["id"]
        for dish in dishes
    }

    expected_restaurant_ids = {
        f"R{i:03d}" for i in range(1, 121)
    }

    expected_dish_ids = {
        f"D{i:04d}" for i in range(1, 3001)
    }

    if restaurant_ids != expected_restaurant_ids:
        raise ValueError("Invalid or duplicate restaurant IDs")

    if dish_ids != expected_dish_ids:
        raise ValueError("Invalid or duplicate dish IDs")

    dish_counts = Counter(
        dish["restaurant_id"]
        for dish in dishes
    )

    for restaurant_id in restaurant_ids:

        if dish_counts[restaurant_id] != 25:
            raise ValueError(
                f"Incorrect dish count for {restaurant_id}"
            )

    for dish in dishes:

        if dish["restaurant_id"] not in restaurant_ids:
            raise ValueError("Invalid restaurant reference")

        if dish["price"] <= 0:
            raise ValueError("Invalid dish price")

        if dish["veg_type"] not in {"veg", "egg", "nonveg"}:
            raise ValueError("Invalid dietary type")

        if not 0 <= dish["spice_level"] <= 5:
            raise ValueError("Invalid spice level")

        if not isinstance(dish["allergens"], list):
            raise ValueError("Invalid allergen format")

        if not all(
            isinstance(item, str)
            for item in dish["allergens"]
        ):
            raise ValueError("Invalid allergen value")

    print("Dataset validation successful!")


def insert_records(connection, model, records):

    table = model.__table__

    batch_size = 250

    for start in range(0, len(records), batch_size):

        batch = records[start:start + batch_size]

        statement = insert(table).values(batch)

        statement = statement.on_conflict_do_nothing(
            index_elements=["id"]
        )

        connection.execute(statement)


def verify_records(connection, model, records):

    table = model.__table__

    result = connection.execute(
        select(table)
    ).mappings()

    stored_records = {
        row["id"]: dict(row)
        for row in result
    }

    for record in records:

        record_id = record["id"]

        if stored_records.get(record_id) != record:
            raise ValueError(
                f"Data mismatch for {record_id}"
            )

    return len(records)


def seed_database():

    print("Loading dataset...")

    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    print("Restaurants loaded:", len(restaurants))
    print("Dishes loaded:", len(dishes))

    validate_dataset(restaurants, dishes)

    engine = get_engine()

    try:

        with engine.begin() as connection:

            print("Importing restaurants...")

            insert_records(
                connection,
                Restaurant,
                restaurants
            )

            print("Importing dishes...")

            insert_records(
                connection,
                Dish,
                dishes
            )

            print("Verifying database records...")

            restaurant_count = verify_records(
                connection,
                Restaurant,
                restaurants
            )

            dish_count = verify_records(
                connection,
                Dish,
                dishes
            )

        print("\nDATABASE SEEDING SUCCESSFUL")
        print("Restaurants verified:", restaurant_count)
        print("Dishes verified:", dish_count)
        print("Cities:", len({r["city"] for r in restaurants}))

    finally:
        engine.dispose()


if __name__ == "__main__":
    seed_database()