"""Route handlers. Each takes a ``Request`` and returns a ``Response``."""

from __future__ import annotations

from http import HTTPStatus

from .errors import not_found
from .validation import clean_search_query, validate_new_note
from .web import Request, Response, json_response, no_content


def health(request: Request) -> Response:
    return json_response({"status": "ok"})


def list_notes(request: Request) -> Response:
    notes = request.store.list()
    q = request.query_param("q")
    if q is not None:
        text = clean_search_query(q)
        notes = [n for n in notes if text in n.title.lower() or text in n.body.lower()]
    return json_response([note.to_dict() for note in notes])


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
