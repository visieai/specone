"""Dependencies for routes (`Depends(...)`)."""

from __future__ import annotations

from shop.db import Store
from shop.framework import HTTPException, Request


def get_store(request: Request) -> Store:
    assert request.app is not None
    store: Store = request.app.state["store"]
    return store


def current_user(request: Request) -> str:
    """The signed-in user from the `X-User` header (set by the gateway)."""
    user = (request.header("x-user") or "").strip()
    if not user:
        raise HTTPException(401, "Not authenticated")
    return user
