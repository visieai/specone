"""`specone branch <ID>`: move the work to the spec's build branch (CLI-WORKFLOW-AC09).

The name and the git command are decided here, not by a prompt (PROJECT_BRIEF
section 4): `fix/<id-lower>` when the spec is being fixed, else
`feat/<id-lower>`; an existing `feat/`, `fix/` or older `specone/` branch of
the spec is reused, so work in progress continues where it is.
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path, PurePosixPath
from typing import Any

from specone import secrets
from specone.claims import Claims
from specone.command import Result, SpeconeError, Subparsers, add_command
from specone.project import Project
from specone.secrets import COMMIT_RE, git, git_text
from specone.state import StateData, find_spec, load_state, update_state

SCHEMA = "specone.branch/1"
PREFIXES = ("feat", "fix", "specone")  # `specone/` is the name before v0.8.0


def register(subparsers: Subparsers) -> None:
    """Registers `specone branch`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "branch", "switch to the spec's build branch")
    parser.add_argument("id", metavar="ID", help="spec ID")
    parser.add_argument(
        "--dry-run", action="store_true", help="say what would happen; change nothing"
    )
    parser.set_defaults(run=run)


def spec_branches(spec_id: str) -> list[str]:
    """The branch names a spec's work may use, newest naming first.

    Args:
        spec_id: The spec ID.

    Returns:
        `feat/<id-lower>`, `fix/<id-lower>` and `specone/<id-lower>`.
    """
    return [f"{prefix}/{spec_id.lower()}" for prefix in PREFIXES]


def scope_re(spec_id: str) -> re.Pattern[str]:
    """A Conventional Commits subject with the spec ID as its scope (docs/spec-format.md).

    `<type>(<ID>): ` or `<type>(<ID>)!: `, case ignored; task commits
    (CLI-FINDINGS-AC05) and `map --fill`'s own commits (CLI-MAP-AC06) use it.
    """
    return re.compile(rf"^[a-z]+\({re.escape(spec_id)}\)!?: ", re.IGNORECASE)


def commit_files(root: Path, *args: str) -> list[tuple[bool, str, list[str]]] | None:
    """Lists commits with their subjects and changed files (`git log`).

    Shared by `findings scope` (CLI-FINDINGS-AC05) and `map --fill`'s own
    commits (CLI-MAP-AC06).

    Args:
        root: The project root.
        *args: The range and options after `git log`.

    Returns:
        (is a merge, subject, root-relative files) per commit, or None when
        git fails. With `--cc`, a merge lists only its own conflict fixes.
    """
    fmt = "--format=%x1e%P%x00%s"
    out = secrets.git(root, "log", "--no-renames", "--name-only", "-z", "--relative", fmt, *args)
    if out is None:
        return None
    found: list[tuple[bool, str, list[str]]] = []
    for record in os.fsdecode(out).split("\x1e")[1:]:
        parents, subject, *files = record.split("\0")
        if files:  # git puts a newline between the format and the first path
            files[0] = files[0].removeprefix("\n")
        names = [p for p in files if p]
        found.append((len(parents.split()) > 1, subject, names))
    return found


def _first_red_commit(runs: Any) -> str | None:
    """The commit of the first matched red run, or None (BRANCH-BASE Constraints)."""
    for run_record in runs if isinstance(runs, list) else []:
        if not isinstance(run_record, dict) or run_record.get("phase") != "red":
            continue
        if run_record.get("matched") is not True:
            continue
        commit = str(run_record.get("commit") or "")
        if COMMIT_RE.fullmatch(commit):
            return commit
    return None


def branch_start(project: Project, spec_id: str, tip: str = "HEAD") -> tuple[str, str] | None:
    """Finds the commit a spec's branch is measured from (BRANCH-BASE-AC02, AC03).

    Args:
        project: The project.
        spec_id: The spec ID.
        tip: The branch tip: the branch ref, or HEAD when it is checked out.

    Returns:
        `(commit, "branch_base")` while the recorded `branch_base` is valid
        (also an ancestor of, or equal to, the first matched red run's commit
        once there is one),
        else the merge base with main, then master, as
        `(commit, "merge_base:<name>")`; with `origin/<name>` as
        `(commit, "merge_base:origin/<name>")` when the local branch is
        strictly behind it (STALE-MAIN-AC01); None when there is neither.
    """
    merge_base: tuple[str, str] | None = None
    for name in ("main", "master"):
        commit = git_text(project.root, "merge-base", tip, f"refs/heads/{name}")
        if commit is not None:
            merge_base = commit, f"merge_base:{name}"
            remote = f"refs/remotes/origin/{name}"
            # STALE-MAIN-AC01: a local branch strictly behind origin's is stale.
            if git(
                project.root, "merge-base", "--is-ancestor", f"refs/heads/{name}", remote
            ) is not None and git_text(project.root, "rev-parse", f"refs/heads/{name}") != git_text(
                project.root, "rev-parse", remote
            ):
                behind = git_text(project.root, "merge-base", tip, remote)
                if behind is not None:
                    merge_base = behind, f"merge_base:origin/{name}"
            break
    try:
        state: StateData = load_state(project, spec_id)
    except SpeconeError:
        state = {}
    recorded = state.get("branch_base")
    red = _first_red_commit(state.get("runs"))
    if (
        isinstance(recorded, str)
        and COMMIT_RE.fullmatch(recorded)
        and git(project.root, "merge-base", "--is-ancestor", recorded, tip) is not None
        and (
            merge_base is None
            or git(project.root, "merge-base", "--is-ancestor", merge_base[0], recorded) is not None
        )
        and (
            red is None
            or git(project.root, "merge-base", "--is-ancestor", recorded, red) is not None
        )
    ):
        return recorded, "branch_base"
    return merge_base


def is_fix(history: list[Any]) -> bool:
    """Whether a move of the current round has a note starting with `fix:`.

    The round is the moves since the last `done`; for a spec whose last move
    is to `done`, it is the round that move ended (FLOW-SHIP-AC02).
    """
    rounds: list[list[Any]] = [[]]
    for entry in history:
        rounds[-1].append(entry)
        if isinstance(entry, dict) and entry.get("to") == "done":
            rounds.append([])
    current = rounds[-1] if rounds[-1] or len(rounds) == 1 else rounds[-2]
    return any(isinstance(e, dict) and str(e.get("note") or "").startswith("fix:") for e in current)


def _mid_build(history: list[Any]) -> bool:
    """Whether no move to `done` follows the last move to `planned` or `implementing`."""
    building = False
    for entry in history:
        if isinstance(entry, dict) and entry.get("to") in ("planned", "implementing"):
            building = True
        elif isinstance(entry, dict) and entry.get("to") == "done":
            building = False
    return building


def _merged(project: Project, name: str) -> bool:
    """Whether the branch is merged into `main` or `master`."""
    return any(
        git(project.root, "merge-base", "--is-ancestor", name, f"refs/heads/{base}") is not None
        for base in ("main", "master")
        if git(project.root, "rev-parse", "--verify", "--quiet", f"refs/heads/{base}") is not None
    )


def _dirty_paths(project: Project) -> list[str]:
    """The paths `git status` lists: changed, staged and untracked."""
    out = git(project.root, "status", "--porcelain", "-z", "--untracked-files=all")
    entries = [os.fsdecode(raw) for raw in (out or b"").split(b"\0")]
    paths: list[str] = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        if entry[0] in "RC":
            index += 1  # with -z the original path of a rename follows
        paths.append(entry[3:])
    return sorted(set(paths))


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone branch`.

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.branch/1` result.

    Raises:
        SpeconeError: Outside git, or when git cannot switch (exit 1).
    """
    root = project.root
    if git(root, "rev-parse", "--is-inside-work-tree") is None:
        raise SpeconeError("specone branch needs a git repository; run `git init` first")
    spec = find_spec(project, args.id)
    spec_id = str(spec.id)
    existing = [
        name
        for name in spec_branches(spec_id)
        if git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}") is not None
    ]
    history = load_state(project, spec_id).get("history") or []
    kind = "fix" if is_fix(history) else "feat"
    current = git_text(root, "branch", "--show-current") or ""
    preferred = f"{kind}/{spec_id.lower()}"
    legacy = f"specone/{spec_id.lower()}"
    if current in existing and current in {preferred, legacy}:
        name = current
    elif preferred in existing:
        name = preferred
    elif legacy in existing:
        name = legacy
    else:
        name = preferred
    if current == name:
        action = "stay"
    elif name not in existing:
        action = "create"
    elif _merged(project, name) or (
        not _mid_build(history)
        and git(root, "merge-base", "--is-ancestor", name, "HEAD") is not None
    ):
        action = "reset"  # already merged (a fix after done): start from this code
    else:  # FIX-BATCH-FOUR-AC06: mid-build, the branch is never recreated
        action = "switch"
    folder = PurePosixPath(spec.rel_path).parent.as_posix() + "/"
    dirty = _dirty_paths(project)
    spec_paths = [p for p in dirty if p.startswith(folder)]
    user_paths = [p for p in dirty if not p.startswith(folder)]
    head = git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    if not args.dry_run and action != "stay":
        flag = {"create": "-c", "switch": None, "reset": "-C"}[action]
        argv = ["switch", *([flag] if flag else []), name]
        if git(root, *argv) is None:
            raise SpeconeError(
                f"git could not switch to {name}; commit or stash the conflicting changes, "
                f"then run `specone branch {spec_id}` again"
            )
        if action in {"create", "reset"} and head is not None:

            def record(state: StateData) -> None:
                state["branch_base"] = head

            update_state(project, spec_id, record)
        Claims(project).move(spec_id)  # FIX-BATCH-FOUR-AC01
    stored = load_state(project, spec_id).get("branch_base")
    data = {
        "id": spec_id,
        "branch": name,
        "action": action,
        "dry_run": bool(args.dry_run),
        "spec_paths": spec_paths,
        "user_paths": user_paths,
        "branch_base": stored if isinstance(stored, str) else None,
    }
    if args.dry_run:
        verb = {
            "stay": "would stay on {}",
            "create": "would create {}",
            "switch": "would switch to {}",
            "reset": "would recreate {} from the current commit",
        }
        came = "your uncommitted changes would come along: "
    else:
        verb = {
            "stay": "already on {}",
            "create": "created {}",
            "switch": "switched to {}",
            "reset": "recreated {} from the current commit",
        }
        came = "your uncommitted changes came along: "
    text = f"{spec_id}: " + verb[action].format(name)
    if user_paths:
        text += "\n" + came + ", ".join(user_paths)
    return Result(SCHEMA, data, 0, text)
