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
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from specone import secrets
from specone.branch import spec_branches
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.frontmatter import FrontMatterError, parse_frontmatter
from specone.project import Project
from specone.shared_proof import amend_mutate, amend_source
from specone.spec import AC, SARIF_NAME, Spec, load_specs, select
from specone.state import (
    Move,
    MoveResult,
    Refusal,
    StateData,
    apply_move,
    approve_hint,
    cli_launcher,
    default_state,
    find_spec,
    is_baseline_only,
    load_state,
    local_file,
    locked,
    lost_state,
    now_iso,
    register_guard,
    state_path,
    state_payload,
    write_json_atomic,
)
from specone.trace import context_scan
from specone.validate import (
    _KEYWORD_RE,
    _OPEN_BOX_RE,
    CheckContext,
    Issue,
    bare_line,
    register_check,
    validate,
)

SCHEMA = "specone.approve/1"
LATE_STATES = frozenset({"reviewing", "verifying", "done"})
OPEN_QUESTIONS = "open questions"
ACCEPTANCE_CRITERIA = "acceptance criteria"
REVIEW_REQUEST = "review-request.md"
REVIEW_REQUEST_DONE = "review-request.done.md"

_SPACE_RE = re.compile(r"\s+")


def _collapse(text: str) -> str:
    "."







    return _SPACE_RE.sub(" ", text.strip())


HASH_VERSION = 2
"""The hash version new approvals record (AC-HASH-FULL-AC01)."""


def _visible(text: str) -> str:
    "."










    kept: list[str] = []
    while (start := text.find("<!--")) >= 0:
        end = text.find("-->", start + 2)
        if end < 0:
            break
        kept.append(text[:start])
        text = text[end + 3 :]
    kept.append(text)
    return "".join(kept).strip()


def _indent(line: str) -> int:
    "."
    wide = line.expandtabs(4)
    return len(wide) - len(wide.lstrip(" "))


def _uncommented(ac: AC) -> list[tuple[str, bool]]:
    "."














    fenced = {number for number, _ in ac.fenced}
    kept: list[tuple[str, bool]] = []
    opened: list[tuple[str, bool]] | None = None
    indent = 0
    for number, line in sorted(ac.body + ac.fenced):
        text, code = line.strip(), number in fenced
        if opened is not None:
            if indent and text and _indent(line) < indent:
                kept.extend(opened)
                opened = None
            elif (end := text.find("-->")) < 0:
                opened.append((text, code))
                continue
            else:
                kept.append((_visible(text[end + 3 :]), False))
                opened = None
                continue

        if not code and line.lstrip(" \t").startswith("<!--") and _indent(line) < 4:
            if (end := text.find("-->", 2)) < 0:
                opened, indent = [(text, False)], _indent(line)
                continue
            text = _visible(text[end + 3 :])
        kept.append((text, code))
    return kept + (opened or [])


def _clauses(ac: AC) -> list[str]:
    "."













    clauses: list[list[str]] = []
    for text, code in _uncommented(ac):
        if not text:
            continue
        if not clauses or (not code and _KEYWORD_RE.match(bare_line(text))):
            clauses.append([])
        clauses[-1].append(text)
    return [_collapse(" ".join(clause)) for clause in clauses]


def hash_lines(ac: AC, version: int = HASH_VERSION) -> list[str]:
    "."










    lines = [_collapse(f"{ac.id}: {ac.title}")]
    if version != 1:
        return lines + _clauses(ac)
    for _, line in ac.body:
        text = bare_line(line)
        if _KEYWORD_RE.match(text):
            lines.append(_collapse(line))
    return lines


def _sha256(lines: list[str]) -> str:
    "."







    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def ac_hash(ac: AC, version: int = HASH_VERSION) -> str:
    "."








    return _sha256(hash_lines(ac, version))


def spec_hash(spec: Spec, version: int = HASH_VERSION) -> str:
    "."










    return _sha256(
        [line for ac in spec.acs if ac.id is not None for line in hash_lines(ac, version)]
    )


def hash_version(record: dict[str, Any], key: str = "hash_version") -> int | None:
    "."









    if key not in record:
        return 1
    value = record[key]
    return value if type(value) is int and value in (1, 2) else None


def unknown_version_text(record: dict[str, Any]) -> str:
    "."
    return f"unknown hash_version {json.dumps(record.get('hash_version'))}; approve again"


def ac_hashes(spec: Spec, version: int = HASH_VERSION) -> dict[str, str]:
    "."








    return {ac.id: ac_hash(ac, version) for ac in spec.acs if ac.id is not None}


def open_questions(spec: Spec) -> list[str]:
    "."







    section = spec.sections.get(OPEN_QUESTIONS)
    if section is None:
        return []
    return [line.strip() for _, line in section.lines if _OPEN_BOX_RE.match(line)]


TEST_FIELDS = ("test", "tests")
"""Front matter fields the approval covers besides the ACs (PROOF-INPUTS-AC01)."""


def _field_values(values: dict[str, Any] | None) -> dict[str, Any]:
    "."
    values = values or {}
    test = values.get("test")
    tests = values.get("tests")
    if isinstance(tests, str):
        tests = [tests]
    return {
        "test": test if isinstance(test, str) else None,
        "tests": [str(item) for item in tests] if isinstance(tests, list) else None,
    }


def test_fields(spec: Spec) -> dict[str, Any]:
    "."







    return _field_values(spec.frontmatter.values if spec.frontmatter is not None else None)


def _json_hash(value: object) -> str:
    "."
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode("utf-8")).hexdigest()


def test_hash(spec: Spec) -> str:
    "."








    return _json_hash(test_fields(spec))


def test_field_hashes(spec: Spec) -> dict[str, str]:
    "."
    return {name: _json_hash(value) for name, value in test_fields(spec).items()}


def _baseline_fields(spec_file: str, approved_at: str) -> dict[str, Any] | None:
    "."









    folder = Path(spec_file).parent
    commit = secrets.git_text(folder, "log", "-1", "--format=%H", f"--before={approved_at}", "HEAD")
    if commit is None:
        return None
    name = Path(spec_file).name
    raw = secrets.git(folder, "show", f"{commit}:./{name}")
    if raw is None:
        return None
    try:
        front = parse_frontmatter(raw.decode("utf-8", errors="replace"))
    except FrontMatterError:
        return None
    return _field_values(front.values) if front is not None else None


def changed_test_fields(spec: Spec, state: StateData) -> list[str]:
    "."












    approval = state.get("approval")
    if not isinstance(approval, dict):
        return []
    current = test_field_hashes(spec)
    recorded = approval.get("test_field_hashes")
    if isinstance(recorded, dict):
        return [name for name in TEST_FIELDS if recorded.get(name) != current[name]]
    if "test_hash" in approval:

        return [] if approval["test_hash"] == test_hash(spec) else list(TEST_FIELDS)
    approved_at = approval.get("at")
    if not isinstance(approved_at, str):
        return []
    baseline = _baseline_fields(str(spec.path), approved_at)
    if baseline is None:
        return []
    old = {name: _json_hash(value) for name, value in baseline.items()}
    return [name for name in TEST_FIELDS if old[name] != current[name]]


def is_stale(spec: Spec, state: StateData) -> bool:
    "."









    approval = state.get("approval")
    if not isinstance(approval, dict):
        return False
    version = hash_version(approval)
    if version is None:
        return True
    return bool(approval.get("hash") != spec_hash(spec, version)) or bool(
        changed_test_fields(spec, state)
    )


def changed_acs(spec: Spec, state: StateData) -> list[str]:
    "."










    approval = state.get("approval")
    old = approval.get("ac_hashes") if isinstance(approval, dict) else None
    if not isinstance(old, dict):
        return []
    version = hash_version(cast(dict[str, Any], approval))
    if version is None:
        return sorted(set(old) | set(ac_hashes(spec)))
    new = ac_hashes(spec, version)
    return sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))


def stale_text(spec: Spec, state: StateData) -> str:
    "."
    approval = state.get("approval")
    if not isinstance(approval, dict):
        approval = {}
    version = hash_version(approval)
    if version is None:
        return unknown_version_text(approval)
    changed = changed_acs(spec, state)
    fields = changed_test_fields(spec, state)
    parts = []
    if changed or approval.get("hash") != spec_hash(spec, version):
        parts.append(f"the ACs ({', '.join(changed)})" if changed else "the ACs")
    if fields and "test_hash" in approval and "test_field_hashes" not in approval:
        parts.append("the front matter `test` or `tests`")
    elif fields:
        parts.append("the front matter " + " and ".join(f"`{name}`" for name in fields))
    what = " and ".join(parts) or "the ACs"
    return f"{what} changed after approval by {approval.get('by')} on {approval.get('at')}"


def reapprove_hint(spec_id: str | None, state: StateData | None = None) -> str:
    "."













    approve = approve_hint(cast(str, spec_id))
    to_review = f"`specone state set {spec_id} spec_review`"
    current = state["state"] if state is not None else None
    if current == "done":
        return (
            f"a done spec reopens through draft: run `specone state set {spec_id} draft`, "
            f"then {to_review} and {approve}"
        )
    if current == "blocked":
        return f"run `specone state set {spec_id} spec_review --note <answer>`, then {approve}"
    if current == "cancelled":
        return "the spec is cancelled and cannot move; write a new spec for the change"
    return f"run {to_review}, then {approve}"


def _sentence(text: str) -> str:
    "."
    return text[0].upper() + text[1:] + "."


def _use_approve_guard(move: Move) -> list[Refusal]:
    "."











    if move.to != "approved" or move.via != "state":
        return []
    if move.frm == "blocked" and isinstance(move.state.get("approval"), dict):
        return []
    message = f"use {approve_hint(cast(str, move.spec.id), ' to approve')}"
    return [Refusal("use_approve", message, False)]


def _stale_allows(move: Move) -> bool:
    "."








    if move.to in ("spec_review", "blocked", "cancelled"):
        return True
    if move.to != "draft":
        return False
    return move.frm == "done" or (
        move.frm == "blocked" and move.state.get("blocked_from") == "draft"
    )


def _stale_guard(move: Move) -> list[Refusal]:
    "."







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
    "."










    history = [h for h in state.get("history", []) if isinstance(h, dict)]
    start = 0
    for index, item in enumerate(history):
        if item.get("from") == "spec_review" and item.get("to") == "approved":
            start = index + 1
    return [item for item in history[start:] if item.get("forced") is True]


WAIVED_BLOCKER_HINT = "A blocker was waived; check the reason before merging."


def _waived_blockers(spec: Spec) -> list[Issue]:
    "."







    if not (spec.path.parent / SARIF_NAME).is_file():
        return []
    from specone.findings import load_findings

    try:
        stored = load_findings(spec)
    except SpeconeError:
        return []
    issues: list[Issue] = []
    for item in stored:
        if item.get("severity") != "blocker" or item.get("status") != "waived":
            continue
        raw = item.get("waiver")
        waiver: dict[str, Any] = raw if isinstance(raw, dict) else {}
        issues.append(
            Issue(
                "warning",
                "waived_blocker",
                spec.id,
                spec.rel_path,
                None,
                f"{spec.id}: blocker {item.get('id')} waived by {waiver.get('by')} at "
                f"{waiver.get('at')}: {waiver.get('reason') or 'no reason'}",
                WAIVED_BLOCKER_HINT,
            )
        )
    return issues


def _approval_check(ctx: CheckContext) -> list[Issue]:
    "."







    issues: list[Issue] = []
    late: list[tuple[Spec, str]] = []
    for spec in ctx.selected:
        if spec.id is None:
            continue
        issues.extend(_waived_blockers(spec))
        try:
            state = ctx.state(spec)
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
        tested = {mention.ac_id for mention in context_scan(ctx, False).mentions}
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
    "."




    parser = add_command(subparsers, "approve", "approve a spec's acceptance criteria")
    parser.add_argument(
        "id",
        metavar="ID",
        nargs="*",
        help="spec IDs or folder names, each approved on its own (default: the one spec "
        "waiting for approval, or the one the current branch names when several wait)",
    )
    parser.add_argument(
        "--by", help='who approves (default: git user.name; example: --by "Your Name")'
    )
    parser.add_argument(
        "--note", default=None, help="history note (default: approved; `-` reads stdin)"
    )
    parser.add_argument(
        "--pr",
        type=_positive_int,
        metavar="N",
        help="approve from an approving review of this spec pull request (needs gh; no --by)",
    )
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="record the ACs of legacy specs (no state.json) as approved once, "
        "without moving them (default: every legacy spec)",
    )
    parser.set_defaults(run=run)


def _positive_int(text: str) -> int:
    "."










    if not text.isascii() or not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"not a positive number: {text!r}")
    return int(text)


def _refusals(
    project: Project, spec: Spec, state: StateData, issues: list[Issue] | None = None
) -> list[Refusal]:
    "."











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
            command = f"{cli_launcher(project)} state set {spec.id} spec_review"
            message += f"; run `{command}` first"
        refusals.append(Refusal("not_in_spec_review", message, False))
    if issues is None:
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


def _result(
    spec_id: str,
    refusals: list[Refusal],
    state: StateData,
    picked: dict[str, Any] | None = None,
    amend: tuple[dict[str, Any] | None, str] | None = None,
) -> Result:
    "."













    approved = not refusals
    data: dict[str, Any] = {
        "id": spec_id,
        "approved": approved,
        "refusals": [r.to_dict() for r in refusals],
        "approval": state_payload(state).get("approval"),
        "state": state["state"],
        **(picked or {}),
    }
    if amend is not None:
        data["amend_proof"] = amend[0]
    if approved:
        text = f"{spec_id}: approved by {state['approval']['by']}"
        if amend is not None:
            text += f"\n{amend[1]}"
    else:
        text = "\n".join(
            [f"{spec_id}: not approved"] + [f"refused ({r.code}): {r.message}" for r in refusals]
        )
    return Result(SCHEMA, data, 0 if approved else 1, text)


def run(args: argparse.Namespace, project: Project) -> Result:
    "."















    ids: list[str] = args.id or []
    if getattr(args, "baseline", False):
        return _run_baseline(args, project, ids)
    if len(ids) > 1:
        return _run_many(args, project, ids)
    args.id = ids[0] if ids else None
    if args.pr is not None:
        return _run_pr(args, project)
    picked: dict[str, Any] | None = None
    ref = args.id
    if ref is None:
        ref, picked, refused = _pick(project)
        if refused is not None:
            return refused
    identity = git_identity(project)
    by = (args.by or "").strip() or (identity["name"] or "").strip()
    if not by:
        raise UsageError(f'--by needs a name; for example: specone approve {ref} --by "Your Name"')
    spec, _state, refused = _prechecked(project, ref, picked)
    if refused is not None:
        return refused
    return record(
        project, spec, by=by, note=args.note or "approved", identity=identity, picked=picked
    )


def _run_many(args: argparse.Namespace, project: Project, ids: list[str]) -> Result:
    "."














    repeated = sorted({ref for ref in ids if ids.count(ref) > 1})
    if repeated:
        raise UsageError(f"each spec ID once; repeated: {', '.join(repeated)}")
    if args.pr is not None:
        raise UsageError("--pr approves one spec; give one ID with --pr")
    if args.by is not None and not args.by.strip():
        raise UsageError('--by needs a name; for example: --by "Your Name"')
    identity = git_identity(project)
    by = (args.by or "").strip() or (identity["name"] or "").strip()
    if not by:
        raise UsageError(
            f'--by needs a name; for example: specone approve {ids[0]} --by "Your Name"'
        )
    results: list[Result] = []
    for ref in ids:
        kind = "unknown_spec"
        try:
            spec = find_spec(project, ref)
            kind = "state_unreadable"
            state = load_state(project, cast(str, spec.id))
            kind = "approve_failed"
            refusals = _refusals(project, spec, state)
            refused = _result(cast(str, spec.id), refusals, state) if refusals else None
        except SpeconeError as error:
            refusal = Refusal(kind, str(error), False)
            data = {"id": ref, "approved": False, "refusals": [refusal.to_dict()]}
            results.append(Result(SCHEMA, {**data, "approval": None, "state": None}, 1, ""))
            continue
        if refused is None:
            refused = record(project, spec, by=by, note=args.note or "approved", identity=identity)
        results.append(refused)
    lines = []
    for result in results:
        refusals = result.data["refusals"]
        if not refusals:
            lines.append(f"{result.data['id']}: approved by {by}")
        else:
            reasons = "; ".join(f"({r['code']}) {r['message']}" for r in refusals)
            lines.append(f"{result.data['id']}: refused {reasons}")
    code = 1 if any(result.exit_code for result in results) else 0
    return Result(SCHEMA, {"results": [r.data for r in results]}, code, "\n".join(lines))


def _not_legacy_reason(project: Project, spec: Spec, state_exists: bool) -> str | None:
    "."














    from specone.adopt import generated_tool

    if generated_tool(spec.frontmatter.values if spec.frontmatter else None) is not None:
        return "(generated); the baseline is only for hand-written specs"
    if state_exists or not lost_state(project, cast(str, spec.id), spec=spec):
        return None
    return (
        "(it lost its state.json; its folder still holds specone records); "
        "the baseline is only for specs that never had one"
    )


def _baseline_one(
    project: Project,
    ref: str,
    by: str,
    identity: dict[str, str | None],
    issues: Callable[[], list[Issue]] | None = None,
) -> dict[str, Any]:
    "."














    def entry(
        spec_id: str, outcome: str, acs: list[str], refusals: list[Refusal], state: StateData | None
    ) -> dict[str, Any]:
        return {
            "id": spec_id,
            "approved": False,
            "outcome": outcome,
            "acs": acs,
            "refusals": [r.to_dict() for r in refusals],
            "approval": state_payload(state).get("approval") if state is not None else None,
            "state": state["state"] if state is not None else None,
        }

    loaded = load_specs(project)
    found = [s for s in select(*loaded, [ref])[0] if s.id is not None]
    try:
        spec = find_spec(project, ref, loaded)
    except SpeconeError as error:
        if not found:
            return entry(ref, "refused", [], [Refusal("unknown_spec", str(error), False)], None)

        acs = [ac.id for ac in found[0].acs if ac.id is not None]
        refusal = Refusal("validation_errors", str(error), False)
        return entry(cast(str, found[0].id), "refused", acs, [refusal], None)
    spec_id = cast(str, spec.id)
    acs = [ac.id for ac in spec.acs if ac.id is not None]
    try:
        path = state_path(project, spec_id, spec=spec)
        exists = path.exists()
        state = load_state(project, spec_id, spec=spec, path=path)
        reason = _not_legacy_reason(project, spec, exists)
    except SpeconeError as error:
        return entry(
            spec_id, "refused", acs, [Refusal("state_unreadable", str(error), False)], None
        )
    if reason is None and exists and not is_baseline_only(state):
        reason = f"(state {state['state']}); the baseline is only for specs without state.json"
    if reason is not None:
        message = f"{spec_id} is not a legacy spec {reason}"
        return entry(spec_id, "refused", acs, [Refusal("not_legacy", message, False)], state)
    if exists:
        if is_stale(spec, state):

            hint = (
                f"run `specone amend {spec_id} --note <why>`"
                if changed_acs(spec, state)
                else reapprove_hint(spec_id, state)
            )
            message = f"{stale_text(spec, state)}; {hint}"
            return entry(
                spec_id, "refused", acs, [Refusal("approval_stale", message, False)], state
            )
        return entry(spec_id, "unchanged", acs, [], state)
    found_issues = issues() if issues is not None else None
    refusals = [
        r for r in _refusals(project, spec, state, found_issues) if r.code != "not_in_spec_review"
    ]
    if refusals:
        return entry(spec_id, "refused", acs, refusals, state)
    with locked(local_file(project, f"{spec_id}.json")):
        if path.exists():
            current = load_state(project, spec_id, spec=spec, path=path)
            message = f"{spec_id} got a state.json while the baseline ran"
            return entry(spec_id, "refused", acs, [Refusal("not_legacy", message, False)], current)
        state = default_state(spec_id)
        state["approval"] = {
            **approval_record(project, spec, by=by, identity=identity),
            "baseline": True,
        }
        write_json_atomic(path, state)
    return entry(spec_id, "recorded", acs, [], state)


def _baseline_ids(project: Project) -> list[str]:
    "."









    specs, _failures = load_specs(project)
    ids = []
    for spec in sorted((s for s in specs if s.id is not None), key=lambda s: s.path):
        spec_id = cast(str, spec.id)
        try:
            path = state_path(project, spec_id, spec=spec)
            exists = path.exists()
            if _not_legacy_reason(project, spec, exists) is not None:
                continue
            if exists and not is_baseline_only(load_state(project, spec_id, spec=spec, path=path)):
                continue
        except SpeconeError:
            continue
        ids.append(spec_id)
    return list(dict.fromkeys(ids))


def _run_baseline(args: argparse.Namespace, project: Project, ids: list[str]) -> Result:
    "."














    if args.pr is not None or args.note is not None:
        raise UsageError(
            "--baseline takes no --pr or --note; "
            "usage: specone approve --baseline [<ID>...] [--by NAME]"
        )
    repeated = sorted({ref for ref in ids if ids.count(ref) > 1})
    if repeated:
        raise UsageError(f"each spec ID once; repeated: {', '.join(repeated)}")
    identity = git_identity(project)
    by = (args.by or "").strip() or (identity["name"] or "").strip()
    if not by:
        raise UsageError("no approver name: set git user.name, or give --by with your name")
    refs = ids or _baseline_ids(project)
    found: list[list[Issue]] = []

    def issues() -> list[Issue]:
        if not found:
            found.append(validate(project, refs)[0])
        return found[0]

    results = [_baseline_one(project, ref, by, identity, issues) for ref in refs]
    lines = []
    for result in results:
        approval = result["approval"] or {}
        if result["outcome"] == "recorded":
            lines.append(f"{result['id']}: baseline recorded for {len(result['acs'])} ACs by {by}")
        elif result["outcome"] == "unchanged":
            lines.append(
                f"{result['id']}: baseline already recorded by {approval.get('by')} "
                f"on {approval.get('at')}"
            )
        else:
            reasons = "; ".join(f"({r['code']}) {r['message']}" for r in result["refusals"])
            lines.append(f"{result['id']}: refused {reasons}")
    code = 1 if any(r["outcome"] == "refused" for r in results) else 0
    data = {"baseline": True, "results": results}
    return Result(SCHEMA, data, code, "\n".join(lines) or "no legacy specs")


def waiting_specs(project: Project) -> list[Spec]:
    "."








    specs, _failures = load_specs(project)
    waiting = []
    for spec in specs:
        if spec.id is None:
            continue
        try:
            state = load_state(project, spec.id)
        except SpeconeError:
            continue
        if state["state"] == "spec_review":
            waiting.append(spec)
    return waiting


def only_waiting(project: Project, spec_id: str) -> bool:
    "."








    waiting = waiting_specs(project)
    return len(waiting) == 1 and waiting[0].id == spec_id


def _picked(spec: Spec, by: str) -> dict[str, Any]:
    "."
    return {"title": _title(spec), "picked_by": by}


def _pick(project: Project) -> tuple[str, dict[str, Any], Result | None]:
    "."











    waiting = waiting_specs(project)
    if len(waiting) == 1:
        return cast(str, waiting[0].id), _picked(waiting[0], "only_waiting"), None
    if not waiting:
        refusal = Refusal("no_spec_waiting", "no spec is waiting for approval", False)
        return "", {}, _no_pick([refusal], [])
    branch = secrets.git_text(project.root, "branch", "--show-current") or ""
    matches = [s for s in waiting if branch and branch in spec_branches(cast(str, s.id))]
    if len(matches) == 1:
        return cast(str, matches[0].id), _picked(matches[0], "current_branch"), None
    candidates = [{"id": s.id, "title": _title(s)} for s in waiting]
    names = ", ".join(str(c["id"]) for c in candidates)
    message = f"several specs are waiting for approval ({names}); run `specone approve <ID>`"
    return "", {}, _no_pick([Refusal("several_waiting", message, False)], candidates)


def _title(spec: Spec) -> str:
    "."
    values = spec.frontmatter.values if spec.frontmatter else {}
    title = values.get("title")
    return title if isinstance(title, str) else ""


def _no_pick(refusals: list[Refusal], candidates: list[dict[str, Any]]) -> Result:
    "."








    data: dict[str, Any] = {
        "id": None,
        "approved": False,
        "refusals": [r.to_dict() for r in refusals],
        "approval": None,
        "state": None,
    }
    text = "nothing approved"
    if candidates:
        data["candidates"] = candidates
        text += "\n" + "\n".join(f"  {c['id']}: {c['title']}" for c in candidates)
    text += "".join(f"\nrefused ({r.code}): {r.message}" for r in refusals)
    return Result(SCHEMA, data, 1, text)


def _prechecked(
    project: Project, ref: str, picked: dict[str, Any] | None = None
) -> tuple[Spec, StateData, Result | None]:
    "."









    spec = find_spec(project, ref)
    spec_id = cast(str, spec.id)
    state = load_state(project, spec_id)
    refusals = _refusals(project, spec, state)
    return spec, state, _result(spec_id, refusals, state, picked) if refusals else None


def _run_pr(args: argparse.Namespace, project: Project) -> Result:
    "."













    from specone import approval

    if args.by is not None:
        raise UsageError("--pr takes the approver from the pull request review; drop --by")
    picked: dict[str, Any] | None = None
    ref = args.id
    if ref is None:
        ref, picked, refused = _pick(project)
        if refused is not None:
            return refused
    spec, state, refused = _prechecked(project, ref, picked)
    if refused is not None:
        return refused
    try:
        login, url = approval.pr_approver(project, spec, args.pr)
    except approval.PrRefusedError as error:
        return _result(cast(str, spec.id), [error.refusal], state, picked)
    note = f"approved in GitHub review {url}"
    if args.note:
        note = f"{args.note} ({note})"
    return record(project, spec, by=login, note=note, picked=picked)


def record(
    project: Project,
    spec: Spec,
    *,
    by: str,
    note: str,
    identity: dict[str, str | None] | None = None,
    picked: dict[str, Any] | None = None,
) -> Result:
    "."















    spec_id = cast(str, spec.id)
    approval = approval_record(project, spec, by=by, identity=identity)

    def set_approval(data: StateData) -> None:
        "."




        data["approval"] = approval

    outcome: MoveResult = apply_move(
        project, spec, "approved", by=by, note=note, via="approve", mutate=set_approval
    )
    if not outcome.moved:
        return _result(spec_id, outcome.refusals, outcome.state, picked)
    _close_review_request(spec)
    source = amend_source(outcome.state)
    if source is None:
        return _result(spec_id, [], outcome.state, picked)
    return _amend_path(project, spec, source, by, picked)


def _amend_path(
    project: Project, spec: Spec, source: str, by: str, picked: dict[str, Any] | None
) -> Result:
    "."














    spec_id = cast(str, spec.id)
    note = f"amend proof from {source}"
    try:
        outcome = apply_move(
            project,
            spec,
            "verifying",
            by=by,
            note=note,
            via="approve",
            mutate=amend_mutate(project, spec),
        )
        why = "; ".join(r.message for r in outcome.refusals)
    except SpeconeError as error:
        outcome, why = None, str(error)
    if outcome is not None and outcome.moved:
        run = outcome.state["runs"][-1]
        return _result(spec_id, [], outcome.state, picked, (run, f"{note}: now in verifying"))
    line = (
        f"stays in approved: {why}; the build goes on as usual (plan, implement, red, green), "
        f"or `{cli_launcher(project)} state set {spec_id} verifying` retries once {source} "
        "has a proof"
    )
    return _result(spec_id, [], load_state(project, spec_id), picked, (None, line))


def approval_record(
    project: Project, spec: Spec, *, by: str, identity: dict[str, str | None] | None = None
) -> dict[str, Any]:
    "."











    return {
        "by": by,
        "at": now_iso(),
        "hash": spec_hash(spec),
        "ac_hashes": ac_hashes(spec),
        "hash_version": HASH_VERSION,
        "test_hash": test_hash(spec),
        "test_field_hashes": test_field_hashes(spec),
        "git": git_identity(project) if identity is None else identity,
    }


def git_identity(project: Project) -> dict[str, str | None]:
    "."








    inside = secrets.git(project.root, "rev-parse", "--is-inside-work-tree")
    if inside is None or inside.strip() != b"true":
        return {"name": None, "email": None}

    def value(key: str) -> str | None:
        return secrets.git_text(project.root, "config", key)

    return {"name": value("user.name"), "email": value("user.email")}


def _close_review_request(spec: Spec) -> None:
    "."







    request = spec.path.parent / REVIEW_REQUEST
    if request.is_file():
        with contextlib.suppress(OSError):
            os.replace(request, request.with_name(REVIEW_REQUEST_DONE))
