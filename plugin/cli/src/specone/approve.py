"""Approval, the AC hash and state-aware guards (spec: CLI-APPROVE).

Adds `specone approve`, two state guards (`use_approve`, `approval_stale`) and
one validate check (stale approval and untested ACs in late states). Guards
and the check are registered at import time; neither `state.py` nor
`validate.py` imports this module.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import os
import re
from typing import Any, cast

from specone import secrets
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.project import Project
from specone.spec import AC, Spec
from specone.state import (
    Move,
    MoveResult,
    Refusal,
    StateData,
    apply_move,
    find_spec,
    load_state,
    now_iso,
    register_guard,
    state_payload,
)
from specone.trace import scan_tests
from specone.validate import CheckContext, Issue, register_check, validate

SCHEMA = "specone.approve/1"
LATE_STATES = frozenset({"reviewing", "verifying", "done"})
OPEN_QUESTIONS = "open questions"
ACCEPTANCE_CRITERIA = "acceptance criteria"
REVIEW_REQUEST = "review-request.md"
REVIEW_REQUEST_DONE = "review-request.done.md"

_LIST_MARKER_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_EMPHASIS_RE = re.compile(r"^(?:\*\*|__)")
_KEYWORD_RE = re.compile(r"^(?:given|when|then|and|but)(?![A-Za-z0-9])", re.IGNORECASE)
_OPEN_BOX_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[ \]")
_SPACE_RE = re.compile(r"\s+")


def _collapse(text: str) -> str:
    """Strips a text and collapses every whitespace run to one space.

    Args:
        text: The text.

    Returns:
        The normalized text.
    """
    return _SPACE_RE.sub(" ", text.strip())


def hash_lines(ac: AC) -> list[str]:
    """Returns the lines an AC hash covers (CLI-APPROVE-AC01, AC02).

    Args:
        ac: The AC.

    Returns:
        `"<ID>: <title>"` followed by each Given/When/Then/And/But line, each
        stripped with whitespace runs collapsed (list marker and bold kept).
    """
    lines = [_collapse(f"{ac.id}: {ac.title}")]
    for _, line in ac.body:
        text = _EMPHASIS_RE.sub("", _LIST_MARKER_RE.sub("", line.strip(), count=1), count=1)
        if _KEYWORD_RE.match(text):
            lines.append(_collapse(line))
    return lines


def _sha256(lines: list[str]) -> str:
    """Hashes lines joined by newlines.

    Args:
        lines: The lines.

    Returns:
        The SHA-256 hex digest.
    """
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def ac_hash(ac: AC) -> str:
    """Returns the hash of one AC (CLI-APPROVE-AC01).

    Args:
        ac: The AC.

    Returns:
        The SHA-256 hex digest of `hash_lines(ac)`.
    """
    return _sha256(hash_lines(ac))


def spec_hash(spec: Spec) -> str:
    """Returns the hash of a spec's whole Acceptance criteria section.

    ACs without a valid ID are skipped (validation already fails for them).

    Args:
        spec: The spec.

    Returns:
        The SHA-256 hex digest of the kept lines of every AC, in file order.
    """
    return _sha256([line for ac in spec.acs if ac.id is not None for line in hash_lines(ac)])


def ac_hashes(spec: Spec) -> dict[str, str]:
    """Returns one hash per AC ID (CLI-APPROVE-AC01).

    Args:
        spec: The spec.

    Returns:
        AC ID to `ac_hash`.
    """
    return {ac.id: ac_hash(ac) for ac in spec.acs if ac.id is not None}


def open_questions(spec: Spec) -> list[str]:
    """Lists the unchecked `- [ ]` lines under Open questions.

    Args:
        spec: The spec.

    Returns:
        The stripped text of each open question line.
    """
    section = spec.sections.get(OPEN_QUESTIONS)
    if section is None:
        return []
    return [line.strip() for _, line in section.lines if _OPEN_BOX_RE.match(line)]


def is_stale(spec: Spec, state: StateData) -> bool:
    """Tells whether an approval no longer matches the ACs (CLI-APPROVE-AC02).

    Args:
        spec: The spec.
        state: The spec's state data.

    Returns:
        True when an approval is recorded and its hash differs from the
        current spec hash.
    """
    approval = state.get("approval")
    if not isinstance(approval, dict):
        return False
    return bool(approval.get("hash") != spec_hash(spec))


def changed_acs(spec: Spec, state: StateData) -> list[str]:
    """Names the ACs added, changed or removed since the approval (CLI-APPROVE-AC02).

    Args:
        spec: The spec.
        state: The spec's state data.

    Returns:
        The AC IDs whose hash differs from the recorded per-AC hash, sorted;
        empty when there is no approval or no per-AC hashes.
    """
    approval = state.get("approval")
    old = approval.get("ac_hashes") if isinstance(approval, dict) else None
    if not isinstance(old, dict):
        return []
    new = ac_hashes(spec)
    return sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))


def stale_text(spec: Spec, state: StateData) -> str:
    """Describes a stale approval: who approved, and which ACs changed."""
    approval = state.get("approval")
    if not isinstance(approval, dict):
        approval = {}
    changed = changed_acs(spec, state)
    which = f" ({', '.join(changed)})" if changed else ""
    return f"the ACs{which} changed after approval by {approval.get('by')} on {approval.get('at')}"


def reapprove_hint(spec_id: str | None, state: StateData | None = None) -> str:
    """The runnable commands that re-approve a spec, for its current state.

    A stale approval refuses every move except to `spec_review`, `blocked` or
    `cancelled`, and to `draft` from `done` or from a spec blocked in `draft`
    (CLI-APPROVE-AC02). A `done` spec may only move to `draft`; a `blocked`
    one may go to `spec_review` with the answer as its note (CLI-STATE-AC02).

    Args:
        spec_id: The spec ID.
        state: The state data; None means a state that may move to `spec_review`.

    Returns:
        The hint, starting with a lowercase verb.
    """
    approve = f"`specone approve {spec_id} --by <name>`"
    to_review = f"`specone state set {spec_id} spec_review --by <name>`"
    current = state["state"] if state is not None else None
    if current == "done":
        return (
            f"a done spec reopens through draft: run `specone state set {spec_id} draft "
            f"--by <name>`, then {to_review} and {approve}"
        )
    if current == "blocked":
        return (
            f"run `specone state set {spec_id} spec_review --by <name> --note <answer>`, "
            f"then {approve}"
        )
    if current == "cancelled":
        return "the spec is cancelled and cannot move; write a new spec for the change"
    return f"run {to_review}, then {approve}"


def _sentence(text: str) -> str:
    """Capitalizes a hint and ends it with a full stop."""
    return text[0].upper() + text[1:] + "."


def _use_approve_guard(move: Move) -> list[Refusal]:
    """Refuses `state set <id> approved` (CLI-APPROVE-AC01).

    A spec returning from `blocked` to `approved` with an approval on record
    is an unblock, not an approval; the stale guard refuses it when the
    approval no longer matches the ACs.

    Args:
        move: The requested move.

    Returns:
        A non-forceable `use_approve` refusal, or nothing.
    """
    if move.to != "approved" or move.via != "state":
        return []
    if move.frm == "blocked" and isinstance(move.state.get("approval"), dict):
        return []
    return [
        Refusal(
            "use_approve", f"use `specone approve {move.spec.id} --by <name>` to approve", False
        )
    ]


def _stale_allows(move: Move) -> bool:
    """Tells whether a move is allowed while the approval is stale (CLI-APPROVE-AC02).

    Args:
        move: The requested move.

    Returns:
        True for moves to `spec_review`, `blocked` or `cancelled`, and to
        `draft` from `done` or from a spec blocked in `draft`.
    """
    if move.to in ("spec_review", "blocked", "cancelled"):
        return True
    if move.to != "draft":
        return False
    return move.frm == "done" or (
        move.frm == "blocked" and move.state.get("blocked_from") == "draft"
    )


def _stale_guard(move: Move) -> list[Refusal]:
    """Refuses moves of a spec whose approval is stale (CLI-APPROVE-AC02).

    Args:
        move: The requested move.

    Returns:
        A non-forceable `approval_stale` refusal, or nothing.
    """
    if _stale_allows(move) or not is_stale(move.spec, move.state):
        return []
    return [
        Refusal(
            "approval_stale",
            f"{stale_text(move.spec, move.state)}; {reapprove_hint(move.spec.id, move.state)}",
            False,
        )
    ]


def forced_since_approval(state: StateData) -> list[dict[str, Any]]:
    """Lists the forced history entries since the last approval (CLI-APPROVE-AC04).

    The last approval is the last move from `spec_review` to `approved`; with
    none, every entry counts.

    Args:
        state: The state data.

    Returns:
        The forced history entries, oldest first.
    """
    history = [h for h in state.get("history", []) if isinstance(h, dict)]
    start = 0
    for index, item in enumerate(history):
        if item.get("from") == "spec_review" and item.get("to") == "approved":
            start = index + 1
    return [item for item in history[start:] if item.get("forced") is True]


def _approval_check(ctx: CheckContext) -> list[Issue]:
    """Reports stale approvals and untested ACs in late states (AC02, AC03).

    Args:
        ctx: The validate check context.

    Returns:
        The issues found; specs with a broken state file are skipped.
    """
    issues: list[Issue] = []
    late: list[tuple[Spec, str]] = []
    for spec in ctx.selected:
        if spec.id is None:
            continue
        try:
            state = load_state(ctx.project, spec.id)
        except SpeconeError:
            continue
        if is_stale(spec, state):
            section = spec.sections.get(ACCEPTANCE_CRITERIA)
            issues.append(
                Issue(
                    "error",
                    "approval_stale",
                    spec.id,
                    spec.rel_path,
                    section.line if section is not None else None,
                    f"{spec.id}: {stale_text(spec, state)}",
                    _sentence(reapprove_hint(spec.id, state)),
                )
            )
        issues.extend(
            Issue(
                "warning",
                "forced_move",
                spec.id,
                spec.rel_path,
                None,
                f"{spec.id}: forced move {item.get('from')} -> {item.get('to')} at "
                f"{item.get('at')} by {item.get('by')}: {item.get('note') or 'no note'}",
                "A guard was overridden with --force since the last approval; "
                "check the note before merging.",
            )
            for item in forced_since_approval(state)
        )
        if state["state"] in LATE_STATES and not ctx.require_tests:
            late.append((spec, state["state"]))
    if late:
        tested = {mention.ac_id for mention in scan_tests(ctx.project, ctx.specs).mentions}
        for spec, current in late:
            issues.extend(
                Issue(
                    "error",
                    "untested_ac",
                    spec.id,
                    spec.rel_path,
                    ac.line,
                    f"{ac.id} has no test that mentions it (required in {current})",
                    f"Add a test whose name or comment contains {ac.id}.",
                )
                for ac in spec.acs
                if ac.id is not None and ac.id not in tested
            )
    return issues


register_guard(_use_approve_guard)
register_guard(_stale_guard)
register_check(_approval_check)


def register(subparsers: Subparsers) -> None:
    """Registers `specone approve <id> --by NAME [--note TEXT]`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "approve", "approve a spec's acceptance criteria")
    parser.add_argument("id", metavar="ID", help="spec ID or folder name")
    parser.add_argument("--by", help='who approves (example: --by "Your Name")')
    parser.add_argument(
        "--note", default="", help="history note (default: approved; `-` reads stdin)"
    )
    parser.set_defaults(run=run)


def _refusals(project: Project, spec: Spec, state: StateData) -> list[Refusal]:
    """Collects every reason a spec cannot be approved (CLI-APPROVE-AC01).

    Args:
        project: The project.
        spec: The spec.
        state: Its state data.

    Returns:
        The refusals, none forceable.
    """
    refusals: list[Refusal] = []
    approval = state.get("approval")
    if state["state"] == "approved" and isinstance(approval, dict) and not is_stale(spec, state):
        message = f"{spec.id} is already approved by {approval.get('by')} at {approval.get('at')}"
        refusals.append(Refusal("not_in_spec_review", message, False))
    elif state["state"] != "spec_review":
        message = f"{spec.id} is in {state['state']}, not spec_review"
        if is_stale(spec, state):
            message += f"; {reapprove_hint(spec.id, state)}"
        elif state["state"] == "draft":
            message += f"; run `specone state set {spec.id} spec_review --by <name>` first"
        refusals.append(Refusal("not_in_spec_review", message, False))
    issues, _count = validate(project, [cast(str, spec.id)])
    refusals.extend(
        Refusal("validation_errors", f"{issue.code}: {issue.message}", False)
        for issue in issues
        if issue.severity == "error" and (issue.file == spec.rel_path or issue.spec_id == spec.id)
    )
    refusals.extend(
        Refusal("open_questions", f"open question: {question}", False)
        for question in open_questions(spec)
    )
    return refusals


def _result(spec_id: str, refusals: list[Refusal], state: StateData) -> Result:
    """Builds the `specone.approve/1` result.

    Args:
        spec_id: The spec ID.
        refusals: The refusals; empty when approved.
        state: The state data after the command.

    Returns:
        The result: exit 0 when approved, else 1.
    """
    approved = not refusals
    data: dict[str, Any] = {
        "id": spec_id,
        "approved": approved,
        "refusals": [r.to_dict() for r in refusals],
        "approval": state_payload(state).get("approval"),
        "state": state["state"],
    }
    if approved:
        text = f"{spec_id}: approved by {state['approval']['by']}"
    else:
        text = "\n".join(
            [f"{spec_id}: not approved"] + [f"refused ({r.code}): {r.message}" for r in refusals]
        )
    return Result(SCHEMA, data, 0 if approved else 1, text)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone approve` (CLI-APPROVE-AC01).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.approve/1` result.

    Raises:
        UsageError: When `--by` is empty.
    """
    by = (args.by or "").strip()
    if not by:
        raise UsageError(
            f'--by needs a name; for example: specone approve {args.id} --by "Your Name"'
        )
    spec = find_spec(project, args.id)
    spec_id = cast(str, spec.id)
    state = load_state(project, spec_id)
    refusals = _refusals(project, spec, state)
    if refusals:
        return _result(spec_id, refusals, state)
    approval = {
        "by": by,
        "at": now_iso(),
        "hash": spec_hash(spec),
        "ac_hashes": ac_hashes(spec),
        "git": git_identity(project),
    }

    def set_approval(data: StateData) -> None:
        """Writes the approval into the state being saved.

        Args:
            data: The state data.
        """
        data["approval"] = approval

    outcome: MoveResult = apply_move(
        project,
        spec,
        "approved",
        by=by,
        note=args.note or "approved",
        via="approve",
        mutate=set_approval,
    )
    if not outcome.moved:
        return _result(spec_id, outcome.refusals, outcome.state)
    _close_review_request(spec)
    return _result(spec_id, [], outcome.state)


def git_identity(project: Project) -> dict[str, str | None]:
    """Reads the git identity of the approver (CLI-APPROVE-AC01).

    Args:
        project: The project.

    Returns:
        `{"name", "email"}` from `git config user.name` and `user.email`;
        each None when not set, when git is missing or outside a git work tree.
    """
    inside = secrets.git(project.root, "rev-parse", "--is-inside-work-tree")
    if inside is None or inside.strip() != b"true":
        return {"name": None, "email": None}

    def value(key: str) -> str | None:
        raw = secrets.git(project.root, "config", key)
        text = os.fsdecode(raw).strip() if raw is not None else ""
        return text or None

    return {"name": value("user.name"), "email": value("user.email")}


def _close_review_request(spec: Spec) -> None:
    """Renames `review-request.md` to `review-request.done.md` (CLI-APPROVE-AC05).

    An older `review-request.done.md` is replaced. A file that cannot be
    renamed is left alone: the approval already happened.

    Args:
        spec: The approved spec.
    """
    request = spec.path.parent / REVIEW_REQUEST
    if request.is_file():
        with contextlib.suppress(OSError):
            os.replace(request, request.with_name(REVIEW_REQUEST_DONE))
