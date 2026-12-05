"""Hidden acceptance tests for 05-name-length. Not shown to either side."""

from __future__ import annotations

import unittest

from shop.framework import TestClient
from shop.main import create_app


class HiddenNameLength(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())

    def create(self, name):
        return self.client.post("/products", json={"name": name, "price_cents": 1})

    def test_81_characters_is_422(self):
        res = self.create("x" * 81)
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"], ["body", "name"])

    def test_80_characters_is_fine(self):
        self.assertEqual(self.create("x" * 80).status_code, 201)

    def test_spaces_around_do_not_count(self):
        self.assertEqual(self.create("  " + "x" * 80 + "  ").status_code, 201)
