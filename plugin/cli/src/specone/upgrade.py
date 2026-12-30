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
from specone.secrets import read_text_bounded
from specone.spec import Spec, load_specs, relative
from specone.state import STATE_FILE, spec_folder, write_json_atomic

RENAMED = {"po_review": "spec_review", "po_finding": "spec_finding"}


def _new(value: Any) -> Any:
    "."
    return RENAMED.get(value, value) if isinstance(value, str) else value


def _update_state(data: dict[str, Any]) -> None:
    "."
    for key in ("state", "blocked_from"):
        if key in data:
            data[key] = _new(data[key])
    for entry in data.get("history") or []:
        if isinstance(entry, dict):
            for key in ("from", "to"):
                if key in entry:
                    entry[key] = _new(entry[key])


def _update_metrics(data: dict[str, Any]) -> None:
    "."
    for entry in data.get("entries") or []:
        if isinstance(entry, dict) and "kind" in entry:
            entry["kind"] = _new(entry["kind"])


def _migrated(path: Path, name: str, rel: str) -> dict[str, Any] | None:
    "."







    try:
        data = json.loads(read_text_bounded(path))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    except RecursionError as err:
        raise SpeconeError(f"{rel}: not valid JSON: nested too deeply") from err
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


def _unreadable(rel: str, reason: object) -> dict[str, Any]:
    "."
    return {
        "code": "record_unreadable",
        "app": None,
        "files": [rel],
        "message": f"{rel}: not updated from names before 0.6, cannot read it: {reason}",
    }


def migrate(
    project: Project,
    write: bool,
    specs: list[Spec] | None = None,
    warnings: list[dict[str, Any]] | None = None,
) -> list[str]:
    "."














    found: list[str] = []
    if specs is None:
        specs, _failures = load_specs(project)
    for spec in specs:
        if spec.id is None:
            continue
        try:
            folder = spec_folder(project, spec.id)
        except SpeconeError:
            continue
        for name in (STATE_FILE, METRICS_FILE):
            path = folder / name
            rel = relative(path, project.root)
            try:
                data = _migrated(path, name, rel)
            except FileNotFoundError:
                continue
            except OSError as err:
                if warnings is not None:
                    warnings.append(_unreadable(rel, err))
                continue
            if data is None:
                continue
            if write:
                write_json_atomic(path, data)
            found.append(rel)
    return sorted(found)
