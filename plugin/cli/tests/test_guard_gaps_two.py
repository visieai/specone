"""Tests for the guard gaps of the v0.31 command check (spec: GUARD-GAPS-TWO).

Every test name carries the AC it covers. The hook runs in process
(`guard.hook_main` and `cli.main` with swapped streams), so no test spawns a
subprocess.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from typing import Any
from unittest import mock

from tests.schema_check import check, load_schema


def payload(tool: str, **tool_input: Any) -> dict[str, Any]:
    """A PreToolUse payload for one tool call in `/project`."""
    return {
        "hook_event_name": "PreToolUse",
        "cwd": "/project",
        "tool_name": tool,
        "tool_input": tool_input,
    }


def hook(data: Any) -> str:
    """Runs the bare hook on one payload (dict or raw text) and returns its stdout."""
    from specone.guard import hook_main

    out = io.StringIO()
    text = data if isinstance(data, str) else json.dumps(data)
    assert hook_main(io.StringIO(text), out) == 0
    return out.getvalue()


def reason(data: dict[str, Any]) -> str:
    """The deny reason the hook gives, or "" when it lets the call through."""
    out = hook(data)
    return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"] if out else ""


def bash(command: str) -> dict[str, Any]:
    return payload("Bash", command=command)


class ModuleFormTest(unittest.TestCase):
    """GUARD-GAPS-TWO-AC01: every module form that runs the CLI is read as specone."""

    def test_GUARD_GAPS_TWO_AC01_module_and_main_file_forms_are_refused(self) -> None:
        approve = reason(bash("specone approve A"))
        waive = reason(bash("specone findings waive A F1 --reason -"))
        cases = {
            "python3 -m specone.__main__ approve A": approve,
            "eval python3 -m specone.cli approve A": approve,
            "py -3 -m specone.cli approve A": approve,
            "python3 -Imspecone.__main__ findings waive A F1 --reason -": waive,
            "python3 plugin/cli/src/specone/__main__.py approve A": approve,
            "stdbuf -oL python3 Plugin/CLI/src/SPECONE/__MAIN__.PY approve A": approve,
        }
        for command, expected in cases.items():
            self.assertEqual(reason(bash(command)), expected, command)
        force = "python3 -m specone.__main__ state set A done --force --note -"
        self.assertIn("`--force` is a human-only command", reason(bash(force)), force)
        self.assertIn("`--force`", reason(bash("eval " + force)))

    def test_GUARD_GAPS_TWO_AC01_help_version_and_other_modules_are_allowed(self) -> None:
        for command in (
            "git commit -m specone.notes approve",  # review F2: no python before `-m`
            "python3 -m specone.__main__ --version",
            "python3 -m specone.__main__ approve --help",
            "python3 -m specone_review.cli",
            "python3 -m speconex approve",
        ):
            self.assertEqual(hook(bash(command)), "", command)


class ProofCaseTest(unittest.TestCase):
    """GUARD-GAPS-TWO-AC02: proof-file names match in any letter case."""

    def test_GUARD_GAPS_TWO_AC02_any_case_write_is_refused(self) -> None:
        cases = [
            payload("Write", file_path="specs/features/login/STATE.JSON", content="{}"),
            payload("NotebookEdit", notebook_path="specs/features/login/Review.SARIF"),
            bash("echo x > specs/features/login/State.Json"),
            bash("rm Specs/features/login/Review.Sarif"),
        ]
        for data in cases:
            self.assertIn("written only by the specone CLI", reason(data), data["tool_input"])

    def test_GUARD_GAPS_TWO_AC02_reads_and_other_names_are_allowed(self) -> None:
        for command in (
            "cat specs/features/login/STATE.JSON",
            "echo x > specs/features/login/state.json.bak",
            "rm specs/features/login/my-state.json",
        ):
            self.assertEqual(hook(bash(command)), "", command)


class WriteToolsTest(unittest.TestCase):
    """GUARD-GAPS-TWO-AC03: more file-writing tools are refused on proof files."""

    def test_GUARD_GAPS_TWO_AC03_extra_tools_are_refused(self) -> None:
        for command in (
            "dd if=/tmp/x of=specs/features/login/state.json",
            "truncate -s 0 specs/features/login/review.sarif",
            "ln -sf /tmp/x specs/features/login/state.json",
            "ln -s -t specs/features/login /tmp/state.json",
            "cd specs/features/login && ln -s /tmp/review.sarif",
            "rsync /tmp/state.json specs/features/login/",
            "rsync -t /tmp/state.json specs/features/login/",
            "git mv old.json specs/features/login/state.json",
            "git -C specs/features/login mv old.json state.json",
        ):
            self.assertIn("written only by the specone CLI", reason(bash(command)), command)

    def test_GUARD_GAPS_TWO_AC03_wrapped_and_upper_case_tools_are_refused(self) -> None:
        # Review F1: a wrapper or an upper-case tool name still writes the file.
        for command in (
            "sudo dd if=/tmp/x of=specs/features/login/state.json",
            "doas -u root rm specs/features/login/review.sarif",
            "env A=1 rm specs/features/login/state.json",
            "RM specs/features/login/state.json",
            "sudo CP /tmp/x specs/features/login/review.sarif",
        ):
            self.assertIn("written only by the specone CLI", reason(bash(command)), command)

    def test_GUARD_GAPS_TWO_AC03_same_tools_on_other_files_are_allowed(self) -> None:
        for command in (
            "dd if=specs/features/login/state.json of=/tmp/x",
            "rsync specs/features/login/state.json /tmp/",
            "git mv a.md b.md",
            "truncate -r specs/features/login/state.json /tmp/x",
        ):
            self.assertEqual(hook(bash(command)), "", command)


class GuardJsonTest(unittest.TestCase):
    """GUARD-GAPS-TWO-AC04: guard --json prints one document."""

    def run_json(self, stdin: str) -> tuple[int, Any]:
        from specone import cli

        out = io.StringIO()
        with (
            mock.patch.object(sys, "stdin", io.StringIO(stdin)),
            mock.patch.object(sys, "stdout", out),
        ):
            code = cli.main(["guard", "--json"])
        return code, json.loads(out.getvalue())  # one document, or this raises

    def test_GUARD_GAPS_TWO_AC04_one_document_for_each_input(self) -> None:
        schema = load_schema("guard-1")
        refused = bash("specone approve A")
        for stdin, expected in (
            (json.dumps(refused), json.loads(hook(refused))),
            (json.dumps(bash("ls")), None),
            ("", None),
            ("not json", None),
        ):
            code, doc = self.run_json(stdin)
            self.assertEqual(code, 0, stdin)
            self.assertEqual(check(doc, schema), [], stdin)
            self.assertEqual((doc["ok"], doc["decision"]), (True, expected), stdin)

    def test_GUARD_GAPS_TWO_AC04_bare_hook_prints_only_the_deny_object(self) -> None:
        from specone import cli

        for data, empty in ((bash("specone approve A"), False), (bash("ls"), True)):
            out = io.StringIO()
            stdin = io.StringIO(json.dumps(data))
            with mock.patch.object(sys, "stdin", stdin), mock.patch.object(sys, "stdout", out):
                self.assertEqual(cli.main(["guard"]), 0)
            text = out.getvalue()
            self.assertEqual(text == "", empty)
            if not empty:
                self.assertEqual(list(json.loads(text)), ["hookSpecificOutput"])


if __name__ == "__main__":
    unittest.main()
