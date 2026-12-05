"""Validation of request payloads.

Each ``clean_*`` function takes raw client input and returns a cleaned value,
or raises ``errors.bad_request`` naming the offending field. Handlers only
ever see cleaned data.
"""

from __future__ import annotations

import re
from typing import Any

from .errors import bad_request

TITLE_MAX_LENGTH = 200
BODY_MAX_LENGTH = 10_000
MAX_TAGS = 10
TAG_MAX_LENGTH = 30
TAG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 100

NOTE_FIELDS = frozenset({"title", "body", "tags"})


def require_object(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise bad_request("Request body must be a JSON object")
    return payload


def reject_unknown_fields(payload: dict, allowed: frozenset[str]) -> None:
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise bad_request(f"Unknown field '{unknown[0]}'", field=unknown[0])


def clean_title(value: Any) -> str:
    if not isinstance(value, str):
        raise bad_request("title must be a string", field="title")
    title = value.strip()
    if not title:
        raise bad_request("title must not be empty", field="title")
    if len(title) > TITLE_MAX_LENGTH:
        raise bad_request(
            f"title must be at most {TITLE_MAX_LENGTH} characters", field="title"
        )
    return title


def clean_body(value: Any) -> str:
    if not isinstance(value, str):
        raise bad_request("body must be a string", field="body")
    if len(value) > BODY_MAX_LENGTH:
        raise bad_request(
            f"body must be at most {BODY_MAX_LENGTH} characters", field="body"
        )
    return value


def clean_tag(value: Any, field: str = "tags") -> str:
    """Normalise one tag: trimmed, lower case, letters/digits/'-'/'_' only."""
    if not isinstance(value, str):
        raise bad_request("each tag must be a string", field=field)
    tag = value.strip().lower()
    if not tag:
        raise bad_request("tags must not be empty", field=field)
    if len(tag) > TAG_MAX_LENGTH:
        raise bad_request(
            f"tags must be at most {TAG_MAX_LENGTH} characters", field=field
        )
    if not TAG_PATTERN.match(tag):
        raise bad_request(
            f"Invalid tag '{value}': use letters, digits, '-' or '_'", field=field
        )
    return tag


def clean_tags(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise bad_request("tags must be a list of strings", field="tags")
    tags: list[str] = []
    for item in value:
        tag = clean_tag(item)
        if tag not in tags:
            tags.append(tag)
    if len(tags) > MAX_TAGS:
        raise bad_request(f"a note can have at most {MAX_TAGS} tags", field="tags")
    return tags


def _whole_number(
    value: str, field: str, minimum: int, maximum: int | None = None
) -> int:
    if not value.isascii() or not value.isdigit():
        raise bad_request(f"{field} must be a whole number", field=field)
    number = int(value)
    if number < minimum or (maximum is not None and number > maximum):
        upper = f" and {maximum}" if maximum is not None else " or more"
        raise bad_request(f"{field} must be between {minimum}{upper}", field=field)
    return number


def clean_page(limit: str | None, offset: str | None) -> tuple[int, int]:
    """Parse ``limit``/``offset`` query values (strings or None)."""
    clean_limit = (
        DEFAULT_PAGE_LIMIT
        if limit is None
        else _whole_number(limit, "limit", 1, MAX_PAGE_LIMIT)
    )
    clean_offset = 0 if offset is None else _whole_number(offset, "offset", 0)
    return clean_limit, clean_offset


def validate_new_note(payload: Any) -> dict:
    """Validate a POST /notes body and return ``{title, body, tags}``."""
    data = require_object(payload)
    reject_unknown_fields(data, NOTE_FIELDS)
    if "title" not in data:
        raise bad_request("title is required", field="title")
    return {
        "title": clean_title(data["title"]),
        "body": clean_body(data.get("body", "")),
        "tags": clean_tags(data.get("tags", [])),
    }
