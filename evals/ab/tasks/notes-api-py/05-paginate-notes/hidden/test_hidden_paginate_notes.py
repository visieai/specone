"""Hidden acceptance tests for 05-paginate-notes. Not shown to either side."""

from __future__ import annotations

import http.client
import json
import threading
import unittest

from notes_api.server import create_server
from notes_api.store import NoteStore


class HiddenCase(unittest.TestCase):
    def setUp(self):
        self.store = NoteStore()
        self.server = create_server(port=0, store=self.store, quiet=True)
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


class PaginationTests(HiddenCase):
    def get(self, path):
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5
        )
        try:
            conn.request("GET", path)
            res = conn.getresponse()
            return res.status, res.headers, json.loads(res.read())
        finally:
            conn.close()

    def seed(self, count):
        for i in range(count):
            self.store.create(title=f"n{i:03}")

    def page(self, path):
        status, headers, body = self.get(path)
        self.assertEqual(status, 200, body)
        self.assertIsInstance(body, list, "response must stay a JSON array")
        return [n["title"] for n in body], headers

    def test_default_page_is_first_50(self):
        self.seed(120)
        titles, headers = self.page("/notes")
        self.assertEqual(titles, [f"n{i:03}" for i in range(50)])
        self.assertEqual(headers.get("X-Total-Count"), "120")

    def test_small_lists_are_unchanged(self):
        self.seed(3)
        titles, headers = self.page("/notes")
        self.assertEqual(titles, ["n000", "n001", "n002"])
        self.assertEqual(headers.get("X-Total-Count"), "3")

    def test_limit_and_offset(self):
        self.seed(120)
        self.assertEqual(
            self.page("/notes?limit=10")[0], [f"n{i:03}" for i in range(10)]
        )
        self.assertEqual(
            self.page("/notes?limit=10&offset=10")[0],
            [f"n{i:03}" for i in range(10, 20)],
        )
        self.assertEqual(
            self.page("/notes?offset=115&limit=10")[0],
            [f"n{i:03}" for i in range(115, 120)],
        )
        self.assertEqual(
            self.page("/notes?offset=100")[0], [f"n{i:03}" for i in range(100, 120)]
        )

    def test_max_limit_is_100(self):
        self.seed(120)
        titles, headers = self.page("/notes?limit=100")
        self.assertEqual(len(titles), 100)
        self.assertEqual(headers.get("X-Total-Count"), "120")

    def test_offset_past_the_end_is_empty(self):
        self.seed(5)
        titles, headers = self.page("/notes?offset=500")
        self.assertEqual(titles, [])
        self.assertEqual(headers.get("X-Total-Count"), "5")

    def test_empty_store(self):
        titles, headers = self.page("/notes?limit=5")
        self.assertEqual(titles, [])
        self.assertEqual(headers.get("X-Total-Count"), "0")

    def test_invalid_limit_or_offset_is_rejected(self):
        self.seed(3)
        for query in (
            "limit=0",
            "limit=101",
            "limit=-1",
            "limit=abc",
            "limit=1.5",
            "limit=",
            "offset=-1",
            "offset=x",
            "offset=",
            "limit=5&limit=6",
        ):
            with self.subTest(query=query):
                self.assertValidationError(f"/notes?{query}")


if __name__ == "__main__":
    unittest.main()
