"""Hidden acceptance tests for 03-edit-note. Not shown to either side."""

from __future__ import annotations

import http.client
import json
import re
import tempfile
from pathlib import Path
import threading
import unittest

from notes_api.server import create_server
from notes_api.store import NoteStore


class HiddenCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data_path = Path(self.tmp.name) / "notes.json"
        self.store = NoteStore(path=self.data_path)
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


TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|\+00:00)$")


class EditNoteTests(HiddenCase):
    def setUp(self):
        super().setUp()
        status, self.note = self.call(
            "POST",
            "/notes",
            {"title": "Original", "body": "first body", "tags": ["one"]},
        )
        self.assertEqual(status, 201)
        self.path = f"/notes/{self.note['id']}"

    def assertUnchanged(self):
        status, current = self.call("GET", self.path)
        self.assertEqual(status, 200)
        for key in ("id", "title", "body", "tags", "created_at"):
            self.assertEqual(current[key], self.note[key], key)

    def assertRejected(self, body, code="validation_error"):
        status, error = self.call("PATCH", self.path, body)
        self.assertEqual(status, 400, error)
        self.assertEqual(error["error"]["code"], code)
        self.assertUnchanged()
        return error

    def test_patch_changes_only_the_given_fields(self):
        status, updated = self.call("PATCH", self.path, {"title": "  Renamed "})
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["title"], "Renamed")
        self.assertEqual(updated["body"], "first body")
        self.assertEqual(updated["tags"], ["one"])
        self.assertEqual(updated["id"], self.note["id"])
        self.assertEqual(updated["created_at"], self.note["created_at"])

    def test_change_is_visible_on_read(self):
        self.call("PATCH", self.path, {"body": "second body"})
        status, current = self.call("GET", self.path)
        self.assertEqual(status, 200)
        self.assertEqual(current["body"], "second body")
        self.assertEqual(current["title"], "Original")

    def test_edit_sets_updated_at(self):
        status, updated = self.call("PATCH", self.path, {"body": "x"})
        self.assertEqual(status, 200)
        self.assertRegex(updated.get("updated_at") or "", TIMESTAMP)

    def test_tags_are_cleaned_like_on_create(self):
        status, updated = self.call(
            "PATCH", self.path, {"tags": ["Work", "work ", "home"]}
        )
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["tags"], ["work", "home"])

    def test_body_and_tags_can_be_cleared(self):
        status, updated = self.call("PATCH", self.path, {"body": "", "tags": []})
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["body"], "")
        self.assertEqual(updated["tags"], [])

    def test_invalid_values_are_rejected(self):
        self.assertEqual(
            self.assertRejected({"title": "   "})["error"].get("field"), "title"
        )
        self.assertRejected({"title": "x" * 201})
        self.assertRejected({"tags": "work"})
        self.assertRejected({"tags": ["bad tag"]})
        self.assertRejected({"body": None})

    def test_empty_update_is_rejected(self):
        self.assertRejected({})

    def test_unknown_and_read_only_fields_are_rejected(self):
        self.assertRejected({"colour": "red"})
        self.assertRejected({"id": "abc"})
        self.assertRejected({"created_at": "2020-01-01T00:00:00Z"})
        self.assertRejected({"title": "ok", "id": "abc"})

    def test_body_must_be_a_json_object(self):
        self.assertRejected(["title"])

    def test_invalid_json_is_rejected(self):
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5
        )
        try:
            conn.request(
                "PATCH",
                self.path,
                body=b"{nope",
                headers={"Content-Type": "application/json"},
            )
            res = conn.getresponse()
            body = json.loads(res.read())
        finally:
            conn.close()
        self.assertEqual(res.status, 400)
        self.assertEqual(body["error"]["code"], "invalid_json")
        self.assertUnchanged()

    def test_unknown_note_is_404(self):
        status, error = self.call("PATCH", "/notes/doesnotexist", {"title": "x"})
        self.assertEqual(status, 404)
        self.assertEqual(error["error"]["code"], "not_found")

    def test_edit_survives_a_restart(self):
        self.call("PATCH", self.path, {"title": "Persisted", "tags": ["kept"]})
        reloaded = NoteStore(path=self.data_path).get(self.note["id"])
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded.title, "Persisted")
        self.assertEqual(reloaded.tags, ["kept"])


if __name__ == "__main__":
    unittest.main()
