"""Hidden acceptance tests for 03-export-loans-csv. Not shown to either side."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime

from minidjango import timezone
from minidjango.test import TestCase


class HiddenLoanExport(TestCase):
    def rows(self, res):
        return list(csv.reader(io.StringIO(res.content.decode("utf-8"))))

    def test_loans_as_csv(self):
        with timezone.freeze(datetime(2026, 5, 1, 9, tzinfo=UTC)):
            self.client.post("/members/", {"name": "Ana", "email": "ana@example.com"})
            self.client.post("/books/", {"title": "Dune", "author": "Frank Herbert"})
            self.client.post("/books/", {"title": "Emma", "author": "Jane Austen"})
            self.client.post("/loans/", {"book_id": 1, "member_id": 1})
            self.client.post("/loans/", {"book_id": 2, "member_id": 1})
            self.client.post("/loans/2/return/")
            res = self.client.get("/loans/export/")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res["Content-Type"].startswith("text/csv"))
        self.assertIn('filename="loans.csv"', res["Content-Disposition"])
        self.assertEqual(
            self.rows(res),
            [
                [
                    "id",
                    "book_title",
                    "member_name",
                    "borrowed_on",
                    "due_on",
                    "returned_on",
                ],
                ["1", "Dune", "Ana", "2026-05-01", "2026-05-15", ""],
                ["2", "Emma", "Ana", "2026-05-01", "2026-05-15", "2026-05-01"],
            ],
        )

    def test_other_exports_still_work(self):
        self.assertEqual(self.client.get("/members/export/").status_code, 200)
