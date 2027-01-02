"""`specone status`: what each spec needs next (spec: CLI-WORKFLOW-AC06)."""

from __future__ import annotations

import argparse
from typing import Any, cast

from specone.adopt import TOOL_NAMES, generated_tool
from specone.approve import open_questions
from specone.command import Result, Subparsers, add_command
from specone.findings import open_blockers
from specone.project import Project, skill_ref
from specone.spec import Spec, load_specs
from specone.state import (
    StateData,
    cli_launcher,
    is_baseline_only,
    load_state,
    lost_state,
    spec_warnings,
    state_path,
    warning_lines,
)
from specone.trace import scan_tests
from specone.workflow import load_design

SCHEMA = "specone.status/1"
WAITING = ("blocked_question", "developer_review", "approval", "open_blockers", "build", "none")

# The states `--open` counts instead of listing (LEAN-OUTPUT-AC03).
FINISHED = ("done", "cancelled", "legacy")


def waiting_for(spec: Spec, state: StateData) -> str:
    """Tells what a spec waits for: the first value of `WAITING` that applies.

    Args:
        spec: The spec.
        state: The spec's state data.

    Returns:
        One of `WAITING`.
    """
    if generated_tool(spec.frontmatter.values if spec.frontmatter else None):
        return "none"  # CLI-WORKFLOW-AC06: the host tool owns the flow
    if state["state"] == "blocked":
        return "blocked_question"
    if state["state"] == "spec_review":
        if (spec.path.parent / "review-request.md").exists():
            return "developer_review"
        return "approval"
    if open_blockers(spec):
        return "open_blockers"
    if state["state"] == "approved":
        return "build"
    return "none"


def spec_status(project: Project, spec: Spec, tested: set[str]) -> dict[str, Any]:
    """Builds one status row.

    Args:
        project: The project.
        spec: The spec (must have an ID).
        tested: AC IDs mentioned by tests.

    Returns:
        The row as in `specone.status/1`.
    """
    spec_id = cast(str, spec.id)
    state = load_state(project, spec_id, spec=spec)
    ac_ids = [ac.id for ac in spec.acs if ac.id is not None]
    design = load_design(spec)
    title = spec.frontmatter.values.get("title") if spec.frontmatter else None
    host_tool = generated_tool(spec.frontmatter.values if spec.frontmatter else None)
    legacy = host_tool is None and (
        is_baseline_only(state)  # LEGACY-BASELINE-AC05
        or (
            not state_path(project, spec_id, spec=spec).exists()
            and not lost_state(project, spec_id, spec=spec)  # LEGACY-SPECS-AC04
        )
    )
    row: dict[str, Any] = {
        "id": spec_id,
        "title": title if isinstance(title, str) else "",
        "status": spec.status,
        "state": "legacy" if legacy else state["state"],  # LEGACY-SPECS-AC02
        "lane": state["lane"],
        "acs": len(ac_ids),
        "tested_acs": sum(1 for ac_id in ac_ids if ac_id in tested),
        "open_questions": len(open_questions(spec)),
        "tasks_done": design.done if design else None,
        "tasks_total": design.total if design else None,
        "waiting_for": waiting_for(spec, state),
        "adopted": host_tool is not None,
        "host_tool": host_tool,
    }
    runs = state.get("runs")
    last = runs[-1] if isinstance(runs, list) and runs else None
    if isinstance(last, dict) and isinstance(last.get("proven_by"), str):
        row["proven_by"] = last["proven_by"]  # VERIFY-ONCE-AC04: the status skill's mark
    return row


def status_rows(project: Project) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Builds the status rows of every spec with a valid ID (PLUGIN-BASE-AC04).

    Args:
        project: The project.

    Returns:
        The rows: those waiting for the user (`waiting_for` other than
        `none`) first, then the rest; each group sorted by ID. Then the
        warnings for the specs it cannot show and for shared IDs
        (INPUT-ROBUST-AC02).
    """
    specs, warnings = spec_warnings(project, *load_specs(project))
    if not specs:
        return [], warnings
    tested = {m.ac_id for m in scan_tests(project, specs).mentions}
    rows = [spec_status(project, s, tested) for s in specs]
    return sorted(rows, key=lambda r: (r["waiting_for"] == "none", r["id"])), warnings


def register(subparsers: Subparsers) -> None:
    """Registers `specone status`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "status", "show what each spec needs next")
    parser.add_argument(
        "--open",
        action="store_true",
        help="list only the specs that are open or wait for you, and count the rest",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone status`.

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.status/1` result (always exit 0), with `warnings`
        when a spec cannot be shown or two share an ID (INPUT-ROBUST-AC02).
    """
    from specone.claims import Claims

    rows, warnings = status_rows(project)
    claims = Claims(project)
    counts: dict[str, int] = {}
    no_spec = not rows
    if args.open:  # LEAN-OUTPUT-AC03
        rest = [
            r
            for r in rows
            if r["state"] in FINISHED
            and r["waiting_for"] == "none"
            and not r["adopted"]
            # Another folder may still build a spec that is finished here.
            and (not (claim := claims.read(r["id"])) or claim.get("finished"))
        ]
        rows = [r for r in rows if r not in rest]
        counts = {s: n for s in FINISHED if (n := sum(r["state"] == s for r in rest))}
    # E2E-FIXES-AC08: no SPEC STATUS column; `--json` keeps `status`.
    table = [("ID", "STATE", "LANE", "TESTED", "WAITING FOR")]
    table += [
        (
            r["id"],
            f"adopted ({TOOL_NAMES[r['host_tool']]})" if r["adopted"] else r["state"],
            "-" if r["adopted"] else r["lane"],
            f"{r['tested_acs']}/{r['acs']}",
            r["waiting_for"],
        )
        for r in rows
    ]
    for r in rows:
        r.pop("host_tool")
    widths = [max(len(row[i]) for row in table) for i in range(len(table[0]))]
    lines = [
        "  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() for row in table
    ]
    if no_spec:
        text = (
            f"no specs; write the first one: {skill_ref(project, 'spec')} "
            f'(or {cli_launcher(project)} new <ID> --title "<title>")'
        )
    elif not rows:
        text = "No open specs."
    else:
        for row in rows:
            sid = row["id"]
            if message := claims.describe(sid, row, claims.read(sid)):
                lines.append(f"{sid}: {message}")
        text = "\n".join(lines)
    if counts:
        listed = ", ".join(f"{n} {state}" for state, n in counts.items())
        text += f"\nNot listed: {listed}. To see them: {cli_launcher(project)} status"
    text = "\n".join([text, *warning_lines(warnings)])
    # INPUT-ROBUST-AC02: with no broken spec the output is unchanged (no `warnings` key;
    # FAST-STATUS-AC02 goldens).
    data: dict[str, Any] = {"specs": rows}
    if args.open:
        data["counts"] = counts
    if warnings:
        data["warnings"] = warnings
    return Result(SCHEMA, data, 0, text)
