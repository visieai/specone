"""Session store and rate limit for the Superpowers login plan (made up for the evals)."""

from __future__ import annotations

import time

MAX_TRIES = 5
WINDOW_SECONDS = 60.0


class SessionStore:
    """Keeps signed-in users by session token, in memory."""

    def __init__(self) -> None:
        self._sessions: dict[str, str] = {}

    def create(self, token: str, user: str) -> None:
        self._sessions[token] = user

    def user(self, token: str) -> str | None:
        return self._sessions.get(token)


class RateLimit:
    """Allows at most MAX_TRIES login tries per user in WINDOW_SECONDS."""

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._tries: dict[str, list[float]] = {}

    def allow(self, user: str) -> bool:
        now = self._clock()
        recent = [t for t in self._tries.get(user, []) if now - t < WINDOW_SECONDS]
        if len(recent) >= MAX_TRIES:
            self._tries[user] = recent
            return False
        self._tries[user] = [*recent, now]
        return True
