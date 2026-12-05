"""The app factory: `create_app()` wires the routers (FastAPI style)."""

from __future__ import annotations

from typing import Any

from shop.db import Clock, Store
from shop.framework import FastAPI
from shop.routers import cart, discounts, orders, products


def create_app(store: Store | None = None, clock: Clock | None = None) -> FastAPI:
    app = FastAPI(title="shop")
    app.state["store"] = store or Store(clock=clock)
    app.include_router(products.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(discounts.router)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok"}

    return app
