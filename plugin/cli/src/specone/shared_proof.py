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

# The fields a reused run copies from its source (VERIFY-ONCE-AC01).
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
    """The runs of every spec in the project.

    Attributes:
        runs: `(spec ID, run)` pairs, in spec folder order.
        unreadable: The root-relative path of the first state file (or the
            specs folder) that cannot be read, or None.
    """

    runs: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    unreadable: str | None = None


# The last answer of `all_runs` per specs folder, with the state files'
# fingerprint it was read from (v0.32 speed audit: `next` asks once per spec).
_CACHE: dict[str, tuple[tuple[Any, ...], AllRuns]] = {}


def _fingerprint(folders: list[Path]) -> tuple[Any, ...]:
    """Each folder's link flag and its state file's identity, size and times."""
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
    """Reads the runs of every `specs_dir/*/state.json` (VERIFY-ONCE-AC02).

    The answer is kept for the process and read again only when a state file
    or a spec folder changes.

    Args:
        project: The project.

    Returns:
        The runs; `unreadable` names a state file that is a symlink, a
        special file, or cannot be read or parsed, or the specs folder when
        it cannot be listed.
    """
    try:
        folders = sorted(p for p in project.specs_dir.iterdir() if p.is_dir())
    except OSError:
        # The folder cannot be listed: it may hide a failed run (VERIFY-ONCE-AC03).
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
    """Reads the runs of the state files in `folders` (see `all_runs`)."""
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
    """Tells whether a run is a failed green or verify run (red runs never count)."""
    return run.get("phase") in ("green", "verify") and (
        run.get("matched") is not True or run.get("timed_out") is True
    )


def failed_by(
    runs: AllRuns, masked: str, digest: str, cwd: str, commit: str, raw: str | None = None
) -> str | None:
    """Names a spec with a failed run of a command in a folder at a commit (VERIFY-ONCE-AC02).

    A run without `command_sha256` matches by masked text (RUN-HASH-AC03);
    one without `cwd` matches any folder.

    Args:
        runs: Every spec's runs.
        masked: The command's masked text.
        digest: The command's `command_sha256`.
        cwd: The root-relative folder.
        commit: The commit.
        raw: The command as typed; a run without a hash that holds it (an
            older CLI that masked less) matches too, so reuse is refused.

    Returns:
        The first such spec's ID, or None.
    """
    from specone.workflow import same_command  # workflow imports this module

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
    """Finds another spec's clean passing run of a command at HEAD (VERIFY-ONCE-AC01).

    A source is a `green` or `verify` run with `matched` true, `dirty`
    false, `commit` HEAD, the same `command_sha256` and `cwd`, and no
    `proven_by` (proof never chains) or `scope` (a spec-scoped run covers
    only its own spec's tests, GREEN-ONCE-AC02).

    Args:
        runs: Every spec's runs.
        spec_id: The spec that wants to reuse a run; its own runs never count.
        digest: The command's `command_sha256`.
        cwd: The root-relative folder.
        head: The HEAD commit.

    Returns:
        `(spec ID, run)` of the newest source by `started_at`, ties broken by
        spec ID; or None.
    """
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
    """Builds the `proven_by` run that copies a source run (VERIFY-ONCE-AC01, GREEN-ONCE-AC01).

    Args:
        source: The source run.
        proven_by: The source run's spec ID.
        move_index: This spec's current `move_index`.
        phase: The phase of the recorded run, `verify` or `green`.

    Returns:
        The run record.
    """
    record: dict[str, Any] = {"phase": phase}
    record.update({key: source[key] for key in COPIED if key in source})
    record.setdefault("collection_error", False)
    record.update(matched=True, dirty=False, move_index=move_index, proven_by=proven_by)
    return record


def spoiled(runs: AllRuns, run: dict[str, Any]) -> str | None:
    """Tells why a `proven_by` run no longer counts (VERIFY-ONCE-AC03).

    Args:
        runs: Every spec's runs.
        run: A `proven_by` verify or green run (GREEN-ONCE-AC03).

    Returns:
        A short reason naming the spec with a failed run of it at its commit,
        or the state file that cannot be read; None when the run counts.
    """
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


# --- the amend path (AMEND-PROOF) --------------------------------------------

REBUILD = "amend without --source to rebuild"


def _full_commands(project: Project, spec: Spec) -> tuple[list[str], str]:
    """Returns the `command_sha256` of the app's `test` and `check` and the app folder.

    Args:
        project: The project.
        spec: The amended spec (X); its app decides the commands and folder.

    Returns:
        The hashes (empty when the app sets neither) and the root-relative folder.
    """
    from specone.workflow import app_check, command_sha256  # workflow imports this module

    app = app_for(project, spec)
    test = app.get("test") if app else None
    commands = [c for c in (test, app_check(project, spec)) if isinstance(c, str) and c.strip()]
    path = app.get("path") if app else None
    cwd = project.root / path if isinstance(path, str) and path else project.root
    return [command_sha256(c) for c in commands], relative(cwd, project.root)


def amend_proof(project: Project, spec: Spec, source: str) -> tuple[dict[str, Any] | None, str]:
    """Finds the run of SRC that proves X's amended ACs (AMEND-PROOF-AC01, Glossary proof rule).

    SRC is another spec of the project, not `cancelled`; every state file
    is readable; the run is SRC's newest `green` or `verify` run since SRC
    last entered `implementing` that passed with a clean tree, has no
    `proven_by` or `scope`, ran X's app `test` or `check` in X's app folder,
    and has no failed run of that command and folder at its commit in any spec.

    Args:
        project: The project.
        spec: The amended spec (X).
        source: SRC's ID or folder name.

    Returns:
        `(run, "")`, or `(None, why)` naming the missing part.
    """
    from specone.workflow import implementing_start  # workflow imports this module

    try:
        found = find_spec(project, source)
    except SpeconeError:
        return None, f"{source} is not a spec of this project"
    src = str(found.id)
    if src == spec.id:
        return None, f"{src} is the amended spec itself"
    every = all_runs(project)
    if every.unreadable is not None:
        return None, f"state file {every.unreadable} cannot be read"
    state = load_state(project, src)
    if state["state"] == "cancelled":
        return None, f"{src} is cancelled"
    digests, cwd = _full_commands(project, spec)
    start = implementing_start(state)
    runs = [r for r in state["runs"] if isinstance(r, dict)]
    for run in reversed(runs):
        digest = run.get("command_sha256")
        commit = run.get("commit")
        if (
            run.get("phase") in ("green", "verify")
            and isinstance(run.get("move_index"), int)
            and run["move_index"] >= start
            and run.get("matched") is True
            and run.get("timed_out") is not True
            and run.get("dirty") is False
            and "proven_by" not in run
            and "scope" not in run
            and digest in digests
            and run.get("cwd") == cwd
            and isinstance(commit, str)
            and failed_by(every, str(run.get("command")), str(digest), cwd, commit) is None
        ):
            return run, ""
    return None, (
        f"{src} ({state['state']}) has no proof run: no clean passing green or verify run of "
        f"the app's test or check in `{cwd}` since it last entered implementing, with no "
        "failed run of it at its commit"
    )


def amend_source(state: StateData) -> str | None:
    """Returns the `amend_source` of the spec's last move into `spec_review`, or None."""
    for item in reversed(state.get("history", [])):
        if isinstance(item, dict) and item.get("to") == "spec_review":
            value = item.get("amend_source")
            return value if isinstance(value, str) else None
    return None


def built_since_review(state: StateData) -> bool:
    """Tells whether the spec entered `planned` or `implementing` after its last `spec_review`."""
    for item in reversed(state.get("history", [])):
        if not isinstance(item, dict):
            continue
        if item.get("to") == "spec_review":
            return False
        if item.get("to") in ("planned", "implementing"):
            return True
    return False


def amend_path_source(state: StateData) -> str | None:
    """Names SRC while the spec is on the amend path past its move to verifying (AMEND-PROOF-AC04).

    Returns:
        SRC when the spec's last `approved -> verifying` move has `amend_source`
        and it has not entered `implementing` since; else None.
    """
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
    """Tells why `approved -> verifying` is not allowed (AMEND-PROOF-AC03).

    Returns:
        The missing part, or None when the move is allowed.
    """
    source = amend_source(state)
    if source is None:
        return "the last amend named no source (`specone amend --source`); plan and build as usual"
    if built_since_review(state):
        return f"{spec.id} was in planned or implementing since the amend; build as usual"
    _run, why = amend_proof(project, spec, source)
    return why or None


def amend_mutate(project: Project, spec: Spec) -> Callable[[StateData], None]:
    """Returns the change the `approved -> verifying` move writes (AMEND-PROOF-AC02, AC03).

    It marks the move with `amend_source` and appends one `green` run linked
    to SRC's proof. The guard checked the proof under the same lock; it is
    read again here, and a proof gone meanwhile aborts the write.
    """
    from specone.workflow import append_run  # workflow imports this module

    def mutate(state: StateData) -> None:
        source = amend_source(state)
        run, why = amend_proof(project, spec, source or "")
        if source is None or run is None:
            raise SpeconeError(why or "no amend source")
        state["history"][-1]["amend_source"] = source
        append_run(state, reused_record(run, source, len(state["history"]), "green"))

    return mutate
