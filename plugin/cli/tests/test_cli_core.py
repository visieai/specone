"""Tests for the shared CLI plumbing (spec: CLI-CORE).

New modules (`specone.command`, `specone.project`) and the fake commands are
imported inside the tests, so the Phase 0 tests keep running on their own.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from specone import __version__
from specone.cli import error_payload, main
from tests.schema_check import SCHEMAS_DIR, check, load_schema
from tests.support import run_cli

BIN = Path(__file__).resolve().parents[1] / "bin" / "specone"
REPO = Path(__file__).resolve().parents[3]
CLI_JSON_DOC = REPO / "docs" / "cli-json.md"


@contextlib.contextmanager
def fake_cli() -> Iterator[Path]:
    """Patches the fake commands into `cli.COMMANDS` and runs in an empty temp folder.

    Yields:
        The resolved temporary folder, which is also the current folder.
    """
    from specone import cli
    from tests import fake_command

    with (
        tempfile.TemporaryDirectory() as tmp,
        contextlib.chdir(tmp),
        mock.patch.object(cli, "COMMANDS", (fake_command.register,)),
    ):
        yield Path(tmp).resolve()


def run_json(argv: list[str]) -> tuple[int, dict[str, Any], str]:
    """Runs the CLI and decodes stdout, which must be exactly one JSON document.

    Args:
        argv: Arguments without the program name.

    Returns:
        The exit code, the decoded stdout and the stderr text.
    """
    code, out, err = run_cli(argv)
    payload: dict[str, Any] = json.loads(out)
    return code, payload, err


class CliCoreAC01Test(unittest.TestCase):
    def test_CLI_CORE_AC01_version_flag_prints_version(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), f"specone {__version__}")

    def test_CLI_CORE_AC01_launcher_runs_without_install(self) -> None:
        result = subprocess.run(
            [sys.executable, str(BIN), "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"specone {__version__}")

    def test_CLI_CORE_AC01_launcher_rejects_old_python(self) -> None:
        # CLI-CORE-AC01: with Python older than 3.11 the launcher exits non-zero
        # with a message naming the required version.
        # PLUGIN-BASE-AC02 (v0.32): the message goes to stderr and the exit is 2.
        err = io.StringIO()
        with (
            mock.patch.object(sys, "version_info", (3, 10, 12, "final", 0)),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as exit_info,
        ):
            runpy.run_path(str(BIN), run_name="__main__")
        code = exit_info.exception.code
        self.assertNotIn(code, (0, None))
        self.assertIn("3.11", f"{code} {err.getvalue()}")


class CliCoreAC02Test(unittest.TestCase):
    def test_CLI_CORE_AC02_unknown_command_suggests_help(self) -> None:
        # CLI-CORE-AC02: an unknown command ends with the top-level help command.
        code, _out, err = run_cli(["not-a-command"])
        self.assertEqual(code, 2)
        self.assertIn("see `specone --help`", err)

    def test_CLI_CORE_AC02_error_payload_shape(self) -> None:
        payload = error_payload("boom")
        self.assertEqual(payload, {"schema": "specone.error/1", "ok": False, "error": "boom"})
        json.dumps(payload)  # must be serializable

    def test_CLI_CORE_AC02_command_module_reexports(self) -> None:
        # CLI-CORE-AC02: the shared types live in specone.command; cli re-exports them.
        from specone import cli, command

        self.assertIs(cli.SpeconeError, command.SpeconeError)
        self.assertIs(cli.error_payload, command.error_payload)
        self.assertEqual(command.SpeconeError("x").exit_code, 1)
        self.assertEqual(command.SpeconeError("x", exit_code=2).exit_code, 2)
        usage = command.UsageError("bad")
        self.assertIsInstance(usage, command.SpeconeError)
        self.assertEqual(usage.exit_code, 2)
        self.assertEqual(str(usage), "bad")

    def test_CLI_CORE_AC02_success_exits_0(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["fake", "--json"])
        self.assertEqual(code, 0)
        self.assertIs(payload["ok"], True)
        self.assertEqual(payload["schema"], "specone.fake/1")

    def test_CLI_CORE_AC02_success_with_warnings_exits_0(self) -> None:
        with fake_cli():
            code, out, _err = run_cli(["fake", "--outcome", "warn"])
        self.assertEqual(code, 0)
        self.assertIn("warning:", out)

    def test_CLI_CORE_AC02_failed_check_exits_1(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["fake", "--json", "--outcome", "fail"])
        self.assertEqual(code, 1)
        self.assertIs(payload["ok"], False)
        self.assertEqual(payload["schema"], "specone.fake/1")
        self.assertEqual(payload["problems"], ["check failed: something is wrong"])

    def test_CLI_CORE_AC02_guard_refusal_exits_1(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["fake", "--json", "--outcome", "refuse"])
        self.assertEqual(code, 1)
        self.assertIs(payload["ok"], False)
        self.assertEqual(payload["problems"], ["guard refused: not allowed"])

    def test_CLI_CORE_AC02_no_result_prints_only_error_payload(self) -> None:
        with fake_cli():
            code, out, err = run_cli(["fake", "--json", "--outcome", "error"])
        self.assertEqual(code, 1)
        self.assertEqual(
            json.loads(out),
            {"schema": "specone.error/1", "ok": False, "error": "cannot produce a result"},
        )
        self.assertEqual(err, "")

    def test_CLI_CORE_AC02_specone_error_keeps_its_exit_code(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["fake", "--json", "--outcome", "usage"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertEqual(payload["error"], "bad usage from command")

    def test_CLI_CORE_AC02_internal_error_exits_1_with_error_payload(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["fake", "--json", "--outcome", "crash"])
        self.assertEqual(code, 1)
        self.assertEqual(set(payload), {"schema", "ok", "error"})
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIs(payload["ok"], False)
        self.assertEqual(payload["error"], "internal error: RuntimeError: boom")

    def test_CLI_CORE_AC02_internal_error_text_mode_goes_to_stderr(self) -> None:
        with fake_cli():
            code, out, err = run_cli(["fake", "--outcome", "crash"])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("specone: error: internal error: RuntimeError: boom", err)

    def test_CLI_CORE_AC02_unknown_command_exits_2(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["--json", "no-such-command"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIs(payload["ok"], False)
        self.assertIsInstance(payload["error"], str)
        self.assertTrue(payload["error"])

    def test_CLI_CORE_AC02_unknown_command_json_after_command(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["no-such-command", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["schema"], "specone.error/1")

    def test_CLI_CORE_AC02_unknown_command_text_mode(self) -> None:
        with fake_cli():
            code, out, err = run_cli(["no-such-command"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("specone: error:", err)

    def test_CLI_CORE_AC02_invalid_argument_exits_2(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["fake", "--json", "--no-such-flag"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIs(payload["ok"], False)

    def test_CLI_CORE_AC02_invalid_choice_exits_2(self) -> None:
        with fake_cli():
            code, payload, _err = run_json(["--json", "fake", "--outcome", "nope"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["schema"], "specone.error/1")

    def test_CLI_CORE_AC02_invalid_argument_text_mode(self) -> None:
        with fake_cli():
            code, out, err = run_cli(["fake", "--no-such-flag"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("specone: error:", err)

    def test_CLI_CORE_AC02_json_flag_before_or_after_command(self) -> None:
        with fake_cli():
            before = run_cli(["--json", "fake", "--outcome", "fail"])
            after = run_cli(["fake", "--outcome", "fail", "--json"])
        self.assertEqual(before, after)
        self.assertEqual(before[0], 1)
        self.assertEqual(json.loads(before[1])["schema"], "specone.fake/1")

    def test_CLI_CORE_AC02_root_flag_before_or_after_command(self) -> None:
        # CLI-CORE-AC02 (global flags constraint): --root works on either side.
        with fake_cli(), tempfile.TemporaryDirectory() as other:
            other_root = str(Path(other).resolve())
            code1, before, _ = run_json(["--root", other, "--json", "fake"])
            code2, after, _ = run_json(["fake", "--json", "--root", other])
        self.assertEqual((code1, code2), (0, 0))
        self.assertEqual(before["root"], other_root)
        self.assertEqual(after["root"], other_root)

    def test_CLI_CORE_AC02_json_after_double_dash_is_not_a_flag(self) -> None:
        with fake_cli():
            code, out, err = run_cli(["fake", "--", "--json"])
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("fake: ok"), out)
        with fake_cli():
            code, out, err = run_cli(["no-such-command", "--", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("specone: error:", err)

    def test_CLI_CORE_AC02_text_mode_result_on_stdout(self) -> None:
        with fake_cli() as tmp:
            code, out, err = run_cli(["fake", "--outcome", "fail"])
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), f"fake: fail at {tmp}")
        self.assertEqual(err, "")

    def test_CLI_CORE_AC02_no_subcommand_prints_help(self) -> None:
        with fake_cli():
            code, out, _err = run_cli([])
        self.assertEqual(code, 0)
        self.assertIn("usage:", out)
        self.assertIn("fake", out)

    def test_CLI_CORE_AC02_help_says_where_to_start(self) -> None:
        code, out, _err = run_cli(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("getting started", out)
        # Owner plan 2026-12-02 (PROGRESS section B.2): start with `/specone:spec`.
        self.assertIn("/specone:spec <idea>", " ".join(out.split()))

    def test_CLI_CORE_AC05_spec_id_placeholder_is_upper_case(self) -> None:
        # CLI-CORE-AC05 (v0.8 command review): every command's help shows the
        # spec ID placeholder as `ID`, the standard upper-case form.
        from specone.cli import _build

        def commands(
            parser: argparse.ArgumentParser, prefix: str
        ) -> Iterator[tuple[str, argparse.ArgumentParser]]:
            for action in parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    for name, sub in action.choices.items():
                        label = f"{prefix} {name}".strip()
                        yield label, sub
                        yield from commands(sub, label)

        for label, cmd in commands(_build()[0], ""):
            with self.subTest(command=label):
                usage = cmd.format_usage()
                self.assertNotRegex(usage, r"(?<![\w-])\[?id\]?(?![\w-])")

    def test_CLI_CORE_AC05_command_help_lists_positional_arguments(self) -> None:
        # CLI-CORE-AC05: each command's help shows its arguments, such as the ID.
        code, out, _err = run_cli(["new", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("positional arguments:", out)
        self.assertIn("ID", out)
        code, out, _err = run_cli(["state", "set", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("positional arguments:", out)

    def test_CLI_CORE_AC05_help_groups_commands(self) -> None:
        # CLI-CORE-AC05 (owner plan B4): "you use" first, then "used by the skills".
        from specone.cli import USER_COMMANDS, command_names

        code, out, _err = run_cli(["--help"])
        self.assertEqual(code, 0)
        # CLI-CORE-AC05 (amended by FINISH-TOUCHES-AC03): `next` is a skills command.
        self.assertEqual(USER_COMMANDS, ("init", "status", "validate", "audit"))
        head, sep, rest = out.partition("\nyou use:\n")
        self.assertTrue(sep, out)
        # COMMAND-CONSISTENCY-AC04: "you decide" (approve) sits between the two groups.
        mine, sep, rest = rest.partition("\nyou decide:\n")
        self.assertTrue(sep, out)
        _decide, sep, skills = rest.partition("\nused by the skills:\n")
        self.assertTrue(sep, out)
        skills = skills.split("\n\n", 1)[0]
        first = [line.split()[0] for line in mine.splitlines() if re.match(r"  \S", line)]
        self.assertEqual(first, list(USER_COMMANDS))
        rows = [line.split()[0] for line in skills.splitlines() if re.match(r"  \S", line)]
        others = [n for n in command_names() if n not in (*USER_COMMANDS, "approve")]
        self.assertEqual(sorted(rows), others)
        self.assertIn("usage: specone", head)
        self.assertIn("--json", out)
        self.assertIn("getting started", out)
        # Each platform's own command form: Claude Code plugin and other tools.
        self.assertIn("`/specone:spec <idea>` in Claude Code", " ".join(out.split()))
        self.assertIn("`specone-spec <idea>` in other AI tools", " ".join(out.split()))

    def test_CLI_CORE_AC02_help_exits_0(self) -> None:
        with fake_cli():
            code, out, _err = run_cli(["fake", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("--outcome", out)


class CliCoreAC03Test(unittest.TestCase):
    def test_CLI_CORE_AC03_ok_matches_exit_code(self) -> None:
        from specone.command import Result

        ok = Result(schema="specone.fake/1", data={"items": [1]}, exit_code=0, text="t")
        bad = Result(schema="specone.fake/1", data={"items": []}, exit_code=1, text="t")
        self.assertEqual(ok.payload(), {"schema": "specone.fake/1", "ok": True, "items": [1]})
        self.assertEqual(bad.payload(), {"schema": "specone.fake/1", "ok": False, "items": []})
        self.assertEqual(list(ok.payload())[:2], ["schema", "ok"])

    def test_CLI_CORE_AC03_cli_ok_matches_exit_code(self) -> None:
        for outcome in ("ok", "warn", "fail", "refuse"):
            with self.subTest(outcome=outcome), fake_cli():
                code, payload, _err = run_json(["fake", "--json", "--outcome", outcome])
                self.assertIn(code, (0, 1))
                self.assertIs(payload["ok"], code == 0)

    def test_CLI_CORE_AC03_payload_names_schema_and_matches(self) -> None:
        from tests.fake_command import FAKE_SCHEMA

        for outcome in ("ok", "fail", "refuse"):
            with self.subTest(outcome=outcome), fake_cli():
                _code, payload, _err = run_json(["fake", "--json", "--outcome", outcome])
                self.assertRegex(payload["schema"], r"^specone\.[a-z][a-z-]*/\d+$")
                self.assertEqual(check(payload, FAKE_SCHEMA), [])

    def test_CLI_CORE_AC03_error_payload_matches_schema(self) -> None:
        schema = load_schema("error-1")
        self.assertEqual(check(error_payload("boom"), schema), [])
        cases = [
            ["fake", "--json", "--outcome", "error"],
            ["fake", "--json", "--outcome", "crash"],
            ["fake", "--json", "--outcome", "usage"],
            ["--json", "no-such-command"],
            ["fake", "--json", "--no-such-flag"],
        ]
        for argv in cases:
            with self.subTest(argv=argv), fake_cli():
                _code, payload, _err = run_json(argv)
                self.assertEqual(check(payload, schema), [])

    def test_CLI_CORE_AC03_schema_files_are_valid_2020_12(self) -> None:
        files = sorted(SCHEMAS_DIR.glob("*.schema.json"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(path=path.name):
                schema = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertRegex(path.name, r"^[a-z][a-z-]*-\d+\.schema\.json$")
                name, number = path.name.removesuffix(".schema.json").rsplit("-", 1)
                self.assertEqual(schema["title"], f"specone.{name}/{number}")
                # Only the documented keyword subset is used (checker raises otherwise).
                check({}, schema)

    def test_CLI_CORE_AC03_every_command_listed_in_cli_json_doc(self) -> None:
        from specone.cli import command_names

        doc = CLI_JSON_DOC.read_text(encoding="utf-8")
        names = ["error", *command_names()]
        for name in names:
            with self.subTest(command=name):
                match = re.search(
                    rf"\|\s*`specone\.{re.escape(name)}/(\d+)`\s*\|.*\]\(schemas/"
                    rf"{re.escape(name)}-(\d+)\.schema\.json\)",
                    doc,
                )
                self.assertIsNotNone(match, f"no row for {name} in docs/cli-json.md")
                assert match is not None
                self.assertEqual(match.group(1), match.group(2))
                self.assertTrue((SCHEMAS_DIR / f"{name}-{match.group(2)}.schema.json").is_file())

    def test_DOCS_MATCH_CLI_AC01_every_long_flag_listed_in_cli_json_doc(self) -> None:
        from specone.cli import _build

        doc = CLI_JSON_DOC.read_text(encoding="utf-8")
        global_flags = {"--json", "--root", "--help", "--version"}
        missing: list[str] = []

        def walk(parser: argparse.ArgumentParser, label: str) -> None:
            for action in parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    for name, sub in action.choices.items():
                        walk(sub, f"{label} {name}".strip())
                    continue
                if not label:
                    continue
                for flag in action.option_strings:
                    if not flag.startswith("--") or flag in global_flags:
                        continue
                    if not re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", doc):
                        missing.append(f"{label} {flag}")

        walk(_build()[0], "")
        self.assertEqual(missing, [], "flags missing from docs/cli-json.md")

    def test_DOCS_MATCH_CLI_AC02_every_refusal_code_listed_in_cli_json_doc(self) -> None:
        import ast

        src = Path(__file__).resolve().parents[1] / "src" / "specone"
        code_arg = {"Refusal": 0, "_refuse": 0, "AdoptWarning": 0, "_error": 1, "Issue": 1}
        shape = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+")

        def const(node: ast.expr | None) -> str | None:
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                return node.value if shape.fullmatch(node.value) else None
            return None

        codes: dict[str, str] = {}
        for path in sorted(src.glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                found: list[str | None] = []
                if isinstance(node, ast.Call):
                    func = node.func
                    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                    index = code_arg.get(name)
                    if index is not None and len(node.args) > index:
                        found.append(const(node.args[index]))
                    found += [const(k.value) for k in node.keywords if k.arg == "code"]
                    if name == "SpeconeError" and node.args:
                        first = node.args[0]
                        text = (
                            first.values[0]
                            if isinstance(first, ast.JoinedStr) and first.values
                            else first
                        )
                        if isinstance(text, ast.Constant) and isinstance(text.value, str):
                            head = re.match(r"([a-z0-9_]+): ", text.value)
                            found.append(const(ast.Constant(head.group(1))) if head else None)
                elif isinstance(node, ast.Dict):
                    found += [
                        const(v)
                        for k, v in zip(node.keys, node.values, strict=True)
                        if isinstance(k, ast.Constant) and k.value == "code"
                    ]
                codes.update({c: path.name for c in found if c})
        self.assertGreater(len(codes), 40, "the code scan found too few codes")
        doc = CLI_JSON_DOC.read_text(encoding="utf-8")
        missing = [
            f"{c} ({f})"
            for c, f in sorted(codes.items())
            if not re.search(rf"(?<![\w-]){c}(?![\w-])", doc)
        ]
        self.maxDiff = None
        self.assertEqual(missing, [], "codes missing from docs/cli-json.md")

    def test_CLI_CORE_AC03_command_names_lists_registered_commands(self) -> None:
        from specone.cli import command_names

        with fake_cli():
            self.assertEqual(command_names(), sorted([*command_names()]))
            self.assertIn("fake", command_names())
            self.assertIn("fake-config", command_names())

    def test_CLI_CORE_AC03_schema_checker_rejects_bad_payloads(self) -> None:
        schema = load_schema("error-1")
        good = {"schema": "specone.error/1", "ok": False, "error": "x"}
        self.assertEqual(check(good, schema), [])
        self.assertNotEqual(check({**good, "error": 3}, schema), [])  # wrong type
        self.assertNotEqual(check({"schema": "specone.error/1", "ok": False}, schema), [])
        self.assertNotEqual(check({**good, "extra": 1}, schema), [])  # extra key
        self.assertNotEqual(check({**good, "ok": True}, schema), [])  # const
        self.assertNotEqual(check({**good, "schema": "specone.other/1"}, schema), [])
        enum_schema: dict[str, Any] = {"enum": ["error", "warning"]}
        self.assertNotEqual(check("info", enum_schema), [])
        minimum: dict[str, Any] = {"type": ["integer", "null"], "minimum": 1}
        self.assertNotEqual(check(0, minimum), [])
        self.assertEqual(check(None, minimum), [])
        self.assertNotEqual(check(True, minimum), [])  # a bool is not an integer
        items: dict[str, Any] = {"type": "array", "items": {"type": "string"}}
        self.assertNotEqual(check(["a", 1], items), [])


class _ClosedPipe(io.StringIO):
    """A stdout whose reader has gone away, like `specone ... | head -1`."""

    def __init__(self, fd: int) -> None:
        """Keeps a real file descriptor for `fileno`.

        Args:
            fd: A file descriptor that the CLI may redirect to /dev/null.
        """
        super().__init__()
        self._fd = fd

    def write(self, text: str) -> int:
        """Fails like a write to a closed pipe.

        Args:
            text: Ignored.

        Raises:
            BrokenPipeError: Always.
        """
        raise BrokenPipeError(32, "Broken pipe")

    def fileno(self) -> int:
        """Returns the real file descriptor.

        Returns:
            The descriptor given to the constructor.
        """
        return self._fd


class CliCoreOutputRobustnessTest(unittest.TestCase):
    def test_CLI_CORE_AC02_json_without_command_prints_version_payload(self) -> None:
        # INPUT-ROBUST-AC07 amends this: `--json` alone prints `specone.version/1`, exit 0.
        with fake_cli():
            code, payload, err = run_json(["--json"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["schema"], "specone.version/1")
        self.assertEqual(err, "")

    def test_CLI_CORE_AC02_closed_stdout_pipe_exits_without_traceback(self) -> None:
        with tempfile.TemporaryFile() as sink:
            pipe = _ClosedPipe(sink.fileno())
            err = io.StringIO()
            with (
                fake_cli(),
                mock.patch.object(sys, "stdout", pipe),
                contextlib.redirect_stderr(err),
            ):
                code = main(["fake", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(err.getvalue(), "")


class StdinTextAC04Test(unittest.TestCase):
    """CLI-CORE-AC04: free text from stdin with `-`."""

    def project(self) -> Path:
        """Writes a project with the spec DEMO and a blocker finding F1."""
        from tests.flow_support import ac_ids, design_md, spec_md, spec_rel
        from tests.support import make_project

        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = make_project(
            tmp,
            {
                spec_rel("DEMO"): spec_md("DEMO"),
                spec_rel("DEMO", "design.md"): design_md("DEMO", ac_ids("DEMO", 2)),
                "a.py": "a = 1\n",  # the finding below names a real file and line
            },
        )
        return root

    def run_stdin(self, text: str, *argv: str) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--json` and text on stdin."""
        with mock.patch.object(sys, "stdin", io.StringIO(text)):
            code, out, err = run_cli([*argv, "--json"])
        try:
            return code, json.loads(out)
        except ValueError:
            return code, {"stdout": out, "stderr": err}

    def test_CLI_CORE_AC04_note_question_reason_read_from_stdin(self) -> None:
        root = self.project()
        r = ("--root", str(root))
        text = 'it\'s $(rm -rf /) and `whoami` "quoted"\nsecond line'
        code, payload = self.run_stdin(
            text + "\n", "state", "set", "DEMO", "spec_review", "--note", "-", *r
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["state"]["history"][-1]["note"], text)
        code, payload = self.run_stdin(
            "Which DB?\n", "state", "set", "DEMO", "blocked", "--question", "-", *r
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["state"]["question"], "Which DB?")
        code, payload = self.run_stdin(
            "use postgres\n\n", "state", "set", "DEMO", "spec_review", "--note", "-", *r
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["state"]["history"][-1]["note"], "use postgres\n")
        code, payload = self.run_stdin(
            "ship it\n", "approve", "DEMO", "--by", "Ann", "--note", "-", *r
        )
        self.assertEqual(code, 0, payload)
        state = json.loads((root / "specs/features/demo/state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["history"][-1]["note"], "ship it")
        code, payload = self.run_stdin("stopped at 1.2\n", "handoff", "DEMO", "--note", "-", *r)
        self.assertEqual(code, 0, payload)
        handoff = (root / ".specone/state/DEMO.handoff.md").read_text(encoding="utf-8")
        self.assertIn("stopped at 1.2", handoff)
        code, payload = self.run_stdin("why so?\n", "metrics", "add", "DEMO", "--question", "-", *r)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["entries"][-1]["value"], "why so?")
        finding = [
            {
                "lens": "security",
                "severity": "blocker",
                "slug": "x",
                "file": "a.py",
                "line": 1,
                "ac": None,
                "summary": "s",
                "evidence": "e",
                "verified": False,
            }
        ]
        code, payload = self.run_stdin(
            json.dumps(finding), "findings", "add", "DEMO", "--lens", "security", *r
        )
        self.assertEqual(code, 0, payload)
        code, payload = self.run_stdin(
            "internal only\n",
            "findings",
            "waive",
            "DEMO",
            "F1",
            "--type",
            "wont-fix",
            "--by",
            "Ann",
            "--reason",
            "-",
            *r,
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["findings"][0]["waiver"]["reason"], "internal only")

    def test_CLI_CORE_AC04_title_spec_finding_and_knowledge_from_stdin(self) -> None:
        # CLI-CORE-AC04 (recheck round 2): agent text for `new --title`,
        # `metrics add --spec-finding` and `knowledge record` also goes on stdin.
        from tests.flow_support import spec_rel

        root = self.project()
        r = ("--root", str(root))
        title = "Fix `slugify` crash on $(id)"
        code, payload = self.run_stdin(title + "\n", "new", "SLUG-FIX", "--title", "-", *r)
        self.assertEqual(code, 0, payload)
        spec = (root / spec_rel("SLUG-FIX")).read_text(encoding="utf-8")
        self.assertIn(title, spec)
        text = "testable: AC02 says `fast` with no number"
        code, payload = self.run_stdin(
            text + "\n", "metrics", "add", "DEMO", "--spec-finding", "-", *r
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["entries"][-1]["value"], text)
        code, payload = self.run_stdin(
            "a rename only\n", "knowledge", "record", "DEMO", "--nothing-new", "--reason", "-", *r
        )
        self.assertEqual(code, 0, payload)
        state = json.loads((root / "specs/features/demo/state.json").read_text(encoding="utf-8"))
        self.assertIn("a rename only", json.dumps(state))
        code, payload = self.run_stdin("", "knowledge", "record", "DEMO", "--summary", "-", *r)
        self.assertEqual(code, 2, payload)

    def test_CLI_CORE_AC04_amend_note_and_audit_waive_reason_from_stdin(self) -> None:
        # CLI-CORE-AC04 (amended by FINISH-TOUCHES): `amend --note -` and
        # `audit waive --reason -` read stdin too.
        root = self.project()
        r = ("--root", str(root))
        self.run_stdin("x\n", "state", "set", "DEMO", "spec_review", "--note", "-", *r)
        self.run_stdin("ok\n", "approve", "DEMO", "--by", "Ann", "--note", "-", *r)
        spec = root / "specs/features/demo/spec.md"
        spec.write_text(spec.read_text("utf-8").replace("**Then**", "**Then** now", 1), "utf-8")
        code, payload = self.run_stdin("AC text changed\n", "amend", "DEMO", "--note", "-", *r)
        self.assertEqual(code, 0, payload)
        state = (root / "specs/features/demo/state.json").read_text(encoding="utf-8")
        self.assertIn("AC text changed", state)
        code, payload = self.run_stdin(
            "no fix yet\n",
            "audit",
            "waive",
            "GHSA-xxxx-yyyy-0001",
            "--reason",
            "-",
            "--by",
            "t",
            *r,
        )
        self.assertEqual(code, 0, payload)
        self.assertIn("no fix yet", json.dumps(payload))

    def test_CLI_CORE_AC04_empty_stdin_or_two_dashes_exit_2(self) -> None:
        root = self.project()
        r = ("--root", str(root))
        code, payload = self.run_stdin("", "state", "set", "DEMO", "spec_review", "--note", "-", *r)
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        code, payload = self.run_stdin(
            "x\n", "state", "set", "DEMO", "blocked", "--question", "-", "--note", "-", *r
        )
        self.assertEqual(code, 2, payload)
        self.assertIn("one", payload["error"])


if __name__ == "__main__":
    unittest.main()
