"""Test helpers: run the API on a free port and talk to it over real HTTP."""

from __future__ import annotations

import http.client
import json
import threading
import unittest

from notes_api.server import create_server
from notes_api.store import NoteStore


class ApiTestCase(unittest.TestCase):
    """Starts a fresh server (with an empty in-memory store) for each test."""

    def make_store(self) -> NoteStore:
        return NoteStore()

    def setUp(self) -> None:
        self.store = self.make_store()
        self.server = create_server(port=0, store=self.store, quiet=True)
        self.thread = threading.Thread(
            target=self.server.serve_forever, args=(0.05,), daemon=True
        )
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(self, method: str, path: str, body=None, raw: bytes | None = None):
        """Send a request; returns (status, headers, decoded JSON or None)."""
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5
        )
        headers = {}
        data = raw
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        try:
            conn.request(method, path, body=data, headers=headers)
            response = conn.getresponse()
            payload = response.read()
            decoded = json.loads(payload) if payload else None
            return response.status, dict(response.getheaders()), decoded
        finally:
            conn.close()

    def create_note(self, title="A note", body="", tags=None) -> dict:
        status, _, note = self.request(
            "POST", "/notes", {"title": title, "body": body, "tags": tags or []}
        )
        self.assertEqual(status, 201, note)
        return note
