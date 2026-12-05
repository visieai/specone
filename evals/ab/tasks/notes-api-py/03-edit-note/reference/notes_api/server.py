"""HTTP layer: routing, body parsing and JSON responses.

Add an endpoint by writing a handler in ``handlers.py`` and adding a line to
``ROUTES``. Path parameters are named regex groups and arrive in
``request.params``.
"""

from __future__ import annotations

import json
import logging
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import handlers
from .errors import ApiError, method_not_allowed, payload_too_large, route_not_found
from .store import NoteStore
from .web import Request, Response

log = logging.getLogger(__name__)

MAX_BODY_BYTES = 1_000_000

ROUTES = [
    ("GET", r"/health", handlers.health),
    ("GET", r"/notes", handlers.list_notes),
    ("POST", r"/notes", handlers.create_note),
    ("GET", r"/notes/(?P<note_id>[A-Za-z0-9_-]+)", handlers.get_note),
    ("PATCH", r"/notes/(?P<note_id>[A-Za-z0-9_-]+)", handlers.update_note),
    ("DELETE", r"/notes/(?P<note_id>[A-Za-z0-9_-]+)", handlers.delete_note),
]

_COMPILED_ROUTES = [
    (method, re.compile(pattern), handler) for method, pattern, handler in ROUTES
]


def resolve(method: str, path: str):
    """Find the handler for a request, or raise 404 / 405."""
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    allowed: list[str] = []
    for route_method, pattern, handler in _COMPILED_ROUTES:
        match = pattern.fullmatch(path)
        if match is None:
            continue
        if route_method == method:
            return handler, match.groupdict()
        allowed.append(route_method)
    if allowed:
        raise method_not_allowed(method, path, allowed)
    raise route_not_found(path)


class NotesRequestHandler(BaseHTTPRequestHandler):
    server_version = "NotesAPI/1.0"

    def do_GET(self) -> None:
        self._dispatch()

    def do_POST(self) -> None:
        self._dispatch()

    def do_PUT(self) -> None:
        self._dispatch()

    def do_PATCH(self) -> None:
        self._dispatch()

    def do_DELETE(self) -> None:
        self._dispatch()

    def _dispatch(self) -> None:
        url = urlsplit(self.path)
        try:
            handler, params = resolve(self.command, url.path)
            request = Request(
                method=self.command,
                path=url.path,
                params=params,
                query=parse_qs(url.query, keep_blank_values=True),
                raw_body=self._read_body(),
                store=self.server.store,
            )
            response = handler(request)
        except ApiError as exc:
            response = Response(exc.status, exc.to_dict(), exc.headers)
        except Exception:  # noqa: BLE001 - last-resort guard, logged below
            log.exception("Unhandled error for %s %s", self.command, self.path)
            response = Response(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "error": {
                        "code": "internal_error",
                        "message": "Something went wrong",
                    }
                },
            )
        self._send(response)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            raise payload_too_large(MAX_BODY_BYTES)
        return self.rfile.read(length) if length else b""

    def _send(self, response: Response) -> None:
        self.send_response(int(response.status))
        for name, value in response.headers.items():
            self.send_header(name, value)
        if response.body is None:
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        payload = json.dumps(response.body).encode("utf-8")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - stdlib signature
        if not self.server.quiet:
            super().log_message(format, *args)


class NotesServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, store: NoteStore, quiet: bool = False) -> None:
        super().__init__(address, NotesRequestHandler)
        self.store = store
        self.quiet = quiet


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    store: NoteStore | None = None,
    quiet: bool = False,
) -> NotesServer:
    return NotesServer(
        (host, port), store if store is not None else NoteStore(), quiet=quiet
    )
