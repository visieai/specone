"""Updates spec records written before specone 0.6 (CLI-INIT-AC07, D0048).

The state `po_review` became `spec_review` and the metrics kind
`po_finding` became `spec_finding`. Only those fields change; free text
such as notes is left as it is.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from specone.command import SpeconeError
from specone.metrics import METRICS_FILE
from specone.project import Project
from specone.spec import Spec, load_specs, relative
from specone.state import STATE_FILE, record_file, write_json_atomic

RENAMED = {"po_review": "spec_review", "po_finding": "spec_finding"}


def _new(value: Any) -> Any:
    """Returns the new name of an old one, else the value unchanged."""
    return RENAMED.get(value, value) if isinstance(value, str) else value


def _update_state(data: dict[str, Any]) -> None:
    """Renames the state fields of a state file in place."""
    for key in ("state", "blocked_from"):
        if key in data:
            data[key] = _new(data[key])
    for entry in data.get("history") or []:
        if isinstance(entry, dict):
            for key in ("from", "to"):
                if key in entry:
                    entry[key] = _new(entry[key])


def _update_metrics(data: dict[str, Any]) -> None:
    """Renames the entry kinds of a metrics file in place."""
    for entry in data.get("entries") or []:
        if isinstance(entry, dict) and "kind" in entry:
            entry["kind"] = _new(entry["kind"])


def _migrated(path: Path, name: str) -> dict[str, Any] | None:
    """Returns the updated record, or None when nothing changes."""
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    before = json.dumps(data, sort_keys=True)
    if name == STATE_FILE:
        _update_state(cast(dict[str, Any], data))
    else:
        _update_metrics(cast(dict[str, Any], data))
    if json.dumps(data, sort_keys=True) == before:
        return None
    return cast(dict[str, Any], data)


def migrate(project: Project, write: bool, specs: list[Spec] | None = None) -> list[str]:
    """Finds, and with `write` rewrites, the records that use old names.

    Args:
        project: The project.
        write: False for a dry run.
        specs: The loaded specs, when the caller already has them.

    Returns:
        The root-relative paths of the records that use old names, sorted.
    """
    found: list[str] = []
    if specs is None:
        specs, _failures = load_specs(project)
    for spec in specs:
        if spec.id is None:
            continue
        for name in (STATE_FILE, METRICS_FILE):
            try:
                path = record_file(project, spec.id, name)
            except SpeconeError:
                continue
            if not path.is_file():
                continue
            data = _migrated(path, name)
            if data is None:
                continue
            if write:
                write_json_atomic(path, data)
            found.append(relative(path, project.root))
    return sorted(found)
