"""Request and response objects passed between the server and handlers."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .errors import bad_request, invalid_json
from .store import NoteStore


@dataclass
class Request:
    method: str
    path: str
    params: dict[str, str]
    query: dict[str, list[str]]
    raw_body: bytes
    store: NoteStore

    def json(self) -> Any:
        if not self.raw_body:
            raise invalid_json("Request body is required")
        try:
            return json.loads(self.raw_body)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise invalid_json() from None

    def query_param(self, name: str) -> str | None:
        """The single value of a query parameter, or None when it is absent."""
        values = self.query.get(name)
        if not values:
            return None
        if len(values) > 1:
            raise bad_request(
                f"Query parameter '{name}' must be given once", field=name
            )
        return values[0]


@dataclass
class Response:
    status: int
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)


def json_response(
    body: Any, status: int = 200, headers: dict[str, str] | None = None
) -> Response:
    return Response(status=status, body=body, headers=headers or {})


def no_content() -> Response:
    return Response(status=204)
