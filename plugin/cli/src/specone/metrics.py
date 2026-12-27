"""`specone metrics add|record|summary`: per-spec metrics (spec: CLI-METRICS).

The file `<spec folder>/metrics.json` (D0045) is itself an `specone.metrics/1` document:
`add` appends entries (AC01), `record` replaces the summary computed from the
entries, the state history, `review.sarif` and the trace (AC02). `summary`
gives medians per lane across `done` specs and writes nothing
(METRICS-BASELINE-AC03); with `--since <ref>` only over the specs finished
since that git ref, plus the batch's medians and totals (METRICS-SINCE).
"""

from __future__ import annotations

import argparse
import itertools
import math
import re
import statistics
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command, global_flags
from specone.findings import SEVERITIES, STATUSES, WAIVER_TYPES, load_findings
from specone.project import Project
from specone.secrets import (
    MAX_TEXT_BYTES,
    TooLargeError,
    git,
    git_text,
    mask_secret_values,
    read_text_bounded,
)
from specone.spec import Spec, load_specs, relative
from specone.state import (
    StateData,
    failed_verify_stays,
    find_spec,
    load_state,
    loads_finite,
    local_file,
    locked,
    now_iso,
    parse_time,
    record_file,
    state_path,
    too_large,
    write_json_atomic,
)
from specone.trace import scan_tests

METRICS_FILE = "metrics.json"
SCHEMA = "specone.metrics/1"
SCHEMA_VERSION = 1
SUMMARY_SCHEMA = "specone.metrics-summary/1"
FILL_REFUSED = "fill_refused"
"""The entry kind `map --fill` adds when it refuses an old branch (METRICS-SINCE-AC04)."""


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
        text = read_text_bounded(path)
    except FileNotFoundError:
        return {
            "schema": SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "id": spec_id,
            "entries": [],
            "summary": None,
        }
    except TooLargeError as err:
        raise SpeconeError(too_large("metrics", rel)) from err
    except (OSError, UnicodeDecodeError) as err:
        raise SpeconeError(f"metrics file {rel}: cannot read it: {err}") from err
    try:
        data = loads_finite(text)
    except (ValueError, RecursionError) as err:
        raise SpeconeError(f"metrics file {rel}: not valid JSON: {err}") from err
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise SpeconeError(f"metrics file {rel}: not a metrics document")
    version = data.get("schema_version")
    if isinstance(version, bool) or version != SCHEMA_VERSION:
        raise SpeconeError(f"metrics file {rel}: schema_version {version!r} is not supported")
    for index, entry in enumerate(data["entries"]):
        problem = _bad_entry(entry)
        if problem is not None:
            raise SpeconeError(f"metrics file {rel}: entry {index + 1} {problem}")
    return data


def _bad_entry(entry: object) -> str | None:
    """Checks one stored metrics entry (CLI-HARDENING-AC02, CLI-HARDENING-AC03).

    Args:
        entry: The stored entry.

    Returns:
        What is wrong with it; None when it is valid.
    """
    if not isinstance(entry, dict):
        return "is not an object"
    step = entry.get("step")
    if step is not None and not isinstance(step, str):
        return "has a step that is not text"
    if entry.get("kind") == "tokens":
        value = entry.get("value")
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_STAT:
            return "is a tokens entry without a whole-number value of 0 or more within range"
        agents = entry.get("agents")
        if agents is not None and (
            isinstance(agents, bool) or not isinstance(agents, int) or not 0 <= agents <= MAX_STAT
        ):
            return "is a tokens entry whose agents is not a whole number of 0 or more within range"
    return None


def add_entry(
    project: Project,
    spec_id: str,
    kind: str,
    value: str | int,
    step: str | None,
    agents: int | None = None,
    *,
    wait: bool = True,
) -> dict[str, Any]:
    """Appends one entry to a metrics file (AC01).

    Args:
        project: The project.
        spec_id: The spec ID.
        kind: `question`, `spec_finding`, `tokens` or `fill_refused`.
        value: The text, or the token count.
        step: The workflow step, or None.
        agents: The agent runs of a tokens entry, or None (METRICS-BASELINE-AC01).
        wait: False: refuse instead of waiting for a busy lock (METRICS-SINCE-AC04).

    Returns:
        The written document.
    """
    path = metrics_path(project, spec_id)
    if isinstance(value, str):
        value = str(mask_secret_values(value))  # as state notes are (FIX-BATCH-FOUR Constraints)
    entry: dict[str, Any] = {"kind": kind, "value": value, "step": step, "at": now_iso()}
    if kind == "tokens":
        entry["agents"] = agents
    load_metrics(project, spec_id)  # a damaged file is refused before the lock file is made
    with locked(local_file(project, f"{spec_id}.metrics.json"), wait=wait):
        doc = load_metrics(project, spec_id)
        doc["entries"].append(entry)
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


def tokens_by_step(entries: Sequence[dict[str, Any]]) -> dict[str, int] | None:
    """Sums the tokens per step (METRICS-BASELINE-AC02).

    Args:
        entries: The metrics entries.

    Returns:
        Step to summed tokens, `unknown` for entries without a step; None
        when there is no tokens entry.
    """
    totals: dict[str, int] = {}
    for entry in entries:
        if entry.get("kind") == "tokens":
            step = entry.get("step") or "unknown"
            totals[step] = totals.get(step, 0) + entry["value"]
    return totals or None


def agent_runs(entries: Sequence[dict[str, Any]]) -> int | None:
    """Sums `agents` over the tokens entries (METRICS-BASELINE-AC02).

    Args:
        entries: The metrics entries.

    Returns:
        The sum; None when there is no tokens entry or one has no `agents`.
    """
    counts = [e.get("agents") for e in entries if e.get("kind") == "tokens"]
    if not counts or any(count is None for count in counts):
        return None
    return sum(cast(list[int], counts))


def build_seconds(history: Sequence[dict[str, Any]]) -> float | None:
    """Times the build from the last move into `approved` to the last move (METRICS-BASELINE-AC02).

    Args:
        history: The state history.

    Returns:
        The seconds; None when the spec was never approved or a time cannot
        be parsed.
    """
    approved = [h for h in history if h.get("to") == "approved"]
    if not approved:
        return None
    start = parse_time(approved[-1].get("at"))
    end = parse_time(history[-1].get("at"))
    if start is None or end is None:
        return None
    return (end - start).total_seconds()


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
    by_status = {status: 0 for status in STATUSES}
    # WAIVE-ONE-AC02: waivers counted by reason type, each 0 when there are none;
    # an old waiver stored without a type counts as `untyped`.
    waived_by_type = {kind: 0 for kind in (*WAIVER_TYPES, "untyped")}
    for finding in findings:
        by_severity[finding["severity"]] += 1
        by_status[finding["status"]] += 1
        kind = (finding.get("waiver") or {}).get("type") if finding["status"] == "waived" else None
        if finding["status"] == "waived":
            waived_by_type[kind if kind in WAIVER_TYPES else "untyped"] += 1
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
        "findings": {
            "by_severity": by_severity,
            "by_lens": by_lens,
            "by_status": by_status,
            "waived_by_type": waived_by_type,
        },
        "rework_loops": sum(1 for h in history if h.get("rework") is True),
        "forced_moves": sum(1 for h in history if h.get("forced") is True),
        "seconds_per_state": seconds_per_state(history),
        "acs": len(ac_ids),
        "tested_acs": tested,
        "ac_coverage": round(tested / len(ac_ids), 4) if ac_ids else None,
        "lane": state.get("lane"),
        "tokens_by_step": tokens_by_step(entries),
        "agent_runs": agent_runs(entries),
        "build_seconds": build_seconds(history),
        "verify_rounds_total": len(failed_verify_stays(state)),
    }


def review_text(summary: dict[str, Any]) -> str:
    """Builds the exact Review line of `pr.md` and the change note (PR-TEXT-FROM-METRICS-AC01).

    Args:
        summary: A metrics summary (`summarize`).

    Returns:
        `Review: no findings.`, or the counts by severity, by lens (above 0,
        sorted by code point) and by status, every severity and status shown;
        with waived findings, then their count by reason type (WAIVE-ONE-AC02).
    """
    findings = summary["findings"]
    severity, lens, status = (findings[key] for key in ("by_severity", "by_lens", "by_status"))
    total = sum(severity.values())
    if not total:
        return "Review: no findings."
    word = "finding" if total == 1 else "findings"
    by_severity = ", ".join(f"{name} {severity[name]}" for name in SEVERITIES)
    by_lens = ", ".join(f"{name} {count}" for name, count in sorted(lens.items()) if count > 0)
    by_status = ", ".join(f"{name} {status.get(name, 0)}" for name in STATUSES)
    line = f"Review: {total} {word}; by severity: {by_severity}; by lens: {by_lens}; {by_status}."
    if status.get("waived", 0) > 0:
        kinds = findings.get("waived_by_type") or {}
        parts = [f"{k} {kinds.get(k, 0)}" for k in WAIVER_TYPES]
        if kinds.get("untyped", 0) > 0:
            parts.append(f"untyped {kinds['untyped']}")
        line += " Waived: " + ", ".join(parts) + "."
    return line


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


def _stat(values: Sequence[float | None]) -> dict[str, float | None]:
    """Gives the median, minimum and maximum of the values that are set.

    Args:
        values: The values; None means no value.

    Returns:
        `{median, min, max}`; each None when no value is set.
    """
    known = [v for v in values if v is not None]
    if not known:
        return {"median": None, "min": None, "max": None}
    return {"median": statistics.median(known), "min": min(known), "max": max(known)}


MAX_STAT = 10**15
"""The largest stored statistic or tokens value accepted; bigger numbers are bad data."""

STAT_FIELDS = ("tokens", "agent_runs", "build_seconds", "verify_rounds_total")


def _waived(summary: dict[str, Any]) -> Any:
    """Reads `findings.by_status.waived` of a stored summary.

    Args:
        summary: The stored summary.

    Returns:
        The value; None when a level is missing or not an object.
    """
    findings = summary.get("findings")
    by_status = findings.get("by_status") if isinstance(findings, dict) else None
    return by_status.get("waived") if isinstance(by_status, dict) else None


def _bad_stat(summary: dict[str, Any]) -> str | None:
    """Finds a statistic of a stored summary that is not a finite number or null.

    Args:
        summary: The stored summary.

    Returns:
        The first bad field name; None when every statistic is valid.
    """
    values = {name: summary.get(name) for name in STAT_FIELDS}
    values["findings.by_status.waived"] = _waived(summary)
    for name, value in values.items():
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return name
        if isinstance(value, int):
            if value < 0 or value > MAX_STAT:
                return name
        elif not math.isfinite(value) or not 0 <= value <= MAX_STAT:
            return name
    return None


def _lane_stats(summaries: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Builds one lane of `specone.metrics-summary/1` (METRICS-BASELINE-AC03).

    Args:
        summaries: The stored summaries of the lane's `done` specs.

    Returns:
        The counts and `{median, min, max}` per statistic.
    """
    return {
        "specs": len(summaries),
        "with_tokens": sum(1 for s in summaries if s.get("tokens") is not None),
        "tokens": _stat([s.get("tokens") for s in summaries]),
        "agent_runs": _stat([s.get("agent_runs") for s in summaries]),
        "build_seconds": _stat([s.get("build_seconds") for s in summaries]),
        "verify_rounds_total": _stat([s.get("verify_rounds_total") for s in summaries]),
        "findings": {"by_status": {"waived": _stat([_waived(s) for s in summaries])}},
    }


SEVERITY_NAMES = ("blocker", "major", "minor", "nit")


def resolve_since(project: Project, ref: str) -> tuple[str, str]:
    """Resolves `--since <ref>` to a commit (METRICS-SINCE-AC03).

    Args:
        project: The project.
        ref: The ref as given (never empty, never starting with `-`).

    Returns:
        The full commit ID and the project folder's path from the
        repository top (`""` or ending in `/`).

    Raises:
        SpeconeError: When git is not installed, the project is not in a git
            work tree, or git cannot resolve the ref to a commit.
    """
    root = project.root
    if git(root, "--version") is None:
        raise SpeconeError(f"--since {ref}: git is not installed")
    if git_text(root, "rev-parse", "--is-inside-work-tree") != "true":
        raise SpeconeError(f"--since {ref}: the project is not in a git work tree")
    commit = git_text(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if commit is None:
        raise SpeconeError(f"--since {ref}: git cannot resolve it to a commit")
    return commit, git_text(root, "rev-parse", "--show-prefix") or ""


def _done_moves(history: object) -> int:
    """Counts the moves into `done` of a state history (METRICS-SINCE-AC01)."""
    if not isinstance(history, list):
        return 0
    return sum(1 for h in history if isinstance(h, dict) and h.get("to") == "done")


def _done_moves_at(project: Project, spec: Spec, commit: str, prefix: str) -> int:
    """Counts the moves into `done` in the copy of a spec's state file at a commit.

    Args:
        project: The project.
        spec: The spec.
        commit: The commit ID.
        prefix: The project folder's path from the repository top.

    Returns:
        The count; 0 when the copy is missing or cannot be read (METRICS-SINCE-AC01).
    """
    rel = state_path(project, str(spec.id), spec=spec).relative_to(project.root).as_posix()
    out = git(project.root, "show", f"{commit}:{prefix}{rel}")
    if out is None or len(out) > MAX_TEXT_BYTES:
        return 0
    try:
        data = loads_finite(out.decode("utf-8"))
    except (ValueError, RecursionError):  # UnicodeDecodeError is a ValueError
        return 0
    return _done_moves(data.get("history")) if isinstance(data, dict) else 0


def _whole(value: object) -> bool:
    """Tells whether a stored value is a whole number from 0 to 10^15 (METRICS-SINCE-AC02)."""
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_STAT


def _since_values(summary: dict[str, Any]) -> dict[str, Any]:
    """Reads the batch measures of a stored summary (METRICS-SINCE-AC02).

    Args:
        summary: The stored summary.

    Returns:
        Measure name to its value; None when the summary has none.

    Raises:
        SpeconeError: When a value is not a whole number from 0 to 10^15, or
            `findings.by_severity` is not an object; the message names the field.
    """
    values: dict[str, Any] = {
        "verify_rounds": ("verify_rounds_total", summary.get("verify_rounds_total")),
        "questions": ("questions", summary.get("questions")),
        "spec_findings": ("spec_findings", summary.get("spec_findings")),
    }
    findings = summary.get("findings")
    if isinstance(findings, dict) and "by_severity" in findings:
        by_severity = findings["by_severity"]
        if not isinstance(by_severity, dict):
            raise SpeconeError("summary field findings.by_severity is not an object")
        for name in SEVERITY_NAMES:
            values[name] = (f"findings.by_severity.{name}", by_severity.get(name))
    for field, value in values.values():
        if value is not None and not _whole(value):
            raise SpeconeError(
                f"summary field {field} is not a whole number from 0 to 10^15, or null"
            )
    return {name: value for name, (_field, value) in values.items()}


def _median_total(values: Sequence[int | None]) -> dict[str, Any]:
    """Gives `{median, total}` over the values that are set (METRICS-SINCE-AC02)."""
    known = [v for v in values if v is not None]
    return {"median": statistics.median(known) if known else None, "total": sum(known)}


def _since_data(
    ref: str, commit: str, picked: Sequence[tuple[str, dict[str, Any], int, bool]]
) -> dict[str, Any]:
    """Builds the `since` field (METRICS-SINCE-AC01, AC02).

    Args:
        ref: The ref as given.
        commit: Its full commit ID.
        picked: Per picked spec with a summary: the ID, its batch measures,
            its review rounds and whether it has a `fill_refused` entry.

    Returns:
        The `since` object.
    """
    rows = sorted(picked, key=lambda row: row[0])
    return {
        "ref": ref,
        "commit": commit,
        "specs": [row[0] for row in rows],
        "verify_rounds": _median_total([row[1]["verify_rounds"] for row in rows]),
        "review_rounds": _median_total([row[2] for row in rows]),
        "questions": _median_total([row[1]["questions"] for row in rows]),
        "spec_findings": _median_total([row[1]["spec_findings"] for row in rows]),
        "findings_by_severity": {
            name: _median_total([row[1].get(name) for row in rows]) for name in SEVERITY_NAMES
        },
        "fill_refused_specs": sum(1 for row in rows if row[3]),
    }


def _since_line(since: dict[str, Any]) -> str:
    """The text line of the `since` field (METRICS-SINCE-AC02)."""
    verify, review = since["verify_rounds"], since["review_rounds"]
    findings = " ".join(
        f"{name} {since['findings_by_severity'][name]['total']}" for name in SEVERITY_NAMES
    )
    return (
        f"since {since['ref']}: {len(since['specs'])} specs, verify rounds median "
        f"{verify['median']} total {verify['total']}, review rounds median {review['median']} "
        f"total {review['total']}, findings {findings}, fill refused {since['fill_refused_specs']}"
    )


FLAKY_PHASES = ("green", "verify")


def _flaky_runs(spec_runs: Sequence[tuple[str, Sequence[dict[str, Any]]]]) -> list[dict[str, Any]]:
    """Lists the commands that failed and then passed at one commit (AGENT-LOOP-AC03).

    Only `green` and `verify` runs count that are not `dirty: true` and not
    `proven_by` copies; a failed one must not have timed out. The counted
    runs of all summarized specs are ordered by `started_at` (each spec's own
    order breaks ties and places runs without one); a failed run followed by
    a passing run of the same command, commit and `cwd`, in any summarized
    spec, makes that command and commit flaky.

    Args:
        spec_runs: Per summarized spec: its ID and its runs, oldest first.

    Returns:
        One `{command, commit, specs, failed, passed}` per flaky command and
        commit, sorted by commit then command; `specs` holds the sorted IDs
        of the specs whose runs form such a pair, `failed` and `passed` count
        the failed and the passing counted runs of that command and commit in
        every summarized spec.
    """
    counted: list[tuple[str, dict[str, Any]]] = [
        (spec_id, run)
        for spec_id, runs in spec_runs
        for run in runs
        if run.get("phase") in FLAKY_PHASES
        and run.get("dirty") is not True
        and "proven_by" not in run
        and isinstance(run.get("command"), str)
        and isinstance(run.get("commit"), str)
    ]
    counted.sort(key=lambda row: s if isinstance(s := row[1].get("started_at"), str) else "")
    counts: dict[tuple[str, str], list[int]] = {}
    flaky: dict[tuple[str, str], set[str]] = {}
    failed_at: dict[tuple[str, str, object], set[str]] = {}
    for spec_id, run in counted:
        key = (run["command"], run["commit"])
        where = (*key, run.get("cwd"))
        if run.get("matched") is True:
            counts.setdefault(key, [0, 0])[1] += 1
            if where in failed_at:
                flaky.setdefault(key, set()).update(failed_at[where], {spec_id})
        elif run.get("matched") is False and run.get("timed_out") is False:
            counts.setdefault(key, [0, 0])[0] += 1
            failed_at.setdefault(where, set()).add(spec_id)
    return [
        {
            "command": command,
            "commit": commit,
            "specs": sorted(flaky[(command, commit)]),
            "failed": counts[(command, commit)][0],
            "passed": counts[(command, commit)][1],
        }
        for commit, command in sorted((commit, command) for command, commit in flaky)
    ]


def project_summary(project: Project, since: str | None = None) -> Result:
    """Summarizes the `done` specs per lane; writes nothing (METRICS-BASELINE-AC03).

    Args:
        project: The project.
        since: A git ref: only the specs finished since it count, and the
            result gains `since` (METRICS-SINCE); None: every `done` spec.

    Returns:
        The `specone.metrics-summary/1` result; exit code 1 when a spec's
        state or metrics file cannot be read.

    Raises:
        SpeconeError: When `since` cannot be resolved (METRICS-SINCE-AC03).
    """
    commit, prefix = resolve_since(project, since) if since is not None else ("", "")
    picked: list[tuple[str, dict[str, Any], int, bool]] = []
    spec_runs: list[tuple[str, list[dict[str, Any]]]] = []
    specs, _failures = load_specs(project)
    lanes: dict[str, list[dict[str, Any]]] = {"quick": [], "full": []}
    missing: list[str] = []
    unreadable: list[dict[str, str]] = []
    for spec in specs:
        if spec.id is None:
            continue
        try:
            state = load_state(project, spec.id, spec=spec)
            if state["state"] != "done":
                continue
            if since is not None and _done_moves(state["history"]) <= _done_moves_at(
                project, spec, commit, prefix
            ):
                continue  # not finished since the ref (METRICS-SINCE-AC01)
            doc = load_metrics(project, spec.id)
            summary = doc.get("summary")
            rel = relative(metrics_path(project, spec.id), project.root)
            if summary is not None and not isinstance(summary, dict):
                raise SpeconeError(f"metrics file {rel}: summary field is not an object")
            bad = _bad_stat(summary) if isinstance(summary, dict) else None
            if bad is not None:
                raise SpeconeError(
                    f"metrics file {rel}: summary field {bad} is not a number of 0 or more "
                    "within range, or null"
                )
            if since is not None and isinstance(summary, dict):
                try:
                    values = _since_values(summary)
                except SpeconeError as err:
                    raise SpeconeError(f"metrics file {rel}: {err}") from err
                history = state["history"]
                reviews = sum(
                    1
                    for h in history
                    if isinstance(h, dict)
                    and h.get("from") == "implementing"
                    and h.get("to") == "reviewing"
                )
                refused = any(e.get("kind") == FILL_REFUSED for e in doc["entries"])
                picked.append((spec.id, values, reviews, refused))
        except SpeconeError as err:
            unreadable.append({"id": spec.id, "message": str(err)})
            continue
        spec_runs.append((spec.id, state["runs"]))
        if isinstance(summary, dict):
            lanes[state["lane"]].append(summary)
        else:
            missing.append(spec.id)
    stats = {name: _lane_stats(items) for name, items in lanes.items()}
    since_data = _since_data(since, commit, picked) if since is not None else None
    data = {
        "lanes": stats,
        "missing_summary": sorted(missing),
        "unreadable": sorted(unreadable, key=lambda item: item["id"]),
        "since": since_data,
        "flaky_runs": _flaky_runs(spec_runs),
    }
    lines = []
    for name, lane in stats.items():
        tokens = lane["tokens"]["median"]
        rounds = lane["verify_rounds_total"]["median"]
        lines.append(
            f"{name}: {lane['specs']} specs, {lane['with_tokens']} with tokens, "
            f"median tokens {tokens}, median verify rounds {rounds}"
        )
    if since_data is not None:
        lines.append(_since_line(since_data))
    if data["flaky_runs"]:
        lines.append(f"flaky: {len(data['flaky_runs'])} commands")
    return Result(SUMMARY_SCHEMA, data, 1 if unreadable else 0, "\n".join(lines))


def register(subparsers: Subparsers) -> None:
    """Registers `specone metrics add|record|summary`.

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
    add.add_argument(
        "--agents", default=None, help="agent runs of the step (with --tokens; 0 or more)"
    )
    record = actions.add_parser(
        "record", parents=[global_flags()], help="compute and store the summary"
    )
    record.add_argument("id", metavar="ID", help="spec ID or folder name")
    summary = actions.add_parser(
        "summary", parents=[global_flags()], help="medians per lane across done specs"
    )
    summary.add_argument(
        "--since",
        metavar="REF",
        default=None,
        help="only specs finished since this git ref (a tag, branch or commit)",
    )
    parser.set_defaults(run=run)


def _within_limit(flag: str, digits: str) -> int:
    """The whole number of a flag, refused above `MAX_STAT` (FIX-BATCH-FOUR-AC02)."""
    trimmed = digits.lstrip("0") or "0"
    if len(trimmed) > len(str(MAX_STAT)) or int(trimmed) > MAX_STAT:
        raise UsageError(f"{flag} must be at most 10^15")
    return int(trimmed)


def _entry_args(args: argparse.Namespace) -> tuple[str, str | int, int | None]:
    """Checks the `metrics add` flags.

    Args:
        args: The parsed arguments.

    Returns:
        The kind, the value and the agent runs (None when not given).

    Raises:
        UsageError: For empty text, a bad `--tokens`, or a bad or misplaced
            `--agents` (METRICS-BASELINE-AC01).
    """
    if args.agents is not None:
        if args.tokens is None:
            raise UsageError("--agents needs --tokens")
        if not re.fullmatch(r"\d+", args.agents):
            raise UsageError("--agents must be a whole number of 0 or more")
    if args.tokens is not None:
        if not re.fullmatch(r"\d+", args.tokens):
            raise UsageError("--tokens must be a whole number of 0 or more")
        agents = _within_limit("--agents", args.agents) if args.agents is not None else None
        return "tokens", _within_limit("--tokens", args.tokens), agents
    kind, value = (
        ("question", args.question)
        if args.question is not None
        else ("spec_finding", args.spec_finding)
    )
    if not str(value).strip():
        flag = "--question" if kind == "question" else "--spec-finding"
        raise UsageError(f"{flag} must not be empty")
    return kind, cast(str, value), None


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone metrics add|record|summary`.

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.metrics/1` result, or `specone.metrics-summary/1` for
        `summary`.
    """
    if args.metrics_action == "summary":
        since = args.since
        if since is not None and (not since or since.startswith("-")):
            raise UsageError("--since needs a git ref that is not empty and does not start with -")
        return project_summary(project, since)
    if args.metrics_action == "add":
        kind, value, agents = _entry_args(args)
        spec = find_spec(project, args.id)
        spec_id = cast(str, spec.id)
        doc = add_entry(project, spec_id, kind, value, args.step, agents)
        text = f"{spec_id}: added {kind} ({len(doc['entries'])} entries)"
    else:
        spec = find_spec(project, args.id)
        spec_id = cast(str, spec.id)
        path = metrics_path(project, spec_id)
        load_metrics(project, spec_id)  # a damaged file is refused before the lock file is made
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
    if args.metrics_action == "record":  # computed, never stored (PR-TEXT-FROM-METRICS-AC01)
        data["review_text"] = review_text(doc["summary"])
    return Result(SCHEMA, data, 0, text)
