"""Live test of specone in Antigravity CLI (spec: TOOL-LIVE-AGY).

AC01: Antigravity is a fourth tool row.
AC02: a missing or signed-out `agy` is skipped.
AC03: the run is scored and published like the others.

Reuses TOOL-LIVE's fake-tool harness (`test_tool_live.LiveBase`); the fake
`agy` also answers `agy login --status`. No network, no model.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

HERE = Path(__file__).resolve().parent


def _load_base() -> ModuleType:
    """Imports the TOOL-LIVE test module from its file (its harness only)."""
    path = HERE / "test_tool_live.py"
    spec = importlib.util.spec_from_file_location("specone_test_tool_live", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["specone_test_tool_live"] = module
    spec.loader.exec_module(module)
    return module


base = _load_base()
OLD_LOGIN = 'if args[:2] == ["login", "status"]:\n'
NEW_LOGIN = (
    'if args[:2] in (["login", "status"], ["login", "--status"]):\n'
    '    time.sleep(conf.get("login_sleep", 0))\n'
)
if OLD_LOGIN not in base.FAKE:
    raise ImportError("test_tool_live.FAKE changed its login check")
FAKE = base.FAKE.replace(OLD_LOGIN, NEW_LOGIN)
VALIDATE = base.VALIDATE
PROMPT = "Use the specone-spec" + base.PROMPT_TAIL
INSTALL = "curl -fsSL https://antigravity.google/cli/install.sh | bash"


def agy_call(command: str) -> str:
    """An `agy` `stream-json` shell tool call."""
    return json.dumps(
        {"type": "tool_use", "tool_name": "run_command", "parameters": {"command": command}}
    )


def passing(**extra: Any) -> dict[str, Any]:
    """A fake `agy` run that writes a valid spec in spec_review and runs validate."""
    return {"mode": "pass", "events": [agy_call(VALIDATE)], **extra}


class AgyBase(base.LiveBase):
    """TOOL-LIVE's harness with a fake that also answers `login --status`."""

    def setUp(self) -> None:
        """Same as TOOL-LIVE's setUp, with the `login --status` fake."""
        super().setUp()
        git = shutil.which("git") or "git"
        self.fake = FAKE.format(
            python=sys.executable,
            git=git,
            scripts=str(base.REPO / "scripts"),
            cli=str(base.CLI_SRC),
        )


class FourthRowTest(AgyBase):
    """TOOL-LIVE-AGY-AC01."""

    def test_four_tools_run_in_order_and_agy_gets_its_project_without_settings(self) -> None:
        """TOOL-LIVE-AGY-AC01: gemini, opencode, codex, antigravity; init, no .gemini file."""
        self.tools(gemini={}, opencode={}, codex={}, agy={})
        _code, rows = self.json_rows()
        self.assertEqual(list(rows), ["gemini", "opencode", "codex", "antigravity"])
        runs = self.entries("run")
        self.assertEqual([r["tool"] for r in runs], ["gemini", "opencode", "codex", "agy"])
        seen = runs[3]["seen"]
        self.assertTrue(seen["fixture"] and seen["seeded"] and seen["skills"], seen)
        self.assertEqual((seen["commits"], seen["clean"]), ("1", True))
        self.assertIsNone(seen["settings"])

    def test_agy_starts_headless_with_its_flags_model_and_the_fixed_prompt(self) -> None:
        """TOOL-LIVE-AGY-AC01: `agy -p ... --model ... --dangerously-skip-permissions`."""
        self.tools(agy={})
        self.main("--tools", "antigravity")
        runs = self.entries("run")
        self.assertEqual(len(runs), 1)
        self.assertEqual(
            runs[0]["argv"],
            [
                "-p",
                PROMPT,
                "--model",
                "gemini-3.1-flash-lite",
                "--dangerously-skip-permissions",
                "--output-format",
                "stream-json",
            ],
        )
        self.assertEqual(self.mod.TIME_LIMIT, 20 * 60)

    def test_tools_model_and_dry_run_options_work_for_antigravity(self) -> None:
        """TOOL-LIVE-AGY-AC01: `--tools antigravity`, `--model antigravity=<m>`, `--dry-run`."""
        self.tools(gemini={}, agy={})
        self.main("--tools", "antigravity", "--model", "antigravity=gemini-other")
        runs = self.entries("run")
        self.assertEqual([r["tool"] for r in runs], ["agy"])
        self.assertEqual(runs[0]["argv"][3], "gemini-other")
        self.log.unlink()
        code, out = self.main("--tools", "antigravity", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(self.entries(), [])
        self.assertIn("agy -p", out)
        self.assertIn("--dangerously-skip-permissions", out)
        self.assertIn("gemini-3.1-flash-lite", out)
        self.assertIn("$0.10", out)

    def test_agy_is_not_a_tool_name(self) -> None:
        """TOOL-LIVE-AGY-AC01: `--tools agy` is an unknown tool name and exits 2."""
        self.tools(agy={})
        self.assertEqual(self.main("--tools", "agy")[0], 2)
        self.assertEqual(self.main("--model", "agy=x")[0], 2)
        self.assertEqual(self.entries(), [])


class SkipTest(AgyBase):
    """TOOL-LIVE-AGY-AC02."""

    def test_agy_not_on_path_is_skipped_with_its_install_command(self) -> None:
        """TOOL-LIVE-AGY-AC02: no `agy` is `skipped (not installed)` with the curl installer."""
        self.tools(gemini={})
        _code, rows = self.json_rows()
        row = rows["antigravity"]
        self.assertEqual(row["result"], "skipped")
        self.assertIn("not installed", row["reason"])
        self.assertIn(INSTALL, row["reason"])
        self.assertEqual([r["tool"] for r in self.entries("run")], ["gemini"])

    def test_a_failing_or_hanging_status_check_skips_before_any_run(self) -> None:
        """TOOL-LIVE-AGY-AC02: `agy login --status` non-zero or past its limit: not signed in."""
        self.tools(agy={"login_code": 1})
        _code, rows = self.json_rows("--tools", "antigravity")
        self.assertEqual(
            (rows["antigravity"]["result"], rows["antigravity"]["reason"]),
            ("skipped", "not signed in"),
        )
        self.assertEqual(self.entries("run"), [])
        self.assertEqual([e["argv"] for e in self.entries("login")], [["login", "--status"]])
        self.assertEqual(self.mod.SIGNIN_CHECK["antigravity"], (["login", "--status"], 30))
        self.tools(agy={"login_sleep": 30})
        with mock.patch.dict(self.mod.SIGNIN_CHECK, {"antigravity": (["login", "--status"], 1)}):
            began = time.monotonic()
            _code, rows = self.json_rows("--tools", "antigravity")
        self.assertLess(time.monotonic() - began, 20)
        self.assertEqual(rows["antigravity"]["reason"], "not signed in")
        self.assertEqual(self.entries("run"), [])

    def test_a_sign_in_error_on_a_clean_tree_is_skipped(self) -> None:
        """TOOL-LIVE-AGY-AC02: a non-zero run with agy's sign-in error and a clean tree."""
        error = "Error: you are not signed in. Run `agy` to sign in.\n"
        self.tools(agy={"exit": 1, "stderr": error})
        _code, rows = self.json_rows("--tools", "antigravity")
        self.assertEqual(
            (rows["antigravity"]["result"], rows["antigravity"]["reason"]),
            ("skipped", "not signed in"),
        )

    def test_agy_gets_the_same_environment_and_no_install_login_or_logout(self) -> None:
        """TOOL-LIVE-AGY-AC02: only `--version`, `login --status` and `-p`; env plus one flag."""
        self.tools(agy={})
        expected = {**os.environ, "SPECONE_NO_UPDATE_CHECK": "1"}
        self.main("--tools", "antigravity")
        self.assertEqual(self.entries("run")[0]["env"], expected)
        calls = [e["argv"] for e in self.entries()]
        self.assertIn(["login", "--status"], calls)
        for argv in calls:
            self.assertTrue(
                argv == ["--version"] or argv == ["login", "--status"] or argv[:1] == ["-p"],
                argv,
            )


class ScoreAndPublishTest(AgyBase):
    """TOOL-LIVE-AGY-AC03."""

    def test_a_good_agy_run_passes_the_six_checks_from_stream_json(self) -> None:
        """TOOL-LIVE-AGY-AC03: six checks; ran_validate from agy tool-call events; version."""
        self.tools(agy=passing(version="agy 1.2.3\nbuild 9"))
        code, rows = self.json_rows("--tools", "antigravity")
        row = rows["antigravity"]
        self.assertEqual(code, 0)
        self.assertEqual(row["result"], "pass", row)
        self.assertEqual(len(row["checks"]), 6)
        self.assertTrue(all(row["checks"].values()), row)
        self.assertEqual(row["version"], "agy 1.2.3")

    def test_validate_outside_a_tool_call_event_fails_ran_validate(self) -> None:
        """TOOL-LIVE-AGY-AC03: a message or an unknown event shape is not a tool call."""
        message = json.dumps({"type": "message", "role": "assistant", "content": VALIDATE})
        unknown = json.dumps({"type": "step", "call": {"cmd": VALIDATE}})
        self.tools(agy={"mode": "pass", "events": [message, unknown]})
        code, rows = self.json_rows("--tools", "antigravity")
        self.assertEqual(code, 1)
        self.assertEqual(rows["antigravity"]["failed"], ["ran_validate"])
        self.assertEqual(
            self.mod.tool_calls("antigravity", agy_call("specone validate X")),
            ["specone validate X"],
        )

    def test_the_row_is_printed_and_written_to_the_docs_as_antigravity(self) -> None:
        """TOOL-LIVE-AGY-AC03: table row and `### Live checks` row named `antigravity`."""
        self.tools(agy=passing(version="9.9"))
        before = [
            line
            for line in self.docs.read_text(encoding="utf-8").splitlines()
            if line.startswith(("| gemini |", "| opencode |", "| codex |"))
        ]
        code, out = self.main()
        self.assertEqual(code, 0)
        printed = next(line for line in out.splitlines() if line.startswith("| antigravity |"))
        self.assertIn("| gemini-3.1-flash-lite | 9.9 | pass |", printed)
        lines = self.docs.read_text(encoding="utf-8").splitlines()
        written = [line for line in lines if line.startswith("| antigravity |")]
        self.assertEqual(len(written), 1)
        self.assertIn("| antigravity | gemini-3.1-flash-lite | 9.9 |", written[0])
        self.assertTrue(written[0].endswith("| pass |"))
        others = ("| gemini |", "| opencode |", "| codex |")
        after = [line for line in lines if line.startswith(others)]
        self.assertEqual(after, before)

    def test_install_docs_hold_a_not_yet_run_antigravity_row(self) -> None:
        """TOOL-LIVE-AGY-AC03: the Live checks table has an `antigravity` row to fill."""
        lines = base.DOCS.read_text(encoding="utf-8").splitlines()
        start = lines.index("### Live checks")
        rows = [line for line in lines[start:] if line.startswith("| antigravity |")]
        self.assertEqual(len(rows), 1)
        self.assertIn("gemini-3.1-flash-lite", rows[0])


if __name__ == "__main__":
    import unittest

    unittest.main()
