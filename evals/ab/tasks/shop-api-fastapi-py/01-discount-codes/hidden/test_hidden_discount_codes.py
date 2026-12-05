"""Hidden acceptance tests for 01-discount-codes. Not shown to either side."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime

from shop.framework import TestClient
from shop.main import create_app

USER = {"X-User": "ana"}


class HiddenDiscounts(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
        self.client = TestClient(create_app(clock=lambda: self.now))
        res = self.client.post(
            "/products", json={"name": "Mug", "price_cents": 1000, "stock": 50}
        )
        self.mug = res.json()["id"]

    def code(self, **body):
        return self.client.post("/discounts", json=body)

    def buy(self, quantity=1, code=None):
        self.client.put(
            f"/cart/items/{self.mug}", json={"quantity": quantity}, headers=USER
        )
        body = {"discount_code": code} if code is not None else None
        return self.client.post("/orders", json=body, headers=USER)

    def test_create_percent_code(self):
        res = self.code(code="spring10", percent_off=10)
        self.assertEqual(res.status_code, 201, res.json())
        self.assertEqual(res.json()["code"], "SPRING10")
        self.assertEqual(res.json()["uses"], 0)

    def test_percent_code_lowers_the_total(self):
        self.code(code="SPRING10", percent_off=10)
        res = self.buy(3, "spring10")
        self.assertEqual(res.status_code, 201, res.json())
        order = res.json()
        self.assertEqual(order["discount_code"], "SPRING10")
        self.assertEqual(order["discount_cents"], 300)
        self.assertEqual(order["total_cents"], 2700)

    def test_percent_rounds_down(self):
        self.client.post(
            "/products", json={"name": "Pen", "price_cents": 999, "stock": 5}
        )
        self.code(code="SAVE15", percent_off=15)
        self.client.put("/cart/items/2", json={"quantity": 1}, headers=USER)
        order = self.client.post(
            "/orders", json={"discount_code": "SAVE15"}, headers=USER
        ).json()
        self.assertEqual(order["discount_cents"], 149)
        self.assertEqual(order["total_cents"], 850)

    def test_fixed_code_never_goes_below_zero(self):
        self.code(code="FIVE", amount_off_cents=500)
        self.assertEqual(self.buy(1, "FIVE").json()["total_cents"], 500)
        self.code(code="BIG", amount_off_cents=5000)
        order = self.buy(1, "BIG").json()
        self.assertEqual((order["discount_cents"], order["total_cents"]), (1000, 0))

    def test_no_code_keeps_the_total(self):
        order = self.buy(2).json()
        self.assertEqual(order["total_cents"], 2000)
        self.assertEqual(order["discount_cents"], 0)
        self.assertIsNone(order["discount_code"])

    def test_exactly_one_kind_of_discount(self):
        self.assertEqual(
            self.code(code="BOTH", percent_off=5, amount_off_cents=5).status_code, 422
        )
        self.assertEqual(self.code(code="NONE").status_code, 422)
        self.assertEqual(self.code(code="HUGE", percent_off=101).status_code, 422)

    def test_duplicate_code_is_409(self):
        self.code(code="SPRING10", percent_off=10)
        self.assertEqual(self.code(code="spring10", percent_off=20).status_code, 409)

    def test_unknown_code_is_400_and_cart_stays(self):
        res = self.buy(1, "NOPE")
        self.assertEqual(res.status_code, 400)
        self.assertIn("detail", res.json())
        cart = self.client.get("/cart", headers=USER).json()
        self.assertEqual(len(cart["items"]), 1)
        self.assertEqual(self.client.get("/orders", headers=USER).json(), [])

    def test_expired_code_is_400(self):
        self.code(code="OLD", percent_off=10, expires_at="2026-05-01T09:00:00Z")
        self.assertEqual(self.buy(1, "OLD").status_code, 400)
        self.code(code="LATER", percent_off=10, expires_at="2026-05-02T00:00:00Z")
        self.assertEqual(self.buy(1, "LATER").status_code, 201)

    def test_minimum_total(self):
        self.code(code="MIN", amount_off_cents=100, min_total_cents=2000)
        self.assertEqual(self.buy(1, "MIN").status_code, 400)
        self.client.put(f"/cart/items/{self.mug}", json={"quantity": 0}, headers=USER)
        self.assertEqual(self.buy(2, "MIN").status_code, 201)

    def test_usage_limit_counts_successful_checkouts(self):
        self.code(code="ONCE", percent_off=10, max_uses=1)
        self.assertEqual(self.buy(1, "ONCE").status_code, 201)
        self.assertEqual(self.buy(1, "ONCE").status_code, 400)
