from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from notes_api.store import NoteStore


def fixed_clock():
    return datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


class NoteStoreTests(unittest.TestCase):
    def test_create_uses_clock_and_id_factory(self):
        ids = iter(["n1", "n2"])
        store = NoteStore(clock=fixed_clock, id_factory=lambda: next(ids))
        note = store.create(title="t", tags=["a"])
        self.assertEqual(note.id, "n1")
        self.assertEqual(note.to_dict()["created_at"], "2026-01-02T03:04:05Z")

    def test_delete_reports_whether_note_existed(self):
        store = NoteStore()
        note = store.create(title="t")
        self.assertTrue(store.delete(note.id))
        self.assertFalse(store.delete(note.id))

    def test_notes_survive_a_restart_with_a_file_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.json"
            first = NoteStore(path=path)
            kept = first.create(title="keep", body="b", tags=["x"])
            gone = first.create(title="gone")
            first.delete(gone.id)

            second = NoteStore(path=path)
            self.assertEqual([n.to_dict() for n in second.list()], [kept.to_dict()])


if __name__ == "__main__":
    unittest.main()
