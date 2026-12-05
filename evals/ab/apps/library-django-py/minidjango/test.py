"""`TestCase` (fresh tables per test) and `Client` (calls views in process)."""

from __future__ import annotations

import json
import unittest
from typing import Any
from urllib.parse import urlsplit

from minidjango import db
from minidjango.handler import handle
from minidjango.http import HttpRequest, HttpResponse


class Client:
    def request(self, method: str, url: str, data: Any = None) -> HttpResponse:
        parts = urlsplit(url)
        body = (
            b""
            if data is None
            else (data if isinstance(data, bytes) else json.dumps(data).encode())
        )
        return handle(HttpRequest(method, parts.path, parts.query, body))

    def get(self, url: str) -> HttpResponse:
        return self.request("GET", url)

    def post(self, url: str, data: Any = None) -> HttpResponse:
        return self.request("POST", url, data)

    def patch(self, url: str, data: Any = None) -> HttpResponse:
        return self.request("PATCH", url, data)

    def delete(self, url: str) -> HttpResponse:
        return self.request("DELETE", url)


class TestCase(unittest.TestCase):
    def setUp(self) -> None:
        db.reset()
        self.client = Client()
