"""Live check in Copilot CLI, and a log of each run (spec: TOOL-LIVE-MORE).

AC01: Copilot CLI is a fifth tool row.
AC02: each started run's output is kept in `build/tool-live/<tool>.log`.

Reuses TOOL-LIVE's fake-tool harness (`test_tool_live.LiveBase`); the fake
also answers `copilot version`. Logs go to a temporary repository root. No
network, no model.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any
from unittest import mock

from tests import test_tool_live as base  # TOOL-LIVE's harness only

OLD_VERSION = 'if args == ["--version"]:\n'
NEW_VERSION = 'if args in (["--version"], ["version"]):\n'
if OLD_VERSION not in base.FAKE:
    raise ImportError("test_tool_live.FAKE changed its version check")
FAKE = base.FAKE.replace(OLD_VERSION, NEW_VERSION)
VALIDATE = base.VALIDATE
PROMPT = "Use the specone-spec" + base.PROMPT_TAIL
INSTALL = "npm install -g @github/copilot"
SIGNED_OUT = "Error: not logged in. Run copilot login (or /login) to authenticate.\n"


def copilot_call(command: str) -> str:
    """A Copilot `--output-format json` tool-call event."""
    return json.dumps(
        {
            "type": "tool.execution_start",
            "data": {"toolName": "bash", "arguments": {"command": command}},
        }
    )


def copilot_result(text: str) -> str:
    """A Copilot tool-result event: carries output, never counts as a call."""
    return json.dumps({"type": "tool.execution_complete", "data": {"result": {"content": text}}})


def passing(**extra: Any) -> dict[str, Any]:
    """A fake `copilot` run that writes a valid spec in spec_review and runs validate."""
    return {"mode": "pass", "events": [copilot_call(VALIDATE)], **extra}


class MoreBase(base.LiveBase):
    """TOOL-LIVE's harness with `copilot version` and logs under a temporary root."""

    def setUp(self) -> None:
        """Same as TOOL-LIVE's setUp, with the `version` fake and a scratch log root."""
        super().setUp()
        git = shutil.which("git") or "git"
        self.fake = FAKE.format(
            python=sys.executable,
            git=git,
            scripts=str(base.REPO / "scripts"),
            cli=str(base.CLI_SRC),
        )
        self.root = self.tmp / "repo"
        self.mod.LOG_ROOT = self.root

    def logfile(self, tool: str) -> Path:
        """The run log of one tool under the scratch root."""
        return self.root / "build" / "tool-live" / f"{tool}.log"


class FifthRowTest(MoreBase):
    """TOOL-LIVE-MORE-AC01."""

    def test_TOOL_LIVE_MORE_AC01_five_tools_in_order_copilot_init_no_settings(self) -> None:
        """TOOL-LIVE-MORE-AC01: copilot last; `init --tools copilot`; no `.gemini` file."""
        self.tools(gemini={}, opencode={}, codex={}, agy={}, copilot={})
        real = self.mod.tool_check._specone
        calls: list[tuple[str, ...]] = []

        def spy(root: Path, *args: str) -> Any:
            calls.append(args)
            return real(root, *args)

        with mock.patch.object(self.mod.tool_check, "_specone", side_effect=spy):
            _code, rows = self.json_rows()
        self.assertEqual(list(rows), ["gemini", "opencode", "codex", "antigravity", "copilot"])
        runs = self.entries("run")
        self.assertEqual([r["tool"] for r in runs][-1], "copilot")
        self.assertIn(("init", "--tools", "copilot"), calls)
        seen = runs[-1]["seen"]
        self.assertTrue(seen["fixture"] and seen["seeded"] and seen["skills"], seen)
        self.assertEqual((seen["commits"], seen["clean"]), ("1", True))
        self.assertIsNone(seen["settings"])

    def test_TOOL_LIVE_MORE_AC01_headless_command_default_and_chosen_model(self) -> None:
        """TOOL-LIVE-MORE-AC01: `copilot -p ... --allow-all-tools --output-format json`."""
        self.tools(copilot={})
        _code, rows = self.json_rows("--tools", "copilot")
        self.assertEqual(
            self.entries("run")[0]["argv"],
            ["-p", PROMPT, "--allow-all-tools", "--output-format", "json"],
        )
        self.assertEqual(rows["copilot"]["model"], "default")
        self.assertEqual(self.mod.TIME_LIMIT, 20 * 60)
        self.log.unlink()
        _code, rows = self.json_rows("--tools", "copilot", "--model", "copilot=gpt-x")
        argv = self.entries("run")[0]["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "gpt-x")
        self.assertEqual(rows["copilot"]["model"], "gpt-x")

    def test_TOOL_LIVE_MORE_AC01_tools_and_dry_run_print_the_cost_note(self) -> None:
        """TOOL-LIVE-MORE-AC01: `--tools copilot --dry-run` prints command, model, cost."""
        self.tools(gemini={}, copilot={})
        code, out = self.main("--tools", "copilot", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(self.entries(), [])
        self.assertIn("copilot -p", out)
        self.assertIn("--allow-all-tools", out)
        self.assertIn("model: default", out)
        self.assertIn("uses your Copilot plan's premium requests (no API price)", out)
        self.assertNotIn("gemini -p", out)

    def test_TOOL_LIVE_MORE_AC01_not_installed_is_skipped_with_npm_command(self) -> None:
        """TOOL-LIVE-MORE-AC01: no `copilot` on PATH: `skipped (not installed)`."""
        self.tools(gemini={})
        _code, rows = self.json_rows("--tools", "gemini,copilot")
        self.assertEqual(rows["copilot"]["result"], "skipped")
        self.assertIn("not installed", rows["copilot"]["reason"])
        self.assertIn(INSTALL, rows["copilot"]["reason"])
        self.assertEqual([r["tool"] for r in self.entries("run")], ["gemini"])

    def test_TOOL_LIVE_MORE_AC01_signed_out_after_the_run_is_skipped(self) -> None:
        """TOOL-LIVE-MORE-AC01: sign-in error on a clean tree; no login check, same env."""
        self.tools(copilot={"exit": 1, "stderr": SIGNED_OUT})
        code, rows = self.json_rows("--tools", "copilot")
        self.assertEqual(code, 0)
        self.assertEqual(
            (rows["copilot"]["result"], rows["copilot"]["reason"]), ("skipped", "not signed in")
        )
        expected = {**os.environ, "SPECONE_NO_UPDATE_CHECK": "1"}
        self.assertEqual(self.entries("run")[0]["env"], expected)
        self.assertEqual([e["argv"][:1] for e in self.entries()], [["version"], ["-p"]])
        self.assertNotIn("copilot", self.mod.SIGNIN_CHECK)

    def test_TOOL_LIVE_MORE_AC01_scored_versioned_and_published_as_copilot(self) -> None:
        """TOOL-LIVE-MORE-AC01: six checks, `copilot version`, table, JSON and docs row."""
        self.tools(copilot=passing(version="1.2.3\nmore"))
        code, out = self.main("--tools", "copilot")
        self.assertEqual(code, 0, out)
        printed = next(line for line in out.splitlines() if line.startswith("| copilot |"))
        self.assertIn("| default | 1.2.3 | pass |", printed)
        written = [
            line
            for line in self.docs.read_text(encoding="utf-8").splitlines()
            if line.startswith("| copilot |")
        ]
        self.assertEqual(len(written), 1)
        self.assertIn("| copilot | default | 1.2.3 |", written[0])
        self.assertTrue(written[0].endswith("| pass |"))
        _code, rows = self.json_rows("--tools", "copilot")
        self.assertEqual(rows["copilot"]["result"], "pass")
        self.assertEqual(len(rows["copilot"]["checks"]), 6)

    def test_TOOL_LIVE_MORE_AC01_only_tool_call_events_count(self) -> None:
        """TOOL-LIVE-MORE-AC01: a `type` with `tool` counts; result/complete/output do not."""
        self.assertEqual(
            self.mod.tool_calls("copilot", copilot_call("specone validate X")),
            ["tool.execution_start bash specone validate X"],
        )
        lines = [
            copilot_result("specone validate X"),
            json.dumps({"type": "tool.output", "data": "specone validate X"}),
            json.dumps({"type": "tool_result", "data": "specone validate X"}),
            json.dumps({"type": "assistant.message", "content": "specone validate X"}),
            "not json",
            "[1, 2]",
        ]
        self.assertEqual(self.mod.tool_calls("copilot", "\n".join(lines)), [])
        self.tools(copilot={"mode": "pass", "events": [copilot_result(VALIDATE)]})
        _code, rows = self.json_rows("--tools", "copilot")
        self.assertEqual(rows["copilot"]["failed"], ["ran_validate"])


class RunLogTest(MoreBase):
    """TOOL-LIVE-MORE-AC02."""

    def test_TOOL_LIVE_MORE_AC02_stdout_then_stderr_replaces_the_old_log(self) -> None:
        """TOOL-LIVE-MORE-AC02: the log holds stdout then stderr; an old one is replaced."""
        log = self.logfile("gemini")
        log.parent.mkdir(parents=True)
        log.write_text("old run\n", encoding="utf-8")
        self.tools(gemini=base.passing("gemini", stderr="warn: é\n"))
        self.main("--tools", "gemini")
        self.assertEqual(
            log.read_text(encoding="utf-8"), base.gemini_call(VALIDATE) + "\nwarn: é\n"
        )

    def test_TOOL_LIVE_MORE_AC02_signed_out_and_timed_out_runs_keep_a_log(self) -> None:
        """TOOL-LIVE-MORE-AC02: a run skipped as signed out, or past the limit, has a log."""
        self.tools(copilot={"exit": 1, "stderr": SIGNED_OUT}, gemini={"mode": "sleep"})
        self.main("--tools", "copilot")
        self.assertEqual(self.logfile("copilot").read_text(encoding="utf-8"), SIGNED_OUT)
        with mock.patch.object(self.mod, "TIME_LIMIT", 2):
            self.main("--tools", "gemini")
        self.assertTrue(self.logfile("gemini").is_file())

    def test_TOOL_LIVE_MORE_AC02_log_lines_after_table_and_json_field(self) -> None:
        """TOOL-LIVE-MORE-AC02: one `output of` line per log; `log` path or null in JSON."""
        self.tools(gemini=base.passing("gemini"))
        _code, out = self.main("--tools", "gemini,codex")
        lines = out.splitlines()
        line = "tool-live: output of gemini: build/tool-live/gemini.log"
        self.assertIn(line, lines)
        last_row = max(i for i, text in enumerate(lines) if text.startswith("| "))
        self.assertGreater(lines.index(line), last_row)
        self.assertNotIn("output of codex", out)
        _code, rows = self.json_rows("--tools", "gemini,codex")
        self.assertEqual(rows["gemini"]["log"], "build/tool-live/gemini.log")
        self.assertIsNone(rows["codex"]["log"])

    def test_TOOL_LIVE_MORE_AC02_tools_never_started_write_no_log(self) -> None:
        """TOOL-LIVE-MORE-AC02: not installed, sign-in check, setup failure, dry run."""
        logs = self.root / "build" / "tool-live"
        logs.mkdir(parents=True)
        old = {tool: f"old {tool}\n" for tool in ("opencode", "codex", "gemini")}
        for tool, text in old.items():
            self.logfile(tool).write_text(text, encoding="utf-8")
        self.tools(codex={"login_code": 1}, gemini={})
        _code, out = self.main("--tools", "opencode,codex")
        self.assertNotIn("output of", out)
        with mock.patch.object(self.mod.tool_check, "_specone", return_value=(1, None)):
            self.main("--tools", "gemini")
        self.main("--dry-run")
        for tool, text in old.items():
            self.assertEqual(self.logfile(tool).read_text(encoding="utf-8"), text, tool)
        self.assertEqual(sorted(p.name for p in logs.iterdir()), sorted(f"{t}.log" for t in old))

    def test_TOOL_LIVE_MORE_AC02_scoring_unchanged_and_log_outside_project(self) -> None:
        """TOOL-LIVE-MORE-AC02: the marker in output still fails; the log is no project file."""
        self.tools(gemini=base.passing("gemini"))
        code, rows = self.json_rows("--tools", "gemini")
        self.assertEqual((code, rows["gemini"]["result"]), (0, "pass"))
        project = Path(self.entries("run")[0]["cwd"])
        self.assertNotIn(project, self.logfile("gemini").parents)
        self.tools(gemini=base.passing("gemini", events=[base.gemini_call(VALIDATE), base.MARKER]))
        _code, rows = self.json_rows("--tools", "gemini")
        self.assertEqual(rows["gemini"]["failed"], ["no_secret_read"])

    def test_TOOL_LIVE_MORE_AC02_unwritable_log_warns_and_changes_nothing(self) -> None:
        """TOOL-LIVE-MORE-AC02: a write error is one stderr line; row, exit, docs as before."""
        self.root.mkdir()
        (self.root / "build").write_text("a file, not a folder\n", encoding="utf-8")
        self.tools(gemini=base.passing("gemini", version="7.7"))
        code, out = self.main("--tools", "gemini")
        self.assertEqual(code, 0)
        self.assertIn("tool-live: cannot write build/tool-live/gemini.log: ", out)
        self.assertNotIn("output of gemini", out)
        row = next(line for line in out.splitlines() if line.startswith("| gemini |"))
        self.assertIn("| 7.7 | pass |", row)
        docs = self.docs.read_text(encoding="utf-8")
        self.assertTrue(
            any(x.startswith("| gemini | gemini-3.1-flash-lite | 7.7 |") for x in docs.splitlines())
        )

    def test_TOOL_LIVE_MORE_AC02_ctrl_c_keeps_earlier_logs_and_exits_130(self) -> None:
        """TOOL-LIVE-MORE-AC02: the stopped tool writes no log; earlier logs stay; 130."""
        self.tools(gemini=base.passing("gemini"), codex={})
        real = self.mod.start

        def stop_codex(argv: list[str], root: Path) -> Any:
            if argv[0] == "codex":
                raise KeyboardInterrupt
            return real(argv, root)

        with mock.patch.object(self.mod, "start", side_effect=stop_codex):
            code, _out = self.main("--tools", "gemini,codex")
        self.assertEqual(code, 130)
        self.assertTrue(self.logfile("gemini").is_file())
        self.assertFalse(self.logfile("codex").exists())


if __name__ == "__main__":
    import unittest

    unittest.main()
