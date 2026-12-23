#!/usr/bin/env python3
"""End-to-end check per supported AI tool, with no model calls.

ROADMAP Step 1.7 (easy-on-every-platform item 5, INSTALL-ANY-TOOL-AC02).
For each tool: a new temp project (git, a `package.json`), `specone init
--tools <tool> --json`; every placed `specone-*` skill must sit in a folder
that tool's docs name (the table below, taken from
`docs/research/plugin-formats.md` sections 5 and 5e, with the windsurf,
cline, opencode and zed entries read from each tool's docs on 2026-12-09,
each entry citing its URL; kept apart from `specone/tools.py` on purpose,
so a wrong folder there is caught here), hold a
`SKILL.md` whose `name` is the folder name, and the count must equal the
plugin's skills. Then a spec is written by hand from the CLI's spec
template (`SPEC_TEMPLATE` in `specone/workflow.py`) and `specone validate --json` must exit 0
with no errors.

Usage:
    python3 scripts/tool_check.py [--tools claude,codex,...] [--json]

With no `--tools`, every tool in `specone.tools.TOOL_NAMES` is checked.

Exit codes: 0 every tool passes, 1 a tool fails or a supported tool has no
DOCUMENTED entry, 2 unknown tool name.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
CLI_SRC = REPO / "plugin" / "cli" / "src"
PORTABLE = "plugin/cli/src/specone/templates/skills"
SPEC_ID = "TOOLCHECK"
# Project skills folders each tool's docs name (read 2026-12-01; research note
# sections 5 and 5e; windsurf, cline, opencode and zed read 2026-12-09). Any
# folder here is fine; specone places one of them.
DOCUMENTED: dict[str, tuple[tuple[str, ...], str]] = {
    "claude": ((".claude/skills",), "https://code.claude.com/docs/en/skills"),
    "codex": ((".agents/skills",), "https://developers.openai.com/codex/skills"),
    "cursor": (
        (".agents/skills", ".cursor/skills", ".claude/skills", ".codex/skills"),
        "https://cursor.com/docs/skills",
    ),
    "gemini": ((".agents/skills", ".gemini/skills"), "https://geminicli.com/docs/cli/skills/"),
    "copilot": (
        (".agents/skills", ".github/skills", ".claude/skills"),
        "https://docs.github.com/en/copilot/concepts/agents/about-agent-skills",
    ),
    "antigravity": ((".agents/skills",), "https://antigravity.google/docs/skills"),
    "windsurf": (
        (".agents/skills", ".devin/skills", ".windsurf/skills"),
        "https://docs.devin.ai/desktop/cascade/skills",
    ),
    "cline": (
        (".cline/skills", ".clinerules/skills", ".claude/skills"),
        "https://docs.cline.bot/features/skills",
    ),
    "opencode": (
        (".agents/skills", ".opencode/skills", ".claude/skills"),
        "https://opencode.ai/docs/skills/",
    ),
    "zed": ((".agents/skills",), "https://zed.dev/docs/ai/skills"),
}
_NAME_RE = re.compile(r"^name:\s*(\S+)\s*$", re.MULTILINE)
_FILLS = {
    "<short title>": "Tool check works",
    "- **Given** ...": "- **Given** a project set up with `specone init --tools`",
    "- **When** ...": "- **When** `specone validate` runs",
    "- **Then** ...": "- **Then** it reports no errors",
    "- When ..., the system shall ...": "- When validate runs, the system shall report no errors.",
    "## Users and scenarios\n\n<!-- Who uses it and the main situations, in plain language. -->"
    "\n\n-\n": "## Users and scenarios\n\n- A developer checks a new tool setup.\n",
    "## Constraints and non-goals\n\n<!-- Limits the solution must respect, and what this spec "
    "deliberately does not cover. -->\n\n-\n": "## Constraints and non-goals\n\n- None.\n",
}


def spec_from_template(app: str) -> str:
    """Fills the feature-spec template by hand, as a user would.

    Args:
        app: The app name for the `app` field.

    Returns:
        The spec text.

    Raises:
        ValueError: When the template no longer has a part this check fills.
    """
    text = template_text()
    for old, new in _FILLS.items():
        if old not in text:
            raise ValueError(f"template changed: {old.splitlines()[0]!r} not found")
        text = text.replace(old, new)
    values = {
        "ID": SPEC_ID,
        "TITLE": "Tool check",
        "OWNER": "qa",
        "APP": app,
        "DATE": _dt.date.today().isoformat(),
    }
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    if "{{" in text:
        raise ValueError("template changed: a {{...}} placeholder is left")
    return text.replace(
        "## Purpose\n\n", "## Purpose\n\nChecks one tool's setup end to end.\n\n", 1
    )


def _specone(root: Path, *args: str) -> tuple[int, dict[str, Any] | None]:
    """Runs the repo's CLI with `--json --root`; returns (exit code, payload or None)."""
    env = {**os.environ, "PYTHONPATH": str(CLI_SRC)}
    proc = subprocess.run(  # noqa: S603 (fixed argv, no shell)
        [sys.executable, "-P", "-m", "specone", *args, "--json", "--root", str(root)],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        return proc.returncode, None
    return proc.returncode, payload if isinstance(payload, dict) else None


def check_tool(tool: str, tmp: Path) -> dict[str, Any]:
    """Runs the check for one tool in a new project under `tmp`.

    Args:
        tool: The `--tools` name.
        tmp: An empty folder.

    Returns:
        `{tool, folder, skills, validate_errors, problems}`.
    """
    root = tmp / f"proj-{tool}"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=False, capture_output=True)  # noqa: S603, S607
    (root / "package.json").write_text('{"name": "demo", "version": "1.0.0"}\n', encoding="utf-8")
    result: dict[str, Any] = {
        "tool": tool,
        "folder": None,
        "skills": 0,
        "validate_errors": None,
        "problems": [],
    }
    problems: list[str] = result["problems"]
    code, init = _specone(root, "init", "--tools", tool)
    if code != 0 or init is None:
        problems.append(f"specone init --tools {tool} exited {code}")
        return result
    folders, source = DOCUMENTED[tool]
    items = [i for i in init.get("tools", []) if i.get("tool") == tool]
    for item in items:
        path = str(item.get("path", ""))
        folder = path.rsplit("/", 1)[0] if "/" in path else ""
        result["folder"] = folder
        if folder not in folders:
            problems.append(
                f"{path} is not in a folder the docs name ({', '.join(folders)}; {source})"
            )
        if item.get("method") not in ("link", "copy"):
            problems.append(f"{path}: method {item.get('method')}")
        skill = root / path / "SKILL.md"
        found = _NAME_RE.search(skill.read_text(encoding="utf-8")) if skill.is_file() else None
        if found is None or found.group(1) != path.rsplit("/", 1)[-1]:
            problems.append(f"{path}/SKILL.md missing or its name is not the folder name")
    result["skills"] = len(items)
    # OWNER-COMMANDS-AC02: the owner's skills have no portable copy.
    expected = len(list((REPO / PORTABLE).glob("specone-*/SKILL.md")))
    if len(items) != expected:
        problems.append(f"{len(items)} skills placed, {expected} expected")
    apps = init.get("apps") or [{}]
    try:
        text = spec_from_template(str(apps[0].get("name", "demo")))
    except ValueError as err:
        problems.append(str(err))
        return result
    spec = root / "specs" / "features" / "toolcheck" / "spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(text, encoding="utf-8")
    code, report = _specone(root, "validate")
    errors = (report or {}).get("counts", {}).get("errors")
    result["validate_errors"] = errors if isinstance(errors, int) else None
    if code != 0 or errors != 0:
        issues = [
            i.get("message")
            for i in (report or {}).get("issues", [])
            if i.get("severity") == "error"
        ]
        problems.append(f"specone validate exited {code}: {'; '.join(map(str, issues))}")
    return result


def template_text() -> str:
    """The CLI's spec template, the one source (D0060)."""
    if str(CLI_SRC) not in sys.path:
        sys.path.insert(0, str(CLI_SRC))
    from specone.workflow import SPEC_TEMPLATE

    return SPEC_TEMPLATE


def supported_tools() -> tuple[str, ...]:
    """The tools `specone init --tools` supports, in the CLI's order."""
    if str(CLI_SRC) not in sys.path:
        sys.path.insert(0, str(CLI_SRC))
    from specone.tools import TOOL_NAMES

    return tuple(TOOL_NAMES)


def main(argv: Sequence[str] | None = None) -> int:
    """Checks each tool and prints the report.

    Args:
        argv: The arguments (default `sys.argv[1:]`).

    Returns:
        0 all pass, 1 a tool fails or has no DOCUMENTED entry, 2 unknown tool.
    """
    supported = supported_tools()
    parser = argparse.ArgumentParser(description="End-to-end check per AI tool (no model).")
    parser.add_argument("--tools", default=",".join(supported), help="comma-separated")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    tools = [t.strip() for t in args.tools.split(",") if t.strip()]
    unknown = [t for t in tools if t not in supported]
    if unknown or not tools:
        print(
            f"error: unknown tool: {', '.join(unknown)}; valid: {', '.join(supported)}",
            file=sys.stderr,
        )
        return 2
    undocumented = [t for t in tools if t not in DOCUMENTED]
    if undocumented:
        print(
            f"error: no documented folder for: {', '.join(undocumented)}; "
            "add it to DOCUMENTED in scripts/tool_check.py",
            file=sys.stderr,
        )
        return 1
    with tempfile.TemporaryDirectory(prefix="specone-tool-check-") as tmp:
        results = [check_tool(t, Path(tmp)) for t in tools]
    failed = [r for r in results if r["problems"]]
    if args.json:
        print(
            json.dumps(
                {"schema": "specone.tool-check/1", "ok": not failed, "tools": results}, indent=2
            )
        )
    else:
        for r in results:
            if r["problems"]:
                print(f"FAIL {r['tool']}: {'; '.join(r['problems'])}")
            else:
                print(f"ok   {r['tool']}: {r['skills']} skills in {r['folder']}, spec validates")
        print(f"tool check: {len(results)} tools, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
