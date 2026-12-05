"""`now()` and `localdate()`; tests fix the time with `freeze(...)`."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from datetime import UTC, date, datetime

_frozen: datetime | None = None


def now() -> datetime:
    return _frozen or datetime.now(UTC)


def localdate() -> date:
    return now().date()


@contextlib.contextmanager
def freeze(moment: datetime) -> Iterator[None]:
    global _frozen
    old, _frozen = _frozen, moment
    try:
        yield
    finally:
        _frozen = old
