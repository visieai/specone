from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs


class Http404(Exception):
    """Raise it in a view for a 404."""


class QueryDict(dict[str, list[str]]):
    def get(self, key: str, default: Any = None) -> Any:  # type: ignore[override]
        values = super().get(key)
        return values[-1] if values else default

    def getlist(self, key: str) -> list[str]:
        return list(super().get(key, []))


class HttpRequest:
    def __init__(
        self, method: str, path: str, query: str = "", body: bytes = b""
    ) -> None:
        self.method = method.upper()
        self.path = path
        self.GET = QueryDict(parse_qs(query, keep_blank_values=True))
        self.body = body

    def json(self) -> Any:
        """The JSON body; raises ValueError when it is not JSON."""
        return json.loads(self.body or b"null")


class HttpResponse:
    def __init__(
        self,
        content: bytes | str = b"",
        content_type: str = "text/html; charset=utf-8",
        status: int = 200,
    ) -> None:
        self.content = content.encode() if isinstance(content, str) else content
        self.status_code = status
        self.headers: dict[str, str] = {"Content-Type": content_type}

    def __getitem__(self, name: str) -> str:
        return self.headers[name]

    def __setitem__(self, name: str, value: str) -> None:
        self.headers[name] = value

    def json(self) -> Any:
        return json.loads(self.content)


class JsonResponse(HttpResponse):
    def __init__(self, data: Any, status: int = 200, safe: bool = True) -> None:
        if safe and not isinstance(data, dict):
            raise TypeError("pass safe=False to send a non-dict")
        super().__init__(json.dumps(data), "application/json", status)


class HttpResponseNotAllowed(JsonResponse):
    def __init__(self, permitted: list[str]) -> None:
        super().__init__({"error": "method not allowed"}, status=405)
        self["Allow"] = ", ".join(permitted)
