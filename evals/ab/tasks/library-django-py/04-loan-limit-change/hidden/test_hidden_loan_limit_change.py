"""Hidden acceptance tests for 04-loan-limit-change. Not shown to either side."""

from __future__ import annotations

from datetime import UTC, datetime

from minidjango import timezone
from minidjango.test import TestCase


class HiddenLoanLimitChange(TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(timezone.freeze(datetime(2026, 5, 1, 9, tzinfo=UTC)))
        self.client.post("/members/", {"name": "Ana", "email": "ana@example.com"})

    def borrow_new_book(self, n):
        book = self.client.post("/books/", {"title": f"Book {n}", "author": "A"}).json()
        return self.client.post("/loans/", {"book_id": book["id"], "member_id": 1})

    def test_five_open_loans_are_fine(self):
        for n in range(5):
            self.assertEqual(self.borrow_new_book(n).status_code, 201)

    def test_sixth_open_loan_is_refused(self):
        for n in range(5):
            self.borrow_new_book(n)
        res = self.borrow_new_book(5)
        self.assertEqual(
            (res.status_code, res.json()), (409, {"error": "loan limit reached"})
        )

    def test_overdue_loan_blocks_borrowing(self):
        self.borrow_new_book(0)
        with timezone.freeze(datetime(2026, 5, 16, 9, tzinfo=UTC)):
            res = self.borrow_new_book(1)
        self.assertEqual(
            (res.status_code, res.json()),
            (409, {"error": "member has an overdue loan"}),
        )

    def test_due_today_is_not_overdue(self):
        self.borrow_new_book(0)
        with timezone.freeze(datetime(2026, 5, 15, 9, tzinfo=UTC)):
            self.assertEqual(self.borrow_new_book(1).status_code, 201)

    def test_returning_the_overdue_book_unblocks(self):
        self.borrow_new_book(0)
        with timezone.freeze(datetime(2026, 5, 16, 9, tzinfo=UTC)):
            self.client.post("/loans/1/return/")
            self.assertEqual(self.borrow_new_book(1).status_code, 201)
