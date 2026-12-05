"""A tiny stand-in for FastAPI, standard library only.

FastAPI is not installed in the benchmark, so this file keeps FastAPI's
shape instead: `FastAPI` and `APIRouter` with decorator routes, path
parameters typed by annotations, `Depends`, `HTTPException`, request bodies
parsed into `Schema` classes (like pydantic models, with `Field` limits) and
an in-process `TestClient`. Errors use FastAPI's format: `{"detail": ...}`,
and a 422 lists each problem as `{"loc", "msg", "type"}`.
"""

from __future__ import annotations

import json
import re
import types
import typing
from collections.abc import Callable
from dataclasses import dataclass, field
from inspect import Parameter, signature
from typing import Any
from urllib.parse import parse_qs, urlsplit


class HTTPException(Exception):
    """Raise it from a route or dependency to send an error response."""

    def __init__(self, status_code: int, detail: Any = None) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class RequestValidationError(Exception):
    """Invalid input; sent as 422 with FastAPI's error list."""

    def __init__(self, errors: list[dict[str, Any]]) -> None:
        super().__init__(errors)
        self.errors = errors


def invalid(
    loc: list[Any], msg: str, kind: str = "value_error"
) -> RequestValidationError:
    return RequestValidationError([{"loc": loc, "msg": msg, "type": kind}])


# --- schemas (pydantic-like) -------------------------------------------------------

_MISSING = object()


@dataclass
class FieldInfo:
    default: Any = _MISSING
    ge: int | None = None
    le: int | None = None
    min_length: int | None = None
    max_length: int | None = None


def Field(default: Any = _MISSING, **limits: Any) -> Any:  # noqa: N802 (FastAPI's name)
    return FieldInfo(default, **limits)


class Schema:
    """Base class for request bodies. Annotate fields; `parse` checks them."""

    @classmethod
    def parse(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            raise invalid(["body"], "Input should be a valid object", "model_type")
        hints = typing.get_type_hints(cls)
        errors: list[dict[str, Any]] = []
        values: dict[str, Any] = {}
        for name, hint in hints.items():
            spec = getattr(cls, name, _MISSING)
            info = spec if isinstance(spec, FieldInfo) else FieldInfo(spec)
            if name not in data:
                if info.default is _MISSING:
                    errors.append(
                        {
                            "loc": ["body", name],
                            "msg": "Field required",
                            "type": "missing",
                        }
                    )
                else:
                    values[name] = info.default
                continue
            try:
                values[name] = _check(hint, data[name], info, ["body", name])
            except RequestValidationError as err:
                errors += err.errors
        if errors:
            raise RequestValidationError(errors)
        obj = cls.__new__(cls)
        obj.__dict__.update(values)
        return obj

    def dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _check(hint: Any, value: Any, info: FieldInfo, loc: list[Any]) -> Any:
    args = typing.get_args(hint)
    if typing.get_origin(hint) in (typing.Union, types.UnionType):
        if value is None and type(None) in args:
            return None
        hint = next(a for a in args if a is not type(None))
    origin = typing.get_origin(hint)
    if origin is list:
        if not isinstance(value, list):
            raise invalid(loc, "Input should be a valid list", "list_type")
        inner = typing.get_args(hint)[0]
        items = [_check(inner, v, FieldInfo(), [*loc, i]) for i, v in enumerate(value)]
        _limits(len(items), info, loc, "items")
        return items
    if hint is bool:
        if not isinstance(value, bool):
            raise invalid(loc, "Input should be a valid boolean", "bool_type")
        return value
    if hint is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise invalid(loc, "Input should be a valid integer", "int_type")
        if info.ge is not None and value < info.ge:
            raise invalid(loc, f"Input should be greater than or equal to {info.ge}")
        if info.le is not None and value > info.le:
            raise invalid(loc, f"Input should be less than or equal to {info.le}")
        return value
    if hint is str:
        if not isinstance(value, str):
            raise invalid(loc, "Input should be a valid string", "string_type")
        value = value.strip()
        _limits(len(value), info, loc, "characters")
        return value
    return value


def _limits(size: int, info: FieldInfo, loc: list[Any], unit: str) -> None:
    if info.min_length is not None and size < info.min_length:
        raise invalid(
            loc, f"Should have at least {info.min_length} {unit}", "too_short"
        )
    if info.max_length is not None and size > info.max_length:
        raise invalid(loc, f"Should have at most {info.max_length} {unit}", "too_long")


# --- requests and routing ------------------------------------------------------------


@dataclass
class Request:
    method: str
    path: str
    query: dict[str, list[str]]
    headers: dict[str, str]
    body: bytes = b""
    path_params: dict[str, str] = field(default_factory=dict)
    app: FastAPI | None = None

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    def query_param(self, name: str) -> str | None:
        """One query value; a repeated parameter is a 422."""
        values = self.query.get(name, [])
        if len(values) > 1:
            raise invalid(["query", name], "Give this parameter once")
        return values[0] if values else None

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError:
            raise invalid(["body"], "JSON decode error", "json_invalid") from None


@dataclass
class Response:
    status_code: int
    content: Any = None
    headers: dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        return self.content


class Depends:
    """Marks a parameter as a dependency: `store: Store = Depends(get_store)`."""

    def __init__(self, dependency: Callable[[Request], Any]) -> None:
        self.dependency = dependency


@dataclass
class Route:
    method: str
    path: str
    endpoint: Callable[..., Any]
    status_code: int
    pattern: re.Pattern[str] = field(init=False)

    def __post_init__(self) -> None:
        regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", self.path)
        self.pattern = re.compile(f"^{regex}$")


class APIRouter:
    def __init__(self, prefix: str = "", tags: list[str] | None = None) -> None:
        self.prefix = prefix
        self.tags = tags or []
        self.routes: list[Route] = []

    def add(self, method: str, path: str, status_code: int) -> Callable[..., Any]:
        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            self.routes.append(Route(method, self.prefix + path, fn, status_code))
            return fn

        return decorator

    def get(self, path: str, status_code: int = 200) -> Callable[..., Any]:
        return self.add("GET", path, status_code)

    def post(self, path: str, status_code: int = 200) -> Callable[..., Any]:
        return self.add("POST", path, status_code)

    def put(self, path: str, status_code: int = 200) -> Callable[..., Any]:
        return self.add("PUT", path, status_code)

    def patch(self, path: str, status_code: int = 200) -> Callable[..., Any]:
        return self.add("PATCH", path, status_code)

    def delete(self, path: str, status_code: int = 200) -> Callable[..., Any]:
        return self.add("DELETE", path, status_code)


class FastAPI(APIRouter):
    def __init__(self, title: str = "app") -> None:
        super().__init__()
        self.title = title
        self.state: dict[str, Any] = {}

    def include_router(self, router: APIRouter) -> None:
        self.routes += router.routes

    def handle(self, request: Request) -> Response:
        request.app = self
        try:
            return self._dispatch(request)
        except HTTPException as err:
            return Response(err.status_code, {"detail": err.detail})
        except RequestValidationError as err:
            return Response(422, {"detail": err.errors})

    def _dispatch(self, request: Request) -> Response:
        allowed = False
        for route in self.routes:
            match = route.pattern.match(request.path)
            if not match:
                continue
            if route.method != request.method:
                allowed = True
                continue
            request.path_params = match.groupdict()
            result = route.endpoint(**_arguments(route.endpoint, request))
            if isinstance(result, Response):
                return result
            return Response(
                route.status_code, None if route.status_code == 204 else result
            )
        if allowed:
            raise HTTPException(405, "Method Not Allowed")
        raise HTTPException(404, "Not Found")


def _arguments(endpoint: Callable[..., Any], request: Request) -> dict[str, Any]:
    """Fills the endpoint's parameters: dependencies, path, body and query."""
    hints = typing.get_type_hints(endpoint)
    kwargs: dict[str, Any] = {}
    for name, param in signature(endpoint).parameters.items():
        hint = hints.get(name, str)
        if isinstance(param.default, Depends):
            kwargs[name] = param.default.dependency(request)
        elif hint is Request:
            kwargs[name] = request
        elif name in request.path_params:
            raw = request.path_params[name]
            if hint is int:
                if not raw.isdigit():
                    raise invalid(
                        ["path", name], "Input should be a valid integer", "int_parsing"
                    )
                kwargs[name] = int(raw)
            else:
                kwargs[name] = raw
        elif _schema(hint) is not None:
            schema = _schema(hint)
            if not request.body.strip():
                if param.default is Parameter.empty:
                    raise invalid(["body"], "Field required", "missing")
                kwargs[name] = param.default
            else:
                kwargs[name] = schema.parse(request.json())
        else:
            value = request.query_param(name)
            if value is None:
                if param.default is Parameter.empty:
                    raise invalid(["query", name], "Field required", "missing")
                kwargs[name] = param.default
            elif hint is int or int in typing.get_args(hint):
                if not value.lstrip("-").isdigit():
                    raise invalid(
                        ["query", name],
                        "Input should be a valid integer",
                        "int_parsing",
                    )
                kwargs[name] = int(value)
            elif hint is bool or bool in typing.get_args(hint):
                if value not in ("true", "false"):
                    raise invalid(
                        ["query", name],
                        "Input should be a valid boolean",
                        "bool_parsing",
                    )
                kwargs[name] = value == "true"
            else:
                kwargs[name] = value
    return kwargs


def _schema(hint: Any) -> type[Schema] | None:
    for candidate in (hint, *typing.get_args(hint)):
        if isinstance(candidate, type) and issubclass(candidate, Schema):
            return candidate
    return None


class TestClient:
    """Calls the app in process, like `fastapi.testclient.TestClient`."""

    __test__ = False

    def __init__(self, app: FastAPI) -> None:
        self.app = app

    def request(
        self,
        method: str,
        url: str,
        json: Any = None,  # noqa: A002 (FastAPI's name)
        headers: dict[str, str] | None = None,
        content: bytes | None = None,
    ) -> Response:
        parts = urlsplit(url)
        body = content if content is not None else b""
        if json is not None:
            body = _json_dumps(json)
        request = Request(
            method.upper(),
            parts.path,
            parse_qs(parts.query, keep_blank_values=True),
            {k.lower(): v for k, v in (headers or {}).items()},
            body,
        )
        response = self.app.handle(request)
        # Round-trip through JSON, as a real HTTP client would see it.
        if response.content is not None:
            response.content = _round_trip(response.content)
        return response

    def get(self, url: str, **kw: Any) -> Response:
        return self.request("GET", url, **kw)

    def post(self, url: str, **kw: Any) -> Response:
        return self.request("POST", url, **kw)

    def put(self, url: str, **kw: Any) -> Response:
        return self.request("PUT", url, **kw)

    def patch(self, url: str, **kw: Any) -> Response:
        return self.request("PATCH", url, **kw)

    def delete(self, url: str, **kw: Any) -> Response:
        return self.request("DELETE", url, **kw)


def _round_trip(value: Any) -> Any:
    return json.loads(_json_dumps(value))


def _json_dumps(value: Any) -> bytes:
    return json.dumps(
        value, default=lambda o: o.dict() if isinstance(o, Schema) else str(o)
    ).encode()
