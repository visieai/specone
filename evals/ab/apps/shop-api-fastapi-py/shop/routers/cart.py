from __future__ import annotations

from typing import Any

from shop.db import Store
from shop.deps import current_user, get_store
from shop.framework import APIRouter, Depends, HTTPException
from shop.schemas import CartItemIn

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("")
def get_cart(
    user: str = Depends(current_user), store: Store = Depends(get_store)
) -> Any:
    return store.cart_view(user)


@router.put("/items/{product_id}")
def set_item(
    product_id: int,
    item: CartItemIn,
    user: str = Depends(current_user),
    store: Store = Depends(get_store),
) -> Any:
    if store.get_product(product_id) is None:
        raise HTTPException(404, "Product not found")
    store.set_quantity(user, product_id, item.quantity)
    return store.cart_view(user)


@router.delete("/items/{product_id}", status_code=204)
def remove_item(
    product_id: int,
    user: str = Depends(current_user),
    store: Store = Depends(get_store),
) -> None:
    if not store.remove_item(user, product_id):
        raise HTTPException(404, "Item not in cart")
