"""Hidden acceptance tests for 02-cart-quantity-bug. Not shown to either side."""

from __future__ import annotations

import unittest

from shop.framework import TestClient
from shop.main import create_app

USER = {"X-User": "ana"}


class HiddenCartQuantity(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())
        self.client.post(
            "/products", json={"name": "Mug", "price_cents": 1000, "stock": 9}
        )

    def put(self, quantity):
        return self.client.put(
            "/cart/items/1", json={"quantity": quantity}, headers=USER
        ).json()

    def test_changing_the_quantity_sets_it(self):
        self.put(2)
        cart = self.put(3)
        self.assertEqual(cart["items"][0]["quantity"], 3)
        self.assertEqual(cart["total_cents"], 3000)

    def test_lowering_the_quantity(self):
        self.put(5)
        self.assertEqual(self.put(1)["items"][0]["quantity"], 1)

    def test_same_quantity_twice(self):
        self.put(2)
        self.assertEqual(self.put(2)["items"][0]["quantity"], 2)

    def test_first_put_and_zero_still_work(self):
        self.assertEqual(self.put(2)["items"][0]["quantity"], 2)
        self.assertEqual(self.put(0)["items"], [])
