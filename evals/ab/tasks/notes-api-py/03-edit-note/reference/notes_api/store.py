"""Note storage.

``NoteStore`` keeps notes in memory, in creation order. Pass ``path`` to also
persist them to a JSON file; every write rewrites the file atomically.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .models import Note, utc_now


def new_note_id() -> str:
    return uuid.uuid4().hex[:12]


class NoteStore:
    def __init__(
        self,
        path: str | os.PathLike | None = None,
        clock: Callable[[], datetime] = utc_now,
        id_factory: Callable[[], str] = new_note_id,
    ) -> None:
        self._path = Path(path) if path is not None else None
        self._clock = clock
        self._new_id = id_factory
        self._lock = threading.RLock()
        self._notes: dict[str, Note] = {}
        if self._path is not None and self._path.exists():
            self._load()

    def list(self) -> list[Note]:
        """All notes, oldest first."""
        with self._lock:
            return list(self._notes.values())

    def get(self, note_id: str) -> Note | None:
        with self._lock:
            return self._notes.get(note_id)

    def create(
        self, *, title: str, body: str = "", tags: list[str] | None = None
    ) -> Note:
        with self._lock:
            note = Note(
                id=self._new_id(),
                title=title,
                body=body,
                tags=list(tags or []),
                created_at=self._clock(),
            )
            self._notes[note.id] = note
            self._save()
            return note

    def update(self, note_id: str, changes: dict) -> Note | None:
        """Apply cleaned ``changes`` (title/body/tags) and stamp updated_at."""
        with self._lock:
            note = self._notes.get(note_id)
            if note is None:
                return None
            for name, value in changes.items():
                setattr(note, name, list(value) if name == "tags" else value)
            note.updated_at = self._clock()
            self._save()
            return note

    def delete(self, note_id: str) -> bool:
        with self._lock:
            if self._notes.pop(note_id, None) is None:
                return False
            self._save()
            return True

    def _load(self) -> None:
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        for item in raw.get("notes", []):
            note = Note.from_dict(item)
            self._notes[note.id] = note

    def _save(self) -> None:
        if self._path is None:
            return
        data = {"notes": [note.to_dict() for note in self._notes.values()]}
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)
