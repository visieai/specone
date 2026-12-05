"""Error responses. Every view error goes through these."""

from __future__ import annotations

from catalog.forms import ValidationError
from minidjango.http import JsonResponse


def invalid(err: ValidationError) -> JsonResponse:
    """400 with `{"errors": {field: [messages]}}`."""
    return JsonResponse({"errors": err.errors}, status=400)


def conflict(message: str) -> JsonResponse:
    """409 with `{"error": message}`."""
    return JsonResponse({"error": message}, status=409)
