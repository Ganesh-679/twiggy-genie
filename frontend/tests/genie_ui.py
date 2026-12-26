"""Run after npm run build with Python Playwright and Chromium. No live services."""
import os
import shutil
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

DIST = Path(__file__).resolve().parents[1] / "dist"
DISHES = [
    dict(dish_id="D001", dish_name="Masala Dosa", price=280, eta_minutes=22,
         veg_type="veg", spice_level=2, allergens=["peanut"]),
    dict(dish_id="D002", dish_name="Idli Sambar (Large)", price=240, eta_minutes=32,
         veg_type="veg", spice_level=1, allergens=[]),
]
ROWS = [
    dict(name=name, example=dict(name=d["dish_name"], price=d["price"],
         eta=d["eta_minutes"], diet="veg", spice=d["spice_level"]))
    for name, d in zip(["Dosa Darbar", "Green Hub"], DISHES)
]


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 850})
    page.set_default_timeout(4000)
    errors, sent = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    cart = dict(items=[], budget=250, total_quantity=0, total_amount=0)
    routes = {
        "auth/login": {"access_token": "test"},
        "profile": {"diet": "veg", "budget": 250},
        "profile/address": {"city": "Hyderabad"},
        "search": {"results": [], "offset": 0, "total": 0},
        "cart": cart,
        "orders": [],
    }

    def route(r):
        path = urlparse(r.request.url).path
        if not path.startswith("/api/"):
            asset = DIST / (path.lstrip("/") or "index.html")
            return r.fulfill(path=asset) if asset.is_file() else r.abort()
        if path != "/api/chat":
            return r.fulfill(json=routes[path[5:]])
        payload = r.request.post_data_json
        msg = payload["message"]
        sent.append(msg)
        if msg == "dosa":
            action, data = "search_restaurants", dict(restaurants=ROWS, total=2, offset=0)
        elif msg == "Show option 1":
            action, data = "get_menu", dict(dishes=DISHES)
        elif msg == "Pick for me":
            action, data = "get_menu", dict(dishes=DISHES, pick_id="D002", portions=4)
        elif msg == "Add 4 portions of D002":
            cart.update(items=[*cart["items"], dict(**DISHES[1], unit_price=240, restaurant_name="Dosa Darbar",
                                    quantity=4)], total_quantity=5, total_amount=1240)
            action, data = "add_to_cart", cart
        elif msg == "Add D001":
            cart.update(items=[dict(**DISHES[0], unit_price=280, restaurant_name="Dosa Darbar",
                                    quantity=1)], total_quantity=1, total_amount=280)
            action, data = "add_to_cart", cart
        elif msg == "Preview order":
            action, data = "preview_order", {"cart": cart}
        elif msg == "Track my order":
            action, data = "track_order", {"status": "PREPARING", "timeline": [dict(status="PLACED", created_at="2026-12-26T12:00:00Z")]}
        else:
            return r.fulfill(status=429, json={})
        reply = {
            "search_restaurants": "Two restaurants nearby.\n1. Dosa Darbar\n2. Green Hub",
            "get_menu": "Dosa Darbar\n1. Masala Dosa\n2. Idli Sambar",
            "add_to_cart": "Added one dosa.",
            "preview_order": "₹280. Reply 'confirm over budget' or 'cancel checkout'.",
            "track_order": "Order test - PREPARING",
        }[action]
        r.fulfill(json=dict(action=action, data=data, reply=reply, context_token="test"))

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator(".gg-thread").evaluate("el => el.scrollWidth <= el.clientWidth + 1")

    page.route("**/*", route)
    page.goto("http://twiggy.test/")
    page.fill('[name=email]', "test@example.org")
    page.fill('[name=password]', "fixture")
    page.click("button.primary")
    page.get_by_role("button", name="Genie", exact=True).click()
    field = page.get_by_label("Message Genie")
    field.click()
    field.press_sequentially("dosa")
    field.press("Enter")
    page.get_by_text("Compare", exact=True).click()
    assert page.locator(".gg-win").all_text_contents() == ["22 min", "₹240"]
    fits()
    assert sent == ["dosa"]
    page.get_by_label("Menu for Dosa Darbar").click()
    page.get_by_text("Listed allergens · peanut").wait_for()
    fits()
    page.get_by_label("Add one Masala Dosa").click()
    page.get_by_text("₹30 over").wait_for()
    assert page.locator(".gg-item button, .gg-grid button").count() == 0
    page.get_by_text("Preview order", exact=True).click()
    page.get_by_text("Review before confirming").wait_for()
    assert sent == ["dosa", "Show option 1", "Add D001", "Preview order"]
    page.get_by_text("New chat").click()
    page.get_by_text("₹30 over").wait_for()
    page.get_by_text("My delivery").click()
    page.get_by_text("Order update").wait_for()
    assert page.locator(".gg-timeline li").count() == 1
    field.click()
    field.press_sequentially("unavailable")
    field.press("Enter")
    page.get_by_text("Too many requests", exact=False).wait_for()
    fits()
    page.get_by_text("New chat").click()
    field.fill("dosa")
    field.press("Enter")
    page.get_by_label("Menu for Dosa Darbar").click()
    page.get_by_text("Pick for me", exact=True).click()
    page.get_by_text("Genie’s pick", exact=True).wait_for()
    fits()
    page.get_by_label("Add 4 portions of Idli Sambar (Large) for ₹960").click()
    page.get_by_text("₹990 over").wait_for()
    assert sent[-1] == "Add 4 portions of D002"
    assert not errors, errors
    print(width, "passed")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"))
        for size in (1366, 390, 320):
            check(browser, size)
        browser.close()
