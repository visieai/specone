"""Change an approved AC with one command (spec: SPEC-AMEND).

Adds the internal `specone amend`: after an approved AC was edited (or one
added), it writes a History line in spec.md and sends the spec back to
`spec_review` for the owner's approval. It never approves.
"""

from __future__ import annotations

import argparse
import datetime
from typing import Any, cast

from specone import secrets
from specone.approve import changed_acs
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.context import next_for_spec, with_launcher
from specone.project import Project
from specone.shared_proof import REBUILD, amend_proof
from specone.state import (
    LAUNCHER,
    Move,
    allowed_moves,
    apply_move,
    cli_launcher,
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
    parser.add_argument(
        "--source",
        metavar="SRC",
        help="the spec that built and proved the amended behavior; after approval the spec "
        "goes straight to verifying with SRC's proof",
    )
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
    """Runs `specone amend` (SPEC-AMEND-AC01, LEGACY-BASELINE-AC06, AMEND-PROOF-AC01).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.amend/1` result.

    Raises:
        UsageError: For an empty reason.
        SpeconeError: When the spec is not approved or later, no AC changed
            since approval, a move is refused, or `--source` has no proof.
    """
    reason = cast(str, secrets.mask_secret_values(" ".join(args.note.split())))
    if not reason:
        raise UsageError("--note needs the reason for the change")
    spec = find_spec(project, args.id)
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
    source: str | None = None
    proof: dict[str, Any] | None = None
    if args.source is not None:  # AMEND-PROOF-AC01: checked before any write
        proof, why = amend_proof(project, spec, args.source)
        if proof is None:
            raise SpeconeError(f"--source {args.source}: {why}; {REBUILD}")
        source = cast(str, find_spec(project, args.source).id)

    def mark(data: dict[str, Any]) -> None:
        data["history"][-1]["amend_source"] = source

    for to in steps:
        outcome = apply_move(
            project,
            spec,
            to,
            by=args.by,
            note=args.note.strip(),
            mutate=mark if source is not None and to == "spec_review" else None,
        )
        if not outcome.moved:
            raise SpeconeError("; ".join(r.message for r in outcome.refusals))
    today = datetime.date.today().isoformat()
    path = spec.path
    text = path.read_text(encoding="utf-8")
    by_source = f"Amended by {source}: " if source is not None else ""
    line = f"- {today}: {by_source}{', '.join(changed)} amended: {reason}"
    write_text_atomic(path, add_history(text, line))
    step = next_for_spec(project, spec, load_state(project, spec_id))
    if (project.root / LAUNCHER).is_file():
        step = with_launcher(step, cli_launcher(project))
    approve = step.get("cli_command")
    data = {"id": spec_id, "from": origin, "changed": changed, "approve": approve}
    text = f"{spec_id} amended ({', '.join(changed)}); back in spec_review\n  you run: {approve}"
    if source is not None:
        data.update(source=source, proof=proof)
        text += f"\n  after approval it goes to verifying with {source}'s proof"
    return Result(SCHEMA, data, 0, text)
