from __future__ import annotations

import unittest

from tests.support import ApiTestCase


class HealthTests(ApiTestCase):
    def test_health(self):
        status, _, body = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "ok"})


class CreateNoteTests(ApiTestCase):
    def test_create_returns_201_with_note(self):
        status, headers, note = self.request(
            "POST",
            "/notes",
            {"title": "  Groceries ", "body": "milk", "tags": ["Home"]},
        )
        self.assertEqual(status, 201)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(note["title"], "Groceries")
        self.assertEqual(note["body"], "milk")
        self.assertEqual(note["tags"], ["home"])
        self.assertRegex(note["created_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertTrue(note["id"])

    def test_body_and_tags_are_optional(self):
        status, _, note = self.request("POST", "/notes", {"title": "Only a title"})
        self.assertEqual(status, 201)
        self.assertEqual(note["body"], "")
        self.assertEqual(note["tags"], [])

    def test_missing_title_is_rejected(self):
        status, _, body = self.request("POST", "/notes", {"body": "no title"})
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "validation_error")
        self.assertEqual(body["error"]["field"], "title")

    def test_invalid_json_is_rejected(self):
        status, _, body = self.request("POST", "/notes", raw=b"{not json")
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "invalid_json")

    def test_empty_body_is_rejected(self):
        status, _, body = self.request("POST", "/notes")
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "invalid_json")


class ReadNoteTests(ApiTestCase):
    def test_list_returns_notes_oldest_first(self):
        first = self.create_note("first")
        second = self.create_note("second")
        status, _, notes = self.request("GET", "/notes")
        self.assertEqual(status, 200)
        self.assertEqual([n["id"] for n in notes], [first["id"], second["id"]])

    def test_list_is_empty_at_start(self):
        status, _, notes = self.request("GET", "/notes")
        self.assertEqual(status, 200)
        self.assertEqual(notes, [])

    def test_get_one_note(self):
        note = self.create_note("hello", tags=["a"])
        status, _, body = self.request("GET", f"/notes/{note['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(body, note)

    def test_get_unknown_note_is_404(self):
        status, _, body = self.request("GET", "/notes/doesnotexist")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")


class DeleteNoteTests(ApiTestCase):
    def test_delete_removes_note(self):
        note = self.create_note()
        status, _, body = self.request("DELETE", f"/notes/{note['id']}")
        self.assertEqual(status, 204)
        self.assertIsNone(body)
        status, _, _ = self.request("GET", f"/notes/{note['id']}")
        self.assertEqual(status, 404)

    def test_delete_unknown_note_is_404(self):
        status, _, body = self.request("DELETE", "/notes/nope")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")


class RoutingTests(ApiTestCase):
    def test_unknown_route_is_404(self):
        status, _, body = self.request("GET", "/nothing-here")
        self.assertEqual(status, 404)
        self.assertEqual(body["error"]["code"], "not_found")

    def test_wrong_method_is_405_with_allow_header(self):
        status, headers, body = self.request("PUT", "/notes")
        self.assertEqual(status, 405)
        self.assertEqual(body["error"]["code"], "method_not_allowed")
        self.assertEqual(headers["Allow"], "GET, POST")


if __name__ == "__main__":
    unittest.main()
