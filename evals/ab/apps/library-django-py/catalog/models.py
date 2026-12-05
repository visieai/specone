from __future__ import annotations

from typing import Any, ClassVar

from minidjango.db import Model


class Book(Model):
    fields: ClassVar[dict[str, Any]] = {"title": "", "author": ""}


class Member(Model):
    fields: ClassVar[dict[str, Any]] = {"name": "", "email": ""}


class Loan(Model):
    fields: ClassVar[dict[str, Any]] = {
        "book_id": 0,
        "member_id": 0,
        "borrowed_on": None,
        "due_on": None,
        "returned_on": None,
        "renewals": 0,
    }

    @property
    def is_open(self) -> bool:
        return self.returned_on is None
