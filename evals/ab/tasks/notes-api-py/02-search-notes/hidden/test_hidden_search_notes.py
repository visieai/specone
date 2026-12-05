"""Hidden acceptance tests for 02-search-notes. Not shown to either side."""

from __future__ import annotations

import http.client
import json
import threading
import unittest

from notes_api.server import create_server
from notes_api.store import NoteStore


class HiddenCase(unittest.TestCase):
    def setUp(self):
        self.server = create_server(port=0, store=NoteStore(), quiet=True)
        thread = threading.Thread(
            target=self.server.serve_forever, args=(0.05,), daemon=True
        )
        thread.start()

        def stop():
            self.server.shutdown()
            self.server.server_close()
            thread.join(timeout=5)

        self.addCleanup(stop)

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5
        )
        data = json.dumps(body).encode() if body is not None else None
        try:
            conn.request(
                method, path, body=data, headers={"Content-Type": "application/json"}
            )
            res = conn.getresponse()
            raw = res.read()
            return res.status, (json.loads(raw) if raw else None)
        finally:
            conn.close()

    def make(self, title, tags=()):
        status, note = self.call("POST", "/notes", {"title": title, "tags": list(tags)})
        self.assertEqual(status, 201, note)
        return note

    def titles(self, path):
        status, body = self.call("GET", path)
        self.assertEqual(status, 200, body)
        self.assertIsInstance(body, list)
        return [n["title"] for n in body]

    def assertValidationError(self, path):
        status, body = self.call("GET", path)
        self.assertEqual(status, 400, body)
        self.assertEqual(body["error"]["code"], "validation_error")


class SearchNotesTests(HiddenCase):
    def setUp(self):
        super().setUp()
        status, _ = self.call(
            "POST",
            "/notes",
            {"title": "Shopping list", "body": "milk, eggs", "tags": ["groceries"]},
        )
        self.assertEqual(status, 201)
        status, _ = self.call(
            "POST", "/notes", {"title": "Milk budget", "body": "talk to finance"}
        )
        self.assertEqual(status, 201)
        status, _ = self.call(
            "POST",
            "/notes",
            {"title": "Holiday", "body": "pack bags", "tags": ["milk"]},
        )
        self.assertEqual(status, 201)
        self.make("Empty")

    def test_matches_title_or_body_in_original_order(self):
        self.assertEqual(self.titles("/notes?q=milk"), ["Shopping list", "Milk budget"])
        self.assertEqual(self.titles("/notes?q=finance"), ["Milk budget"])

    def test_match_ignores_case(self):
        self.assertEqual(self.titles("/notes?q=MILK"), ["Shopping list", "Milk budget"])
        self.assertEqual(self.titles("/notes?q=hOlIdAy"), ["Holiday"])

    def test_tags_are_not_searched(self):
        self.assertEqual(self.titles("/notes?q=groceries"), [])

    def test_query_is_trimmed_and_matches_phrases(self):
        self.assertEqual(self.titles("/notes?q=%20eggs%20"), ["Shopping list"])
        self.assertEqual(self.titles("/notes?q=pack%20bags"), ["Holiday"])

    def test_no_match_gives_empty_list(self):
        self.assertEqual(self.titles("/notes?q=zebra"), [])

    def test_without_q_lists_everything(self):
        self.assertEqual(
            self.titles("/notes"), ["Shopping list", "Milk budget", "Holiday", "Empty"]
        )

    def test_empty_query_is_rejected(self):
        self.assertValidationError("/notes?q=")
        self.assertValidationError("/notes?q=%20%20")

    def test_query_length_limit(self):
        self.assertEqual(self.titles("/notes?q=" + "x" * 100), [])
        self.assertValidationError("/notes?q=" + "x" * 101)

    def test_query_given_twice_is_rejected(self):
        self.assertValidationError("/notes?q=milk&q=eggs")


if __name__ == "__main__":
    unittest.main()
