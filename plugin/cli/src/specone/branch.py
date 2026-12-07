"""`specone branch <ID>`: move the work to the spec's build branch (CLI-WORKFLOW-AC09).

The name and the git command are decided here, not by a prompt (PROJECT_BRIEF
section 4): `fix/<id-lower>` when the spec is being fixed, else
`feat/<id-lower>`; an existing `feat/`, `fix/` or older `specone/` branch of
the spec is reused, so work in progress continues where it is.
"""

from __future__ import annotations

import argparse
import os
from pathlib import PurePosixPath
from typing import Any

from specone.command import Result, SpeconeError, Subparsers, add_command
from specone.project import Project
from specone.secrets import git
from specone.state import find_spec, load_state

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


def _is_fix(history: list[Any]) -> bool:
    """Whether a move since the last `done` has a note starting with `fix:`."""
    since: list[Any] = []
    for entry in history:
        since = [] if isinstance(entry, dict) and entry.get("to") == "done" else [*since, entry]
    return any(isinstance(e, dict) and str(e.get("note") or "").startswith("fix:") for e in since)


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
    kind = "fix" if _is_fix(history) else "feat"
    current = os.fsdecode(git(root, "branch", "--show-current") or b"").strip()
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
    elif git(root, "merge-base", "--is-ancestor", name, "HEAD") is not None:
        action = "reset"  # already merged here (a fix after done): start from this code
    else:
        action = "switch"
    folder = PurePosixPath(spec.rel_path).parent.as_posix() + "/"
    dirty = _dirty_paths(project)
    spec_paths = [p for p in dirty if p.startswith(folder)]
    user_paths = [p for p in dirty if not p.startswith(folder)]
    if not args.dry_run and action != "stay":
        flag = {"create": "-c", "switch": None, "reset": "-C"}[action]
        argv = ["switch", *([flag] if flag else []), name]
        if git(root, *argv) is None:
            raise SpeconeError(
                f"git could not switch to {name}; commit or stash the conflicting changes, "
                f"then run `specone branch {spec_id}` again"
            )
    data = {
        "id": spec_id,
        "branch": name,
        "action": action,
        "dry_run": bool(args.dry_run),
        "spec_paths": spec_paths,
        "user_paths": user_paths,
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
