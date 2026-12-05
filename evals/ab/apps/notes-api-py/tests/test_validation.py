from __future__ import annotations

import unittest

from notes_api.errors import ApiError
from notes_api.validation import (
    MAX_TAGS,
    TITLE_MAX_LENGTH,
    clean_tags,
    validate_new_note,
)


class ValidateNewNoteTests(unittest.TestCase):
    def assertRejected(self, payload, field=None):
        with self.assertRaises(ApiError) as ctx:
            validate_new_note(payload)
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "validation_error")
        if field is not None:
            self.assertEqual(ctx.exception.field, field)

    def test_valid_note_is_cleaned(self):
        data = validate_new_note(
            {"title": " Hi ", "body": "x", "tags": ["A", "a", "b"]}
        )
        self.assertEqual(data, {"title": "Hi", "body": "x", "tags": ["a", "b"]})

    def test_body_must_be_an_object(self):
        self.assertRejected(["title"])

    def test_title_rules(self):
        self.assertRejected({"title": ""}, "title")
        self.assertRejected({"title": "   "}, "title")
        self.assertRejected({"title": 42}, "title")
        self.assertRejected({"title": "x" * (TITLE_MAX_LENGTH + 1)}, "title")
        self.assertEqual(
            validate_new_note({"title": "x" * TITLE_MAX_LENGTH})["title"],
            "x" * TITLE_MAX_LENGTH,
        )

    def test_unknown_fields_are_rejected(self):
        self.assertRejected({"title": "ok", "colour": "red"}, "colour")

    def test_body_must_be_a_string(self):
        self.assertRejected({"title": "ok", "body": None}, "body")


class CleanTagsTests(unittest.TestCase):
    def test_tags_are_lowercased_and_deduplicated(self):
        self.assertEqual(clean_tags([" Work", "work", "home"]), ["work", "home"])

    def test_invalid_tags(self):
        for bad in ("not a list", [""], ["has space"], [3], ["x" * 31]):
            with self.subTest(bad=bad), self.assertRaises(ApiError):
                clean_tags(bad)

    def test_too_many_tags(self):
        with self.assertRaises(ApiError):
            clean_tags([f"t{i}" for i in range(MAX_TAGS + 1)])


if __name__ == "__main__":
    unittest.main()
