"""Request bodies. All input rules live here as `Field` limits (pydantic-style)."""

from __future__ import annotations

from shop.framework import Field, Schema


class ProductIn(Schema):
    name: str = Field(min_length=1, max_length=80)
    price_cents: int = Field(ge=0)
    stock: int = Field(0, ge=0)
    category: str = Field("general", min_length=1, max_length=30)


class CartItemIn(Schema):
    quantity: int = Field(ge=0, le=99)
