"""Shared fixtures for the Step 1.2 tests (state, findings, approve, workflow).

Also used by the metrics and context tests.

Builds spec and design files, writes and reads state files, and runs the CLI
with `--json` (CLI-STATE-AC01 design, `flow_support.py`).

AC IDs in fixtures are built from parts so that tracing this repository does
not count them as mentions of real ACs.
"""

from __future__ import annotations

import json
import re
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from tests.schema_check import check, load_schema
from tests.support import run_cli

SPECS = "specs/features"

GWT = "- **Given** a thing\n- **When** it runs\n- **Then** it works\n"


def ac_ids(spec_id: str, count: int) -> list[str]:
    """Builds the AC IDs of a fixture spec.

    Args:
        spec_id: The spec ID.
        count: The number of ACs.

    Returns:
        `<spec_id>-AC01` up to `<spec_id>-AC<count>`.
    """
    return [f"{spec_id}-AC{num:02d}" for num in range(1, count + 1)]


def spec_rel(spec_id: str, name: str = "spec.md") -> str:
    """Returns the POSIX path of a file in a spec folder, relative to the root.

    Args:
        spec_id: The spec ID; its folder is the lower-cased ID.
        name: The file name inside the spec folder.

    Returns:
        The relative path.
    """
    return f"{SPECS}/{spec_id.lower()}/{name}"


def spec_md(
    spec_id: str,
    *,
    acs: int = 2,
    app: str | None = None,
    open_questions: Sequence[str] = (),
    status: str = "draft",
) -> str:
    """Builds a valid `spec.md`.

    Args:
        spec_id: The `id` field.
        acs: The number of ACs (`<ID>-AC01` and up).
        app: The `app` field, or None to leave it out.
        open_questions: Unchecked open questions (`- [ ] q`).
        status: The `status` field.

    Returns:
        The spec text.
    """
    front = f"id: {spec_id}\ntitle: A test spec\nstatus: {status}\nowner: tester\n"
    if app is not None:
        front += f"app: {app}\n"
    ac_text = "".join(
        f"### {ac}: Behaviour {num}\n\n{GWT}\n"
        for num, ac in enumerate(ac_ids(spec_id, acs), start=1)
    )
    questions = "".join(f"- [ ] {q}\n" for q in open_questions)
    return (
        f"---\n{front}---\n\n# {spec_id} title\n\n"
        "## Purpose\n\nWhy this exists.\n\n"
        f"## Acceptance criteria\n\n{ac_text}"
        "## Constraints and non-goals\n\n- None.\n\n"
        f"## Open questions\n\n{questions}\n"
        "## History\n\n- Created.\n"
    )


def design_md(spec_id: str, acs: Sequence[str], *, done: int = 0, total: int = 2) -> str:
    """Builds a `design.md` whose Tasks mention the given ACs.

    Args:
        spec_id: The spec ID (used in the title).
        acs: The AC IDs every task covers.
        done: How many of the tasks are checked.
        total: The number of tasks.

    Returns:
        The design text with a Files to change table and a Tasks section.
    """
    covers = ", ".join(acs)
    tasks = "".join(
        f"- [{'x' if num <= done else ' '}] 1.{num} Task {num} (covers: {covers}; "
        "new pattern: fixture)\n"
        for num in range(1, total + 1)
    )
    return (
        f"# Design: {spec_id}\n\n"
        "## Approach\n\nSimple.\n\n"
        "## Files to change\n\n"
        "| File | Change | ACs |\n|---|---|---|\n"
        f"| `src/app.py` | New | {covers} |\n\n"
        f"## Tasks\n\n{tasks}\n"
        "## Risks\n\n- None.\n"
    )


def default_state(spec_id: str) -> dict[str, Any]:
    """Returns the default state file content.

    Args:
        spec_id: The spec ID.

    Returns:
        A `draft`, `full` state with no approval, runs or history.
    """
    return {
        "schema_version": 1,
        "id": spec_id,
        "state": "draft",
        "lane": "full",
        "approval": None,
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": [],
    }


def state_file(root: Path, spec_id: str) -> Path:
    """Returns the path of a spec's state file.

    Args:
        root: The project root.
        spec_id: The spec ID.

    Returns:
        `root/<specs>/<id-lower>/state.json` (D0045).
    """
    return root / spec_rel(spec_id, "state.json")


def write_state(root: Path, spec_id: str, **fields: Any) -> Path:
    """Writes a state file: the default state updated with some fields.

    Args:
        root: The project root.
        spec_id: The spec ID.
        **fields: State fields to set.

    Returns:
        The path of the written file.
    """
    data = default_state(spec_id)
    data.update(fields)
    path = state_file(root, spec_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def read_state(root: Path, spec_id: str) -> dict[str, Any]:
    """Reads a state file.

    Args:
        root: The project root.
        spec_id: The spec ID.

    Returns:
        The parsed JSON object.
    """
    data: dict[str, Any] = json.loads(state_file(root, spec_id).read_text(encoding="utf-8"))
    return data


def json_out(argv: Sequence[str]) -> tuple[int, dict[str, Any]]:
    """Runs the CLI in-process with `--json` and parses its stdout.

    Args:
        argv: Arguments without the program name; `--json` is added at the end.

    Returns:
        The exit code and the parsed JSON payload.

    Raises:
        AssertionError: When stdout is not a JSON object.
    """
    code, out, err = run_cli([*argv, "--json"])
    try:
        payload = json.loads(out)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"stdout is not JSON: {out!r}; stderr: {err!r}") from exc
    if not isinstance(payload, dict):
        raise AssertionError(f"stdout is not a JSON object: {out!r}")
    return code, payload


def status_rows(case: unittest.TestCase, root: Path) -> dict[str, dict[str, Any]]:
    """Runs `specone status --json`, checks it and indexes the rows by ID.

    Checks exit code 0, the `status-1` schema and the `specone.status/1` tag.

    Args:
        case: The running test, for its assertions.
        root: The project root.

    Returns:
        Spec ID to its row.
    """
    code, payload = json_out(["status", "--root", str(root)])
    case.assertEqual(code, 0, payload)
    case.assertEqual(check(payload, load_schema("status-1")), [], payload)
    case.assertEqual(payload["schema"], "specone.status/1")
    return {row["id"]: row for row in payload["specs"]}


def _run(phase: str, exit_code: int, move_index: int) -> dict[str, Any]:
    """Builds one matched test run record.

    Args:
        phase: `red` or `green`.
        exit_code: The command's exit code.
        move_index: `len(history)` when the run started.

    Returns:
        A run dict as in the state file contract.
    """
    return {
        "phase": phase,
        "command": "python -m unittest",
        "cwd": ".",
        "exit_code": exit_code,
        "timed_out": False,
        "matched": True,
        "commit": None,
        "dirty": None,
        "duration_s": 0.5,
        "started_at": "2026-12-01T10:00:00Z",
        "output_tail": "",
        "move_index": move_index,
    }


def green_runs(move_index: int) -> list[dict[str, Any]]:
    """Returns a matched red run followed by a matched green run.

    Args:
        move_index: The `move_index` of both runs.

    Returns:
        Two run dicts that satisfy the red-before-green guard.
    """
    return [_run("red", 1, move_index), _run("green", 0, move_index)]


def portable_skill_text(name: str) -> str:
    """Returns the portable `specone-<name>/SKILL.md` that `make skills` renders.

    Args:
        name: The plugin skill folder name, such as `spec`.

    Returns:
        The rendered text (INSTALL-ANY-TOOL-AC06: commands as `specone-<name>`).
    """
    from specone.tools import render_portable

    skills = Path(__file__).resolve().parents[2] / "skills"
    return render_portable(skills / name)["SKILL.md"].decode("utf-8")


TRIMMED_SKILLS = ("implement", "review", "verify", "done")


def with_parts(path: Path) -> str:
    """Reads a file; for a trimmed skill's `SKILL.md`, adds its on-demand parts.

    SKILL-TRIM moved full-lane and failure-only text from the route skills
    into part files that the skill tells the agent to read at that point.

    Args:
        path: Any file; only `SKILL.md` of the trimmed skills (plugin or
            portable copy) gets its sibling parts appended.

    Returns:
        The file text, then each sibling `.md` part, joined by newlines.
    """
    text = path.read_text(encoding="utf-8")
    if path.name == "SKILL.md" and path.parent.name.removeprefix("specone-") in TRIMMED_SKILLS:
        for part in sorted(path.parent.glob("*.md")):
            if part.name != "SKILL.md":
                text += "\n" + part.read_text(encoding="utf-8")
    return text


def parts_text(skill_md: Path) -> str:
    """Joins the on-demand part files that sit next to a skill's `SKILL.md`.

    Args:
        skill_md: The skill's `SKILL.md`.

    Returns:
        The text of every other `.md` file of the folder, sorted by name.
    """
    return "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted(skill_md.parent.glob("*.md"))
        if p.name != "SKILL.md"
    )


STEP_START = re.compile(r"^\d+\. \*\*", re.M)
PART_LINK = re.compile(r"\]\(([A-Za-z0-9_-]+\.md)\)")


def with_linked_parts(skill_md: Path) -> str:
    """Reads a `SKILL.md` with each part it links read in place.

    A part file (`[upgrades.md](upgrades.md)`) is read on demand by the step
    that links it, so its text counts as part of that step: it is joined in
    where that numbered step ends, with its headings made plain lines. Links
    inside a joined part are followed too, and each part is joined once, at its
    first link. The shared `questions.md` rule is left out.

    Args:
        skill_md: The skill's `SKILL.md` (plugin or portable copy).

    Returns:
        The text with the linked parts joined in.
    """
    text = skill_md.read_text(encoding="utf-8")
    seen = {"SKILL.md", "questions.md"}
    while link := next((m for m in PART_LINK.finditer(text) if m.group(1) not in seen), None):
        seen.add(link.group(1))
        part = skill_md.parent / link.group(1)
        if not part.is_file():
            continue
        body = re.sub(r"^#+ ", "", part.read_text(encoding="utf-8"), flags=re.M)
        found = STEP_START.search(text, link.start())
        at = found.start() if found else len(text)
        text = f"{text[:at]}{body}\n{text[at:]}"
    return text
