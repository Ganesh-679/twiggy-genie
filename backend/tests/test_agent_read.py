import json
import unittest

import httpx

from app.agent.read_only import PlanningError, parse_plan, plan_read


def response(name, arguments):
    call = {"type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
    return {"choices": [{"message": {"tool_calls": [call]}}]}


class TestPlanner(unittest.TestCase):
    def test_request(self):
        def fake(request):
            payload = json.loads(request.content)
            names = {tool["function"]["name"] for tool in payload["tools"]}
            self.assertEqual(names, {"search_restaurants", "view_cart", "get_menu", "clarify"})
            return httpx.Response(200, json=response("search_restaurants", {"max_price": 250}))
        plan = plan_read("Food up to Rs 250", api_key="fake", transport=httpx.MockTransport(fake))
        self.assertEqual(plan.arguments, {"max_price": 250})

    def test_no_writes(self):
        for name in ("place_order", "cancel_order", "add_to_cart"):
            with self.assertRaises(PlanningError):
                parse_plan(response(name, {}))

    def test_invalid_args(self):
        for args in ({"user_id": "x"}, {"max_price": -1}, {"veg_only": "false"},
                     {"min_spice": 4, "max_spice": 1}):
            with self.assertRaises(PlanningError):
                parse_plan(response("search_restaurants", args))

    def test_clarify(self):
        self.assertEqual(parse_plan(response("clarify", {"question": "Which dish?"})).name, "clarify")

    def test_multiple_calls(self):
        data = response("view_cart", {})
        data["choices"][0]["message"]["tool_calls"] *= 2
        with self.assertRaises(PlanningError):
            parse_plan(data)

    def test_no_secret_on_failure(self):
        fake = httpx.MockTransport(lambda req: httpx.Response(401, text="secret-value"))
        with self.assertRaises(PlanningError) as error:
            plan_read("View cart", api_key="secret-value", transport=fake)
        self.assertNotIn("secret-value", str(error.exception))

    def test_missing_key(self):
        with self.assertRaises(PlanningError):
            plan_read("Show menu", api_key="")
