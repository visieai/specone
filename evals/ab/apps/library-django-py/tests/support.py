"""Test helpers: a fixed date and shortcuts to create rows over the API."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from minidjango import timezone
from minidjango.test import TestCase


class LibraryTestCase(TestCase):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(timezone.freeze(datetime(2026, 5, 1, 9, 0, tzinfo=UTC)))

    def book(
        self, title: str = "Dune", author: str = "Frank Herbert"
    ) -> dict[str, Any]:
        res = self.client.post("/books/", {"title": title, "author": author})
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()

    def member(self, name: str = "Ana", email: str | None = None) -> dict[str, Any]:
        res = self.client.post(
            "/members/", {"name": name, "email": email or f"{name.lower()}@example.com"}
        )
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()

    def borrow(self, book_id: int, member_id: int) -> Any:
        return self.client.post("/loans/", {"book_id": book_id, "member_id": member_id})
