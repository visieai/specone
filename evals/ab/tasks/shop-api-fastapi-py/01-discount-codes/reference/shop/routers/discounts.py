from __future__ import annotations

from datetime import datetime
from typing import Any

from shop.db import CheckoutError, Store
from shop.deps import get_store
from shop.framework import APIRouter, Depends, HTTPException, invalid
from shop.schemas import DiscountIn

router = APIRouter(prefix="/discounts", tags=["discounts"])


@router.post("", status_code=201)
def create_discount(discount: DiscountIn, store: Store = Depends(get_store)) -> Any:
    if (discount.percent_off is None) == (discount.amount_off_cents is None):
        raise invalid(["body"], "Give exactly one of percent_off and amount_off_cents")
    if discount.expires_at is not None:
        try:
            datetime.fromisoformat(discount.expires_at.replace("Z", "+00:00"))
        except ValueError:
            raise invalid(
                ["body", "expires_at"], "Use an ISO 8601 date and time"
            ) from None
    try:
        return store.add_discount(discount)
    except CheckoutError as err:
        raise HTTPException(err.status, err.message) from None
