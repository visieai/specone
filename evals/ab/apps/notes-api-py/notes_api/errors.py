"""Error type and helpers shared by every handler.

Handlers never build error responses by hand. They raise an ``ApiError``,
usually through one of the helpers below, and the server turns it into a JSON
body of the form::

    {"error": {"code": "validation_error", "message": "...", "field": "title"}}
"""

from __future__ import annotations

from http import HTTPStatus


class ApiError(Exception):
    """An error that maps directly to an HTTP response."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        field: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.message = message
        self.field = field
        self.headers = headers or {}

    def to_dict(self) -> dict:
        error = {"code": self.code, "message": self.message}
        if self.field is not None:
            error["field"] = self.field
        return {"error": error}


def bad_request(message: str, field: str | None = None) -> ApiError:
    """Invalid input from the client (body or query string)."""
    return ApiError(HTTPStatus.BAD_REQUEST, "validation_error", message, field)


def invalid_json(message: str = "Request body must be valid JSON") -> ApiError:
    return ApiError(HTTPStatus.BAD_REQUEST, "invalid_json", message)


def not_found(resource: str, resource_id: str) -> ApiError:
    return ApiError(
        HTTPStatus.NOT_FOUND, "not_found", f"{resource} '{resource_id}' was not found"
    )


def route_not_found(path: str) -> ApiError:
    return ApiError(HTTPStatus.NOT_FOUND, "not_found", f"No route matches {path}")


def method_not_allowed(method: str, path: str, allowed: list[str]) -> ApiError:
    return ApiError(
        HTTPStatus.METHOD_NOT_ALLOWED,
        "method_not_allowed",
        f"{method} is not allowed on {path}",
        headers={"Allow": ", ".join(sorted(set(allowed)))},
    )


def payload_too_large(limit: int) -> ApiError:
    return ApiError(
        HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        "payload_too_large",
        f"Request body must be at most {limit} bytes",
    )
