import pytest

from sqlalchemy import text

from app.database.session import get_engine


@pytest.fixture(scope="module")
def connection():

    with get_engine().connect() as conn:
        yield conn


def test_database_connection(connection):

    result = connection.execute(
        text("SELECT 1")
    ).scalar()

    assert result == 1


def test_restaurant_count(connection):

    count = connection.execute(
        text("SELECT COUNT(*) FROM restaurants")
    ).scalar()

    assert count == 120


def test_dish_count(connection):

    count = connection.execute(
        text("SELECT COUNT(*) FROM dishes")
    ).scalar()

    assert count == 3000


def test_supported_cities(connection):

    result = connection.execute(
        text("SELECT DISTINCT city FROM restaurants")
    ).scalars()

    cities = set(result)

    assert cities == {
        "Hyderabad",
        "Bengaluru",
        "Mumbai",
        "Delhi",
        "Chennai",
        "Pune"
    }


def test_no_orphan_dishes(connection):

    count = connection.execute(
        text("""
            SELECT COUNT(*)
            FROM dishes d
            LEFT JOIN restaurants r
            ON d.restaurant_id = r.id
            WHERE r.id IS NULL
        """)
    ).scalar()

    assert count == 0


def test_dishes_per_restaurant(connection):

    result = connection.execute(
        text("""
            SELECT r.id
            FROM restaurants r
            LEFT JOIN dishes d
            ON r.id = d.restaurant_id
            GROUP BY r.id
            HAVING COUNT(d.id) != 25
        """)
    ).all()

    assert len(result) == 0


def test_valid_prices(connection):

    count = connection.execute(
        text("""
            SELECT COUNT(*)
            FROM dishes
            WHERE price <= 0
        """)
    ).scalar()

    assert count == 0


def test_valid_diet_types(connection):

    count = connection.execute(
        text("""
            SELECT COUNT(*)
            FROM dishes
            WHERE veg_type NOT IN
            ('veg', 'nonveg', 'egg')
        """)
    ).scalar()

    assert count == 0


def test_valid_spice_levels(connection):

    count = connection.execute(
        text("""
            SELECT COUNT(*)
            FROM dishes
            WHERE spice_level NOT BETWEEN 0 AND 5
        """)
    ).scalar()

    assert count == 0


def test_valid_ratings(connection):

    count = connection.execute(
        text("""
            SELECT COUNT(*)
            FROM dishes
            WHERE rating NOT BETWEEN 0 AND 5
        """)
    ).scalar()

    assert count == 0


def test_valid_preparation_time(connection):

    count = connection.execute(
        text("""
            SELECT COUNT(*)
            FROM dishes
            WHERE prep_minutes <= 0
        """)
    ).scalar()

    assert count == 0


def test_allergen_data(connection):

    count = connection.execute(
        text("""
            SELECT COUNT(*)
            FROM dishes
            WHERE allergens IS NULL
        """)
    ).scalar()

    assert count == 0