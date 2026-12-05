"""Request bodies. All input rules live here as `Field` limits (pydantic-style)."""

from __future__ import annotations

from shop.framework import Field, Schema


class ProductIn(Schema):
    name: str = Field(min_length=1)
    price_cents: int = Field(ge=0)
    stock: int = Field(0, ge=0)
    category: str = Field("general", min_length=1, max_length=30)


class CartItemIn(Schema):
    quantity: int = Field(ge=0, le=99)


class DiscountIn(Schema):
    code: str = Field(min_length=3, max_length=20)
    percent_off: int | None = Field(None, ge=1, le=100)
    amount_off_cents: int | None = Field(None, ge=1)
    expires_at: str | None = Field(None)
    min_total_cents: int = Field(0, ge=0)
    max_uses: int | None = Field(None, ge=1)


class CheckoutIn(Schema):
    discount_code: str | None = Field(None)
