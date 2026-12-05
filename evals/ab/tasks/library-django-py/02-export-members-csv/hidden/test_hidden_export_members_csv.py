"""Hidden acceptance tests for 02-export-members-csv. Not shown to either side."""

from __future__ import annotations

import csv
import io

from minidjango.test import TestCase


class HiddenMemberExport(TestCase):
    def rows(self, res):
        return list(csv.reader(io.StringIO(res.content.decode("utf-8"))))

    def test_members_as_csv(self):
        self.client.post("/members/", {"name": "Ana", "email": "ana@example.com"})
        self.client.post("/members/", {"name": "Ben", "email": "ben@example.com"})
        self.client.post("/books/", {"title": "Dune", "author": "Frank Herbert"})
        self.client.post("/loans/", {"book_id": 1, "member_id": 2})
        res = self.client.get("/members/export/")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res["Content-Type"].startswith("text/csv"))
        self.assertIn('filename="members.csv"', res["Content-Disposition"])
        self.assertEqual(
            self.rows(res),
            [
                ["id", "name", "email", "open_loans"],
                ["1", "Ana", "ana@example.com", "0"],
                ["2", "Ben", "ben@example.com", "1"],
            ],
        )

    def test_returned_loans_do_not_count(self):
        self.client.post("/members/", {"name": "Ana", "email": "ana@example.com"})
        self.client.post("/books/", {"title": "Dune", "author": "Frank Herbert"})
        self.client.post("/loans/", {"book_id": 1, "member_id": 1})
        self.client.post("/loans/1/return/")
        self.assertEqual(self.rows(self.client.get("/members/export/"))[1][3], "0")

    def test_book_export_still_works(self):
        self.assertEqual(self.client.get("/books/export/").status_code, 200)
