# shop-api

A small shop API: products, a cart per user and orders. Python 3.11+.

**FastAPI layout, standard library only.** FastAPI is not installed in this
benchmark, so `shop/framework.py` is a tiny stand-in with FastAPI's shape
(`FastAPI`, `APIRouter`, `Depends`, `HTTPException`, pydantic-like `Schema`
and `Field`, `TestClient`). Treat it like the framework: do not change it.

```sh
python -m shop --port 8000     # serve (stands in for uvicorn)
python -m unittest             # run the tests
```

## Endpoints

| Method | Path | Result |
|---|---|---|
| GET | `/products` | all products, by id |
| POST | `/products` | create (`name`, `price_cents`, `stock?`, `category?`) |
| GET | `/products/{id}` | one product |
| GET | `/cart` | the user's cart: `items` and `total_cents` |
| PUT | `/cart/items/{product_id}` | set the quantity (`{"quantity": n}`, 0 removes) |
| DELETE | `/cart/items/{product_id}` | remove an item (204) |
| POST | `/orders` | check out the cart |
| GET | `/orders` | the user's orders |
| GET | `/orders/{id}` | one order |

The user is the `X-User` header (set by the gateway); cart and order routes
need it (401 without).

## Conventions

- **Routers:** one module per resource in `shop/routers/`, included in
  `shop/main.py`. Routes get the store and the user with `Depends(...)`
  from `shop/deps.py`.
- **Input:** every body is a `Schema` in `shop/schemas.py`; limits are
  `Field(...)` arguments. Bad input is a 422 from the framework.
- **Errors:** raise `HTTPException(status, "message")`; the body is
  `{"detail": "message"}`.
- **Storage:** only `shop/db.py` changes data. Money is integer cents.
- **Time:** use `store.now()` (the injected clock), never `datetime.now()`.
- **Tests:** `unittest` with `tests/support.py` (`ShopTestCase`, in-process
  `TestClient`).
