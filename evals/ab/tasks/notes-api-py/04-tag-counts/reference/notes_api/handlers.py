"""Route handlers. Each takes a ``Request`` and returns a ``Response``."""

from __future__ import annotations

from collections import Counter
from http import HTTPStatus

from .errors import not_found
from .validation import validate_new_note
from .web import Request, Response, json_response, no_content


def health(request: Request) -> Response:
    return json_response({"status": "ok"})


def list_notes(request: Request) -> Response:
    notes = request.store.list()
    return json_response([note.to_dict() for note in notes])


def list_tags(request: Request) -> Response:
    """Every tag in use with its note count, most used first, ties by name."""
    counts = Counter(tag for note in request.store.list() for tag in note.tags)
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return json_response([{"tag": tag, "count": count} for tag, count in ordered])


def get_note(request: Request) -> Response:
    note_id = request.params["note_id"]
    note = request.store.get(note_id)
    if note is None:
        raise not_found("Note", note_id)
    return json_response(note.to_dict())


def create_note(request: Request) -> Response:
    data = validate_new_note(request.json())
    note = request.store.create(**data)
    return json_response(note.to_dict(), status=HTTPStatus.CREATED)


def delete_note(request: Request) -> Response:
    note_id = request.params["note_id"]
    if not request.store.delete(note_id):
        raise not_found("Note", note_id)
    return no_content()
