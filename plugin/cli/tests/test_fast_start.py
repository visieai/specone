"""Tests for loading only the running command's module (spec: FAST-START).

Every check that looks at `sys.modules` runs in a fresh child Python
(`python -c CHILD` with `PYTHONPATH` set to the CLI source), so modules this
test process already imported never hide or add anything.

The "eager path" is the same child with the `COMMANDS` test hook set to every
command (`specone.cli.COMMANDS = specone.cli._commands()`) before `main`
runs: that is how the CLI behaved before this change, so its exit code,
stdout and stderr are the reference for "the same as before".

Example spec IDs are built from parts (`ac_id`), so that tracing this
repository does not count them as mentions of real ACs (TEST-HYGIENE).
"""

from __future__ import annotations

import argparse
import json
import os
import pkgutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from tests.support import make_project
from tests.test_findings_close import CloseCase, finding
from tests.test_workflow import SPEC as CLOSE_SPEC

SRC = Path(__file__).resolve().parents[1] / "src"

CHILD = """
import json, os, sys
import specone.cli as cli
if os.environ.get("FAST_START_EAGER") == "1":
    cli.COMMANDS = cli._commands()
code = 0
try:
    code = cli.main(sys.argv[1:])
except SystemExit as exc:
    code = exc.code
finally:
    out_path = os.environ.get("FAST_START_MODULES")
    if out_path:
        loaded = sorted(
            name for name, mod in list(sys.modules.items())
            if name.startswith("specone.") and callable(getattr(mod, "register", None))
        )
        with open(out_path, "w", encoding="utf-8") as handle:
            json.dump(loaded, handle)
sys.stdout.flush()
sys.exit(code)
"""
"""Runs `specone.cli.main` with argv and writes the register-defining modules it loaded."""

IMPORT_ONLY = """
import json, sys
import_name = sys.argv[1]
__import__(import_name)
print(json.dumps(sorted(
    name for name, mod in list(sys.modules.items())
    if name.startswith("specone.") and callable(getattr(mod, "register", None))
)))
"""
"""Imports one module alone and prints the register-defining modules that brought in."""

SPEC_ID = "DEMO"

GWT = "- **Given** a thing\n- **When** it runs\n- **Then** it works\n"


def ac_id(prefix: str, number: int) -> str:
    """Builds an AC ID from its parts."""
    return f"{prefix}{'-'}AC{number:02d}"


def spec_text(spec_id: str) -> str:
    """Builds a valid `spec.md` with two ACs."""
    front = f"id: {spec_id}\ntitle: A test spec\nstatus: draft\nowner: tester\n"
    acs = "".join(f"### {ac_id(spec_id, n)}: Thing {n}\n\n{GWT}\n" for n in (1, 2))
    return (
        f"---\n{front}---\n\n# {spec_id} title\n\n"
        "## Purpose\n\nWhy this exists.\n\n"
        f"## Acceptance criteria\n\n{acs}"
        "## Constraints and non-goals\n\n- None.\n\n"
        "## Open questions\n\n"
        "## History\n\n- Created.\n"
    )


def project_files() -> dict[str, str]:
    """A small project: one spec and one test file naming its first AC."""
    mention = ac_id(SPEC_ID, 1).replace("-", "_")
    test_body = f"def test_{mention}_works() -> None:\n    assert True\n"
    return {
        "src/app.py": "VALUE = 1\n",
        f"specs/features/{SPEC_ID.lower()}/spec.md": spec_text(SPEC_ID),
        f"tests/test_{SPEC_ID.lower()}.py": test_body,
    }


def child_env(**extra: str) -> dict[str, str]:
    """The child's environment: ours without coverage variables, plus PYTHONPATH."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("COVERAGE_")}
    env["PYTHONPATH"] = str(SRC)
    env.update(extra)
    return env


def run_child(
    argv: Sequence[str], *, eager: bool, modules_out: Path | None = None, stdin: str = ""
) -> subprocess.CompletedProcess[str]:
    """Runs the CLI in a fresh Python.

    Args:
        argv: Arguments without the program name.
        eager: Whether to set the `COMMANDS` hook to every command first.
        modules_out: Where the child writes the register-defining modules it loaded.
        stdin: Text for the child's stdin.

    Returns:
        The finished process.
    """
    extra = {"FAST_START_EAGER": "1" if eager else "0"}
    if modules_out is not None:
        extra["FAST_START_MODULES"] = str(modules_out)
    return subprocess.run(
        [sys.executable, "-c", CHILD, *argv],
        input=stdin,
        capture_output=True,
        text=True,
        env=child_env(**extra),
        timeout=120,
        check=False,
    )


def imported_alone(module: str) -> set[str]:
    """The register-defining modules that importing `module` alone loads."""
    result = subprocess.run(
        [sys.executable, "-c", IMPORT_ONLY, module],
        capture_output=True,
        text=True,
        env=child_env(),
        timeout=120,
        check=True,
    )
    return set(json.loads(result.stdout))


CHECK_PROVIDERS = """
import json
import specone.cli as cli
cli._commands()
import specone.validate as validate
print(json.dumps(sorted({check.__module__ for check in validate._CHECKS})))
"""
"""Prints the modules that add checks to `validate` (`register_check`), all commands loaded."""


def check_providers() -> list[str]:
    """The modules whose checks `validate` runs before this change."""
    result = subprocess.run(
        [sys.executable, "-c", CHECK_PROVIDERS],
        capture_output=True,
        text=True,
        env=child_env(),
        timeout=120,
        check=True,
    )
    return list(json.loads(result.stdout))


def allowed_modules(module: str) -> set[str]:
    """The register-defining modules a command may load (FAST-START-AC01).

    Its own module and what importing it alone loads. When that includes
    `specone.validate`, the modules that add validate's checks (and what they
    import) count as validate's own: without them its output would change.
    """
    allowed = {f"specone.{module}"} | imported_alone(f"specone.{module}")
    if "specone.validate" in allowed:
        for provider in check_providers():
            allowed |= {provider} | imported_alone(provider)
    return allowed


def command_modules() -> list[str]:
    """Short names of the `specone` modules that define a callable `register` (D0028)."""
    names = []
    for info in sorted(
        pkgutil.iter_modules(import_module("specone").__path__), key=lambda m: m.name
    ):
        if info.name.startswith("_") or info.name == "cli":
            continue
        if callable(getattr(import_module(f"specone.{info.name}"), "register", None)):
            names.append(info.name)
    return names


def registered_names(module: str) -> list[str]:
    """The command names one module registers on a fresh subparsers object."""
    from specone import cli

    parser = argparse.ArgumentParser(prog="specone")
    subparsers: Any = parser.add_subparsers(dest="command", parser_class=cli._Parser)
    import_module(f"specone.{module}").register(subparsers)
    return sorted(subparsers.choices)


class FastStartAC01Test(unittest.TestCase):
    """FAST-START-AC01: running a command imports no other command module."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = make_project(Path(self._tmp.name) / "proj", project_files())
        self.scratch = Path(self._tmp.name)

    def check_command(self, module: str, argv: list[str]) -> None:
        """Runs `argv` lazily and eagerly; checks loaded modules, output and exit code."""
        modules_file = self.scratch / f"modules-{module}.json"
        lazy = run_child(argv, eager=False, modules_out=modules_file)
        eager = run_child(argv, eager=True)
        loaded = set(json.loads(modules_file.read_text(encoding="utf-8")))
        extra = sorted(loaded - allowed_modules(module))
        self.assertEqual(extra, [], f"`{argv[2]}` imported other command modules")
        self.assertEqual(lazy.returncode, eager.returncode)
        self.assertEqual(lazy.stdout, eager.stdout)
        self.assertEqual(lazy.stderr, eager.stderr)

    def test_FAST_START_AC01_validate_loads_only_its_module(self) -> None:
        self.check_command("validate", ["--root", str(self.root), "validate", "--json"])

    def test_FAST_START_AC01_status_loads_only_its_module(self) -> None:
        self.check_command("status", ["--root", str(self.root), "status", "--json"])

    def test_FAST_START_AC01_context_loads_only_its_module(self) -> None:
        self.check_command("context", ["--root", str(self.root), "context", SPEC_ID, "--json"])


NO_SOURCES = """
import json
import specone.command as command
command.module_source = lambda name: ""
import specone.validate as validate
validate._load_check_providers()
print(json.dumps(sorted({check.__module__ for check in validate._CHECKS})))
"""
"""Loads validate's checks as if no module source could be read (a sourceless install)."""


class FastStartAC01ChecksKeptTest(unittest.TestCase):
    """FAST-START-AC01: validate never runs fewer checks than before (review F1)."""

    def test_FAST_START_AC01_checks_kept_without_sources(self) -> None:
        result = subprocess.run(
            [sys.executable, "-c", NO_SOURCES],
            capture_output=True,
            text=True,
            env=child_env(),
            timeout=120,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout), check_providers())


class FastStartAC01DiscoveryTest(unittest.TestCase):
    """FAST-START-AC01 with the D0028 constraint: commands are still found by module."""

    def test_FAST_START_AC01_command_module_maps_every_registered_name(self) -> None:
        from specone import cli

        lookup = getattr(cli, "command_module", None)
        if lookup is None:
            self.fail("specone.cli.command_module missing")
        modules = command_modules()
        self.assertIn("validate", modules)
        seen: dict[str, str] = {}
        for module in modules:
            for name in registered_names(module):
                seen[name] = module
                self.assertEqual(lookup(name), module, f"command {name!r}")
        self.assertEqual(sorted(seen), cli.command_names())
        self.assertEqual(lookup("next"), "context")
        self.assertEqual(lookup("testrun"), "workflow")

    def test_FAST_START_AC01_command_module_unknown_is_none(self) -> None:
        from specone import cli

        lookup = getattr(cli, "command_module", None)
        if lookup is None:
            self.fail("specone.cli.command_module missing")
        self.assertIsNone(lookup("nope"))
        self.assertIsNone(lookup(""))

    def test_FAST_START_AC01_command_module_imports_no_command_module(self) -> None:
        code = (
            "import json, sys\n"
            "import specone.cli as cli\n"
            "lookup = getattr(cli, 'command_module', None)\n"
            "names = ('validate', 'next', 'testrun', 'nope')\n"
            "answers = [lookup(n) for n in names] if lookup else None\n"
            "print(json.dumps({'answers': answers, 'loaded': sorted(\n"
            "    n for n, m in list(sys.modules.items())\n"
            "    if n.startswith('specone.') and callable(getattr(m, 'register', None)))}))\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            env=child_env(),
            timeout=120,
            check=True,
        )
        data = json.loads(result.stdout)
        self.assertIsNotNone(data["answers"], "specone.cli.command_module missing")
        self.assertEqual(data["answers"], ["validate", "context", "workflow", None])
        self.assertEqual(data["loaded"], [])

    def test_FAST_START_AC01_guard_hook_loads_no_other_command(self) -> None:
        # SECRET-GUARD-AC03 constraint: running `specone guard` loads only the guard module.
        payload = {
            "session_id": "s",
            "hook_event_name": "PreToolUse",
            "cwd": "/project",
            "tool_name": "Read",
            "tool_input": {"file_path": "README.md"},
        }
        with tempfile.TemporaryDirectory() as tmp:
            modules_file = Path(tmp) / "modules.json"
            result = run_child(
                ["guard"], eager=False, modules_out=modules_file, stdin=json.dumps(payload)
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            loaded = set(json.loads(modules_file.read_text(encoding="utf-8")))
        allowed = {"specone.guard"} | imported_alone("specone.guard")
        self.assertEqual(sorted(loaded - allowed), [])


def state_files(state_name: str) -> dict[str, str]:
    """The small project with the quick-lane spec in `state_name` and no runs."""
    state = {
        "schema_version": 1,
        "id": SPEC_ID,
        "state": state_name,
        "lane": "quick",
        "approval": None,
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": [],
    }
    files = project_files()
    files[f"specs/features/{SPEC_ID.lower()}/state.json"] = json.dumps(state)
    return files


def masked(text: str, root: Path) -> str:
    """Replaces the project root (plain and JSON-escaped) with `<ROOT>`."""
    for form in (json.dumps(str(root))[1:-1], str(root)):
        text = text.replace(form, "<ROOT>")
    return text


class FastStartAC01SideEffectsTest(unittest.TestCase):
    """FAST-START-AC01: output and exit codes are the same as before.

    State guards (`register_guard`) and validate checks (`register_check`) are
    added as import side effects of other command modules, so a command that
    runs them must still see every one, in the same order.
    """

    def run_both(self, args: list[str], state_name: str = "implementing") -> None:
        """Runs `args` lazily and eagerly, each on its own fresh project copy."""
        results = []
        for eager in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root = make_project(Path(tmp) / "proj", state_files(state_name))
                done = run_child(["--root", str(root), *args], eager=eager)
                results.append(
                    (done.returncode, masked(done.stdout, root), masked(done.stderr, root))
                )
        lazy, eager_result = results
        self.assertEqual(lazy[0], eager_result[0], args)
        self.assertEqual(lazy[1], eager_result[1], args)
        self.assertEqual(lazy[2], eager_result[2], args)

    def test_FAST_START_AC01_state_set_done_refusals_unchanged(self) -> None:
        self.run_both(["state", "set", SPEC_ID, "done", "--by", "tester", "--json"], "verifying")

    def test_FAST_START_AC01_state_set_verifying_refusals_unchanged(self) -> None:
        self.run_both(["state", "set", SPEC_ID, "verifying", "--by", "tester", "--json"])

    def test_FAST_START_AC01_next_output_unchanged(self) -> None:
        self.run_both(["next", SPEC_ID, "--json"])

    def test_FAST_START_AC01_trace_output_unchanged(self) -> None:
        self.run_both(["trace", SPEC_ID, "--json"])


class FastStartAC02Test(unittest.TestCase):
    """FAST-START-AC02: help, errors and guarded flags are unchanged."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = make_project(Path(self._tmp.name), project_files())

    def assert_same(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        """Checks that the default path and the eager path behave the same for argv."""
        lazy = run_child(argv, eager=False)
        eager = run_child(argv, eager=True)
        self.assertEqual(lazy.returncode, eager.returncode, argv)
        self.assertEqual(lazy.stdout, eager.stdout, argv)
        self.assertEqual(lazy.stderr, eager.stderr, argv)
        return lazy

    def test_FAST_START_AC02_help_errors_and_flags_unchanged(self) -> None:
        spec_id = SPEC_ID
        cases: list[list[str]] = [
            [],
            ["--help"],
            ["validate", "--help"],
            ["--json"],
            ["valdate"],
            ["bogus", "--json"],
            ["approve", spec_id, "--forc"],
            ["state", "set", spec_id, "done", "--forc"],
            ["--root", str(self.root), "--json", "status"],
            ["--json", "validate", "--bogus"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                self.assert_same(argv)

    def test_FAST_START_AC02_invalid_choice_lists_every_command(self) -> None:
        from specone import cli

        result = self.assert_same(["valdate"])
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid choice", result.stderr)
        for name in cli.command_names():
            self.assertIn(repr(name), result.stderr, name)


class FastStartAC01WaivedBlockerTest(CloseCase):
    """FAST-START-AC01: validate still reports a waived blocker as before."""

    def test_FAST_START_AC01_waived_blocker_warning_unchanged(self) -> None:
        root = self.repo()
        self.add(root, [finding()])
        code, out = self.cli(
            root, "findings", "waive", CLOSE_SPEC, "F1", "--by", "Ann", "--reason", "r",
            "--type", "wont-fix",  # WAIVE-ONE-AC01: a waiver names its reason type
        )  # fmt: skip
        self.assertEqual(code, 0, out)
        argv = ["--root", str(root), "validate", CLOSE_SPEC, "--json"]
        lazy = run_child(argv, eager=False)
        eager = run_child(argv, eager=True)
        self.assertEqual(
            (lazy.returncode, lazy.stdout, lazy.stderr),
            (eager.returncode, eager.stdout, eager.stderr),
        )
        codes = [issue["code"] for issue in json.loads(lazy.stdout)["issues"]]
        self.assertIn("waived_blocker", codes)


if __name__ == "__main__":
    unittest.main()
