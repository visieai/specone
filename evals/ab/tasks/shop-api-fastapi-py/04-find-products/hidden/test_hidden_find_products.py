"""Hidden acceptance tests for 04-find-products. Not shown to either side."""

from __future__ import annotations

import unittest

from shop.framework import TestClient
from shop.main import create_app


class HiddenFindProducts(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())
        for name, category in [
            ("Blue Mug", "kitchen"),
            ("Red mug", "kitchen"),
            ("Mug Rack", "storage"),
            ("Pen", "office"),
        ]:
            self.client.post(
                "/products",
                json={"name": name, "price_cents": 100, "category": category},
            )

    def names(self, query):
        res = self.client.get("/products" + query)
        self.assertEqual(res.status_code, 200, res.json())
        return [p["name"] for p in res.json()]

    def test_text_search_ignores_case(self):
        self.assertEqual(self.names("?q=MUG"), ["Blue Mug", "Red mug", "Mug Rack"])

    def test_category(self):
        self.assertEqual(self.names("?category=kitchen"), ["Blue Mug", "Red mug"])

    def test_both_must_match(self):
        self.assertEqual(self.names("?q=mug&category=storage"), ["Mug Rack"])

    def test_no_match_is_an_empty_list(self):
        self.assertEqual(self.names("?q=lamp"), [])

    def test_empty_or_repeated_is_422(self):
        self.assertEqual(self.client.get("/products?q=").status_code, 422)
        self.assertEqual(self.client.get("/products?q=a&q=b").status_code, 422)

    def test_without_filters_everything_is_listed(self):
        self.assertEqual(len(self.names("")), 4)
