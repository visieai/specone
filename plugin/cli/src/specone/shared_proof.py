"""One clean verify run at a commit counts for every spec with the same command (VERIFY-ONCE).

Reads every `specs_dir/*/state.json` of the project once and answers: which
other spec has a clean passing source run of a command in a folder at a
commit, and whether any spec has a failed green or verify run of it there.
A state file that cannot be read refuses reuse, as it may hide a failed run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from specone.command import SpeconeError
from specone.project import Project
from specone.secrets import is_regular_file
from specone.spec import relative
from specone.state import STATE_FILE, load_state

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


def all_runs(project: Project) -> AllRuns:
    """Reads the runs of every `specs_dir/*/state.json` (VERIFY-ONCE-AC02).

    Args:
        project: The project.

    Returns:
        The runs; `unreadable` names a state file that is a symlink, a
        special file, or cannot be read or parsed, or the specs folder when
        it cannot be listed.
    """
    found = AllRuns()
    try:
        folders = sorted(p for p in project.specs_dir.iterdir() if p.is_dir())
    except OSError:
        # The folder cannot be listed: it may hide a failed run (VERIFY-ONCE-AC03).
        found.unreadable = relative(project.specs_dir, project.root)
        return found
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
