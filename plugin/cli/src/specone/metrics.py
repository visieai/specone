"""`specone metrics add|record`: per-spec metrics (spec: CLI-METRICS).

The file `<spec folder>/metrics.json` (D0045) is itself an `specone.metrics/1` document:
`add` appends entries (AC01), `record` replaces the summary computed from the
entries, the state history, `review.sarif` and the trace (AC02).
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command, global_flags
from specone.findings import SEVERITIES, load_findings
from specone.project import Project
from specone.spec import Spec, load_specs, relative
from specone.state import (
    StateData,
    find_spec,
    load_state,
    local_file,
    locked,
    now_iso,
    record_file,
    write_json_atomic,
)
from specone.trace import scan_tests

METRICS_FILE = "metrics.json"
SCHEMA = "specone.metrics/1"
SCHEMA_VERSION = 1


def metrics_path(project: Project, spec_id: str) -> Path:
    """Returns the metrics file of a spec.

    Args:
        project: The project.
        spec_id: The spec ID.

    Returns:
        `<spec folder>/metrics.json` (D0045).

    Raises:
        SpeconeError: When the ID is not a valid spec ID.
    """
    return record_file(project, spec_id, METRICS_FILE)


def load_metrics(project: Project, spec_id: str) -> dict[str, Any]:
    """Reads a metrics file.

    Args:
        project: The project.
        spec_id: The spec ID.

    Returns:
        The document; an empty one when the file does not exist.

    Raises:
        SpeconeError: When the file is not valid JSON, not an object, or has
            another `schema_version`. The message names the file.
    """
    path = metrics_path(project, spec_id)
    rel = relative(path, project.root)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {
            "schema": SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "id": spec_id,
            "entries": [],
            "summary": None,
        }
    except (OSError, UnicodeDecodeError) as err:
        raise SpeconeError(f"metrics file {rel}: cannot read it: {err}") from err
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise SpeconeError(f"metrics file {rel}: not valid JSON: {err}") from err
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise SpeconeError(f"metrics file {rel}: not a metrics document")
    version = data.get("schema_version")
    if isinstance(version, bool) or version != SCHEMA_VERSION:
        raise SpeconeError(f"metrics file {rel}: schema_version {version!r} is not supported")
    return data


def add_entry(
    project: Project, spec_id: str, kind: str, value: str | int, step: str | None
) -> dict[str, Any]:
    """Appends one entry to a metrics file (AC01).

    Args:
        project: The project.
        spec_id: The spec ID.
        kind: `question`, `spec_finding` or `tokens`.
        value: The text, or the token count.
        step: The workflow step, or None.

    Returns:
        The written document.
    """
    path = metrics_path(project, spec_id)
    with locked(local_file(project, f"{spec_id}.metrics.json")):
        doc = load_metrics(project, spec_id)
        doc["entries"].append({"kind": kind, "value": value, "step": step, "at": now_iso()})
        write_json_atomic(path, doc)
    return doc


def seconds_per_state(history: Sequence[dict[str, Any]]) -> dict[str, float]:
    """Sums the time spent in each state between recorded moves (AC02).

    The time in the current state is not counted; entries with a time that
    cannot be parsed are skipped.

    Args:
        history: The state history.

    Returns:
        State name to seconds.
    """
    times: list[tuple[str, datetime]] = []
    for item in history:
        if not isinstance(item, dict):
            continue
        try:
            at = datetime.fromisoformat(str(item["at"]))
        except (KeyError, ValueError):
            continue
        if at.tzinfo is not None:  # naive and aware times cannot be subtracted
            times.append((str(item["to"]), at))
    totals: dict[str, float] = {}
    for (state, start), (_next, end) in itertools.pairwise(times):
        totals[state] = totals.get(state, 0.0) + (end - start).total_seconds()
    return totals


def summarize(
    project: Project, spec: Spec, doc: dict[str, Any], state: StateData
) -> dict[str, Any]:
    """Computes the summary from recorded data only (AC02).

    Args:
        project: The project.
        spec: The spec.
        doc: The metrics document.
        state: The spec's state data.

    Returns:
        The summary object.
    """
    entries = doc["entries"]
    tokens = [e["value"] for e in entries if e.get("kind") == "tokens"]
    findings = load_findings(spec)
    by_severity = {severity: 0 for severity in SEVERITIES}
    by_lens: dict[str, int] = {}
    for finding in findings:
        by_severity[finding["severity"]] += 1
        by_lens[finding["lens"]] = by_lens.get(finding["lens"], 0) + 1
    history = [h for h in state["history"] if isinstance(h, dict)]
    specs, _failures = load_specs(project)
    mentioned = {m.ac_id for m in scan_tests(project, specs).mentions}
    ac_ids = [ac.id for ac in spec.acs if ac.id is not None]
    tested = sum(1 for ac_id in ac_ids if ac_id in mentioned)
    return {
        "recorded_at": now_iso(),
        "questions": sum(1 for e in entries if e.get("kind") == "question"),
        "spec_findings": sum(1 for e in entries if e.get("kind") == "spec_finding"),
        "tokens": sum(tokens) if tokens else None,
        "findings": {"by_severity": by_severity, "by_lens": by_lens},
        "rework_loops": sum(1 for h in history if h.get("rework") is True),
        "forced_moves": sum(1 for h in history if h.get("forced") is True),
        "seconds_per_state": seconds_per_state(history),
        "acs": len(ac_ids),
        "tested_acs": tested,
        "ac_coverage": round(tested / len(ac_ids), 4) if ac_ids else None,
    }


def _same_summary(old: object, new: dict[str, Any]) -> bool:
    """Tells whether two summaries differ only in `recorded_at`.

    Args:
        old: The stored summary (may be None or malformed).
        new: The freshly computed summary.

    Returns:
        True when every other key has the same value.
    """
    if not isinstance(old, dict):
        return False
    strip = {"recorded_at"}
    return {k: v for k, v in old.items() if k not in strip} == {
        k: v for k, v in new.items() if k not in strip
    }


def register(subparsers: Subparsers) -> None:
    """Registers `specone metrics add|record`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "metrics", "add metrics entries or record the summary")
    actions = parser.add_subparsers(dest="metrics_action", metavar="<action>", required=True)
    add = actions.add_parser("add", parents=[global_flags()], help="add one entry")
    add.add_argument("id", metavar="ID", help="spec ID or folder name")
    kind = add.add_mutually_exclusive_group(required=True)
    kind.add_argument("--question", help="a question asked (`-` reads stdin)")
    kind.add_argument(
        "--spec-finding", dest="spec_finding", help="a spec-review finding (`-` reads stdin)"
    )
    kind.add_argument("--tokens", help="tokens used (whole number of 0 or more)")
    add.add_argument("--step", default=None, help="the workflow step")
    record = actions.add_parser(
        "record", parents=[global_flags()], help="compute and store the summary"
    )
    record.add_argument("id", metavar="ID", help="spec ID or folder name")
    parser.set_defaults(run=run)


def _entry_args(args: argparse.Namespace) -> tuple[str, str | int]:
    """Checks the `metrics add` flags.

    Args:
        args: The parsed arguments.

    Returns:
        The kind and the value.

    Raises:
        UsageError: For empty text or a bad `--tokens`.
    """
    if args.tokens is not None:
        if not re.fullmatch(r"\d+", args.tokens):
            raise UsageError("--tokens must be a whole number of 0 or more")
        return "tokens", int(args.tokens)
    kind, value = (
        ("question", args.question)
        if args.question is not None
        else ("spec_finding", args.spec_finding)
    )
    if not str(value).strip():
        flag = "--question" if kind == "question" else "--spec-finding"
        raise UsageError(f"{flag} must not be empty")
    return kind, cast(str, value)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone metrics add|record`.

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.metrics/1` result.
    """
    if args.metrics_action == "add":
        kind, value = _entry_args(args)
        spec = find_spec(project, args.id)
        spec_id = cast(str, spec.id)
        doc = add_entry(project, spec_id, kind, value, args.step)
        text = f"{spec_id}: added {kind} ({len(doc['entries'])} entries)"
    else:
        spec = find_spec(project, args.id)
        spec_id = cast(str, spec.id)
        path = metrics_path(project, spec_id)
        with locked(local_file(project, f"{spec_id}.metrics.json")):
            doc = load_metrics(project, spec_id)
            old = doc.get("summary")
            new = summarize(project, spec, doc, load_state(project, spec_id))
            if not (path.exists() and _same_summary(old, new)):
                # Nothing new since the last run: keep the file byte for byte
                # (CLI-METRICS Constraints), so a run after a commit is clean.
                doc["summary"] = new
                write_json_atomic(path, doc)
        summary = doc["summary"]
        text = (
            f"{spec_id}: {summary['questions']} questions, {summary['tested_acs']}/"
            f"{summary['acs']} ACs tested, {summary['rework_loops']} rework loops"
        )
    data = {key: value for key, value in doc.items() if key != "schema"}
    return Result(SCHEMA, data, 0, text)
