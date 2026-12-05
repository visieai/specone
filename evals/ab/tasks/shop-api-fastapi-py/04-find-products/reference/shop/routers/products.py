from __future__ import annotations

from typing import Any

from shop.db import Store
from shop.deps import get_store
from shop.framework import APIRouter, Depends, HTTPException, invalid
from shop.schemas import ProductIn

router = APIRouter(prefix="/products", tags=["products"])


@router.get("")
def list_products(
    q: str | None = None, category: str | None = None, store: Store = Depends(get_store)
) -> list[dict[str, Any]]:
    for name, value in (("q", q), ("category", category)):
        if value is not None and not value.strip():
            raise invalid(["query", name], "Must not be empty")
    products = store.list_products()
    if q is not None:
        products = [p for p in products if q.strip().lower() in p["name"].lower()]
    if category is not None:
        products = [
            p for p in products if p["category"].lower() == category.strip().lower()
        ]
    return products


@router.post("", status_code=201)
def create_product(
    product: ProductIn, store: Store = Depends(get_store)
) -> dict[str, Any]:
    return store.add_product(product)


@router.get("/{product_id}")
def get_product(product_id: int, store: Store = Depends(get_store)) -> dict[str, Any]:
    product = store.get_product(product_id)
    if product is None:
        raise HTTPException(404, "Product not found")
    return product
