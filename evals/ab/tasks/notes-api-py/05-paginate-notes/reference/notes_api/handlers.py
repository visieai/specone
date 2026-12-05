"""Route handlers. Each takes a ``Request`` and returns a ``Response``."""

from __future__ import annotations

from http import HTTPStatus

from .errors import not_found
from .validation import clean_page, validate_new_note
from .web import Request, Response, json_response, no_content


def health(request: Request) -> Response:
    return json_response({"status": "ok"})


def list_notes(request: Request) -> Response:
    limit, offset = clean_page(
        request.query_param("limit"), request.query_param("offset")
    )
    notes = request.store.list()
    page = notes[offset : offset + limit]
    return json_response(
        [note.to_dict() for note in page], headers={"X-Total-Count": str(len(notes))}
    )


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
