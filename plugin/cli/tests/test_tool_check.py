"""Tests for `scripts/tool_check.py`, the per-tool end-to-end check.

ROADMAP Step 1.7 (easy-on-every-platform item 5): for each supported tool,
`specone init --tools <tool>` places the skills in that tool's documented
folder, a spec written by hand from the template validates, and no model
is called (INSTALL-ANY-TOOL-AC02).
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import TestCase, mock

from tests.schema_check import check, load_schema

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "tool_check.py"


def load_script() -> ModuleType:
    """Imports `scripts/tool_check.py` from its file."""
    spec = importlib.util.spec_from_file_location("specone_tool_check", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["specone_tool_check"] = module
    spec.loader.exec_module(module)
    return module


TOOL_CHECK = load_script()


def supported_tools() -> tuple[str, ...]:
    """The tools `specone init --tools` supports (TOOL-CHECK-ALL-AC01)."""
    from specone.tools import TOOL_NAMES

    return tuple(TOOL_NAMES)


def run_main_all(args: list[str]) -> tuple[int, str]:
    """Runs the script's main; returns (exit code, stdout + stderr)."""
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = TOOL_CHECK.main(args)
    return code, out.getvalue() + err.getvalue()


def run_main(args: list[str]) -> tuple[int, str]:
    """Runs the script's main; returns (exit code, stdout)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = TOOL_CHECK.main(args)
    return code, out.getvalue()


class ToolCheckTest(TestCase):
    """INSTALL-ANY-TOOL-AC02 end to end, one temp project per tool."""

    def test_INSTALL_ANY_TOOL_AC02_every_supported_tool_passes(self) -> None:
        code, out = run_main(["--json"])
        report: dict[str, Any] = json.loads(out)
        self.assertEqual(check(report, load_schema("tool-check-1")), [])
        self.assertEqual(code, 0, out)
        names = [t["tool"] for t in report["tools"]]
        # TOOL-CHECK-ALL-AC01: every supported tool, in the CLI's order.
        self.assertEqual(names, list(supported_tools()))
        skills = len(list((REPO / "plugin" / "skills").glob("*/SKILL.md")))
        for item in report["tools"]:
            with self.subTest(tool=item["tool"]):
                self.assertEqual(item["problems"], [])
                self.assertEqual(item["skills"], skills)
                self.assertIn(item["folder"], TOOL_CHECK.DOCUMENTED[item["tool"]][0])
                self.assertEqual(item["validate_errors"], 0)

    def test_INSTALL_ANY_TOOL_AC02_wrong_folder_names_the_tool_and_exits_1(self) -> None:
        wrong = {**TOOL_CHECK.DOCUMENTED, "codex": ((".codex/skills",), "test")}
        with mock.patch.object(TOOL_CHECK, "DOCUMENTED", wrong):
            code, out = run_main(["--tools", "codex"])
        self.assertEqual(code, 1)
        self.assertIn("FAIL codex:", out)
        self.assertIn(".agents/skills", out)

    def test_INSTALL_ANY_TOOL_AC02_unknown_tool_exits_2(self) -> None:
        code, _ = run_main(["--tools", "vim"])
        self.assertEqual(code, 2)

    def test_INSTALL_ANY_TOOL_AC02_spec_from_template_has_no_placeholder(self) -> None:
        text = TOOL_CHECK.spec_from_template("demo")
        self.assertNotIn("{{", text)
        self.assertNotIn("...", text)
        self.assertIn(f"### {TOOL_CHECK.SPEC_ID}-AC01:", text)
        self.assertIn("app: demo", text)

    def test_INSTALL_ANY_TOOL_AC02_changed_template_is_a_problem(self) -> None:
        with mock.patch.object(TOOL_CHECK, "TEMPLATE", REPO / "README.md"):
            code, out = run_main(["--tools", "codex"])
        self.assertEqual(code, 1)
        self.assertIn("template", out)

    def test_INSTALL_ANY_TOOL_AC02_text_report_lists_each_tool(self) -> None:
        code, out = run_main(["--tools", "claude, copilot"])
        self.assertEqual(code, 0, out)
        skills = len(list((REPO / "plugin" / "skills").glob("*/SKILL.md")))
        self.assertIn(f"ok   claude: {skills} skills in .claude/skills", out)
        self.assertIn("tool check: 2 tools, 0 failed", out)


class ToolCheckAllTest(TestCase):
    """TOOL-CHECK-ALL-AC01: the check covers every tool in `TOOL_NAMES`."""

    def test_TOOL_CHECK_ALL_AC01_documented_covers_every_supported_tool(self) -> None:
        missing = [t for t in supported_tools() if t not in TOOL_CHECK.DOCUMENTED]
        self.assertEqual(missing, [], "tools with no DOCUMENTED entry")

    def test_TOOL_CHECK_ALL_AC01_documented_entries_cite_https_docs(self) -> None:
        for tool, (folders, source) in TOOL_CHECK.DOCUMENTED.items():
            with self.subTest(tool=tool):
                self.assertTrue(folders, "no documented folder")
                self.assertTrue(source.startswith("https://"), source)

    def test_TOOL_CHECK_ALL_AC01_default_run_checks_every_supported_tool(self) -> None:
        code, out = run_main(["--json"])
        self.assertEqual(code, 0, out)
        report: dict[str, Any] = json.loads(out)
        self.assertEqual([t["tool"] for t in report["tools"]], list(supported_tools()))

    def test_TOOL_CHECK_ALL_AC01_supported_tool_missing_from_table_exits_1(self) -> None:
        tools = supported_tools()
        dropped = tools[-1]
        table = {t: v for t, v in TOOL_CHECK.DOCUMENTED.items() if t != dropped}
        with mock.patch.object(TOOL_CHECK, "DOCUMENTED", table):
            code, out = run_main_all([])
        self.assertEqual(code, 1, out)
        self.assertIn(dropped, out)
