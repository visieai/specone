#!/usr/bin/env python3
"""`python manage.py test` runs the tests; `runserver [port]` serves the API."""

from __future__ import annotations

import sys
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


def runserver(port: int) -> None:
    from minidjango.handler import handle
    from minidjango.http import HttpRequest

    class Handler(BaseHTTPRequestHandler):
        def _serve(self) -> None:
            parts = urlsplit(self.path)
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            response = handle(HttpRequest(self.command, parts.path, parts.query, body))
            self.send_response(response.status_code)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.content)))
            self.end_headers()
            self.wfile.write(response.content)

        do_GET = do_POST = do_PATCH = do_DELETE = _serve  # noqa: N815

    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "test"
    if command == "runserver":
        runserver(int(sys.argv[2]) if len(sys.argv) > 2 else 8000)
    else:
        unittest.main(
            module=None, argv=["manage.py", "discover", "-s", "tests", "-t", "."]
        )
