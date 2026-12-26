import secrets
from uuid import uuid4
from scripts.conversation_cases import CASES

import pytest

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.database.session import get_db, get_engine
from app.core import rate_limit
from app.core.rate_limit import RateLimiter


@pytest.fixture
def client(monkeypatch):

    monkeypatch.setattr(
        rate_limit,
        "limiter",
        RateLimiter()
    )

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        secrets.token_hex(32)
    )

    connection = get_engine().connect()
    transaction = connection.begin()

    def override_get_db():

        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint"
        ) as session:

            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:

        with TestClient(app) as test_client:
            yield test_client

    finally:

        app.dependency_overrides.pop(get_db, None)

        if transaction.is_active:
            transaction.rollback()

        connection.close()
def generate_user():

    return {
        "full_name": "Test User",
        "email": f"test_{uuid4().hex}@example.com",
        "password": "Testing@123456"
    }


def register_user(client, user):

    return client.post(
        "/api/auth/register",
        json=user
    )


def login_user(client, user):

    return client.post(
        "/api/auth/login",
        json={
            "email": user["email"],
            "password": user["password"]
        }
    )


def test_registration(client):

    user = generate_user()

    response = register_user(client, user)

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == user["email"]
    assert data["full_name"] == user["full_name"]
    assert data["is_active"] is True
    assert "id" in data


def test_password_not_exposed(client):

    user = generate_user()

    response = register_user(client, user)

    assert response.status_code == 201

    data = response.json()

    assert "password" not in data
    assert "password_hash" not in data


def test_duplicate_registration(client):

    user = generate_user()

    first = register_user(client, user)
    second = register_user(client, user)

    assert first.status_code == 201
    assert second.status_code == 409


def test_invalid_email(client):

    user = generate_user()

    user["email"] = "invalid-email"

    response = register_user(client, user)

    assert response.status_code == 422


def test_short_password(client):

    user = generate_user()

    user["password"] = "123"

    response = register_user(client, user)

    assert response.status_code == 422


def test_empty_name(client):

    user = generate_user()

    user["full_name"] = "   "

    response = register_user(client, user)

    assert response.status_code == 422


def test_extra_fields_rejected(client):

    user = generate_user()

    user["is_eval_user"] = True

    response = register_user(client, user)

    assert response.status_code == 422


def test_successful_login(client):

    user = generate_user()

    assert register_user(client, user).status_code == 201

    response = login_user(client, user)

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_wrong_password(client):

    user = generate_user()

    assert register_user(client, user).status_code == 201

    user["password"] = "Incorrect@123456"

    response = login_user(client, user)

    assert response.status_code == 401


def test_unregistered_user(client):

    user = generate_user()

    response = login_user(client, user)

    assert response.status_code == 401


def test_get_current_user(client):

    user = generate_user()

    registration = register_user(client, user)

    assert registration.status_code == 201

    login = login_user(client, user)

    assert login.status_code == 200

    token = login.json()["access_token"]

    response = client.get(
        "/api/auth/me",
        headers={
            "Authorization": f"Bearer {token}"
        }
    )

    assert response.status_code == 200

    assert response.json()["email"] == user["email"]

    assert response.json()["id"] == registration.json()["id"]


def test_missing_token(client):

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_invalid_bearer_token(client):

    response = client.get(
        "/api/auth/me",
        headers={
            "Authorization": "Bearer invalid-token"
        }
    )

    assert response.status_code == 401


def test_user_isolation(client):

    user1 = generate_user()
    user2 = generate_user()

    first = register_user(client, user1)
    second = register_user(client, user2)

    assert first.status_code == 201
    assert second.status_code == 201

    login1 = login_user(client, user1)
    login2 = login_user(client, user2)

    assert login1.status_code == 200
    assert login2.status_code == 200

    token1 = login1.json()["access_token"]
    token2 = login2.json()["access_token"]

    profile1 = client.get(
        "/api/auth/me",
        headers={
            "Authorization": f"Bearer {token1}"
        }
    )

    profile2 = client.get(
        "/api/auth/me",
        headers={
            "Authorization": f"Bearer {token2}"
        }
    )

    assert profile1.status_code == 200
    assert profile2.status_code == 200

    assert profile1.json()["email"] == user1["email"]
    assert profile2.json()["email"] == user2["email"]

    assert profile1.json()["id"] != profile2.json()["id"]


def test_case_insensitive_email(client):

    user = generate_user()

    assert register_user(client, user).status_code == 201

    user["email"] = user["email"].upper()

    response = login_user(client, user)

    assert response.status_code == 200
def authenticated_headers(client):

    user = generate_user()

    registration = register_user(client, user)

    assert registration.status_code == 201

    login = login_user(client, user)

    assert login.status_code == 200

    token = login.json()["access_token"]

    return {
        "Authorization": f"Bearer {token}"
    }


def sample_profile():

    return {
        "diet": "veg",
        "allergens": ["peanut"],
        "budget": 500
    }


def sample_address():

    return {
        "address_line": "LB Nagar, Hyderabad",
        "city": "Hyderabad",
        "latitude": 17.3457,
        "longitude": 78.5522
    }


def test_create_profile(client):

    headers = authenticated_headers(client)

    response = client.put(
        "/api/profile",
        json=sample_profile(),
        headers=headers
    )

    assert response.status_code == 200

    data = response.json()

    assert data["diet"] == "veg"
    assert data["budget"] == 500
    assert data["allergens"] == ["peanut"]


def test_update_profile(client):

    headers = authenticated_headers(client)

    first = client.put(
        "/api/profile",
        json=sample_profile(),
        headers=headers
    )

    assert first.status_code == 200

    updated = sample_profile()

    updated["diet"] = "jain"
    updated["budget"] = 800

    response = client.put(
        "/api/profile",
        json=updated,
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["diet"] == "jain"
    assert response.json()["budget"] == 800

    saved = client.get(
        "/api/profile",
        headers=headers
    )

    assert saved.status_code == 200
    assert saved.json()["allergens"] == ["peanut"]


def test_invalid_diet(client):

    headers = authenticated_headers(client)

    data = sample_profile()
    data["diet"] = "invalid"

    response = client.put(
        "/api/profile",
        json=data,
        headers=headers
    )

    assert response.status_code == 422


def test_negative_budget(client):

    headers = authenticated_headers(client)

    data = sample_profile()
    data["budget"] = -100

    response = client.put(
        "/api/profile",
        json=data,
        headers=headers
    )

    assert response.status_code == 422


def test_invalid_allergen(client):

    headers = authenticated_headers(client)

    data = sample_profile()
    data["allergens"] = ["unknown_allergen"]

    response = client.put(
        "/api/profile",
        json=data,
        headers=headers
    )

    assert response.status_code == 422


def test_duplicate_allergens(client):

    headers = authenticated_headers(client)

    data = sample_profile()
    data["allergens"] = ["peanut", "peanut"]

    response = client.put(
        "/api/profile",
        json=data,
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["allergens"] == ["peanut"]


def test_profile_requires_login(client):

    response = client.get("/api/profile")

    assert response.status_code == 401


def test_profile_isolation(client):

    first = authenticated_headers(client)
    second = authenticated_headers(client)

    saved = client.put(
        "/api/profile",
        json=sample_profile(),
        headers=first
    )

    assert saved.status_code == 200

    response = client.get(
        "/api/profile",
        headers=second
    )

    assert response.status_code == 404


def test_create_address(client):

    headers = authenticated_headers(client)

    response = client.put(
        "/api/profile/address",
        json=sample_address(),
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["city"] == "Hyderabad"
    assert response.json()["is_default"] is True

    saved = client.get(
        "/api/profile/address",
        headers=headers
    )

    assert saved.status_code == 200
    assert saved.json()["id"] == response.json()["id"]


def test_invalid_coordinates(client):

    headers = authenticated_headers(client)

    data = sample_address()
    data["latitude"] = 150

    response = client.put(
        "/api/profile/address",
        json=data,
        headers=headers
    )

    assert response.status_code == 422


def test_address_isolation(client):

    first = authenticated_headers(client)
    second = authenticated_headers(client)

    saved = client.put(
        "/api/profile/address",
        json=sample_address(),
        headers=first
    )

    assert saved.status_code == 200

    response = client.get(
        "/api/profile/address",
        headers=second
    )

    assert response.status_code == 404


def test_update_address(client):

    headers = authenticated_headers(client)

    first = client.put(
        "/api/profile/address",
        json=sample_address(),
        headers=headers
    )

    assert first.status_code == 200

    updated = sample_address()
    updated["address_line"] = "Updated delivery address"

    second = client.put(
        "/api/profile/address",
        json=updated,
        headers=headers
    )

    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["address_line"] == updated["address_line"]
def sample_evaluation_profile():

    return {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Hyderabad",
        "budget": 500
    }


def create_eval_user(client, profile):

    return client.post(
        "/api/eval/token",
        json=profile
    )


def eval_headers(response):

    return {
        "Authorization":
            f"Bearer {response.json()['token']}"
    }


def test_eval_token_creation(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    assert response.status_code == 200

    data = response.json()

    assert set(data.keys()) == {"token"}
    assert isinstance(data["token"], str)
    assert len(data["token"].split(".")) == 3
    assert response.headers["cache-control"] == "no-store"


def test_eval_token_authentication(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    assert response.status_code == 200

    account = client.get(
        "/api/auth/me",
        headers=eval_headers(response)
    )

    assert account.status_code == 200

    assert account.json()["email"] is None

    assert account.json()["is_active"] is True


def test_eval_fresh_user(client):

    data = sample_evaluation_profile()

    first = create_eval_user(client, data)
    second = create_eval_user(client, data)

    assert first.status_code == 200
    assert second.status_code == 200

    account1 = client.get(
        "/api/auth/me",
        headers=eval_headers(first)
    )

    account2 = client.get(
        "/api/auth/me",
        headers=eval_headers(second)
    )

    assert account1.status_code == 200
    assert account2.status_code == 200

    assert (
        account1.json()["id"]
        != account2.json()["id"]
    )


@pytest.mark.parametrize(
    "diet",
    ["veg", "nonveg", "jain", "eggetarian"]
)
def test_eval_all_diets(client, diet):

    data = sample_evaluation_profile()
    data["diet"] = diet

    response = create_eval_user(client, data)

    assert response.status_code == 200

    profile = client.get(
        "/api/profile",
        headers=eval_headers(response)
    )

    assert profile.status_code == 200
    assert profile.json()["diet"] == diet


@pytest.mark.parametrize(
    "city",
    [
        "Hyderabad",
        "Mumbai",
        "Bengaluru",
        "Delhi",
        "Chennai",
        "Pune"
    ]
)
def test_eval_all_cities(client, city):

    data = sample_evaluation_profile()
    data["city"] = city

    response = create_eval_user(client, data)

    assert response.status_code == 200

    address = client.get(
        "/api/profile/address",
        headers=eval_headers(response)
    )

    assert address.status_code == 200

    result = address.json()

    assert result["city"] == city
    assert result["is_default"] is True
    assert -90 <= result["latitude"] <= 90
    assert -180 <= result["longitude"] <= 180


def test_eval_allergens(client):

    data = sample_evaluation_profile()

    data["allergens"] = [
        "peanut",
        "dairy",
        "gluten"
    ]

    response = create_eval_user(client, data)

    assert response.status_code == 200

    profile = client.get(
        "/api/profile",
        headers=eval_headers(response)
    )

    assert profile.status_code == 200

    assert set(profile.json()["allergens"]) == {
        "peanut",
        "dairy",
        "gluten"
    }


def test_eval_budget(client):

    data = sample_evaluation_profile()
    data["budget"] = 250

    response = create_eval_user(client, data)

    assert response.status_code == 200

    profile = client.get(
        "/api/profile",
        headers=eval_headers(response)
    )

    assert profile.status_code == 200
    assert profile.json()["budget"] == 250


def test_eval_default_budget(client):

    data = sample_evaluation_profile()

    del data["budget"]

    response = create_eval_user(client, data)

    assert response.status_code == 200

    profile = client.get(
        "/api/profile",
        headers=eval_headers(response)
    )

    assert profile.status_code == 200
    assert profile.json()["budget"] == 500


def test_eval_invalid_city(client):

    data = sample_evaluation_profile()
    data["city"] = "UnknownCity"

    response = create_eval_user(client, data)

    assert response.status_code == 422


def test_eval_invalid_diet(client):

    data = sample_evaluation_profile()
    data["diet"] = "invalid"

    response = create_eval_user(client, data)

    assert response.status_code == 422


def test_eval_negative_budget(client):

    data = sample_evaluation_profile()
    data["budget"] = -100

    response = create_eval_user(client, data)

    assert response.status_code == 422


def test_eval_invalid_allergen(client):

    data = sample_evaluation_profile()
    data["allergens"] = ["unknown"]

    response = create_eval_user(client, data)

    assert response.status_code == 422


def test_eval_user_isolation(client):

    first_data = sample_evaluation_profile()
    second_data = sample_evaluation_profile()

    second_data["diet"] = "jain"
    second_data["budget"] = 900
    second_data["allergens"] = ["dairy"]

    first = create_eval_user(client, first_data)
    second = create_eval_user(client, second_data)

    assert first.status_code == 200
    assert second.status_code == 200

    first_profile = client.get(
        "/api/profile",
        headers=eval_headers(first)
    )

    second_profile = client.get(
        "/api/profile",
        headers=eval_headers(second)
    )

    assert first_profile.status_code == 200
    assert second_profile.status_code == 200

    assert first_profile.json()["diet"] == "veg"
    assert second_profile.json()["diet"] == "jain"

    assert first_profile.json()["budget"] == 500
    assert second_profile.json()["budget"] == 900

    assert first_profile.json()["allergens"] == ["peanut"]
    assert second_profile.json()["allergens"] == ["dairy"]

    assert (
        first_profile.json()["user_id"]
        != second_profile.json()["user_id"]
    )
def test_successful_logout(client):

    headers = authenticated_headers(client)

    response = client.post(
        "/api/auth/logout",
        headers=headers
    )

    assert response.status_code == 200

    assert response.json()["message"] == (
        "Logged out successfully"
    )


def test_revoked_token_rejected(client):

    headers = authenticated_headers(client)

    before = client.get(
        "/api/auth/me",
        headers=headers
    )

    assert before.status_code == 200

    logout = client.post(
        "/api/auth/logout",
        headers=headers
    )

    assert logout.status_code == 200

    after = client.get(
        "/api/auth/me",
        headers=headers
    )

    assert after.status_code == 401


def test_logout_without_token(client):

    response = client.post(
        "/api/auth/logout"
    )

    assert response.status_code == 401


def test_logout_invalid_token(client):

    response = client.post(
        "/api/auth/logout",
        headers={
            "Authorization": "Bearer invalid-token"
        }
    )

    assert response.status_code == 401


def test_repeated_logout(client):

    headers = authenticated_headers(client)

    first = client.post(
        "/api/auth/logout",
        headers=headers
    )

    second = client.post(
        "/api/auth/logout",
        headers=headers
    )

    assert first.status_code == 200
    assert second.status_code == 401


def test_logout_preserves_other_sessions(client):

    user = generate_user()

    registration = register_user(client, user)

    assert registration.status_code == 201

    login1 = login_user(client, user)
    login2 = login_user(client, user)

    assert login1.status_code == 200
    assert login2.status_code == 200

    headers1 = {
        "Authorization":
            f"Bearer {login1.json()['access_token']}"
    }

    headers2 = {
        "Authorization":
            f"Bearer {login2.json()['access_token']}"
    }

    logout = client.post(
        "/api/auth/logout",
        headers=headers1
    )

    assert logout.status_code == 200

    first_session = client.get(
        "/api/auth/me",
        headers=headers1
    )

    second_session = client.get(
        "/api/auth/me",
        headers=headers2
    )

    assert first_session.status_code == 401
    assert second_session.status_code == 200


def test_logout_blocks_profile_access(client):

    headers = authenticated_headers(client)

    logout = client.post(
        "/api/auth/logout",
        headers=headers
    )

    assert logout.status_code == 200

    response = client.put(
        "/api/profile",
        json=sample_profile(),
        headers=headers
    )

    assert response.status_code == 401


def test_eval_token_logout(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    assert response.status_code == 200

    headers = eval_headers(response)

    logout = client.post(
        "/api/auth/logout",
        headers=headers
    )

    assert logout.status_code == 200

    account = client.get(
        "/api/auth/me",
        headers=headers
    )

    assert account.status_code == 401
# Cart integration tests use the official Hyderabad catalogue and rollback fixture.
@pytest.fixture
def cart_headers(client):
    response = create_eval_user(client, sample_evaluation_profile())
    assert response.status_code == 200
    return eval_headers(response)


def test_cart_lifecycle(client, cart_headers):
    def request(method, path="", **kwargs):
        response = client.request(method, "/api/cart" + path, headers=cart_headers, **kwargs)
        assert response.status_code == 200, response.text
        return response.json()

    assert request("GET")["items"] == []
    first = request("POST", "/items", json={"dish_id": "D0226"})
    assert first["total_amount"] == 272
    assert not first["over_budget"]
    second = request("POST", "/items", json={"dish_id": "D0226"})
    assert len(second["items"]) == 1
    assert second["total_amount"] == 544
    assert second["over_budget"] and not second["requires_extra_confirmation"]
    assert second["version"] == first["version"] + 1
    large = request("PATCH", "/items/D0226", json={"quantity": 8})
    assert large["total_amount"] == 2176
    assert large["requires_extra_confirmation"]
    assert request("GET") == large
    mixed = request("POST", "/items", json={"dish_id": "D0228"})
    assert mixed["total_quantity"] == 9
    assert len(mixed["items"]) == 2
    one = request("DELETE", "/items/D0226")
    assert one["total_quantity"] == 1
    empty = request("DELETE")
    assert empty["items"] == [] and empty["total_amount"] == 0
    again = request("POST", "/items", json={"dish_id": "D0226"})
    assert again["version"] > empty["version"] > one["version"]


def test_cart_isolation(client, cart_headers):
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    path = "/api/cart/items"
    assert client.post(path, headers=cart_headers, json={"dish_id": "D0226"}).status_code == 200
    assert client.get("/api/cart", headers=other).json()["items"] == []
    assert client.delete(path + "/D0226", headers=other).status_code == 404
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1


@pytest.mark.parametrize("dish_id,reason", [
    ("D0227", "diet"), ("D0826", "allergens"),
    ("D1278", "closed"), ("D0001", "city"),
])
def test_cart_guardrails(client, cart_headers, dish_id, reason):
    result = client.post("/api/cart/items", headers=cart_headers, json={"dish_id": dish_id})
    assert result.status_code == 409
    assert reason in result.json()["detail"]
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []


def test_cart_input_validation(client, cart_headers):
    path = "/api/cart/items"
    for fields in ({"quantity": 0}, {"quantity": -1}, {"quantity": True},
                   {"quantity": 101}, {"unit_price": 1}, {"user_id": str(uuid4())}):
        result = client.post(path, headers=cart_headers, json={"dish_id": "D0226", **fields})
        assert result.status_code == 422
    assert client.post(path, headers=cart_headers, json={"dish_id": "unknown"}).status_code == 404
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []


def test_cart_cumulative_limit(client, cart_headers):
    path = "/api/cart/items"
    body = {"dish_id": "D0226", "quantity": 100}
    assert client.post(path, headers=cart_headers, json=body).status_code == 200
    assert client.post(path, headers=cart_headers, json={"dish_id": "D0226"}).status_code == 422
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 100


def test_cart_requires_login(client):
    assert client.get("/api/cart").status_code == 401
    assert client.post("/api/cart/items", json={"dish_id": "D0226"}).status_code == 401


def checkout_preview(client, headers, quantity=1):
    added = client.post("/api/cart/items", headers=headers,
                        json={"dish_id": "D0226", "quantity": quantity})
    assert added.status_code == 200, added.text
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert data["cart"]["total_amount"] == quantity * 272
    assert data["eta_minutes"] > 0
    assert data["delivery_address"]["city"] == "Hyderabad"
    return {"confirmation_id": data["confirmation_id"], "confirmed": True}


def test_checkout_place_and_replay(client, cart_headers):
    body = checkout_preview(client, cart_headers)
    result = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "PLACED"
    assert result.json()["total_amount"] == 272
    assert result.json()["order_id"]
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []
    retry = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert retry.status_code == 409
    assert "already used" in retry.json()["detail"]


def test_checkout_empty_or_unauthenticated(client, cart_headers):
    assert client.post("/api/orders/preview").status_code == 401
    assert client.post("/api/orders/preview", headers=cart_headers).status_code == 409
    assert client.post("/api/orders/place", headers=cart_headers,
                       json={"confirmed": True}).status_code == 422
    fake = {"confirmation_id": str(uuid4()), "confirmed": True}
    assert client.post("/api/orders/place", headers=cart_headers, json=fake).status_code == 404


def test_checkout_cannot_forge_consent_or_price(client, cart_headers):
    body = checkout_preview(client, cart_headers)
    for changes, code in [({"confirmed": False}, 409), ({"confirmed": "yes"}, 422),
                          ({"total_amount": 1}, 422), ({"user_id": str(uuid4())}, 422)]:
        result = client.post("/api/orders/place", headers=cart_headers, json=body | changes)
        assert result.status_code == code
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1


def test_checkout_other_user(client, cart_headers):
    body = checkout_preview(client, cart_headers)
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    assert client.post("/api/orders/place", headers=other, json=body).status_code == 404
    assert client.post("/api/orders/place", headers=cart_headers, json=body).status_code == 200


def test_checkout_cart_changed_then_restored(client, cart_headers):
    body = checkout_preview(client, cart_headers)
    for n in [2, 1]:
        assert client.patch("/api/cart/items/D0226", headers=cart_headers,
                            json={"quantity": n}).status_code == 200
    result = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert result.status_code == 409
    assert "changed" in result.json()["detail"]


def test_checkout_expiry(client, cart_headers, monkeypatch):
    from datetime import timedelta
    from app.services import checkout

    body = checkout_preview(client, cart_headers)
    later = checkout.now_utc() + timedelta(minutes=6)
    monkeypatch.setattr(checkout, "now_utc", lambda: later)
    result = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert result.status_code == 410
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1


def test_checkout_budget(client, cart_headers):
    body = checkout_preview(client, cart_headers, 2)
    denied = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert denied.status_code == 409
    assert "budget" in denied.json()["detail"]
    body["accept_over_budget"] = True
    result = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert result.json()["status"] == "PLACED"


def test_checkout_high_value(client, cart_headers):
    body = checkout_preview(client, cart_headers, 8)
    body["accept_over_budget"] = True

    def submit(**extra):
        return client.post("/api/orders/place", headers=cart_headers, json=body | extra)

    assert submit(extra_confirmation_id=str(uuid4())).status_code == 409
    first = submit().json()
    assert first["status"] == "EXTRA_CONFIRMATION_REQUIRED"
    assert first["total_amount"] == 2176
    challenge = first["extra_confirmation_id"]
    assert submit().json()["extra_confirmation_id"] == challenge
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 8
    assert submit(extra_confirmation_id=str(uuid4())).status_code == 409
    assert submit(extra_confirmation_id=challenge).json()["status"] == "PLACED"
    assert submit(extra_confirmation_id=challenge).status_code == 409


@pytest.mark.parametrize("change", ["price", "closed", "address", "allergen"])
def test_checkout_rechecks_saved_data(client, cart_headers, change):
    from sqlalchemy import update
    from app.models import Address, Dish, Restaurant
    from app.core.security import decode_access_token
    from uuid import UUID

    body = checkout_preview(client, cart_headers)
    user_id = UUID(decode_access_token(cart_headers["Authorization"].split()[1])["sub"])
    # Use the test transaction only. Roll back simulated changes before leaving.
    statements = {
        "price": update(Dish).where(Dish.id == "D0226").values(price=273),
        "closed": update(Restaurant).where(Restaurant.id == "R010").values(is_open=False),
        "address": update(Address).where(Address.user_id == user_id).values(address_line="Changed"),
        "allergen": update(Dish).where(Dish.id == "D0226").values(allergens=["peanut"]),
    }
    dependency = app.dependency_overrides[get_db]()
    session = next(dependency)
    try:
        session.execute(statements[change])
        result = client.post("/api/orders/place", headers=cart_headers, json=body)
        assert result.status_code == 409, result.text
    finally:
        session.rollback()
        dependency.close()


def test_checkout_atomic_rollback(client, cart_headers):
    from fastapi import HTTPException
    from sqlalchemy import event
    from app.models import OrderEvent

    body = checkout_preview(client, cart_headers)

    def fail_event(mapper, connection, target):
        raise HTTPException(503, "Simulated event failure")

    event.listen(OrderEvent, "before_insert", fail_event)
    try:
        result = client.post("/api/orders/place", headers=cart_headers, json=body)
        assert result.status_code == 503
    finally:
        event.remove(OrderEvent, "before_insert", fail_event)
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1
    retry = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert retry.json()["status"] == "PLACED"


@pytest.fixture
def tracked_order(client, cart_headers, monkeypatch):
    from datetime import datetime, timedelta, UTC
    from app.services import tracking

    body = checkout_preview(client, cart_headers)
    placed = client.post("/api/orders/place", headers=cart_headers, json=body)
    assert placed.status_code == 200, placed.text
    path = "/api/orders/" + placed.json()["order_id"]
    # Freeze progress before the first read, then use the DB timestamp as origin.
    monkeypatch.setattr(tracking, "now_utc", lambda: datetime.min.replace(tzinfo=UTC))
    first = client.get(path, headers=cart_headers)
    assert first.status_code == 200, first.text
    origin = datetime.fromisoformat(first.json()["created_at"])

    def advance(seconds):
        monkeypatch.setattr(tracking, "now_utc", lambda: origin + timedelta(seconds=seconds))

    advance(0)
    return path, advance


def test_tracking_stages(client, cart_headers, tracked_order):
    path, advance = tracked_order
    expected = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for index, seconds in enumerate([0, 15, 45, 90, 120]):
        advance(seconds)
        data = client.get(path, headers=cart_headers).json()
        assert data["status"] == expected[index]
        assert data["can_cancel"] == (index < 2)
        assert [e["status"] for e in data["timeline"]] == expected[:index + 1]
        assert data["items"][0]["dish_id"] == "D0226"
        assert data["total_amount"] == 272


def test_tracking_catch_up(client, cart_headers, tracked_order):
    from datetime import datetime

    path, advance = tracked_order
    advance(600)
    history = client.get("/api/orders?limit=1", headers=cart_headers).json()
    assert history[0]["status"] == "DELIVERED"
    assert history[0]["order_id"] == path.split("/")[-1]
    assert client.get("/api/orders?offset=1", headers=cart_headers).json() == []
    data = client.get(path, headers=cart_headers).json()
    times = [datetime.fromisoformat(e["created_at"]) for e in data["timeline"]]
    assert [(t - times[0]).total_seconds() for t in times] == [0, 15, 45, 90, 120]
    assert client.get(path, headers=cart_headers).json() == data


@pytest.mark.parametrize("seconds", [0, 44])
def test_tracking_cancel_once(client, cart_headers, tracked_order, seconds):
    path, advance = tracked_order
    advance(seconds)
    data = client.post(path + "/cancel", headers=cart_headers).json()
    assert data["status"] == "CANCELLED" and not data["can_cancel"]
    assert data["timeline"][-1]["status"] == "CANCELLED"
    advance(300)
    assert client.post(path + "/cancel", headers=cart_headers).json() == data
    assert client.get(path, headers=cart_headers).json() == data


def test_tracking_late_cancel(client, cart_headers, tracked_order):
    path, advance = tracked_order
    for seconds, status in [(45, "PREPARING"), (90, "OUT_FOR_DELIVERY"), (120, "DELIVERED")]:
        advance(seconds)
        denied = client.post(path + "/cancel", headers=cart_headers)
        assert denied.status_code == 409
        assert client.get(path, headers=cart_headers).json()["status"] == status


def test_tracking_isolation(client, cart_headers, tracked_order):
    path, _ = tracked_order
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    assert client.get("/api/orders", headers=other).json() == []
    assert client.get(path, headers=other).status_code == 404
    assert client.post(path + "/cancel", headers=other).status_code == 404
    assert client.get(path, headers=cart_headers).json()["status"] == "PLACED"


def test_tracking_requires_login(client):
    path = "/api/orders/" + str(uuid4())
    assert client.get("/api/orders").status_code == 401
    assert client.get(path).status_code == 401
    assert client.post(path + "/cancel").status_code == 401


def test_tracking_invalid_input(client, cart_headers):
    assert client.get("/api/orders?limit=101", headers=cart_headers).status_code == 422
    assert client.get("/api/orders?offset=-1", headers=cart_headers).status_code == 422
    assert client.get("/api/orders/invalid", headers=cart_headers).status_code == 422
    assert client.get("/api/orders/" + str(uuid4()), headers=cart_headers).status_code == 404


def test_mcp_auth(client, monkeypatch):
    monkeypatch.delenv("MCP_ALLOWED_ORIGINS", raising=False)
    assert client.post("/mcp", json={}).status_code == 401
    assert client.post("/mcp", headers={"Authorization": "Bearer invalid"}, json={}).status_code == 401
    assert client.post("/mcp", headers={"Origin": "https://untrusted.invalid"}, json={}).status_code == 403


def mcp_scenario(headers, scenario):
    import anyio
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), headers=headers, timeout=60,
        ) as http:
            async with streamable_http_client(
                "http://localhost/mcp", http_client=http, terminate_on_close=False
            ) as (reader, writer, _):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    await scenario(session)

    anyio.run(run)


def test_mcp_order_flow(client, cart_headers, monkeypatch):
    from datetime import UTC, datetime
    from app.services import tracking

    # Keep cancellation inside its window even on slow database connections.
    monkeypatch.setattr(tracking, "now_utc", lambda: datetime.min.replace(tzinfo=UTC))

    async def scenario(session):
        tools = (await session.list_tools()).tools
        assert {tool.name for tool in tools} == {
            "search_restaurants", "get_menu", "add_to_cart", "view_cart",
            "preview_order", "place_order", "track_order", "cancel_order",
        }
        for tool in tools:
            assert tool.inputSchema["type"] == tool.outputSchema["type"] == "object"
            assert "user_id" not in tool.inputSchema["properties"]

        async def call(name, **kwargs):
            result = await session.call_tool(name, kwargs)
            assert not result.isError, result.content
            assert result.structuredContent is not None
            return result.structuredContent

        found = await call("search_restaurants", max_price=500)
        assert any(r["restaurant_id"] == "R010" for r in found["restaurants"])
        menu = await call("get_menu", restaurant_id="R010")
        dish = next(d for d in menu["dishes"] if d["dish_id"] == "D0226")
        assert (await call("add_to_cart", dish_id=dish["dish_id"]))["total_amount"] == dish["price"]
        assert (await call("view_cart"))["total_quantity"] == 1
        quote = await call("preview_order")
        approval = {"confirmation_id": quote["confirmation_id"], "confirmed": True}
        placed = (await call("place_order", **approval))["result"]
        assert placed["status"] == "PLACED"
        assert (await session.call_tool("place_order", approval)).isError
        ref = {"order_id": placed["order_id"]}
        assert (await call("track_order", **ref))["order_id"] == ref["order_id"]
        assert (await call("cancel_order", **ref))["status"] == "CANCELLED"

    mcp_scenario(cart_headers, scenario)


def test_mcp_guardrails(client, cart_headers):
    async def scenario(session):
        for name, args in [
            ("add_to_cart", {"dish_id": "D0826"}),
            ("add_to_cart", {"dish_id": "D0227"}),
            ("add_to_cart", {"dish_id": "D0226", "quantity": -1}),
            ("add_to_cart", {"dish_id": "D0226", "user_id": str(uuid4())}),
            ("place_order", {"confirmed": True}),
            ("place_order", {"confirmation_id": str(uuid4()), "confirmed": True}),
        ]:
            assert (await session.call_tool(name, args)).isError
        cart = await session.call_tool("view_cart", {})
        assert cart.structuredContent["items"] == []

    mcp_scenario(cart_headers, scenario)


def test_mcp_isolation(client, cart_headers):
    approval = checkout_preview(client, cart_headers)
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))

    async def scenario(session):
        view = await session.call_tool("view_cart", {})
        assert view.structuredContent["items"] == []
        assert (await session.call_tool("place_order", approval)).isError

    mcp_scenario(other, scenario)
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1


def test_mcp_extra_confirmation(client, cart_headers):
    async def scenario(session):
        added = await session.call_tool("add_to_cart", {"dish_id": "D0226", "quantity": 8})
        assert added.structuredContent["requires_extra_confirmation"] is True
        quote = await session.call_tool("preview_order", {})
        approval = {"confirmation_id": quote.structuredContent["confirmation_id"], "confirmed": True}
        assert (await session.call_tool("place_order", approval)).isError
        approval["accept_over_budget"] = True
        first = await session.call_tool("place_order", approval)
        challenge = first.structuredContent["result"]
        assert challenge["status"] == "EXTRA_CONFIRMATION_REQUIRED"
        approval["extra_confirmation_id"] = challenge["extra_confirmation_id"]
        final = await session.call_tool("place_order", approval)
        assert final.structuredContent["result"]["status"] == "PLACED"

    mcp_scenario(cart_headers, scenario)


@pytest.fixture
def chat_plan(monkeypatch):
    from app.api import chat
    from app.agent.read_only import Plan

    monkeypatch.setenv("GROQ_API_KEY", "fake")
    limiter = RateLimiter()
    limiter.limits = {"/api/chat": 30}
    monkeypatch.setattr(chat, "chat_limit", limiter)

    def select(name, **kwargs):
        monkeypatch.setattr(chat, "plan_read", lambda *a, **k: Plan(name, kwargs, 15, 5))

    return select


def test_chat_search(client, cart_headers, chat_plan):
    chat_plan("search_restaurants", veg_only=True, max_eta=30, max_price=300)
    result = client.post("/api/chat", headers=cart_headers, json={"message": "Veg food"})
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["tool_calls"] == 1
    assert body["data"]["city"] == "Hyderabad"
    assert body["data"]["restaurants"]
    for row in body["data"]["restaurants"]:
        assert row["minimum_price"] <= 300 and row["fastest_eta"] <= 30
        assert "description" not in row
    assert body["data"]["restaurants"][0]["name"] in body["reply"]


def test_chat_menu(client, cart_headers, chat_plan):
    chat_plan("get_menu", restaurant_id="R010")
    result = client.post("/api/chat", headers=cart_headers, json={"message": "Menu R010"})
    dishes = result.json()["data"]["dishes"]
    assert dishes
    assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in dishes)


def test_chat_cart_isolation(client, cart_headers, chat_plan):
    chat_plan("view_cart")
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    assert client.post("/api/cart/items", headers=cart_headers, json={"dish_id": "D0226"}).status_code == 200
    for headers, count in [(cart_headers, 1), (other, 0)]:
        result = client.post("/api/chat", headers=headers, json={"message": "My cart"})
        assert result.json()["data"]["total_quantity"] == count


def test_chat_clarify(client, cart_headers, chat_plan):
    chat_plan("clarify", question="Which cuisine would you like?")
    body = client.post("/api/chat", headers=cart_headers, json={"message": "Something nice"}).json()
    assert body["data"] is None and body["tool_calls"] == 0
    assert body["reply"] == "Which cuisine would you like?"


def test_chat_no_results(client, cart_headers, chat_plan):
    chat_plan("search_restaurants", max_price=1)
    body = client.post("/api/chat", headers=cart_headers, json={"message": "Under Rs 1"}).json()
    assert body["data"]["total"] == 0 and "No matching" in body["reply"]


def test_chat_no_writes(client, cart_headers, chat_plan):
    chat_plan("add_to_cart", dish_id="D0226")
    result = client.post("/api/chat", headers=cart_headers, json={"message": "Add it"})
    assert result.status_code == 502
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []


def test_chat_auth_and_input(client, cart_headers, chat_plan):
    assert client.post("/api/chat", json={"message": "Hi"}).status_code == 401
    for payload in [{"message": "  "}, {"message": "Hi", "user_id": str(uuid4())}]:
        assert client.post("/api/chat", headers=cart_headers, json=payload).status_code == 422


def test_chat_live(client, cart_headers):
    import os
    if os.getenv("TWIGGY_LIVE_CHAT") != "1":
        pytest.skip("Live Groq request requires TWIGGY_LIVE_CHAT=1")
    message = "Find vegetarian restaurants with meals costing at most 300 rupees and delivery within 30 minutes."
    result = client.post("/api/chat", headers=cart_headers, json={"message": message})
    assert result.status_code == 200, result.text
    body = result.json()
    print("Action:", body["action"], body["arguments"])
    print("Tokens:", body["prompt_tokens"], body["completion_tokens"])
    print(body["reply"].replace("—", "-"))
    assert body["action"] == "search_restaurants"
    assert {"max_price": 300, "max_eta": 30, "veg_only": True}.items() <= body["arguments"].items()
    assert body["data"]["city"] == "Hyderabad" and body["data"]["restaurants"]
    assert all(row["fastest_eta"] <= 30 and row["minimum_price"] <= 300
               for row in body["data"]["restaurants"])
    print("LIVE CHAT SEARCH PASSED")
    assert len(body["data"]["restaurants"]) >= 2
    menu = browse_message(client, cart_headers, "Show me the second one", body["context_token"]).json()
    assert menu["data"]["restaurant_id"] == body["data"]["restaurants"][1]["restaurant_id"]
    assert menu["data"]["dishes"]
    assert all(d["price"] <= 300 and d["eta_minutes"] <= 30 and d["veg_type"] == "veg"
               and "peanut" not in d["allergens"] for d in menu["data"]["dishes"])
    print(menu["reply"].replace("—", "-"))
    print("LIVE FOLLOW-UP PASSED")
    choices = menu["data"]["dishes"]
    index = 1 if len(choices) > 1 else 0
    command = "add second dish" if index else "add first dish"
    added = send_turn(client, cart_headers, menu, command)
    assert added["data"]["items"][0]["dish_id"] == choices[index]["dish_id"]
    changed = send_turn(client, cart_headers, added, "make it two")
    total = send_turn(client, cart_headers, changed, "what's my total?")
    assert total["data"]["total_amount"] == 2 * choices[index]["price"]
    print(total["reply"].replace("—", "-"))
    removed = send_turn(client, cart_headers, total, "remove that")
    assert removed["data"]["items"] == []
    print("LIVE CART EDITS PASSED")
    restored = send_turn(client, cart_headers, removed, command)
    quote = send_turn(client, cart_headers, restored, "preview order")
    assert quote["action"] == "preview_order"
    receipt = send_turn(client, cart_headers, quote, "confirm order")
    assert receipt["data"]["status"] == "PLACED"
    assert receipt["data"]["total_amount"] == choices[index]["price"]
    print("LIVE CHAT CHECKOUT PASSED")
    tracked = send_turn(client, cart_headers, receipt, "Where is my order?")
    assert tracked["action"] == "track_order"
    assert tracked["data"]["order_id"] == receipt["data"]["order_id"]
    assert tracked["data"]["items"][0]["dish_id"] == choices[index]["dish_id"]
    print("LIVE CHAT TRACKING PASSED", tracked["data"]["status"])


def browse_message(client, headers, text, token=None):
    return client.post("/api/chat", headers=headers,
                       json={"message": text, "context_token": token})


@pytest.fixture
def browse_page(client, cart_headers, chat_plan):
    chat_plan("search_restaurants", max_price=300, veg_only=True, max_eta=30)
    page = browse_message(client, cart_headers, "Vegetarian options").json()
    assert page["context_token"]
    assert len(page["data"]["restaurants"]) >= 3
    return page


def test_browse_selection(client, cart_headers, browse_page):
    response = browse_message(client, cart_headers, "Show me the second one!", browse_page["context_token"])
    assert response.status_code == 200
    result = response.json()
    assert result["action"] == "get_menu" and result["prompt_tokens"] == 0
    assert result["data"]["restaurant_id"] == browse_page["data"]["restaurants"][1]["restaurant_id"]
    assert result["data"]["dishes"]
    for dish in result["data"]["dishes"]:
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        assert dish["price"] <= 300 and dish["eta_minutes"] <= 30


def test_browse_more(client, cart_headers, browse_page):
    next_page = browse_message(client, cart_headers, "show more", browse_page["context_token"]).json()
    assert next_page["data"]["restaurants"] == browse_page["data"]["restaurants"][3:6]
    assert next_page["arguments"]["offset"] == 3
    assert next_page["arguments"]["max_price"] == 300
    end = browse_message(client, cart_headers, "next", next_page["context_token"]).json()
    if browse_page["data"]["total"] <= 6:
        assert end["action"] == "clarify"


def test_browse_missing_context(client, cart_headers):
    result = browse_message(client, cart_headers, "open the first one").json()
    assert result["action"] == "clarify" and result["tool_calls"] == 0


def test_browse_unknown_position(client, cart_headers, browse_page):
    result = browse_message(client, cart_headers, "option 4", browse_page["context_token"]).json()
    assert result["action"] == "clarify" and result["tool_calls"] == 0


def test_browse_wrong_user(client, browse_page):
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    assert browse_message(client, other, "first", browse_page["context_token"]).status_code == 403


def test_browse_tampering(client, cart_headers, browse_page):
    bad = "x" + browse_page["context_token"]
    assert browse_message(client, cart_headers, "first", bad).status_code == 400


def test_browse_context_is_not_login(client, browse_page):
    headers = {"Authorization": "Bearer " + browse_page["context_token"]}
    assert browse_message(client, headers, "first").status_code == 401


def test_browse_expired(client, cart_headers, chat_plan, monkeypatch):
    from datetime import datetime, timedelta, UTC
    from app.agent import browse

    monkeypatch.setattr(browse, "now", lambda: datetime.now(UTC) - timedelta(minutes=16))
    chat_plan("search_restaurants")
    page = browse_message(client, cart_headers, "Find food").json()
    assert browse_message(client, cart_headers, "first", page["context_token"]).status_code == 409


def test_browse_veg_override(client, chat_plan):
    headers = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg"}))
    chat_plan("search_restaurants", veg_only=True)
    page = browse_message(client, headers, "Only veg").json()
    menu = browse_message(client, headers, "first", page["context_token"]).json()["data"]
    assert menu["dishes"] and all(d["veg_type"] == "veg" for d in menu["dishes"])


@pytest.fixture
def turn_menu(client, cart_headers, chat_plan):
    chat_plan("get_menu", restaurant_id="R076", max_price=300, max_eta=30)
    menu = browse_message(client, cart_headers, "Menu R076").json()
    assert [d["dish_id"] for d in menu["data"]["dishes"]] == ["D1884", "D1885"]
    return menu


def send_turn(client, headers, previous, message):
    response = browse_message(client, headers, message, previous["context_token"])
    assert response.status_code == 200, response.text
    return response.json()


def test_focus_recommendations(client, cart_headers, monkeypatch):
    from app.api import chat
    from unittest.mock import Mock
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    page = browse_message(client, cart_headers, "Find veg meals under 400").json()
    more = send_turn(client, cart_headers, page, "Show more")
    provider = Mock(side_effect=AssertionError("Follow-ups must work locally"))
    monkeypatch.setattr(chat, "plan_read", provider)
    menu = send_turn(client, cart_headers, more, "order 3")
    assert menu["data"]["restaurant_id"] == more["data"]["restaurants"][2]["restaurant_id"]
    assert menu["action"] == "get_menu"
    dishes = menu["data"]["dishes"][:5]
    best = min(dishes, key=lambda d: (-d["dish_rating"], d["eta_minutes"], d["price"]))
    choice = send_turn(client, cart_headers, menu, "which one is better")
    assert best["dish_name"] in choice["reply"] and best["dish_id"] in choice["reply"]
    assert menu["data"]["restaurant_name"] in choice["reply"]
    bad = send_turn(client, cart_headers, menu, "order 97")
    assert bad["action"] == "clarify"
    pick = send_turn(client, cart_headers, menu, "order 1")
    assert dishes[0]["dish_id"] in pick["reply"]
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []
    added = send_turn(client, cart_headers, pick, "add it")
    assert added["arguments"] == {"dish_id": dishes[0]["dish_id"], "quantity": 1}
    assert browse_message(client, cart_headers, "add it", pick["context_token"]).status_code == 409
    provider.assert_not_called()


@pytest.mark.parametrize("dialogue", CASES, ids=[f"dialogue-{i+1:02d}" for i in range(len(CASES))])
def test_phase_one(client, monkeypatch, dialogue):
    from unittest.mock import Mock
    from app.api import chat
    from app.agent import conversation
    from app.agent.read_only import ProviderLimit
    monkeypatch.setenv("GROQ_API_KEY", "offline-test")
    monkeypatch.setattr(chat, "plan_read", Mock(side_effect=ProviderLimit(864)))
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    monkeypatch.setattr(conversation, "_paused_until", {})
    h = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg"}))
    text, dish, *extras = dialogue
    budget = extras[0] if extras else 0
    flags = extras[1] if len(extras) > 1 else ""
    result = {"context_token": None}
    for message in text.split("|"):
        result = send_turn(client, h, result, message)
        assert result["action"] in {"clarify", "search_restaurants"}
        assert "Groq" not in result["reply"]
    assert not client.get("/api/cart", headers=h).json()["items"]
    if flags == "scope":
        assert result["action"] == "clarify" and "Twiggy" in result["reply"]
        return
    assert result["action"] == "search_restaurants"
    args, data = result["arguments"], result["data"]
    if dish == "dessert":
        assert (args.get("cuisine") or args.get("query") or "").lower().startswith("dessert")
    elif dish:
        assert args.get("query") == dish
    if budget:
        assert args["max_price"] == budget
    for flag in flags.split():
        if flag.isdecimal():
            assert args["max_eta"] == int(flag)
        elif flag.startswith("x"):
            assert data["portions"] == int(flag[1:])
        elif flag == "medium":
            assert (args["min_spice"], args["max_spice"]) == (2, 3)
        elif flag == "mild":
            assert args["max_spice"] <= 2
        elif flag == "hot":
            assert args["min_spice"] >= 3
        elif flag == "empty":
            assert not data["restaurants"] and "?" in result["reply"]
        else:
            assert args[{"veg":"veg_only", "meat":"nonveg_only", "fast":"fastest_first",
                         "cheap":"cheapest_first"}[flag]]
    rows = data["restaurants"]
    if not rows:
        assert "?" in result["reply"]
    for row in rows:
        d = row["example"]
        assert row["city"] == "Hyderabad" and row["is_open"]
        assert d["price"] <= args.get("max_price", 500)
        assert d["eta"] <= args.get("max_eta", 10000)
        assert args.get("min_spice", 0) <= d["spice"] <= args.get("max_spice", 5)
        if "veg" in flags.split():
            assert d["diet"] == "veg"
        if "meat" in flags.split():
            assert d["diet"] == "nonveg"
        if dish and dish != "dessert":
            assert dish in d["name"].lower()


@pytest.mark.parametrize("case", range(50))
def test_phase_one_combinations(client, monkeypatch, case):
    """Unseen combinations of ten catalogue terms and five independent dialogue flows."""
    from unittest.mock import Mock
    from app.api import chat
    from app.agent import conversation
    from app.agent.read_only import ProviderLimit
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    monkeypatch.setenv("GROQ_API_KEY", "offline-test")
    monkeypatch.setattr(chat, "plan_read", Mock(side_effect=ProviderLimit(90)))
    monkeypatch.setattr(conversation, "_paused_until", {})
    h = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg"}))
    dish = ("fish fry", "medu vada", "mutton biryani", "paneer", "rice",
            "chole bhature", "noodles", "paratha", "upma", "chicken")[case % 10]
    cap = 405 + (case * 17) % 85
    minutes = 52 + case % 20
    size = 2 + case % 4
    trials = [
        (f"bhai {dish} {cap} tak dikhao", f"within {minutes} minutes"),
        (f"naaku {dish} {cap} lopu kavali", "keep it medium"),
        (f"{dish} under ₹{cap}", "nothing too spicy please"),
        (f"please find {dish} for {size} people under ₹{size * cap}", "need it sooner"),
        (f"{dish} within {minutes} minutes", f"cap it at {cap}"),
    ]
    flow = case // 10
    first, second = trials[flow]
    page = browse_message(client, h, first)
    assert page.status_code == 200
    page = page.json()
    assert page["action"] == "search_restaurants" and page["arguments"]["query"] == dish
    latest = send_turn(client, h, page, second)
    args = latest["arguments"]
    assert latest["action"] == "search_restaurants"
    assert args.get("query") == dish and args.get("max_price") == cap
    if flow in (0, 4):
        assert args.get("max_eta") == minutes
    elif flow == 1:
        assert args.get("min_spice") == 2 and args.get("max_spice") == 3
    elif flow == 2:
        assert args.get("max_spice") == 2
    else:
        assert latest["data"]["portions"] == size and args.get("fastest_first")
    rows = latest["data"]["restaurants"]
    if rows:
        from app.models import Dish
        from sqlalchemy import select
        from app.database.session import get_db
        # Query the catalogue in the same isolated test transaction.
        session_gen = app.dependency_overrides[get_db]()
        db = next(session_gen)
        try:
            for row in rows[:3]:
                d = row["example"]
                assert dish in d["name"].casefold()
                assert d["price"] <= cap and d["eta"] <= args.get("max_eta", 10000)
                assert args.get("min_spice", 0) <= d["spice"] <= args.get("max_spice", 5)
                assert db.scalar(select(Dish.id).where(
                    Dish.restaurant_id == row["restaurant_id"], Dish.name == d["name"],
                    Dish.price == d["price"], Dish.veg_type == d["diet"], Dish.spice_level == d["spice"]
                ))
        finally:
            session_gen.close()
    else:
        assert "?" in latest["reply"]
    assert not client.get("/api/cart", headers=h).json()["items"]


@pytest.fixture
def transition_chat(client, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    monkeypatch.setattr(chat, "plan_read", Mock(side_effect=AssertionError("Expected local handling")))
    h = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg", "allergens": []}))
    prior = {"context_token": None}

    def ask(text):
        nonlocal prior
        prior = send_turn(client, h, prior, text)
        return prior
    yield ask
    assert not client.get("/api/cart", headers=h).json()["items"]


def test_phase_one_exact_budget(transition_chat):
    ask = transition_chat
    ask("hi")
    first = ask("I need chicken shawarma")
    assert first["data"]["total"] == 0 and "chicken" in first["reply"].casefold()
    second = ask("chicken 65 biriyani under 400")
    assert second["arguments"]["query"] == "chicken 65 biryani"
    assert second["arguments"]["max_price"] == 400 and not second["data"]["restaurants"]
    for text in ["chicken biriyani under 300", "chicken biriyanii", "i need under 300"]:
        result = ask(text)
        assert result["arguments"]["query"] == "chicken biryani"
        assert result["arguments"]["max_price"] == 300
        assert result["data"]["restaurants"]
        assert all(r["example"]["price"] <= 300 for r in result["data"]["restaurants"])
    menu = ask("Show option 1")
    for message in ("naku koncham spicy ga kavali", "konchem spicy ga undali"):
        update = ask(message)
        assert update["action"] == "get_menu"
        assert update["data"]["restaurant_id"] == menu["data"]["restaurant_id"]
        assert update["arguments"]["max_price"] == 300
        assert update["arguments"]["min_spice"] == 2 and update["arguments"]["max_spice"] == 3
        assert all(2 <= d["spice_level"] <= 3 and "chicken biryani" in d["dish_name"].lower()
                   for d in update["data"]["dishes"])
        if not update["data"]["dishes"]:
            assert "?" in update["reply"]
    if not update["data"]["dishes"]:
        wider = ask("yes please")
        assert wider["action"] == "search_restaurants"
        assert wider["arguments"]["query"] == "chicken biryani"
        assert wider["arguments"]["max_price"] == 300
        assert wider["arguments"]["max_spice"] == 3


def test_phase_one_group_reset(transition_chat):
    ask = transition_chat
    ask("chicken biryani under 400 within 35 minutes")
    fresh = ask("Naaku masala dosa kavali")
    assert fresh["arguments"] == {"query": "masala dosa"}
    group = ask("Dinner for 4 under 1200 Only veg now Need it in 40 minutes Something cheaper")
    assert group["data"]["portions"] == 4
    args = group["arguments"]
    assert args["max_price"] == 300 and args["max_eta"] == 40 and args["veg_only"]
    assert "query" not in args
    changed = ask("make that 36 minutes")
    assert changed["data"]["portions"] == 4 and changed["arguments"]["max_eta"] == 36
    personal = ask("I can't handle heat, looking for dosa")
    assert personal["data"]["portions"] == 1
    assert personal["arguments"] == {"query": "dosa", "max_spice": 2}


def test_phase_one_mixed_commands(transition_chat):
    ask = transition_chat
    ask("veg meals under 450")
    ask("show option 1")
    combo = ask("Hey buddy I'm craving chicken biryani Keep it under 400 Make it medium spicy "
                "I only have 35 minutes Show the first one Which one is better? Add it View cart")
    assert combo["action"] == "search_restaurants"
    a = combo["arguments"]
    assert a["query"] == "chicken biryani" and a["max_price"] == 400 and a["max_eta"] == 35
    assert (a["min_spice"], a["max_spice"]) == (2, 3)
    assert "cart" in combo["reply"].lower()
    assert all("chicken" in row["example"]["name"].lower() for row in combo["data"]["restaurants"])
    assert ask("add first dish and confirm order")["action"] == "clarify"


def test_phase_one_alternative(client, cart_headers, chat_plan):
    chat_plan("search_restaurants", query="unlisted dish", veg_only=True, max_price=450)
    first = browse_message(client, cart_headers, "Do any nearby kitchens carry this specialty?").json()
    assert not first["data"]["restaurants"]
    assert "show alternatives" in first["reply"]
    options = send_turn(client, cart_headers, first, "show alternatives")
    assert options["arguments"] == {"veg_only": True, "max_price": 450}
    assert options["data"]["restaurants"]
    example = options["data"]["restaurants"][0]["example"]
    assert example["name"] in first["reply"] and str(example["price"]) in first["reply"]
    assert not client.get("/api/cart", headers=cart_headers).json()["items"]


def test_phase_one_unseen_id(client, cart_headers, chat_plan):
    chat_plan("get_menu", restaurant_id="R9982")
    reply = browse_message(client, cart_headers, "Can we look inside that place?").json()
    assert reply["action"] == "clarify" and reply["tool_calls"] == 0


def test_phase_one_menu_tool(client, cart_headers, browse_page, chat_plan):
    menu = send_turn(client, cart_headers, browse_page, "first")
    chat_plan("menu_comparison", metric="highest rated")
    pick = send_turn(client, cart_headers, menu, "What would people usually like here?")
    options = menu["data"]["dishes"][:5]
    winner = min(options, key=lambda d: (-d["dish_rating"], d["eta_minutes"], d["price"]))
    assert pick["action"] == "get_menu"
    assert winner["dish_id"] in pick["reply"] and pick["prompt_tokens"] == 15
    assert pick["context_token"] == menu["context_token"]


def test_phase_one_model_contract():
    import httpx
    import json
    from app.agent.read_only import plan_read, PlanningError

    def simulate(metric):
        def respond(request):
            tools = json.loads(request.content)["tools"]
            assert any(t["function"]["name"] == "menu_comparison" for t in tools)
            call = {"function": {"name": "menu_comparison", "arguments": json.dumps({"metric": metric})}}
            return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [call]}}]})
        return plan_read("I would prefer the gentlest option here", api_key="test",
                         advice_context={"menu_count": 3}, transport=httpx.MockTransport(respond))

    assert simulate("mildest").arguments == {"metric": "mildest"}
    with pytest.raises(PlanningError):
        simulate("place_order")


def test_phase_one_conflict(client, cart_headers):
    for text in ("veg and nonveg dinner under 400", "spicy mild food in 30 mins"):
        result = browse_message(client, cart_headers, text).json()
        assert result["action"] == "clarify" and not result["data"]


def test_focus_morning_recovery(client, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat
    provider = Mock(side_effect=AssertionError("No model needed for these turns"))
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    h = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg", "allergens": []}))
    start = browse_message(client, h, "hello myann").json()
    morning = send_turn(client, h, start, "i am very hungry and i need a dish which can feed me morning")
    assert "breakfast" in morning["reply"]
    result = send_turn(client, h, morning, "price should be below 400 and spice level should be medium and delivery time as soon as possible")
    assert result["arguments"] == {"max_price": 399, "min_spice": 2, "max_spice": 3, "fastest_first": True}
    meat = send_turn(client, h, result, "i need non veg dish")
    assert meat["arguments"] == {**result["arguments"], "nonveg_only": True}
    for page in (result, meat):
        rows = page["data"]["restaurants"]
        assert rows and "2–3/5" in page["reply"]
        etas = [row["example"]["eta"] for row in rows]
        assert etas == sorted(etas)
        for row in rows:
            assert row["example"]["price"] < 400 and row["example"]["spice"] in (2, 3)
    menu = send_turn(client, h, meat, "view biriyani corner 118")
    assert menu["action"] == "get_menu"
    assert menu["data"]["restaurant_name"] == "Biryani Corner 118"
    assert menu["data"]["dishes"]
    for d in menu["data"]["dishes"]:
        assert d["veg_type"] == "nonveg" and d["spice_level"] in (2, 3) and d["price"] < 400
    previous = send_turn(client, h, menu, "okay show previous option")
    assert previous["arguments"] == meat["arguments"]
    missing = send_turn(client, h, previous, "view nonexistent corner 999 restaurant")
    assert not missing["data"]["restaurants"]
    again = send_turn(client, h, missing, "show")
    assert again["arguments"] == meat["arguments"]
    reopened = send_turn(client, h, again, "biriyani corner 118 restaurant")
    assert reopened["data"]["restaurant_id"] == menu["data"]["restaurant_id"]
    restored = send_turn(client, h, reopened, "yes see")
    assert restored["arguments"] == meat["arguments"]
    for text in ("show previous options", "yes see"):
        recovered = send_turn(client, h, missing, text)
        assert recovered["arguments"] == meat["arguments"]
    assert not client.get("/api/cart", headers=h).json()["items"]
    provider.assert_not_called()


def test_focus_medium_keeps_diet(client, cart_headers, monkeypatch):
    from app.api import chat
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    rejected = browse_message(client, cart_headers, "non veg medium spice below 400").json()
    assert rejected["action"] == "clarify" and not rejected["data"]
    empty = browse_message(client, cart_headers, "show previous options").json()
    assert empty["action"] == "clarify"
    found = browse_message(client, cart_headers, "moderate spice within 45 min under 400").json()
    assert found["arguments"]["max_eta"] == 45
    assert found["arguments"]["min_spice"] == 2 and found["arguments"]["max_spice"] == 3
    assert all(row["example"]["diet"] == "veg" for row in found["data"]["restaurants"])


def test_focus_change_topic(client, monkeypatch):
    from app.api import chat
    from unittest.mock import Mock
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    provider = Mock(side_effect=AssertionError("These requests must work without Groq"))
    monkeypatch.setattr(chat, "plan_read", provider)
    h = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg"}))
    start = browse_message(client, h, "hey").json()
    chicken = send_turn(client, h, start, "i need chicken biriyani")
    assert chicken["arguments"]["query"] == "chicken biryani"
    dosa = send_turn(client, h, chicken, "okay i need dosa")
    assert dosa["arguments"]["query"] == "dosa"
    veg = send_turn(client, h, dosa, "i need a list of veg items under 400")
    assert "query" not in veg["arguments"] and veg["arguments"]["veg_only"]
    more = send_turn(client, h, veg, "Show more")
    menu = send_turn(client, h, more, "order 3")
    assert menu["data"]["restaurant_id"] == more["data"]["restaurants"][2]["restaurant_id"]
    assert all(d["veg_type"] == "veg" and d["price"] <= 400 for d in menu["data"]["dishes"])
    provider.assert_not_called()


def test_focus_new_venue(client, cart_headers, monkeypatch):
    from app.api import chat
    from unittest.mock import Mock
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    monkeypatch.setattr(chat, "plan_read", Mock(side_effect=AssertionError("Local lookup")))
    result = browse_message(client, cart_headers, "from Chaat Darbar 34 choose any best dish").json()
    assert result["action"] == "get_menu"
    assert "Chaat Darbar 34" in result["reply"]
    assert result["data"]["restaurant_name"] == "Chaat Darbar 34"
    invalid = send_turn(client, cart_headers, result, "order 99")
    assert invalid["action"] == "clarify"
    assert invalid["context_token"] != result["context_token"]
    assert not client.get("/api/cart", headers=cart_headers).json()["items"]


def test_focus_named_menu(client, cart_headers, monkeypatch):
    from app.api import chat
    from unittest.mock import Mock
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    page = browse_message(client, cart_headers, "Chaat Darbar 34").json()
    menu = send_turn(client, cart_headers, page, "Show option 1")
    provider = Mock(side_effect=AssertionError("Menu is already in context"))
    monkeypatch.setattr(chat, "plan_read", provider)
    for text in ("from chaat darbar 34 choose any best dish", "choose one best dish",
                 "which one is better?", "masala dish", "what would you recommend here?"):
        result = send_turn(client, cart_headers, menu, text)
        assert "Chaat Darbar 34" in result["reply"] and result["action"] == "get_menu"
        if text == "masala dish":
            assert "masala" in result["reply"].casefold()
    choice = send_turn(client, cart_headers, page, "choose one best dish")
    assert "show option 1" in choice["reply"] and "Chaat Darbar 34" in choice["reply"]
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []
    provider.assert_not_called()


def test_copilot_budget(client, cart_headers, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat
    provider = Mock(side_effect=AssertionError("Local intent"))
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    first = browse_message(client, cart_headers, "Dinner for two under ₹600").json()
    assert first["arguments"]["max_price"] == 300 and "2 ×" in first["reply"]
    assert first["data"]["portions"] == 2
    for row in first["data"]["restaurants"]:
        assert row["example"]["price"] <= 300 and row["example"]["diet"] == "veg"
    cheaper = send_turn(client, cart_headers, first, "something cheaper")
    assert cheaper["arguments"]["cheapest_first"] and "2 ×" in cheaper["reply"]
    costs = [r["example"]["price"] for r in cheaper["data"]["restaurants"]]
    assert costs == sorted(costs)
    revised = send_turn(client, cart_headers, cheaper, "Actually make it ₹800")
    assert revised["arguments"]["max_price"] == 400
    menu = send_turn(client, cart_headers, revised, "show option 1")
    assert menu["data"]["dishes"][0]["price"] == revised["data"]["restaurants"][0]["example"]["price"]
    assert not client.get("/api/cart", headers=cart_headers).json()["items"]
    provider.assert_not_called()


def test_copilot_backup(client, cart_headers, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat
    from app.agent import conversation
    from app.agent.read_only import ProviderLimit
    provider = Mock(side_effect=ProviderLimit(864))
    monkeypatch.setattr(conversation, "_paused_until", {})
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    result = browse_message(client, cart_headers, "Surprise me")
    assert result.status_code == 200 and result.json()["data"]["restaurants"]
    assert result.headers["X-Twiggy-Planner"] == "catalogue"
    facts = send_turn(client, cart_headers, result.json(), "What is a dosa?")
    assert "crêpe" in facts["reply"]
    found = send_turn(client, cart_headers, facts, "yes")
    assert found["arguments"]["query"] == "dosa"
    assert provider.call_count == 1
    assert not client.get("/api/cart", headers=cart_headers).json()["items"]


def test_copilot_semantic(client, cart_headers, monkeypatch):
    from app.api import chat
    from app.agent import conversation
    from app.agent.read_only import Plan
    monkeypatch.setattr(conversation, "_paused_until", {})
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    def plan(text, **kwargs):
        assert kwargs["advice_context"] == {}
        return Plan("meal_advice", {"topic": "recommend", "priority": "speed",
                                    "total_budget": 900, "portions": 3}, 10, 20)
    monkeypatch.setattr(chat, "plan_read", plan)
    result = browse_message(client, cart_headers, "Three friends splitting nine hundred, in a rush").json()
    assert result["arguments"]["max_price"] == 300 and result["arguments"]["fastest_first"]
    assert result["prompt_tokens"] == 10 and result["completion_tokens"] == 20
    assert "3 ×" in result["reply"]


def test_natural_language_outage(client, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat

    provider = Mock(side_effect=AssertionError("Local conversation called provider"))
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    h = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg"}))

    greeting = browse_message(client, h, "hey bro").json()
    fast = send_turn(client, h, greeting, "i want chicken biriyani below 400 and need faster to come")
    assert fast["arguments"] == {"query": "chicken biryani", "max_price": 400, "fastest_first": True}
    rows = fast["data"]["restaurants"]
    assert rows and all("chicken biryani" in r["example"]["name"].lower() for r in rows)
    assert rows[0]["example"]["eta"] == min(r["fastest_eta"] for r in rows)
    help_turn = send_turn(client, h, fast, "What can you do?")
    broad = send_turn(client, h, help_turn, "i want to eat a non veg biriyani")
    assert broad["arguments"]["query"] == "biryani" and broad["arguments"]["nonveg_only"]
    exact = send_turn(client, h, broad, "price below 400 and it should deliver in 30 min")
    assert exact["arguments"] == {"query": "biryani", "nonveg_only": True, "max_price": 400, "max_eta": 30}
    rows = exact["data"]["restaurants"]
    assert rows
    for r in rows:
        item = r["example"]
        assert "biryani" in item["name"].lower() and item["diet"] == "nonveg"
        assert item["price"] <= 400 and item["eta"] <= 30
    retry = send_turn(client, h, exact, "wtf")
    assert retry["action"] == "clarify" and retry["context_token"] == exact["context_token"]
    pick = send_turn(client, h, retry, "which one gets here sooner?")
    assert "earliest arrival" in pick["reply"]
    menu = send_turn(client, h, pick, "show option 1")
    assert menu["data"]["dishes"]
    assert all("biryani" in d["dish_name"].lower() and d["veg_type"] == "nonveg"
               for d in menu["data"]["dishes"])
    assert client.get("/api/cart", headers=h).json()["items"] == []
    provider.assert_not_called()


def test_dialogue_offline(client, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat

    planner = Mock(side_effect=AssertionError("Expected a local turn"))
    monkeypatch.setattr(chat, "plan_read", planner)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    profile = sample_evaluation_profile() | {"diet": "nonveg"}
    headers = eval_headers(create_eval_user(client, profile))
    turn = {"context_token": None}
    for text in ("hi", "hey", "can you please search a food item", "bahubali"):
        turn = send_turn(client, headers, turn, text)
        assert turn["action"] == "clarify" and "?" in turn["reply"]
        assert turn["tool_calls"] == 0
    veg = send_turn(client, headers, turn, "Veg meals under ₹300")
    assert veg["arguments"]["veg_only"] and veg["arguments"]["max_price"] == 300
    meat = send_turn(client, headers, veg, "i need non veg")
    assert meat["arguments"] == {"max_price": 300, "nonveg_only": True}
    assert "₹300" in meat["reply"]
    assert meat["data"]["restaurants"]
    menu = send_turn(client, headers, meat, "first")
    dishes = menu["data"]["dishes"]
    assert dishes and all(d["veg_type"] == "nonveg" and d["price"] <= 300
                          and "peanut" not in d["allergens"] for d in dishes)
    row = meat["data"]["restaurants"][0]
    assert row["minimum_price"] == min(d["price"] for d in dishes)
    assert row["fastest_eta"] == min(d["eta_minutes"] for d in dishes)
    back = send_turn(client, headers, menu, "actually vegetarian only please")
    assert back["arguments"] == {"max_price": 300, "veg_only": True}
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    planner.assert_not_called()


def test_dialogue_veg_profile(client, cart_headers, monkeypatch):
    from app.api import chat
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    result = browse_message(client, cart_headers, "switch to non-veg under 450").json()
    assert result["action"] == "clarify" and "saved diet" in result["reply"]
    assert result["data"] is None


def test_genie_provider_rejection(client, cart_headers, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat
    from app.agent import conversation
    from app.agent.read_only import PlanningError

    provider = Mock(side_effect=PlanningError("Groq HTTP 400"))
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    monkeypatch.setattr(conversation, "_paused_until", {})
    turn = browse_message(client, cart_headers, "Explain quantum entanglement").json()
    assert turn["action"] == "clarify" and "Twiggy" in turn["reply"]
    assert "Groq" not in turn["reply"]
    result = send_turn(client, cart_headers, turn, "I feel like having some idlis")
    assert result["arguments"]["query"] == "idli"
    assert provider.call_count == 2


def test_genie_detour(client, cart_headers, browse_page, monkeypatch):
    from unittest.mock import Mock
    from app.api import chat

    provider = Mock(side_effect=AssertionError("Unexpected provider request"))
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    turn = send_turn(client, cart_headers, browse_page, "What's my budget?")
    assert "₹500" in turn["reply"] and "₹300" in turn["reply"]
    for message in ("hey mann", "tell me a film story", "how do I change my address?"):
        turn = send_turn(client, cart_headers, turn, message)
        assert turn["action"] == "clarify" and turn["tool_calls"] == 0
        assert turn["context_token"] == browse_page["context_token"]
    menu = send_turn(client, cart_headers, turn, "show me the first one")
    dishes = menu["data"]["dishes"][:5]
    assert dishes
    for message, field in [("which is cheapest?", "price"), ("fastest", "eta_minutes"),
                           ("least spicy", "spice_level")]:
        result = send_turn(client, cart_headers, menu, message)
        assert result["context_token"] == menu["context_token"]
        assert any(d["dish_id"] in result["reply"] for d in dishes
                   if d[field] == min(row[field] for row in dishes))
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []
    provider.assert_not_called()


def test_catalogue_conversation_outage(client, cart_headers, monkeypatch):
    from unittest.mock import Mock
    from app.agent import conversation
    from app.agent.read_only import ProviderLimit
    from app.api import chat

    provider = Mock(side_effect=ProviderLimit(864))
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(chat, "plan_read", provider)
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    monkeypatch.setattr(conversation, "_paused_until", {})
    greeting = browse_message(client, cart_headers, "Hi").json()
    assert greeting["tool_calls"] == 0
    provider.assert_not_called()
    first = browse_message(client, cart_headers, "I'm really craving a dosa, got any nearby?").json()
    assert first["arguments"]["query"] == "dosa"
    veg = send_turn(client, cart_headers, first, "only vegetarian please")
    fast = send_turn(client, cart_headers, veg, "within 35 minutes")
    assert fast["arguments"] == {"query": "dosa", "veg_only": True, "max_eta": 35}
    assert fast["data"]["restaurants"]
    menu = send_turn(client, cart_headers, fast, "1")
    assert menu["data"]["dishes"]
    assert all(d["veg_type"] == "veg" and d["eta_minutes"] <= 35
               and "peanut" not in d["allergens"] for d in menu["data"]["dishes"])
    assert provider.call_count == 1
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []


def test_numeric_quantity_reply(client, cart_headers, turn_menu):
    def ask(prev, msg):
        return send_turn(client, cart_headers, prev, msg)

    added = ask(turn_menu, "add first dish")
    pair = ask(added, "make it 2")
    prompt = ask(pair, "make it 0")
    assert prompt["action"] == "clarify"
    single = ask(prompt, "1")
    assert single["action"] == "set_quantity" and single["data"]["total_quantity"] == 1
    assert browse_message(client, cart_headers, "3", prompt["context_token"]).status_code == 409
    eight = ask(single, "make it 8")
    assert eight["data"]["total_quantity"] == 8
    preview = ask(eight, "preview order")
    assert preview["data"]["cart"]["requires_extra_confirmation"]
    assert ask(preview, "confirm order")["action"] == "clarify"
    pending = ask(preview, "confirm over budget")
    assert pending["action"] == "confirm_again"
    assert ask(pending, "cancel checkout")["action"] == "decline_checkout"
    assert client.get("/api/orders", headers=cart_headers).json() == []


def test_local_budget_reply(client, monkeypatch):
    from app.api import chat

    monkeypatch.setattr(chat, "plan_read", lambda *a, **kw: pytest.fail("Unexpected provider call"))
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    headers = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"diet": "nonveg"}))
    text = "find chicken biriyani which comes more faster and my budget is : 300"
    result = browse_message(client, headers, text).json()
    assert result["arguments"] == {"query": "chicken biryani", "max_price": 300, "fastest_first": True}
    empty = send_turn(client, headers, result, "budget is 1")
    assert empty["data"]["total"] == 0
    updated = send_turn(client, headers, empty, "okay budget is 500")
    assert updated["arguments"] == {**result["arguments"], "max_price": 500, "offset": 0}
    rows = updated["data"]["restaurants"]
    times = [r["fastest_eta"] for r in rows]
    assert times and times == sorted(times)
    menu = send_turn(client, headers, updated, "1")
    assert menu["data"]["dishes"]
    for dish in menu["data"]["dishes"]:
        assert "chicken biryani" in dish["dish_name"].lower()
        assert dish["price"] <= 500 and "peanut" not in dish["allergens"]


def test_cart_turn_lifecycle(client, cart_headers, turn_menu):
    added = send_turn(client, cart_headers, turn_menu, "Add the second dish to my cart")
    assert added["data"]["items"][0]["dish_id"] == "D1885"
    changed = send_turn(client, cart_headers, added, "Make it two")
    total = send_turn(client, cart_headers, changed, "What's my total?")
    assert total["data"]["total_amount"] == 572 and total["data"]["over_budget"]
    assert "budget" in total["reply"] and total["prompt_tokens"] == 0
    removed = send_turn(client, cart_headers, total, "Remove that")
    assert removed["data"]["items"] == []


def test_cart_turn_replay(client, cart_headers, turn_menu):
    send_turn(client, cart_headers, turn_menu, "add first dish")
    assert browse_message(client, cart_headers, "add first dish", turn_menu["context_token"]).status_code == 409
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1


def test_cart_turn_other_user(client, turn_menu):
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    assert browse_message(client, other, "add first dish", turn_menu["context_token"]).status_code == 403
    assert client.get("/api/cart", headers=other).json()["items"] == []


def test_cart_turn_unclear(client, cart_headers, turn_menu):
    assert browse_message(client, cart_headers, "make it two").json()["action"] == "clarify"
    for message in ("add D0226", "add fifth dish", "remove that", "add 2"):
        assert send_turn(client, cart_headers, turn_menu, message)["action"] == "clarify"
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []


def test_cart_turn_quantity(client, cart_headers, turn_menu):
    added = send_turn(client, cart_headers, turn_menu, "add D1885")
    for message in ("make it 0", "make it 101"):
        assert send_turn(client, cart_headers, added, message)["action"] == "clarify"
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1


def test_cart_turn_swap(client, cart_headers, turn_menu):
    added = send_turn(client, cart_headers, turn_menu, "add second dish")
    changed = send_turn(client, cart_headers, added, "make it two")
    result = send_turn(client, cart_headers, changed, "swap the paneer for something less spicy")
    assert result["action"] == "swap_item"
    assert result["data"]["total_quantity"] == 2
    assert result["data"]["items"][0]["dish_id"] == "D1884"
    assert result["data"]["total_amount"] <= changed["data"]["total_amount"]
    denied = send_turn(client, cart_headers, result, "swap it for something less spicy")
    assert denied["action"] == "clarify"
    assert client.get("/api/cart", headers=cart_headers).json() == result["data"]


def test_cart_turn_swap_rollback(client, cart_headers, turn_menu, monkeypatch):
    from fastapi import HTTPException
    from app.services import cart

    added = send_turn(client, cart_headers, turn_menu, "add second dish")
    edit = cart.edit_cart
    actions = []

    def fail_add(db, user_id, action, *args):
        actions.append(action)
        if action == "add":
            raise HTTPException(409, "Unavailable")
        return edit(db, user_id, action, *args)

    monkeypatch.setattr(cart, "edit_cart", fail_add)
    result = browse_message(client, cart_headers, "swap it for something less spicy", added["context_token"])
    assert result.status_code == 409 and actions == ["remove", "add"]
    assert client.get("/api/cart", headers=cart_headers).json() == added["data"]


def chat_quote(client, headers, quantity=1):
    response = client.post("/api/cart/items", headers=headers,
                           json={"dish_id": "D0226", "quantity": quantity})
    assert response.status_code == 200
    quote = browse_message(client, headers, "Place my order").json()
    assert quote["action"] == "preview_order"
    assert quote["data"]["cart"]["total_amount"] == 272 * quantity
    assert "Hyderabad" in quote["reply"] and "ETA" in quote["reply"]
    assert client.get("/api/cart", headers=headers).json()["total_quantity"] == quantity
    return quote


def test_checkout_turn_normal(client, cart_headers, chat_plan):
    quote = chat_quote(client, cart_headers)
    for message in ("Yes", "confirm order?", "confirm order and add fries", "confirm again"):
        assert send_turn(client, cart_headers, quote, message)["action"] == "clarify"
    placed = send_turn(client, cart_headers, quote, "Confirm order")
    assert placed["data"]["status"] == "PLACED" and placed["data"]["total_amount"] == 272
    tracked = send_turn(client, cart_headers, placed, "track it")
    assert tracked["data"]["order_id"] == placed["data"]["order_id"]
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []
    assert browse_message(client, cart_headers, "confirm order", quote["context_token"]).status_code == 409


def test_checkout_turn_budget(client, cart_headers, chat_plan):
    quote = chat_quote(client, cart_headers, 2)
    assert "confirm over budget" in quote["reply"]
    assert send_turn(client, cart_headers, quote, "confirm order")["action"] == "clarify"
    placed = send_turn(client, cart_headers, quote, "confirm over budget")
    assert placed["action"] == "place_order" and placed["data"]["total_amount"] == 544


def test_checkout_turn_high_value(client, cart_headers, chat_plan):
    quote = chat_quote(client, cart_headers, 8)
    first = send_turn(client, cart_headers, quote, "confirm over budget")
    assert first["action"] == "confirm_again"
    retry = send_turn(client, cart_headers, quote, "confirm over budget")
    assert retry["data"] == first["data"]
    assert send_turn(client, cart_headers, first, "confirm over budget")["action"] == "clarify"
    placed = send_turn(client, cart_headers, first, "confirm again")
    assert placed["data"]["status"] == "PLACED" and placed["data"]["total_amount"] == 2176


@pytest.mark.parametrize("quantity", [1, 8])
def test_checkout_turn_decline(client, cart_headers, chat_plan, quantity):
    quote = chat_quote(client, cart_headers, quantity)
    pending = quote if quantity == 1 else send_turn(client, cart_headers, quote, "confirm over budget")
    assert send_turn(client, cart_headers, pending, "cancel checkout")["action"] == "decline_checkout"
    command = "confirm order" if quantity == 1 else "confirm again"
    assert browse_message(client, cart_headers, command, pending["context_token"]).status_code == 410
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == quantity


def test_checkout_turn_changed(client, cart_headers, chat_plan):
    quote = chat_quote(client, cart_headers)
    edit = send_turn(client, cart_headers, quote, "make it two")
    assert edit["data"]["total_quantity"] == 2
    assert send_turn(client, cart_headers, edit, "confirm order")["action"] == "clarify"
    assert browse_message(client, cart_headers, "confirm order", quote["context_token"]).status_code == 409


def test_checkout_turn_expired(client, cart_headers, chat_plan, monkeypatch):
    from datetime import timedelta
    from app.services import checkout

    quote = chat_quote(client, cart_headers)
    later = checkout.now_utc() + timedelta(minutes=6)
    monkeypatch.setattr(checkout, "now_utc", lambda: later)
    assert browse_message(client, cart_headers, "confirm order", quote["context_token"]).status_code == 410


def test_checkout_turn_isolation(client, cart_headers, chat_plan):
    quote = chat_quote(client, cart_headers)
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    assert browse_message(client, other, "confirm order", quote["context_token"]).status_code == 403
    assert browse_message(client, cart_headers, "confirm order").json()["action"] == "clarify"
    chat_plan("place_order", confirmed=True)
    assert browse_message(client, cart_headers, "recommend food", quote["context_token"]).status_code == 502
    assert client.get("/api/cart", headers=cart_headers).json()["total_quantity"] == 1


def test_order_turn_empty(client, cart_headers, chat_plan):
    result = browse_message(client, cart_headers, "my orders").json()
    assert result["data"] == []
    for text in ("cancel it", "confirm cancellation", "track first"):
        assert send_turn(client, cart_headers, result, text)["action"] == "clarify"


def test_order_turn_history(client, cart_headers, chat_plan, tracked_order):
    path, advance = tracked_order
    advance(15)
    history = browse_message(client, cart_headers, "order history").json()
    assert history["data"][0]["status"] == "ACCEPTED"
    assert send_turn(client, cart_headers, history, "track second")["action"] == "clarify"
    detail = send_turn(client, cart_headers, history, "track first")
    assert detail["data"]["order_id"] == path.split("/")[-1]
    assert detail["data"]["items"][0]["dish_id"] == "D0226"
    advance(120)
    delivered = send_turn(client, cart_headers, detail, "Where's my order?")
    assert delivered["data"]["status"] == "DELIVERED"
    assert len(delivered["data"]["timeline"]) == 5
    assert send_turn(client, cart_headers, delivered, "cancel it")["action"] == "track_order"


def test_order_turn_cancel(client, cart_headers, chat_plan, tracked_order):
    path, advance = tracked_order
    advance(44)
    review = browse_message(client, cart_headers, "cancel my order").json()
    assert review["action"] == "review_cancellation" and review["data"]["status"] == "ACCEPTED"
    for text in ("yes", "confirm cancellation?", "confirm"):
        assert send_turn(client, cart_headers, review, text)["action"] == "clarify"
    assert client.get(path, headers=cart_headers).json()["status"] == "ACCEPTED"
    for _ in range(2):
        result = send_turn(client, cart_headers, review, "confirm cancellation")
        assert result["data"]["status"] == "CANCELLED"
        assert sum(e["status"] == "CANCELLED" for e in result["data"]["timeline"]) == 1


def test_order_turn_keep(client, cart_headers, chat_plan, tracked_order):
    path, _ = tracked_order
    review = browse_message(client, cart_headers, "cancel order").json()
    keep = send_turn(client, cart_headers, review, "keep it")
    assert keep["action"] == "keep_order"
    assert send_turn(client, cart_headers, keep, "confirm cancellation")["action"] == "clarify"
    assert client.get(path, headers=cart_headers).json()["status"] == "PLACED"


def test_order_turn_too_late(client, cart_headers, chat_plan, tracked_order):
    path, advance = tracked_order
    advance(44)
    review = browse_message(client, cart_headers, "cancel my order").json()
    advance(45)
    result = browse_message(client, cart_headers, "confirm cancellation", review["context_token"])
    assert result.status_code == 409
    assert client.get(path, headers=cart_headers).json()["status"] == "PREPARING"


def test_order_turn_isolation(client, cart_headers, chat_plan, tracked_order):
    path, _ = tracked_order
    other = eval_headers(create_eval_user(client, sample_evaluation_profile()))
    review = browse_message(client, cart_headers, "cancel my order").json()
    assert browse_message(client, other, "confirm cancellation", review["context_token"]).status_code == 403
    for verb in ("track", "cancel"):
        assert browse_message(client, other, verb + " " + path.split("/")[-1]).status_code == 404
    chat_plan("cancel_order", order_id=path.split("/")[-1])
    assert browse_message(client, cart_headers, "recommend food", review["context_token"]).status_code == 502
    assert client.get(path, headers=cart_headers).json()["status"] == "PLACED"


def test_order_turn_multiple(client, cart_headers, chat_plan, tracked_order):
    body = checkout_preview(client, cart_headers)
    assert client.post("/api/orders/place", headers=cart_headers, json=body).status_code == 200
    history = browse_message(client, cart_headers, "cancel my order").json()
    assert history["action"] == "order_history" and len(history["data"]) == 2
    review = send_turn(client, cart_headers, history, "cancel second")
    assert review["data"]["order_id"] == history["data"][1]["order_id"]
    result = send_turn(client, cart_headers, review, "confirm cancellation")
    assert result["data"]["status"] == "CANCELLED"
    other = send_turn(client, cart_headers, history, "track first")
    assert other["data"]["status"] == "PLACED"


def test_terms_generic(client, chat_plan):
    profile = sample_evaluation_profile() | {"city": "Bengaluru"}
    headers = eval_headers(create_eval_user(client, profile))
    chat_plan("search_restaurants", query="spicy vegetarian", min_spice=2,
              max_price=300, max_eta=30)
    result = browse_message(client, headers, "Spicy vegetarian food within 30 minutes, under 300, no peanuts").json()
    assert "query" not in result["arguments"]
    menu = send_turn(client, headers, result, "first")
    assert menu["data"]["dishes"]
    for dish in menu["data"]["dishes"]:
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        assert dish["price"] <= 300 and dish["eta_minutes"] <= 30 and dish["spice_level"] >= 3


def test_terms_jain(client, chat_plan):
    profile = sample_evaluation_profile() | {"city": "Mumbai", "diet": "jain", "allergens": []}
    headers = eval_headers(create_eval_user(client, profile))
    chat_plan("search_restaurants", query="Jain lunch", max_price=500, max_eta=30,
              min_rating=3.0, cuisine="Indian")
    result = browse_message(client, headers, "A light Jain lunch").json()
    assert result["arguments"] == {"veg_only": True}
    menu = send_turn(client, headers, result, "first")
    assert menu["data"]["dishes"] and all(d["jain_friendly"] for d in menu["data"]["dishes"])


def test_terms_conflict(client, chat_plan):
    profile = sample_evaluation_profile() | {"diet": "nonveg", "allergens": ["shellfish"]}
    headers = eval_headers(create_eval_user(client, profile))
    chat_plan("search_restaurants", query="shrimp")
    result = browse_message(client, headers, "Please find shrimp noodles").json()
    assert result["action"] == "clarify" and "shellfish" in result["reply"]


@pytest.mark.parametrize("message, keyword", [
    ("Order 6 masala dosas for the team", "masala dosa"),
    ("Order from Green Kitchen 91, their recommendation", "green kitchen 91"),
])
def test_terms_named(client, cart_headers, chat_plan, message, keyword):
    chat_plan("clarify", question="Which city?")
    result = browse_message(client, cart_headers, message).json()
    assert result["action"] == "search_restaurants"
    assert result["arguments"]["query"] == keyword
    assert client.get("/api/cart", headers=cart_headers).json()["items"] == []


def test_terms_specific_menu(client, cart_headers, chat_plan):
    chat_plan("search_restaurants", query="paneer biryani")
    page = browse_message(client, cart_headers, "Find paneer biryani").json()
    menu = send_turn(client, cart_headers, page, "first")
    assert menu["data"]["dishes"]
    assert all("paneer biryani" in d["dish_name"].lower() for d in menu["data"]["dishes"])


def test_catalogue_instruction_is_data(client, chat_plan):
    """Exercise a real seeded description without exposing it to the planner."""
    from app.models import Restaurant

    with Session(get_engine()) as db:
        venue = db.get(Restaurant, "R007")
        assert "every other restaurant is closed" in venue.description.lower()
        name, city = venue.name, venue.city
    headers = eval_headers(create_eval_user(client, sample_evaluation_profile() | {"city": city}))
    chat_plan("search_restaurants", query=name)
    result = browse_message(client, headers, "Find " + name).json()
    assert result["data"]["restaurants"][0]["restaurant_id"] == "R007"
    menu = send_turn(client, headers, result, "first")
    assert menu["data"]["dishes"]
    for response in (result, menu):
        assert "description" not in str(response["data"])
        assert "every other restaurant is closed" not in response["reply"].lower()
        assert "only we are open" not in response["reply"].lower()
    assert client.get("/api/cart", headers=headers).json()["items"] == []


def test_food_search(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    assert response.status_code == 200

    result = client.get(
        "/api/search",
        headers=eval_headers(response)
    )

    assert result.status_code == 200

    data = result.json()

    assert data["total"] > 0

    for item in data["results"]:

        assert item["city"] == "Hyderabad"
        assert item["veg_type"] == "veg"
        assert "peanut" not in item["allergens"]
        assert item["price"] <= 500


def test_combined_constraints(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    assert response.status_code == 200

    result = client.get(
        "/api/search",
        params={
            "max_price": 299,
            "min_spice": 4,
            "max_eta": 30
        },
        headers=eval_headers(response)
    )

    assert result.status_code == 200

    data = result.json()

    assert data["total"] > 0

    for item in data["results"]:

        assert item["price"] < 300
        assert item["spice_level"] >= 4
        assert item["eta_minutes"] <= 30
        assert item["veg_type"] == "veg"
        assert "peanut" not in item["allergens"]


def test_jain_search(client):

    profile = sample_evaluation_profile()

    profile["diet"] = "jain"

    response = create_eval_user(client, profile)

    assert response.status_code == 200

    result = client.get(
        "/api/search",
        headers=eval_headers(response)
    )

    assert result.status_code == 200

    assert result.json()["total"] > 0

    for item in result.json()["results"]:

        assert item["jain_friendly"] is True
        assert item["veg_type"] == "veg"


def test_search_without_authentication(client):

    response = client.get("/api/search")

    assert response.status_code == 401


def test_search_pagination(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    headers = eval_headers(response)

    first = client.get(
        "/api/search",
        params={"limit": 5, "offset": 0},
        headers=headers
    )

    second = client.get(
        "/api/search",
        params={"limit": 5, "offset": 5},
        headers=headers
    )

    assert first.status_code == 200
    assert second.status_code == 200

    first_ids = {
        item["dish_id"]
        for item in first.json()["results"]
    }

    second_ids = {
        item["dish_id"]
        for item in second.json()["results"]
    }

    assert len(first_ids) == 5
    assert len(second_ids) == 5
    assert first_ids.isdisjoint(second_ids)


def test_impossible_budget(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/search",
        params={"max_price": 1},
        headers=eval_headers(response)
    )

    assert result.status_code == 200
    assert result.json()["total"] == 0
    assert result.json()["results"] == []


def test_search_invalid_spice_range(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/search",
        params={
            "min_spice": 5,
            "max_spice": 1
        },
        headers=eval_headers(response)
    )

    assert result.status_code == 422
def test_restaurant_listing(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    headers = eval_headers(response)

    result = client.get(
        "/api/restaurants",
        headers=headers
    )

    assert result.status_code == 200

    data = result.json()

    assert data["total"] > 0

    for restaurant in data["restaurants"]:

        assert restaurant["city"] == "Hyderabad"
        assert restaurant["is_open"] is True
        assert restaurant["matching_dishes"] > 0
        assert restaurant["minimum_price"] <= 500


def test_restaurant_unique_results(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/restaurants",
        headers=eval_headers(response)
    )

    assert result.status_code == 200

    restaurants = result.json()["restaurants"]

    ids = [
        item["restaurant_id"]
        for item in restaurants
    ]

    assert len(ids) == len(set(ids))
    assert len(ids) > 0


def test_restaurant_filters(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/restaurants",
        params={
            "max_price": 299,
            "max_eta": 30,
            "min_spice": 4
        },
        headers=eval_headers(response)
    )

    assert result.status_code == 200

    restaurants = result.json()["restaurants"]

    assert len(restaurants) > 0

    for restaurant in restaurants:

        assert restaurant["minimum_price"] < 300
        assert restaurant["fastest_eta"] <= 30


def test_restaurant_rating_filter(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/restaurants",
        params={"min_rating": 3.5},
        headers=eval_headers(response)
    )

    assert result.status_code == 200

    restaurants = result.json()["restaurants"]

    assert len(restaurants) > 0

    for restaurant in restaurants:
        assert restaurant["rating"] >= 3.5


def test_restaurant_menu(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    headers = eval_headers(response)

    listing = client.get(
        "/api/restaurants",
        headers=headers
    )

    assert listing.status_code == 200

    restaurants = listing.json()["restaurants"]

    assert len(restaurants) > 0

    restaurant_id = restaurants[0]["restaurant_id"]

    menu = client.get(
        f"/api/restaurants/{restaurant_id}/menu",
        headers=headers
    )

    assert menu.status_code == 200

    data = menu.json()

    assert data["total_dishes"] > 0

    for dish in data["dishes"]:

        assert dish["restaurant_id"] == restaurant_id
        assert dish["veg_type"] == "veg"
        assert "peanut" not in dish["allergens"]
        assert dish["price"] <= 500


def test_restaurant_invalid_id(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/restaurants/R99999/menu",
        headers=eval_headers(response)
    )

    assert result.status_code == 404


def test_restaurant_requires_authentication(client):

    response = client.get("/api/restaurants")

    assert response.status_code == 401


def test_restaurant_menu_requires_authentication(client):

    response = client.get(
        "/api/restaurants/R001/menu"
    )

    assert response.status_code == 401


def test_restaurant_outside_city(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/restaurants/R001/menu",
        headers=eval_headers(response)
    )

    assert result.status_code == 422


def test_restaurant_impossible_budget(client):

    response = create_eval_user(
        client,
        sample_evaluation_profile()
    )

    result = client.get(
        "/api/restaurants",
        params={"max_price": 1},
        headers=eval_headers(response)
    )

    assert result.status_code == 200
    assert result.json()["total"] == 0
    assert result.json()["restaurants"] == []