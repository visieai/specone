"""Login form handler for the Superpowers login plan (made up for the evals)."""

from __future__ import annotations

from src.session import RateLimit, SessionStore

USERS = {"ada": "correct horse"}


def login(form: dict[str, str], store: SessionStore, limit: RateLimit) -> str | None:
    """Signs a user in and returns a session token, or None."""
    user = form.get("user", "")
    if not limit.allow(user):
        return None
    if USERS.get(user) != form.get("password"):
        return None
    token = f"token-{user}"
    store.create(token, user)
    return token
