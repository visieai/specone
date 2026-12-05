"""Hidden acceptance tests for 01-filter-by-tag. Not shown to either side."""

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


class FilterByTagTests(HiddenCase):
    def setUp(self):
        super().setUp()
        self.make("a", ["work"])
        self.make("b", ["home"])
        self.make("c", ["work", "urgent"])
        self.make("d")

    def test_only_notes_with_the_tag_in_original_order(self):
        self.assertEqual(self.titles("/notes?tag=work"), ["a", "c"])
        self.assertEqual(self.titles("/notes?tag=urgent"), ["c"])

    def test_match_ignores_case_and_surrounding_spaces(self):
        self.assertEqual(self.titles("/notes?tag=WORK"), ["a", "c"])
        self.assertEqual(self.titles("/notes?tag=%20Home%20"), ["b"])

    def test_unknown_tag_gives_empty_list(self):
        self.assertEqual(self.titles("/notes?tag=missing"), [])

    def test_no_tag_still_lists_everything(self):
        self.assertEqual(self.titles("/notes"), ["a", "b", "c", "d"])

    def test_empty_tag_is_rejected(self):
        self.assertValidationError("/notes?tag=")
        self.assertValidationError("/notes?tag=%20%20")

    def test_invalid_tag_is_rejected(self):
        self.assertValidationError("/notes?tag=%23work")
        self.assertValidationError("/notes?tag=" + "x" * 31)

    def test_tag_given_twice_is_rejected(self):
        self.assertValidationError("/notes?tag=work&tag=home")


if __name__ == "__main__":
    unittest.main()
