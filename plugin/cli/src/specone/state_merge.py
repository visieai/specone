"""The git merge driver for `state.json` (STATE-MERGE).

`specone state merge %O %A %B %P` is run by git, never by the user. It joins
both sides' runs, takes a change made on one side only and keeps the state,
the history and the approval only when both sides agree. Anything it cannot
join safely becomes git's own line merge with conflict markers, exit 1.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from specone import secrets
from specone.command import Result
from specone.state import loads_finite, parse_time, write_text_atomic
from specone.workflow import trim_runs

SCHEMA = "specone.state-merge/1"
_MISSING = object()
_TIMED = ("last_review", "last_sync")  # both changed: the later `at` wins (AC02)


class _ConflictError(Exception):
    """One reason the driver cannot merge the files."""


def _key(value: object) -> str:
    """Canonical JSON, so equal runs and values compare equal (AC01)."""
    return json.dumps(value, sort_keys=True, allow_nan=False)


def _read(path: Path, side: str) -> dict[str, Any]:
    """Reads one side as a JSON object with list `runs` and `history` (AC03).

    Raises:
        _ConflictError: When the file is empty, unreadable or not such an object.
    """
    try:
        with open(path, "rb") as handle:
            raw = handle.read(secrets.MAX_TEXT_BYTES + 1)
    except OSError as err:
        raise _ConflictError(f"{side} file cannot be read ({err.strerror})") from err
    if len(raw) > secrets.MAX_TEXT_BYTES:
        raise _ConflictError(f"{side} file is too large")
    if not raw.strip():
        raise _ConflictError(f"{side} file is empty")
    try:
        data = loads_finite(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as err:
        raise _ConflictError(f"{side} file is not valid JSON") from err
    if not isinstance(data, dict):
        raise _ConflictError(f"{side} file is not a JSON object")
    for name in ("runs", "history"):
        if not isinstance(data.get(name), list):
            raise _ConflictError(f"{side} file: {name} is not a list")
    return data


def _history(base: list[Any], ours: list[Any], theirs: list[Any], spec: str) -> list[Any]:
    """Takes the history one side extended, or the same extension of both (AC02)."""
    for side, items in (("ours", ours), ("theirs", theirs)):
        if _key(items[: len(base)]) != _key(base):
            raise _ConflictError(f"{spec}: base history is not a prefix of {side}")
    if _key(ours) == _key(base) or _key(ours) == _key(theirs):
        return theirs
    if _key(theirs) == _key(base):
        return ours
    raise _ConflictError(f"both sides moved {spec} (history differs)")


def _runs(base: list[Any], ours: list[Any], theirs: list[Any], spec: str) -> list[Any]:
    """Joins the runs of both sides once each, in `started_at` order (AC01)."""
    in_base = {_key(r) for r in base}
    dropped = (in_base - {_key(r) for r in ours}) | (in_base - {_key(r) for r in theirs})
    ours_new = [r for r in ours if _key(r) not in in_base]
    theirs_new = [r for r in theirs if _key(r) not in in_base]
    if not theirs_new or not ours_new:
        side = ours if not theirs_new else theirs
        return [r for r in side if _key(r) not in dropped]
    seen: set[str] = set()
    joined: list[tuple[Any, Any]] = []
    for item in [*ours, *theirs]:  # ours first: a stable sort keeps it first on equal times
        key = _key(item)
        if key in seen or key in dropped:
            continue
        seen.add(key)
        at = parse_time(item.get("started_at")) if isinstance(item, dict) else None
        if at is None:
            raise _ConflictError(f"both sides added runs to {spec} and a run has no started_at")
        joined.append((at, item))
    joined.sort(key=lambda pair: pair[0])
    return [item for _at, item in joined]


def _later(name: str, ours: Any, theirs: Any, spec: str) -> Any:
    """Keeps the value with the later `at` time (AC02)."""
    times = [parse_time(v.get("at")) if isinstance(v, dict) else None for v in (ours, theirs)]
    if times[0] is None or times[1] is None or times[0] == times[1]:
        raise _ConflictError(f"both sides changed {name} of {spec} at the same or no time")
    return ours if times[0] > times[1] else theirs


def merge_states(
    base: dict[str, Any], ours: dict[str, Any], theirs: dict[str, Any]
) -> tuple[dict[str, Any] | None, list[str]]:
    """Merges three state records (STATE-MERGE-AC01 to AC03).

    Args:
        base: The common ancestor's record.
        ours: The current branch's record; its key order is kept.
        theirs: The merged-in branch's record.

    Returns:
        The merged record, or None, and the reasons it could not merge.
    """
    spec = str(ours.get("id"))
    for name in ("id", "schema_version"):
        if len({_key(s.get(name)) for s in (base, ours, theirs)}) > 1:
            return None, [f"{name} differs between the sides of {spec}"]
    reasons: list[str] = []
    values: dict[str, Any] = {}
    names = [*ours, *(k for k in theirs if k not in ours)]  # ours' order, then theirs' new keys
    # History first, so a different move is the first reason named (AC03).
    for name in sorted(names, key=lambda n: n != "history"):
        b, o, t = (s.get(name, _MISSING) for s in (base, ours, theirs))
        kb, ko, kt = (_key_or_none(v) for v in (b, o, t))
        try:
            if name == "history":
                value: Any = _history(b, o, t, spec)
            elif name == "runs":
                value = _runs(b, o, t, spec)
            elif ko in (kt, kb):  # same on both sides, or changed by theirs only
                value = t
            elif kt == kb:  # changed by ours only
                value = o
            elif name in _TIMED and o is not _MISSING and t is not _MISSING:
                value = _later(name, o, t, spec)
            else:
                raise _ConflictError(f"both sides changed {name} of {spec}")
        except _ConflictError as err:
            reasons.append(str(err))
            continue
        values[name] = value
    if reasons:
        return None, reasons
    merged = {name: values[name] for name in names if values[name] is not _MISSING}
    moves = merged["history"]
    last = "draft" if not moves else None  # a new or baseline-only spec is a draft
    if moves and isinstance(moves[-1], dict):
        last = moves[-1].get("to")
    if merged.get("state") != last:
        return None, [f"{spec}: state {merged.get('state')} is not its last move ({last})"]
    trim_runs(merged)
    return merged, []


def _key_or_none(value: Any) -> str | None:
    """`_key`, with None for a missing key."""
    return None if value is _MISSING else _key(value)


def _line_merge(ours: Path, base: Path, theirs: Path) -> None:
    """Writes git's line merge of the three files into ours, as `git merge-file` does."""
    program = secrets.find_program("git")
    if program is None:
        return  # ours keeps its content; exit 1 still marks the file conflicted
    argv = [program, "merge-file", "-L", "ours", "-L", "base", "-L", "theirs"]
    secrets.run_quietly([*argv, str(ours), str(base), str(theirs)], Path.cwd())


def run_merge(args: argparse.Namespace) -> Result:
    """Runs `specone state merge <base> <ours> <theirs> <path>` (STATE-MERGE-AC01 to AC03).

    Args:
        args: The parsed arguments (`base`, `ours`, `theirs`, `path`).

    Returns:
        The `specone.state-merge/1` result: exit 0 merged, 1 left in conflict.
    """
    base_path, ours_path, theirs_path = (Path(args.base), Path(args.ours), Path(args.theirs))
    merged: dict[str, Any] | None = None
    try:
        sides = [
            _read(p, s)
            for p, s in ((base_path, "base"), (ours_path, "ours"), (theirs_path, "theirs"))
        ]
        merged, reasons = merge_states(*sides)
    except _ConflictError as err:
        reasons = [str(err)]
    if merged is not None:
        text = json.dumps(merged, indent=2, allow_nan=False) + "\n"
        if len(text.encode("utf-8", "surrogateescape")) > secrets.MAX_TEXT_BYTES:
            reasons = [f"{args.path}: the merged file would be too large"]
        else:
            write_text_atomic(ours_path, text)
            return Result(SCHEMA, {"merged": True, "reasons": []}, 0, "")
    _line_merge(ours_path, base_path, theirs_path)
    print(f"state.json merge: {reasons[0]}", file=sys.stderr)
    return Result(SCHEMA, {"merged": False, "reasons": reasons}, 1, "")
