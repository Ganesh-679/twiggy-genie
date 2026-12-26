"""Mocked browser checks for the production build. No live orders or API calls."""

import os
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

DIST = Path(__file__).resolve().parents[1] / "dist"
FIXTURES = [
    (
        "Grilled Chicken Bowl (Regular)",
        "Biryani Corner 118",
        338,
        24,
        "nonveg",
        "Healthy",
    ),
    ("Idli Sambar (Large)", "Dosa Darbar 58", 272, 39, "veg", "South Indian"),
    ("Millet Khichdi", "Spice House 94", 322, 52, "veg", "Healthy"),
    ("Hyderabadi Chicken Biryani", "Tiffin Express 76", 286, 51, "nonveg", "Biryani"),
    ("Masala Dosa (Large)", "Dosa Darbar 58", 272, 24, "veg", "South Indian"),
    ("Sprouts Chaat (Special)", "Biryani Corner 118", 405, 29, "veg", "Healthy"),
]
DISHES = [
    {
        "dish_name": n,
        "dish_id": f"D{i}",
        "restaurant_name": r,
        "price": p,
        "eta_minutes": t,
        "veg_type": v,
        "cuisine": c,
        "dish_rating": round(4.9 - i * 0.1, 1),
        "spice_level": i % 4,
        "allergens": ["dairy"] if i == 1 else [],
    }
    for i, (n, r, p, t, v, c) in enumerate(FIXTURES)
]


def check(browser, width, height=900):
    page = browser.new_page(viewport={"width": width, "height": height})
    page.set_default_timeout(4500)
    errors, confirmations, edits, lookups = [], [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    profile = {"budget": 500, "diet": "nonveg", "allergens": []}
    address = {
        "address_line": "Garden Street, Jubilee Hills",
        "city": "Hyderabad",
        "latitude": 17.43,
        "longitude": 78.41,
    }
    item = dict(DISHES[0], unit_price=338)
    cart = {
        "items": [],
        "budget": 500,
        "total_quantity": 0,
        "total_amount": 0,
        "over_budget": False,
    }
    order = {
        "order_id": "742d11ab-4f4a-4daf-8bf3-fd29dbe91cee",
        "total_amount": 676,
        "eta_minutes": 24,
        "created_at": "2026-12-24T16:02:00Z",
        "can_cancel": True,
        "status": "ACCEPTED",
        "timeline": [
            {"status": s, "created_at": "2026-12-24T16:02:00Z"}
            for s in ("PLACED", "ACCEPTED")
        ],
    }

    def quantity(n):
        cart.update(
            total_amount=n * 338,
            total_quantity=n,
            over_budget=n * 338 > 500,
            items=[dict(item, quantity=n, subtotal=n * 338)] if n else [],
        )

    def route(r):
        url = urlparse(r.request.url)
        if not url.path.startswith("/api/"):
            asset = DIST / (url.path.lstrip("/") or "index.html")
            if asset.is_file() and DIST in asset.resolve().parents:
                return r.fulfill(path=asset)
            errors.append(url.path)
            return r.abort()
        path = url.path[5:]
        data = r.request.post_data_json if r.request.post_data else None
        if path == "search":
            params = parse_qs(url.query)
            lookups.append(params)
            rows = [
                d
                for d in DISHES
                if params.get("query", [""])[0].lower() in d["dish_name"].lower()
                and ("veg_only" not in params or d["veg_type"] == "veg")
            ]
            return r.fulfill(json={"results": rows, "total": len(rows), "offset": 0})
        if path.startswith("cart/items"):
            edits.append(r.request.method)
            quantity(data.get("quantity", 1) if data else 0)
        if path == "orders/place":
            confirmations.append(data)
            if len(confirmations) == 1:
                return r.fulfill(
                    json={
                        "status": "EXTRA_CONFIRMATION_REQUIRED",
                        "extra_confirmation_id": "second",
                        "message": "Confirm once more.",
                    }
                )
            order["items"] = cart["items"]
            quantity(0)
            return r.fulfill(json=order)
        if path.endswith("/cancel"):
            order.update(status="CANCELLED", can_cancel=False)
            return r.fulfill(json=order)
        if path in ("profile", "profile/address") and data:
            edits.append(data)
        resp = {
            "auth/register": {},
            "auth/login": {"access_token": "mock"},
            "auth/logout": {},
            "profile": profile,
            "profile/address": address,
            "cart": cart,
            "orders/preview": {
                "cart": cart,
                "delivery_address": address,
                "eta_minutes": 24,
                "confirmation_id": "first",
            },
            "orders": [order],
            "orders/" + order["order_id"]: order,
        }
        return r.fulfill(json=cart if path.startswith("cart/items") else resp[path])

    def snapshot(name):
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(130)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
            width,
            name,
        )
        if os.getenv("TWIGGY_SHOTS"):
            page.screenshot(
                path=str(Path(os.environ["TWIGGY_SHOTS"]) / f"{name}-{width}.png")
            )

    def tab(name):
        page.locator(f'[data-tab="{name}"]').click()
        page.locator(f'[data-tab="{name}"][aria-current="page"]').wait_for()

    page.route("**/*", route)
    page.goto("http://twiggy.test/")
    page.locator(".auth").wait_for()
    snapshot("login")
    page.locator(".switch button").last.click()
    page.fill("[name=full_name]", "Test User")
    page.fill("[name=email]", "demo@example.org")
    page.fill("[name=password]", "test-only-pass")
    page.click("button.primary")
    page.locator(".menuCard").first.wait_for()
    snapshot("explore")
    page.locator(".category-rail button").nth(2).click()
    page.locator(".menuCard h3").get_by_text(
        "Masala Dosa", exact=False
    ).first.wait_for()
    assert lookups[-1]["query"] == ["Dosa"]
    page.locator(".quick button").first.click()
    page.locator(".quick [aria-pressed=true]").wait_for()
    assert lookups[-1]["veg_only"] == ["true"]
    page.locator(".search input").fill("missing")
    page.locator(".search input").press("Enter")
    page.locator(".empty").wait_for()
    page.get_by_text("Clear filters").click()
    page.locator(".menuCard .add").first.click()
    page.locator(".stepper").first.wait_for()
    page.locator(".stepper button").first.click()
    page.locator(".menuCard .add").first.wait_for()
    assert edits == ["POST", "DELETE"] and cart["total_quantity"] == 0
    page.locator(".menuCard .add").first.click()
    page.locator(".stepper").first.wait_for()
    tab("Genie")
    snapshot("genie")
    tab("Cart")
    page.locator(".stepper button").last.click()
    page.get_by_text("over your budget", exact=False).wait_for()
    snapshot("cart")
    page.get_by_text("Preview order", exact=True).click()
    page.get_by_text("Review your order").wait_for()
    snapshot("review")
    assert not confirmations
    page.get_by_text("Approve over budget", exact=False).click()
    page.get_by_text("Confirm again", exact=False).wait_for()
    assert len(confirmations) == 1 and confirmations[0]["accept_over_budget"]
    page.get_by_text("Confirm again", exact=False).click()
    page.locator(".tracking .line").wait_for()
    assert (
        len(confirmations) == 2
        and confirmations[1]["extra_confirmation_id"] == "second"
    )
    tab("Explore")
    tab("Orders")
    page.locator(".tracking .line").wait_for()
    snapshot("orders")
    page.get_by_text("Refresh status").click()
    page.once("dialog", lambda d: d.accept())
    page.get_by_text("Cancel order").click()
    page.locator(".tracking [data-status=CANCELLED]").wait_for()
    tab("Profile")
    snapshot("profile")
    page.locator("[name=allergens]").first.check()
    page.get_by_text("Save and explore").click()
    page.locator(".menuCard").first.wait_for()
    assert edits[2:4] == ["POST", "PATCH"] and edits[-2]["allergens"] == ["peanut"]
    page.get_by_label("Sign out").click()
    page.locator(".auth").wait_for()
    assert not errors, errors
    print("Storefront passed at", width, flush=True)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium")
        )
        for size in [1440, 390, 320, 768, 1024]:
            check(browser, size)
        browser.close()
