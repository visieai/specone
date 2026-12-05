from __future__ import annotations

import importlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

_CONVERTERS = {
    "int": (r"[0-9]+", int),
    "str": (r"[^/]+", str),
    "slug": (r"[-a-zA-Z0-9_]+", str),
}


@dataclass
class URLPattern:
    route: str
    view: Callable[..., Any] | None
    name: str | None
    children: list[URLPattern] | None = None

    def regex(self) -> str:
        out = ""
        for part in re.split(r"(<[^>]+>)", self.route):
            if part.startswith("<"):
                kind, _, key = part[1:-1].partition(":")
                out += f"(?P<{key}>{_CONVERTERS[kind][0]})"
            else:
                out += re.escape(part)
        return out


def path(route: str, view: Any, name: str | None = None) -> URLPattern:
    if isinstance(view, list):
        return URLPattern(route, None, name, view)
    return URLPattern(route, view, name)


def include(module: str) -> list[URLPattern]:
    return list(importlib.import_module(module).urlpatterns)


def resolve(
    patterns: list[URLPattern], url: str
) -> tuple[Callable[..., Any], dict[str, Any]] | None:
    """The view and its keyword arguments for a path without the leading `/`."""
    for pattern in patterns:
        if pattern.children is not None:
            match = re.match(pattern.regex(), url)
            if match:
                found = resolve(pattern.children, url[match.end() :])
                if found:
                    return found
            continue
        match = re.fullmatch(pattern.regex(), url)
        if match:
            kwargs = {}
            for part in re.findall(r"<([^>]+)>", pattern.route):
                kind, _, key = part.partition(":")
                kwargs[key] = _CONVERTERS[kind][1](match.group(key))
            assert pattern.view is not None
            return pattern.view, kwargs
    return None
