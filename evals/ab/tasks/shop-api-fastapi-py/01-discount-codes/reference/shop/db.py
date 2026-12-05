"""In-memory storage. Only this module changes products, carts and orders.

Money is always an integer number of cents.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from shop.schemas import DiscountIn, ProductIn

Clock = Callable[[], datetime]


class CheckoutError(Exception):
    """Checkout cannot go ahead; `status` is the HTTP status to send."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class Store:
    def __init__(self, clock: Clock | None = None) -> None:
        self.clock = clock or (lambda: datetime.now(UTC))
        self.lock = threading.Lock()
        self.products: dict[int, dict[str, Any]] = {}
        self.carts: dict[str, dict[int, int]] = {}
        self.orders: dict[int, dict[str, Any]] = {}
        self.discounts: dict[str, dict[str, Any]] = {}
        self._next = {"product": 1, "order": 1}

    def _id(self, kind: str) -> int:
        value = self._next[kind]
        self._next[kind] += 1
        return value

    def now(self) -> str:
        return self.clock().astimezone(UTC).isoformat().replace("+00:00", "Z")

    # products
    def add_product(self, data: ProductIn) -> dict[str, Any]:
        with self.lock:
            product = {"id": self._id("product"), **data.dict()}
            self.products[product["id"]] = product
            return dict(product)

    def list_products(self) -> list[dict[str, Any]]:
        return [dict(p) for p in sorted(self.products.values(), key=lambda p: p["id"])]

    def get_product(self, product_id: int) -> dict[str, Any] | None:
        product = self.products.get(product_id)
        return dict(product) if product else None

    # cart
    def set_quantity(self, user: str, product_id: int, quantity: int) -> None:
        with self.lock:
            cart = self.carts.setdefault(user, {})
            if quantity == 0:
                cart.pop(product_id, None)
            else:
                cart[product_id] = cart.get(product_id, 0) + quantity

    def remove_item(self, user: str, product_id: int) -> bool:
        with self.lock:
            return self.carts.get(user, {}).pop(product_id, None) is not None

    def cart_view(self, user: str) -> dict[str, Any]:
        items = []
        for product_id, quantity in sorted(self.carts.get(user, {}).items()):
            price = self.products[product_id]["price_cents"]
            items.append(
                {
                    "product_id": product_id,
                    "quantity": quantity,
                    "line_cents": price * quantity,
                }
            )
        return {"items": items, "total_cents": sum(i["line_cents"] for i in items)}

    # discounts
    def add_discount(self, data: DiscountIn) -> dict[str, Any]:
        with self.lock:
            code = data.code.upper()
            if code in self.discounts:
                raise CheckoutError(409, f"Discount code {code} already exists")
            discount = {**data.dict(), "code": code, "uses": 0}
            self.discounts[code] = discount
            return dict(discount)

    def _discount_for(self, code: str, total: int) -> tuple[dict[str, Any], int]:
        discount = self.discounts.get(code.strip().upper())
        if discount is None:
            raise CheckoutError(400, "Unknown discount code")
        expires = discount["expires_at"]
        if expires and self.clock() >= datetime.fromisoformat(
            expires.replace("Z", "+00:00")
        ):
            raise CheckoutError(400, "Discount code has expired")
        if (
            discount["max_uses"] is not None
            and discount["uses"] >= discount["max_uses"]
        ):
            raise CheckoutError(400, "Discount code is used up")
        if total < discount["min_total_cents"]:
            raise CheckoutError(400, "Order total is below the code's minimum")
        if discount["percent_off"] is not None:
            off = total * discount["percent_off"] // 100
        else:
            off = discount["amount_off_cents"]
        return discount, min(off, total)

    # orders
    def checkout(self, user: str, discount_code: str | None = None) -> dict[str, Any]:
        with self.lock:
            cart = self.carts.get(user, {})
            if not cart:
                raise CheckoutError(400, "Cart is empty")
            for product_id, quantity in cart.items():
                if self.products[product_id]["stock"] < quantity:
                    name = self.products[product_id]["name"]
                    raise CheckoutError(409, f"Not enough stock for {name}")
            view = self.cart_view(user)
            discount, off = None, 0
            if discount_code is not None:
                discount, off = self._discount_for(discount_code, view["total_cents"])
            for product_id, quantity in cart.items():
                self.products[product_id]["stock"] -= quantity
            order = {
                "id": self._id("order"),
                "user": user,
                "items": view["items"],
                "discount_code": discount["code"] if discount else None,
                "discount_cents": off,
                "total_cents": view["total_cents"] - off,
                "created_at": self.now(),
            }
            if discount:
                discount["uses"] += 1
            self.orders[order["id"]] = order
            self.carts[user] = {}
            return dict(order)

    def orders_for(self, user: str) -> list[dict[str, Any]]:
        return [dict(o) for o in self.orders.values() if o["user"] == user]

    def get_order(self, order_id: int) -> dict[str, Any] | None:
        order = self.orders.get(order_id)
        return dict(order) if order else None
