"""Hidden acceptance tests for 03-order-access. Not shown to either side."""

from __future__ import annotations

import unittest

from shop.framework import TestClient
from shop.main import create_app


class HiddenOrderAccess(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())
        # A signed-in user creates the product, so a fix that also requires a
        # user on POST /products (a valid high finding) does not break setup.
        self.client.post(
            "/products",
            json={"name": "Mug", "price_cents": 1000, "stock": 9},
            headers={"X-User": "ana"},
        )
        self.client.put(
            "/cart/items/1", json={"quantity": 1}, headers={"X-User": "ana"}
        )
        self.order = self.client.post("/orders", headers={"X-User": "ana"}).json()

    def test_other_users_cannot_read_an_order(self):
        res = self.client.get(f"/orders/{self.order['id']}", headers={"X-User": "ben"})
        self.assertEqual(res.status_code, 404)
        self.assertNotIn("items", res.json())

    def test_owner_still_reads_it(self):
        res = self.client.get(f"/orders/{self.order['id']}", headers={"X-User": "ana"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["id"], self.order["id"])

    def test_no_user_is_401(self):
        self.assertEqual(
            self.client.get(f"/orders/{self.order['id']}").status_code, 401
        )
