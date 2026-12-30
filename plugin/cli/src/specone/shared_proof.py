"""One clean verify run at a commit counts for every spec with the same command (VERIFY-ONCE).

Reads every `specs_dir/*/state.json` of the project once and answers: which
other spec has a clean passing source run of a command in a folder at a
commit, and whether any spec has a failed green or verify run of it there.
A state file that cannot be read refuses reuse, as it may hide a failed run.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from specone.command import SpeconeError
from specone.project import Project, app_for
from specone.secrets import is_regular_file
from specone.spec import Spec, relative
from specone.state import STATE_FILE, StateData, find_spec, load_state


COPIED = (
    "command",
    "command_sha256",
    "cwd",
    "exit_code",
    "timed_out",
    "commit",
    "duration_s",
    "started_at",
    "output_tail",
    "collection_error",
    "ignored_loaders",
)


@dataclass
class AllRuns:
    "."







    runs: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    unreadable: str | None = None




_CACHE: dict[str, tuple[tuple[Any, ...], AllRuns]] = {}


def _fingerprint(folders: list[Path]) -> tuple[Any, ...]:
    "."
    marks: list[Any] = []
    for folder in folders:
        try:
            st = os.lstat(folder / STATE_FILE)
            mark: Any = (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_mode)
        except OSError:
            mark = None
        marks.append((folder.name, folder.is_symlink(), mark))
    return tuple(marks)


def all_runs(project: Project) -> AllRuns:
    "."












    try:
        folders = sorted(p for p in project.specs_dir.iterdir() if p.is_dir())
    except OSError:

        return AllRuns(unreadable=relative(project.specs_dir, project.root))
    key = str(project.specs_dir.resolve())
    marks = _fingerprint(folders)
    kept = _CACHE.get(key)
    if kept is not None and kept[0] == marks:
        return AllRuns(list(kept[1].runs), kept[1].unreadable)
    found = _read_runs(project, folders)
    _CACHE[key] = (marks, AllRuns(list(found.runs), found.unreadable))
    return found


def _read_runs(project: Project, folders: list[Path]) -> AllRuns:
    "."
    found = AllRuns()
    for folder in folders:
        path = folder / STATE_FILE
        if not path.is_symlink() and not path.exists():
            continue
        rel = relative(path, project.root)
        if folder.is_symlink() or not is_regular_file(path):
            found.unreadable = found.unreadable or rel
            continue
        try:
            state = load_state(project, folder.name.upper(), path=path)
        except SpeconeError:
            found.unreadable = found.unreadable or rel
            continue
        spec_id = state.get("id")
        owner = spec_id if isinstance(spec_id, str) else folder.name.upper()
        found.runs.extend((owner, run) for run in state["runs"])
    return found


def is_failed(run: dict[str, Any]) -> bool:
    "."
    return run.get("phase") in ("green", "verify") and (
        run.get("matched") is not True or run.get("timed_out") is True
    )


def failed_by(
    runs: AllRuns, masked: str, digest: str, cwd: str, commit: str, raw: str | None = None
) -> str | None:
    "."
















    from specone.workflow import same_command

    for spec_id, run in runs.runs:
        if (
            is_failed(run)
            and run.get("commit") == commit
            and (
                same_command(run, masked, digest)
                or ("command_sha256" not in run and raw is not None and run.get("command") == raw)
            )
            and ("cwd" not in run or run.get("cwd") == cwd)
        ):
            return spec_id
    return None


def source_run(
    runs: AllRuns, spec_id: str, digest: str, cwd: str, head: str
) -> tuple[str, dict[str, Any]] | None:
    "."

















    found = [
        (other, run)
        for other, run in runs.runs
        if other != spec_id
        and run.get("phase") in ("green", "verify")
        and run.get("matched") is True
        and run.get("timed_out") is not True
        and run.get("dirty") is False
        and run.get("commit") == head
        and "proven_by" not in run
        and "scope" not in run
        and run.get("command_sha256") == digest
        and isinstance(run.get("cwd"), str)
        and run.get("cwd") == cwd
    ]
    if not found:
        return None
    newest = max(str(run.get("started_at")) for _other, run in found)
    return min(
        ((other, run) for other, run in found if str(run.get("started_at")) == newest),
        key=lambda item: item[0],
    )


def reused_record(
    source: dict[str, Any], proven_by: str, move_index: int, phase: str = "verify"
) -> dict[str, Any]:
    "."










    record: dict[str, Any] = {"phase": phase}
    record.update({key: source[key] for key in COPIED if key in source})
    record.setdefault("collection_error", False)
    record.update(matched=True, dirty=False, move_index=move_index, proven_by=proven_by)
    return record


def spoiled(runs: AllRuns, run: dict[str, Any]) -> str | None:
    "."









    command = f"{run.get('phase')} run of `{run.get('command')}`"
    if runs.unreadable is not None:
        return (
            f"the {command} proven by {run.get('proven_by')} does not count: "
            f"state file {runs.unreadable} cannot be read"
        )
    digest = run.get("command_sha256")
    cwd = run.get("cwd")
    commit = run.get("commit")
    if not isinstance(digest, str) or not isinstance(cwd, str) or not isinstance(commit, str):
        return f"the {command} proven by {run.get('proven_by')} does not count"
    failed = failed_by(runs, str(run.get("command")), digest, cwd, commit)
    if failed is None:
        return None
    return (
        f"the {command} proven by {run.get('proven_by')} does not count: "
        f"{failed} has a failed run of it at commit {commit[:12]}"
    )




REBUILD = "amend without --source to rebuild"


def _full_commands(project: Project, spec: Spec) -> tuple[list[str], str]:
    "."








    from specone.workflow import app_check, command_sha256

    app = app_for(project, spec)
    test = app.get("test") if app else None
    commands = [c for c in (test, app_check(project, spec)) if isinstance(c, str) and c.strip()]
    path = app.get("path") if app else None
    cwd = project.root / path if isinstance(path, str) and path else project.root
    return [command_sha256(c) for c in commands], relative(cwd, project.root)


def amend_proof(
    project: Project, spec: Spec, source: str, *, amending: bool = False
) -> tuple[dict[str, Any] | None, str]:
    "."





















    from specone.workflow import implementing_start

    try:
        found = find_spec(project, source)
    except SpeconeError:
        return None, f"{source} is not a spec of this project"
    src = str(found.id)
    every = all_runs(project)
    if every.unreadable is not None:
        return None, f"state file {every.unreadable} cannot be read"
    state = load_state(project, src)
    itself = src == spec.id
    if itself and amending and not _self_amendable(state):
        where = state["state"] + (
            f" from {state.get('blocked_from')}" if state["state"] == "blocked" else ""
        )
        return None, f"{src} amends itself only from verifying (or blocked from it), not {where}"
    if state["state"] == "cancelled":
        return None, f"{src} is cancelled"
    digests, cwd = _full_commands(project, spec)
    start = implementing_start(state)
    if itself:
        start = max(start, _after_last_review(state, amending))
    runs = [r for r in state["runs"] if isinstance(r, dict)]
    for run in reversed(runs):
        if not (isinstance(run.get("move_index"), int) and run["move_index"] >= start):
            continue
        if _counts(every, run, digests, cwd) or (
            itself and _copy_counts(project, every, run, digests, cwd)
        ):
            return run, ""
    return None, (
        f"{src} ({state['state']}) has no proof run: no clean passing green or verify run of "
        f"the app's test or check in `{cwd}` since it last entered implementing, with no "
        "failed run of it at its commit"
    )


def _counts(every: AllRuns, run: dict[str, Any], digests: list[str], cwd: str) -> bool:
    "."
    digest = run.get("command_sha256")
    commit = run.get("commit")
    return (
        run.get("phase") in ("green", "verify")
        and run.get("matched") is True
        and run.get("timed_out") is not True
        and run.get("dirty") is False
        and "proven_by" not in run
        and "scope" not in run
        and digest in digests
        and run.get("cwd") == cwd
        and isinstance(commit, str)
        and failed_by(every, str(run.get("command")), str(digest), cwd, commit) is None
    )


def _copy_counts(
    project: Project, every: AllRuns, run: dict[str, Any], digests: list[str], cwd: str
) -> bool:
    "."





    from specone.workflow import implementing_start

    source = run.get("proven_by")
    if not isinstance(source, str) or run.get("phase") != "verify":
        return False
    plain = {key: value for key, value in run.items() if key != "proven_by"}
    if not _counts(every, plain, digests, cwd):
        return False
    try:
        state = load_state(project, str(find_spec(project, source).id))
    except SpeconeError:
        return False
    if state["state"] == "cancelled":
        return False
    start = implementing_start(state)
    return any(
        isinstance(other, dict)
        and isinstance(other.get("move_index"), int)
        and other["move_index"] >= start
        and all(other.get(key) == run.get(key) for key in COPIED if key in run)
        and _counts(every, other, digests, cwd)
        for other in state["runs"]
    )


def _self_amendable(state: StateData) -> bool:
    "."
    current = state["state"]
    return current == "verifying" or (
        current == "blocked" and state.get("blocked_from") == "verifying"
    )


def _after_last_review(state: StateData, amending: bool) -> int:
    "."




    moves = [
        i
        for i, item in enumerate(state.get("history", []))
        if isinstance(item, dict) and item.get("to") == "spec_review"
    ]
    if not amending:
        moves = moves[:-1]
    return moves[-1] + 1 if moves else 0


def amend_source(state: StateData) -> str | None:
    "."
    for item in reversed(state.get("history", [])):
        if isinstance(item, dict) and item.get("to") == "spec_review":
            value = item.get("amend_source")
            return value if isinstance(value, str) else None
    return None


def built_since_review(state: StateData) -> bool:
    "."
    for item in reversed(state.get("history", [])):
        if not isinstance(item, dict):
            continue
        if item.get("to") == "spec_review":
            return False
        if item.get("to") in ("planned", "implementing"):
            return True
    return False


def amend_path_source(state: StateData) -> str | None:
    "."





    for item in reversed(state.get("history", [])):
        if not isinstance(item, dict):
            continue
        if item.get("to") == "implementing":
            return None
        if item.get("from") == "approved" and item.get("to") == "verifying":
            value = item.get("amend_source")
            return value if isinstance(value, str) else None
    return None


def amend_move_refusal(project: Project, spec: Spec, state: StateData) -> str | None:
    "."




    source = amend_source(state)
    if source is None:
        return "the last amend named no source (`specone amend --source`); plan and build as usual"
    if built_since_review(state):
        return f"{spec.id} was in planned or implementing since the amend; build as usual"
    _run, why = amend_proof(project, spec, source)
    return why or None


def amend_mutate(project: Project, spec: Spec) -> Callable[[StateData], None]:
    "."





    from specone.workflow import append_run

    def mutate(state: StateData) -> None:
        source = amend_source(state)
        run, why = amend_proof(project, spec, source or "")
        if source is None or run is None:
            raise SpeconeError(why or "no amend source")
        state["history"][-1]["amend_source"] = source
        append_run(state, reused_record(run, source, len(state["history"]), "green"))

    return mutate
