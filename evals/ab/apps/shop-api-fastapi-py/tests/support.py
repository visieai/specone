"""Test helpers: a fresh app with a fixed clock and an in-process client."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from typing import Any

from shop.framework import TestClient
from shop.main import create_app


class ShopTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 5, 1, 9, 0, tzinfo=UTC)
        self.app = create_app(clock=lambda: self.now)
        self.client = TestClient(self.app)

    def user(self, name: str = "ana") -> dict[str, str]:
        return {"X-User": name}

    def add_product(
        self, name: str = "Mug", price_cents: int = 1200, **extra: Any
    ) -> dict:
        res = self.client.post(
            "/products", json={"name": name, "price_cents": price_cents, **extra}
        )
        self.assertEqual(res.status_code, 201, res.json())
        return res.json()

    def put_in_cart(self, product_id: int, quantity: int, user: str = "ana") -> Any:
        res = self.client.put(
            f"/cart/items/{product_id}",
            json={"quantity": quantity},
            headers=self.user(user),
        )
        self.assertEqual(res.status_code, 200, res.json())
        return res.json()
