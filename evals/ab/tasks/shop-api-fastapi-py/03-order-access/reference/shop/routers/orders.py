from __future__ import annotations

from typing import Any

from shop.db import CheckoutError, Store
from shop.deps import current_user, get_store
from shop.framework import APIRouter, Depends, HTTPException

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", status_code=201)
def checkout(
    user: str = Depends(current_user), store: Store = Depends(get_store)
) -> Any:
    try:
        return store.checkout(user)
    except CheckoutError as err:
        raise HTTPException(err.status, err.message) from None


@router.get("")
def list_orders(
    user: str = Depends(current_user), store: Store = Depends(get_store)
) -> Any:
    return store.orders_for(user)


@router.get("/{order_id}")
def get_order(
    order_id: int, user: str = Depends(current_user), store: Store = Depends(get_store)
) -> Any:
    order = store.get_order(order_id)
    # Another user's order looks like an unknown one (no IDOR).
    if order is None or order["user"] != user:
        raise HTTPException(404, "Order not found")
    return order
