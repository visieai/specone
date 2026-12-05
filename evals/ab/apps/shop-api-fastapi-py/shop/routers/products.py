from __future__ import annotations

from typing import Any

from shop.db import Store
from shop.deps import get_store
from shop.framework import APIRouter, Depends, HTTPException
from shop.schemas import ProductIn

router = APIRouter(prefix="/products", tags=["products"])


@router.get("")
def list_products(store: Store = Depends(get_store)) -> list[dict[str, Any]]:
    return store.list_products()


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
