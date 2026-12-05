"""Turns a request into a response: URL resolving and error pages as JSON."""

from __future__ import annotations

import importlib

from minidjango.conf import settings
from minidjango.http import Http404, HttpRequest, HttpResponse, JsonResponse
from minidjango.urls import resolve


def handle(request: HttpRequest) -> HttpResponse:
    patterns = importlib.import_module(settings.ROOT_URLCONF).urlpatterns
    found = resolve(patterns, request.path.lstrip("/"))
    if found is None:
        return JsonResponse({"error": "not found"}, status=404)
    view, kwargs = found
    try:
        return view(request, **kwargs)
    except Http404:
        return JsonResponse({"error": "not found"}, status=404)
