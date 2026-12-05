"""A small JSON Schema checker for the subset specone's schemas use (CLI-CORE-AC03).

Supported keywords: `type` (a name or a list of names), `const`, `enum`,
`properties`, `required`, `additionalProperties` (false only), `items`,
`minimum`, `minLength` and `pattern` (Python `re.search`). Standard library only (D0003).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "docs" / "schemas"

_SUPPORTED = frozenset(
    {
        "$schema",
        "$id",
        "title",
        "description",
        "type",
        "const",
        "enum",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "minimum",
        "minLength",
        "pattern",
    }
)


def _type_matches(value: object, name: str) -> bool:
    """Tells whether a JSON value has the given JSON Schema type name.

    Args:
        value: A decoded JSON value.
        name: A JSON Schema type name.

    Returns:
        True when the value has that type.

    Raises:
        ValueError: For an unknown type name.
    """
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    if name == "null":
        return value is None
    raise ValueError(f"unknown type name: {name}")


def _check(value: object, schema: dict[str, Any], where: str, errors: list[str]) -> None:
    """Checks one value against one schema and appends error messages.

    Args:
        value: The value to check.
        schema: The schema (subset) to check it against.
        where: A JSON-pointer-like location used in messages.
        errors: The list that collects error messages.

    Raises:
        ValueError: When the schema uses an unsupported keyword.
    """
    unknown = set(schema) - _SUPPORTED
    if unknown:
        raise ValueError(f"unsupported schema keywords at {where}: {sorted(unknown)}")
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_matches(value, name) for name in names):
            errors.append(f"{where}: expected type {names}, got {type(value).__name__}")
            return
    if "const" in schema and (value != schema["const"] or type(value) is not type(schema["const"])):
        errors.append(f"{where}: expected {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} is not one of {schema['enum']!r}")
    if (
        "minimum" in schema
        and isinstance(value, int | float)
        and not isinstance(value, bool)
        and value < schema["minimum"]
    ):
        errors.append(f"{where}: {value!r} is less than {schema['minimum']!r}")
    if isinstance(value, str) and len(value) < schema.get("minLength", 0):
        errors.append(f"{where}: {value!r} is shorter than {schema['minLength']}")
    if isinstance(value, str) and "pattern" in schema and not re.search(schema["pattern"], value):
        errors.append(f"{where}: {value!r} does not match {schema['pattern']!r}")
    if isinstance(value, dict):
        properties: dict[str, Any] = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing required key {key!r}")
        for key, item in value.items():
            if key in properties:
                _check(item, properties[key], f"{where}/{key}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}: unexpected key {key!r}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            _check(item, schema["items"], f"{where}/{index}", errors)


def check(instance: object, schema: dict[str, Any]) -> list[str]:
    """Checks a decoded JSON document against a schema.

    Args:
        instance: The decoded JSON document.
        schema: The schema, using only the supported subset.

    Returns:
        Error messages; an empty list means the document is valid.
    """
    errors: list[str] = []
    _check(instance, schema, "", errors)
    return errors


def load_schema(name: str) -> dict[str, Any]:
    """Loads `docs/schemas/<name>.schema.json`.

    Args:
        name: The schema file name without `.schema.json`, e.g. `error-1`.

    Returns:
        The decoded schema.
    """
    path = SCHEMAS_DIR / f"{name}.schema.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data
