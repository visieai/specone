"""Change an approved AC with one command (spec: SPEC-AMEND).

Adds the internal `specone amend`: after an approved AC was edited (or one
added), it writes a History line in spec.md and sends the spec back to
`spec_review` for the owner's approval. It never approves.
"""

from __future__ import annotations

import argparse
import datetime
from typing import cast

from specone import secrets
from specone.approve import changed_acs
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.context import next_for_spec, with_launcher
from specone.project import Project
from specone.state import (
    LAUNCHER,
    Move,
    allowed_moves,
    apply_move,
    find_spec,
    is_baseline_only,
    load_state,
    write_text_atomic,
)
from specone.workflow import review_ready_guard

SCHEMA = "specone.amend/1"
AMENDABLE = ("approved", "planned", "implementing", "reviewing", "verifying", "done")


def register(subparsers: Subparsers) -> None:
    """Registers `specone amend`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(
        subparsers, "amend", "record a changed AC and send the spec back for the owner to approve"
    )
    parser.add_argument("id", metavar="ID", help="spec ID or folder name")
    parser.add_argument("--note", required=True, help="why the ACs changed (`-` reads stdin)")
    parser.add_argument("--by", default="specone", help="who moves it (default: specone)")
    parser.set_defaults(run=run)


def add_history(text: str, line: str) -> str:
    """Adds a line after the last list line of the `## History` section.

    Args:
        text: The spec.md text.
        line: The line to add.

    Returns:
        The new text; a missing section is added at the end.
    """
    lines = text.splitlines(keepends=True)
    start = next((i for i, row in enumerate(lines) if row.rstrip() == "## History"), None)
    if start is None:
        return text.rstrip("\n") + f"\n\n## History\n\n{line}\n"
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    items = [i for i in range(start + 1, end) if lines[i].startswith("- ")]
    at = items[-1] + 1 if items else start + 1
    while at < end and lines[at].strip() and not lines[at].startswith("- "):
        at += 1  # a wrapped History item continues on the next lines
    if lines[at - 1] and not lines[at - 1].endswith("\n"):
        lines[at - 1] += "\n"
    lines.insert(at, f"{line}\n" if items else f"\n{line}\n")
    return "".join(lines)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone amend` (SPEC-AMEND-AC01, LEGACY-BASELINE-AC06).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.amend/1` result.

    Raises:
        UsageError: For an empty reason.
        SpeconeError: When the spec is not approved or later, no AC changed
            since approval, or a move is refused.
    """
    reason = cast(str, secrets.mask_secret_values(" ".join(args.note.split())))
    if not reason:
        raise UsageError("--note needs the reason for the change")
    spec = find_spec(project, args.id, writes=True)
    spec_id = cast(str, spec.id)
    state = load_state(project, spec_id)
    origin = state["state"]
    if origin not in AMENDABLE and not is_baseline_only(state):  # LEGACY-BASELINE-AC06
        raise SpeconeError(f"{spec_id} is in {origin}; amend needs an approved spec")
    changed = changed_acs(spec, state)
    if not changed:
        raise SpeconeError(f"{spec_id}: no AC changed since approval")
    steps = ("draft", "spec_review") if origin == "done" else ("spec_review",)
    frm = origin
    for to in steps:  # check every move before any write, so amend is all or nothing
        if to not in allowed_moves({**state, "state": frm}):
            raise SpeconeError(f"cannot move {spec_id} from {frm} to {to}")
        frm = to
    move = Move(project, spec, {**state, "state": "draft"}, origin, "spec_review", "state")
    refusals = review_ready_guard(move)
    if refusals:
        raise SpeconeError("; ".join(r.message for r in refusals))
    for to in steps:
        outcome = apply_move(project, spec, to, by=args.by, note=args.note.strip())
        if not outcome.moved:
            raise SpeconeError("; ".join(r.message for r in outcome.refusals))
    today = datetime.date.today().isoformat()
    path = spec.path
    text = path.read_text(encoding="utf-8")
    write_text_atomic(path, add_history(text, f"- {today}: {', '.join(changed)} amended: {reason}"))
    step = next_for_spec(project, spec, load_state(project, spec_id))
    if (project.root / LAUNCHER).is_file():
        step = with_launcher(step, LAUNCHER)
    approve = step.get("cli_command")
    data = {"id": spec_id, "from": origin, "changed": changed, "approve": approve}
    text = f"{spec_id} amended ({', '.join(changed)}); back in spec_review\n  you run: {approve}"
    return Result(SCHEMA, data, 0, text)
