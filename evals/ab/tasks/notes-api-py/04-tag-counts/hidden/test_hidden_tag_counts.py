"""Hidden acceptance tests for 04-tag-counts. Not shown to either side."""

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


class TagCountTests(HiddenCase):
    def tags(self):
        status, body = self.call("GET", "/tags")
        self.assertEqual(status, 200, body)
        self.assertIsInstance(body, list)
        return body

    def test_no_notes_gives_empty_list(self):
        self.assertEqual(self.tags(), [])

    def test_notes_without_tags_give_empty_list(self):
        self.make("plain")
        self.assertEqual(self.tags(), [])

    def test_counts_most_used_first(self):
        self.make("a", ["work", "urgent"])
        self.make("b", ["work"])
        self.make("c", ["home"])
        self.make("d")
        self.make("e", ["urgent", "work"])
        self.assertEqual(
            self.tags(),
            [
                {"tag": "work", "count": 3},
                {"tag": "urgent", "count": 2},
                {"tag": "home", "count": 1},
            ],
        )

    def test_ties_are_alphabetical(self):
        self.make("x", ["beta"])
        self.make("y", ["alpha", "gamma"])
        self.make("z", ["Beta"])
        self.assertEqual(
            self.tags(),
            [
                {"tag": "beta", "count": 2},
                {"tag": "alpha", "count": 1},
                {"tag": "gamma", "count": 1},
            ],
        )

    def test_counts_follow_deletes(self):
        keep = self.make("keep", ["shared"])
        gone = self.make("gone", ["shared", "only-here"])
        status, _ = self.call("DELETE", f"/notes/{gone['id']}")
        self.assertEqual(status, 204)
        self.assertEqual(self.tags(), [{"tag": "shared", "count": 1}])
        self.call("DELETE", f"/notes/{keep['id']}")
        self.assertEqual(self.tags(), [])

    def test_tags_is_read_only(self):
        status, body = self.call("POST", "/tags", {"tag": "x"})
        self.assertEqual(status, 405, body)
        self.assertEqual(body["error"]["code"], "method_not_allowed")


if __name__ == "__main__":
    unittest.main()
