"""Input checks (Django forms style). Each `clean_*` returns clean data or
raises ValidationError with `{field: [messages]}`."""

from __future__ import annotations

from typing import Any

from minidjango.http import HttpRequest


class ValidationError(Exception):
    def __init__(self, errors: dict[str, list[str]]) -> None:
        super().__init__(errors)
        self.errors = errors


def read_json(request: HttpRequest) -> dict[str, Any]:
    try:
        data = request.json()
    except ValueError:
        raise ValidationError({"__all__": ["Send a JSON object."]}) from None
    if not isinstance(data, dict):
        raise ValidationError({"__all__": ["Send a JSON object."]})
    return data


def _text(
    data: dict[str, Any], name: str, errors: dict[str, list[str]], max_length: int
) -> str:
    value = data.get(name)
    if not isinstance(value, str) or not value.strip():
        errors[name] = ["This field is required."]
        return ""
    value = value.strip()
    if len(value) > max_length:
        errors[name] = [f"Ensure this value has at most {max_length} characters."]
    return value


def _id(data: dict[str, Any], name: str, errors: dict[str, list[str]]) -> int:
    value = data.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        errors[name] = ["Enter a whole number."]
        return 0
    return value


def clean_book(data: dict[str, Any]) -> dict[str, Any]:
    errors: dict[str, list[str]] = {}
    cleaned = {
        "title": _text(data, "title", errors, 200),
        "author": _text(data, "author", errors, 100),
    }
    if errors:
        raise ValidationError(errors)
    return cleaned


def clean_member(data: dict[str, Any]) -> dict[str, Any]:
    errors: dict[str, list[str]] = {}
    cleaned = {
        "name": _text(data, "name", errors, 100),
        "email": _text(data, "email", errors, 200),
    }
    if "email" not in errors and "@" not in cleaned["email"]:
        errors["email"] = ["Enter a valid email address."]
    if errors:
        raise ValidationError(errors)
    cleaned["email"] = cleaned["email"].lower()
    return cleaned


def clean_loan(data: dict[str, Any]) -> dict[str, Any]:
    errors: dict[str, list[str]] = {}
    cleaned = {
        "book_id": _id(data, "book_id", errors),
        "member_id": _id(data, "member_id", errors),
    }
    if errors:
        raise ValidationError(errors)
    return cleaned
