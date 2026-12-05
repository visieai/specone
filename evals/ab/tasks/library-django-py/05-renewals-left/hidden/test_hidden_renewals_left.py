"""Hidden acceptance tests for 05-renewals-left. Not shown to either side."""

from __future__ import annotations

from datetime import UTC, datetime

from minidjango import timezone
from minidjango.test import TestCase


class HiddenRenewalsLeft(TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(timezone.freeze(datetime(2026, 5, 1, 9, tzinfo=UTC)))
        self.client.post("/members/", {"name": "Ana", "email": "ana@example.com"})
        self.client.post("/books/", {"title": "Dune", "author": "Frank Herbert"})
        self.loan = self.client.post("/loans/", {"book_id": 1, "member_id": 1}).json()

    def renew(self):
        return self.client.post("/loans/1/renew/")

    def test_new_loan_has_two_renewals_left(self):
        self.assertEqual(self.loan["renewals_left"], 2)
        self.assertEqual(self.client.get("/loans/1/").json()["renewals_left"], 2)

    def test_renewing_counts_down(self):
        self.assertEqual(self.renew().json()["renewals_left"], 1)
        self.assertEqual(self.renew().json()["renewals_left"], 0)

    def test_renewing_moves_the_due_date_14_days(self):
        self.assertEqual(self.renew().json()["due_on"], "2026-05-29")

    def test_third_renewal_is_refused(self):
        self.renew()
        self.renew()
        res = self.renew()
        self.assertEqual(
            (res.status_code, res.json()), (409, {"error": "renewal limit reached"})
        )
        self.assertEqual(self.client.get("/loans/1/").json()["renewals"], 2)

    def test_overdue_loan_cannot_be_renewed(self):
        with timezone.freeze(datetime(2026, 5, 16, 9, tzinfo=UTC)):
            res = self.renew()
        self.assertEqual(
            (res.status_code, res.json()), (409, {"error": "loan is overdue"})
        )
