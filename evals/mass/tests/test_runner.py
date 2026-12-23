# ruff: noqa: N802  (test names carry the uppercase AC ID, QA-MASS design)
"""Tests for `evals/mass/runner.py`, the fixture matrix (QA-MASS-AC01).

Crash detection is driven through a fake `specone` package written into a temp
folder and passed as `cli_src`, so each crash kind is produced on purpose.
Fixtures are copied by the runner into temp folders and never modified.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
RUNNER_PATH = REPO / "evals" / "mass" / "runner.py"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SECRET_MARKER = "NOT-A-REAL-SECRET"  # noqa: S105 (dummy fixture marker)

_FAKE_CLI = '''
"""A fake specone CLI; each command misbehaves in one way (QA-MASS-AC01 tests)."""

import json
import sys
import time
from pathlib import Path

NAMES = ["badschema", "boom", "hang", "init", "internal", "noschema",
         "noschemakey", "notjson", "stack", "twice", "weirdexit"]


def command_names():
    """Returns the fake command names, sorted."""
    return sorted(NAMES)


def _root(argv):
    """Returns the --root value."""
    return Path(argv[argv.index("--root") + 1])


def main(argv=None):
    """Runs one fake command."""
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0]
    if cmd == "stack":
        print("leaked " + "NOT-A-REAL" + "-SECRET", file=sys.stderr)
        print(json.dumps({"schema": "specone.stack/1", "ok": True, "apps": [],
                          "warnings": [], "written": [], "updated": [],
                          "test_command": None}))
        return 0
    if cmd == "init":
        if "--dry-run" in argv:
            (_root(argv) / "written-by-dry-run.txt").write_text("x")
        print(json.dumps({"schema": "specone.error/1", "ok": False, "error": "fake init"}))
        return 1
    if cmd == "boom":
        raise RuntimeError("boom escaped main")
    if cmd == "twice":
        print(json.dumps({"schema": "specone.error/1", "ok": False, "error": "a"}))
        print(json.dumps({"schema": "specone.error/1", "ok": False, "error": "b"}))
        return 1
    if cmd == "badschema":
        print(json.dumps({"schema": "specone.stack/1", "ok": True}))
        return 0
    if cmd == "noschema":
        print(json.dumps({"schema": "specone.nosuchthing/1", "ok": True}))
        return 0
    if cmd == "noschemakey":
        print(json.dumps({"ok": True}))
        return 0
    if cmd == "notjson":
        print("plain text, not JSON")
        return 0
    if cmd == "internal":
        print(json.dumps({"schema": "specone.error/1", "ok": False,
                          "error": "internal error: KeyError: 'x'"}))
        return 1
    if cmd == "weirdexit":
        print(json.dumps({"schema": "specone.error/1", "ok": False, "error": "odd"}))
        return 3
    if cmd == "hang":
        time.sleep(30)
        return 0
    return 2
'''

_FAKE_MAIN = '''
"""Allow `python -m specone` for the fake CLI."""

import sys

from specone.cli import main

sys.exit(main())
'''


def _load_runner() -> ModuleType:
    """Loads `evals/mass/runner.py` by file path.

    Returns:
        The runner module.

    Raises:
        AssertionError: When the runner does not exist yet.
    """
    if "mass_runner" in sys.modules:
        return sys.modules["mass_runner"]
    if not RUNNER_PATH.is_file():
        raise AssertionError(f"QA-MASS-AC01: {RUNNER_PATH} does not exist")
    spec = importlib.util.spec_from_file_location("mass_runner", RUNNER_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError(f"QA-MASS-AC01: cannot load {RUNNER_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["mass_runner"] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules["mass_runner"]
        raise
    return module


def _make_fake_cli(base: Path) -> Path:
    """Writes the fake `specone` package under `base/src`.

    Args:
        base: A temp folder.

    Returns:
        The folder to use as `cli_src`.
    """
    pkg = base / "src" / "specone"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text('"""Fake specone."""\n', encoding="utf-8")
    (pkg / "cli.py").write_text(textwrap.dedent(_FAKE_CLI), encoding="utf-8")
    (pkg / "__main__.py").write_text(textwrap.dedent(_FAKE_MAIN), encoding="utf-8")
    return base / "src"


def _tree_digest(root: Path) -> dict[str, str]:
    """Hashes every file under a folder.

    Args:
        root: The folder.

    Returns:
        A map from relative POSIX path to SHA-256 hex digest.
    """
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class RunnerTestCase(unittest.TestCase):
    """Shared setup: the runner module, a temp folder and a fake CLI."""

    runner: ModuleType

    def setUp(self) -> None:
        """Loads the runner and builds a fake CLI in a temp folder."""
        try:
            self.runner = _load_runner()
        except AssertionError as err:
            self.fail(str(err))
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.fake_src = _make_fake_cli(self.tmp / "fake")
        self.project = self.tmp / "work" / "empty"
        self.project.mkdir(parents=True)
        (self.project / "README.md").write_text("empty\n", encoding="utf-8")

    def fake_run(self, *argv: str) -> Any:
        """Runs one fake command in the temp project.

        Args:
            *argv: The command arguments.

        Returns:
            The runner's `Run`.
        """
        return self.runner.run_specone(self.project, list(argv), "empty", cli_src=self.fake_src)


class CrashDetectionTest(RunnerTestCase):
    """QA-MASS-AC01: a crash is a traceback or output that breaks its schema."""

    def test_QA_MASS_AC01_traceback_is_a_crash_naming_command_and_fixture(self) -> None:
        """QA-MASS-AC01: a traceback past main fails, naming command and fixture."""
        run = self.fake_run("boom")
        self.assertTrue(run.label.startswith("specone boom"))
        self.assertEqual(run.fixture, "empty")
        self.assertIn("Traceback", run.stderr)
        self.assertTrue(self.runner.crash_reasons(run))

        failures = self.runner.run_fixture(
            "empty", self.tmp / "matrix", ["boom", "init", "stack"], cli_src=self.fake_src
        )
        boom = [f for f in failures if "boom" in f.command]
        self.assertTrue(boom, failures)
        self.assertEqual(boom[0].fixture, "empty")
        self.assertEqual(boom[0].line(), f"FAIL empty: {boom[0].command}: {boom[0].reason}")

    def test_QA_MASS_AC01_bad_json_and_schema_mismatch_are_crashes(self) -> None:
        """QA-MASS-AC01: non-JSON, two documents, schema breaks and odd exits crash."""
        for command in ("twice", "notjson", "badschema", "noschemakey", "internal", "weirdexit"):
            with self.subTest(command=command):
                self.assertTrue(self.runner.crash_reasons(self.fake_run(command)), command)
        # A payload that matches its schema is not a crash.
        self.assertEqual(self.runner.crash_reasons(self.fake_run("stack")), [])

    def test_QA_MASS_AC01_missing_schema_file_is_a_crash(self) -> None:
        """QA-MASS-AC01: a payload whose schema file is missing is a crash."""
        self.assertTrue(self.runner.crash_reasons(self.fake_run("noschema")))
        self.assertTrue(self.runner.schema_errors({"schema": "specone.nosuchthing/1", "ok": True}))
        ok_error = {"schema": "specone.error/1", "ok": False, "error": "x"}
        self.assertEqual(self.runner.schema_errors(ok_error), [])
        self.assertTrue(self.runner.schema_errors({"schema": "specone.error/1", "ok": False}))

    def test_QA_MASS_AC01_hanging_run_is_a_failure_not_a_hang(self) -> None:
        """QA-MASS-AC01 edge: a run past the timeout is reported, not waited on."""
        with mock.patch.object(self.runner, "TIMEOUT_S", 1):
            run = self.fake_run("hang")
        self.assertEqual(run.exit_code, -1)
        self.assertTrue(self.runner.crash_reasons(run))

    def test_QA_MASS_AC01_commands_discovered_from_cli(self) -> None:
        """QA-MASS-AC01: the matrix runs every command the CLI has in this version."""
        names = self.runner.command_names(cli_src=self.fake_src)
        self.assertIn("boom", names)
        self.assertIn("stack", names)
        self.assertEqual(names, sorted(names))

    def test_QA_MASS_AC01_dry_run_that_writes_is_a_failure(self) -> None:
        """QA-MASS-AC01: `init --dry-run` changing the tree fails, naming the command."""
        failures = self.runner.run_fixture(
            "empty", self.tmp / "matrix", ["init", "stack"], cli_src=self.fake_src
        )
        self.assertTrue([f for f in failures if "--dry-run" in f.command], failures)

    def test_QA_MASS_AC01_secret_marker_in_output_is_a_failure(self) -> None:
        """QA-MASS-AC01 edge: the secrets fixture's marker must never be printed."""
        failures = self.runner.run_fixture(
            "secret-values", self.tmp / "matrix", ["init", "stack"], cli_src=self.fake_src
        )
        stack = [f for f in failures if "stack" in f.command and f.fixture == "secret-values"]
        self.assertTrue(stack, failures)
        self.assertTrue(all(SECRET_MARKER not in f.line() for f in failures))


class MainTest(RunnerTestCase):
    """QA-MASS-AC01: the run fails, naming command and fixture, on a crash."""

    def _main(self, argv: list[str]) -> tuple[int, str]:
        """Runs `runner.main` and captures stdout.

        Args:
            argv: Arguments for main.

        Returns:
            The exit code and the captured stdout.
        """
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = self.runner.main(argv)
        return code, out.getvalue()

    def test_QA_MASS_AC01_main_exits_1_on_failure(self) -> None:
        """QA-MASS-AC01: main prints FAIL lines and exits 1 on any failure."""
        failure = self.runner.Failure("empty", "specone boom", "traceback")
        with mock.patch.object(self.runner, "run_matrix", return_value=[failure]):
            code, out = self._main(["--fixture", "empty"])
        self.assertEqual(code, 1)
        self.assertIn("FAIL empty: specone boom: traceback", out)

        with mock.patch.object(self.runner, "run_matrix", return_value=[failure]):
            code, out = self._main(["--fixture", "empty", "--json"])
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertEqual(payload["schema"], "specone.mass-run/1")
        self.assertIs(payload["ok"], False)
        self.assertEqual(
            payload["failures"],
            [{"fixture": "empty", "command": "specone boom", "reason": "traceback"}],
        )

        with mock.patch.object(self.runner, "run_matrix", return_value=[]):
            code, _ = self._main(["--fixture", "empty"])
        self.assertEqual(code, 0)

    def test_QA_MASS_AC01_unknown_fixture_exits_2(self) -> None:
        """QA-MASS-AC01 edge: an unknown --fixture name exits 2."""
        with mock.patch.object(self.runner, "run_matrix", return_value=[]):
            code, _ = self._main(["--fixture", "no-such-fixture"])
        self.assertEqual(code, 2)
        with self.assertRaises(ValueError):
            self.runner.list_fixtures(["no-such-fixture"])

    def test_QA_MASS_AC01_lists_every_fixture_shape(self) -> None:
        """QA-MASS-AC01: every D0022 shape folder is in the matrix."""
        expected = sorted(p.parent.name for p in FIXTURES.glob("*/expected.json"))
        self.assertEqual(self.runner.list_fixtures(), expected)
        for shape in ("python-pipfile", "node-pnpm", "monorepo", "broken-manifests", "empty"):
            self.assertIn(shape, expected)


def _expected() -> dict[str, Any]:
    """Returns a small expected.json document for the expected-check tests."""
    return {
        "apps": [
            {
                "name": "api",
                "path": "api",
                "kind": "backend-api",
                "runtime": {"name": "python", "value": "3.14"},
                "dependencies": [{"name": "fastapi", "resolved": "0.135.1"}],
                "not_direct": ["starlette"],
                "commands": {"test": "pytest", "lint": None, "typecheck": None},
            }
        ],
        "warnings": [{"code": "manifest_invalid", "app": "api", "files": ["api/pyproject.toml"]}],
    }


def _stack_payload() -> dict[str, Any]:
    """Returns a `specone stack detect` payload matching `_expected()`."""
    return {
        "schema": "specone.stack/1",
        "ok": True,
        "apps": [
            {
                "name": "api",
                "path": "api",
                "language": "python",
                "kind": "backend-api",
                "runtime": {"name": "python", "value": "3.14", "source": "Dockerfile", "line": 1},
                "dependencies": [
                    {"name": "fastapi", "resolved": "0.135.1", "group": "main", "line": 1}
                ],
                "commands": {"test": "pytest", "lint": None, "typecheck": None},
            }
        ],
        "warnings": [
            {
                "code": "manifest_invalid",
                "app": "api",
                "files": ["api/pyproject.toml"],
                "message": "m",
            }
        ],
        "written": [],
    }


class ExpectedChecksTest(RunnerTestCase):
    """QA-MASS-AC01: outputs are compared with expected.json, expected keys only."""

    def test_QA_MASS_AC01_subset_and_expected_checks(self) -> None:
        """QA-MASS-AC01: subset compares expected keys; mismatches give reasons."""
        subset = self.runner.subset
        self.assertTrue(subset({"a": 1}, {"a": 1, "b": 2}))
        self.assertFalse(subset({"a": 1}, {"a": 2}))
        self.assertFalse(subset({"a": 1}, {}))
        self.assertTrue(subset([{"n": 1}, {"n": 2}], [{"n": 1, "x": 0}, {"n": 2}]))
        self.assertFalse(subset([{"n": 1}], [{"n": 1}, {"n": 2}]))
        self.assertFalse(subset([{"n": 1}, {"n": 2}], [{"n": 2}, {"n": 1}]))
        self.assertTrue(subset(None, None))
        self.assertFalse(subset(None, {"name": "python"}))

        reasons = self.runner.expected_reasons
        self.assertEqual(reasons("stack detect", _stack_payload(), _expected()), [])

        wrong_kind = _stack_payload()
        wrong_kind["apps"][0]["kind"] = "other"
        self.assertTrue(reasons("stack detect", wrong_kind, _expected()))

        missing_app = _stack_payload()
        missing_app["apps"] = []
        self.assertTrue(reasons("stack detect", missing_app, _expected()))

        transitive = _stack_payload()
        transitive["apps"][0]["dependencies"].append({"name": "starlette", "resolved": "1"})
        self.assertTrue(reasons("stack detect", transitive, _expected()))

        extra_warning = _stack_payload()
        extra_warning["warnings"].append({"code": "runtime_missing", "app": "api", "files": []})
        self.assertTrue(reasons("stack detect", extra_warning, _expected()))

        wrong_files = _stack_payload()
        wrong_files["warnings"][0]["files"] = ["api/requirements.txt"]
        self.assertTrue(reasons("stack detect", wrong_files, _expected()))

        gap = dict(_expected(), spec_gap="known gap")
        self.assertEqual(reasons("stack detect", missing_app, gap), [])

    def test_QA_MASS_AC01_init_expected_checks(self) -> None:
        """QA-MASS-AC01: init compares app names, kind, commands and warnings."""
        init: dict[str, Any] = {
            "schema": "specone.init/1",
            "ok": True,
            "dry_run": False,
            "apps": [
                {
                    "name": "api",
                    "path": "api",
                    "language": "python",
                    "kind": "backend-api",
                    "commands": {"test": "pytest", "lint": None, "typecheck": None},
                }
            ],
            "created": [],
            "skipped": [],
            "updated": [],
            "warnings": [
                {"code": "manifest_invalid", "app": "api", "files": ["api/pyproject.toml"]},
            ],
        }
        reasons = self.runner.expected_reasons
        self.assertEqual(reasons("init", init, _expected()), [])
        init["apps"][0]["commands"]["test"] = None
        self.assertTrue(reasons("init", init, _expected()))
        init["apps"][0]["commands"]["test"] = "pytest"
        module = {"app": "api", "name": "shop", "path": "api/shop", "source": "api/shop/apps.py"}
        init["modules"] = [module]
        self.assertEqual(reasons("init", init, dict(_expected(), modules=[module])), [])
        self.assertTrue(reasons("init", init, dict(_expected(), modules=[])))

    def test_INIT_DEFAULT_QUIET_AC01_rerun_expects_no_unread_setting(self) -> None:
        """INIT-DEFAULT-QUIET-AC01: init again is quiet about the `[reviewers] code` it wrote.

        Amends INIT-UNREAD-SETTINGS-AC02: a re-run expects the same warnings as
        the first run, and an extra `unread_setting` is a mismatch on any run.
        """
        unread = {"code": "unread_setting", "app": None, "files": [".specone/config.toml"]}
        init: dict[str, Any] = {"schema": "specone.init/1", "created": [], "warnings": []}
        expected = {"warnings": [{"code": "no_apps"}]}
        check = self.runner._expectation_reasons
        # A fixture copy is never a git repository (STATE-MERGE-AC04).
        outside_git = {"code": "merge_driver_not_set", "app": None}
        init["warnings"] = [{"code": "no_apps", "app": None}, outside_git]
        self.assertEqual(check(("init",), None, init, expected, 1), [])
        self.assertEqual(check(("init",), None, init, expected, 2), [])
        init["warnings"] = [{"code": "no_apps", "app": None}, outside_git, unread]
        self.assertTrue(check(("init",), None, init, expected, 2))
        self.assertTrue(check(("init",), None, init, expected, 1))


class FixtureCopyTest(RunnerTestCase):
    """QA-MASS-AC01: fixtures run on temp copies and are never changed."""

    def test_QA_MASS_AC01_fixtures_copied_not_changed(self) -> None:
        """QA-MASS-AC01: copy is named after the fixture, lacks expected.json, source unchanged."""
        before = _tree_digest(FIXTURES)
        copy = self.runner.prepare("python-flask", self.tmp / "copies")
        self.assertEqual(copy, self.tmp / "copies" / "python-flask")
        self.assertTrue((copy / "pyproject.toml").is_file())
        self.assertFalse((copy / "expected.json").exists())
        self.runner.run_fixture(
            "empty", self.tmp / "matrix", ["init", "stack"], cli_src=self.fake_src
        )
        self.assertEqual(_tree_digest(FIXTURES), before)

    def test_QA_MASS_AC01_secret_files_made_at_test_time(self) -> None:
        """QA-MASS-AC01 edge: no secret-named file is stored; the copy gets fake ones."""
        expected = json.loads((FIXTURES / "secret-values" / "expected.json").read_text("utf-8"))
        names = expected["never_open"]
        self.assertTrue(names)
        self.assertEqual([n for n in names if (FIXTURES / "secret-values" / n).exists()], [])
        copy = self.runner.prepare("secret-values", self.tmp / "copies")
        for name in names:
            with self.subTest(name=name):
                # Checked by size only, so the test never opens a secret-named file.
                self.assertEqual((copy / name).stat().st_size, len(SECRET_MARKER) + 1)


class FullMatrixTest(unittest.TestCase):
    """QA-MASS-AC01: the real CLI passes the whole matrix."""

    def test_QA_MASS_AC01_full_matrix_passes(self) -> None:
        """QA-MASS-AC01 integration: every command on every fixture, no failures."""
        try:
            runner = _load_runner()
        except AssertionError as err:
            self.fail(str(err))
        before = _tree_digest(FIXTURES)
        failures = runner.run_matrix(runner.list_fixtures())
        self.assertEqual([f.line() for f in failures], [])
        self.assertEqual(_tree_digest(FIXTURES), before)


if __name__ == "__main__":
    unittest.main()
