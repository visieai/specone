"""`require_http_methods`, like `django.views.decorators.http`."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

from minidjango.http import HttpResponseNotAllowed


def require_http_methods(methods: list[str]) -> Callable[..., Any]:
    def decorator(view: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(view)
        def wrapper(request: Any, *args: Any, **kwargs: Any) -> Any:
            if request.method not in methods:
                return HttpResponseNotAllowed(methods)
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
