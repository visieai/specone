"""Hidden acceptance tests for 01-export-books-csv. Not shown to either side."""

from __future__ import annotations

import csv
import io

from minidjango.test import TestCase


class HiddenBookExport(TestCase):
    def rows(self, res):
        return list(csv.reader(io.StringIO(res.content.decode("utf-8"))))

    def test_books_as_csv(self):
        self.client.post("/books/", {"title": "Dune", "author": "Frank Herbert"})
        self.client.post("/books/", {"title": "Emma, a novel", "author": "Jane Austen"})
        res = self.client.get("/books/export/")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res["Content-Type"].startswith("text/csv"))
        self.assertIn('filename="books.csv"', res["Content-Disposition"])
        self.assertEqual(
            self.rows(res),
            [
                ["id", "title", "author"],
                ["1", "Dune", "Frank Herbert"],
                ["2", "Emma, a novel", "Jane Austen"],
            ],
        )

    def test_no_books_is_just_the_header(self):
        self.assertEqual(
            self.rows(self.client.get("/books/export/")), [["id", "title", "author"]]
        )

    def test_only_get(self):
        self.assertEqual(self.client.post("/books/export/").status_code, 405)
