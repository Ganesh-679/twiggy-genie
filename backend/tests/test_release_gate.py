from fastapi.testclient import TestClient
from app import production


def test_site_boundaries(tmp_path, monkeypatch):
    for name in ("assets", "plates"):
        (tmp_path / name).mkdir()
    (tmp_path / "index.html").write_text("Genie")
    (tmp_path / "assets" / "check.js").write_text("ok")
    with TestClient(production.build_site(tmp_path)) as client:
        root = client.get("/")
        assert root.text == "Genie" and "frame-ancestors 'none'" in root.headers["Content-Security-Policy"]
        assert client.get("/assets/check.js").text == "ok"
        assert client.get("/health").status_code == 200
        assert client.get("/.env").status_code == 404
        assert client.post("/api/chat", json={"message": "hello"},
                           headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        for path in ("/api/chat", "/mcp"):
            response = client.post(path, json={})
            assert response.status_code in (401, 403)
            assert response.headers["cache-control"] == "no-store"

        def unavailable():
            raise RuntimeError("private database detail")
        monkeypatch.setattr(production, "get_engine", unavailable)
        response = client.get("/ready")
        assert response.status_code == 503 and "private" not in response.text


def test_catalogue_outage_group_and_limits(monkeypatch, client, cart_headers):
    from app.api import chat
    from app.core.rate_limit import RateLimiter
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(chat, "chat_limit", RateLimiter())
    token = None

    def ask(text):
        nonlocal token
        response = client.post("/api/chat", headers=cart_headers,
                               json={"message": text, "context_token": token})
        assert response.status_code == 200
        reply = response.json()
        token = reply["context_token"]
        return reply

    meal = ask("get me a vegetarian lunch under 380 within 45 minutes")
    assert meal["action"] == "search_restaurants"
    assert meal["arguments"]["max_eta"] == 45 and meal["arguments"]["max_price"] == 380
    token = None
    ask("Dinner for 3 under 1200")
    assert ask("Show option 1")["action"] == "get_menu"
    assert ask("add first dish")["action"] == "add_to_cart"
    changed = ask("make it 3")
    assert changed["action"] == "set_quantity" and changed["data"]["total_quantity"] == 3
    assert not client.get("/api/orders", headers=cart_headers).json()


if __package__:
    from .test_auth import client, cart_headers
else:
    from test_auth import client, cart_headers
