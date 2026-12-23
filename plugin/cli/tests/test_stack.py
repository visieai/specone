"""Tests for `specone stack detect` (spec: CLI-STACK, AC01 to AC06).

Every test name carries the AC it covers. `specone.stack` is imported inside the
tests, so a missing module fails only the tests that need it. Fixtures from
`evals/mass/fixtures/` are copied (without `expected.json`) into a temporary
folder named after the fixture, and never modified.
"""

from __future__ import annotations

import builtins
import contextlib
import io
import json
import os
import tempfile
import unittest
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, Literal
from unittest import mock

from specone.secrets import is_secret
from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, copy_fixture, run_cli

FIXTURES = Path(__file__).resolve().parents[3] / "evals" / "mass" / "fixtures"
STACK_MD = ".specone/knowledge/apps/{app}/stack.md"
DEPS_MD = ".specone/knowledge/apps/{app}/stack-deps.md"
DATE = "2026-12-01"
MARKER = "NOT-A-REAL-SECRET"


@contextlib.contextmanager
def temp_dir() -> Iterator[Path]:
    """Creates a temporary folder.

    Yields:
        The resolved path of a new, empty temporary folder.
    """
    with tempfile.TemporaryDirectory() as name:
        yield Path(name).resolve()


def write_files(root: Path, files: Mapping[str, str | bytes]) -> Path:
    """Writes files below a folder (no `.specone/config.toml` is added).

    Args:
        root: The project folder; created when missing.
        files: POSIX paths relative to `root` mapped to their content.

    Returns:
        `root`.
    """
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return root


def load_expected(name: str) -> dict[str, Any]:
    """Reads a fixture's expected.json.

    Args:
        name: The fixture folder name.

    Returns:
        The decoded expected.json.
    """
    data: dict[str, Any] = json.loads((FIXTURES / name / "expected.json").read_text("utf-8"))
    return data


class StackTestCase(unittest.TestCase):
    """Helpers shared by the CLI-STACK tests."""

    def detect(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone --root <root> stack detect --json` and checks the schema.

        Args:
            root: The project root.
            *extra: Extra arguments after `detect`.

        Returns:
            The exit code and the decoded payload.
        """
        code, out, _err = run_cli(["--root", str(root), "stack", "detect", "--json", *extra])
        try:
            payload: dict[str, Any] = json.loads(out)
        except json.JSONDecodeError:
            self.fail(f"stdout is not one JSON document (exit {code}): {out!r}")
        if code == 0:
            errors = check(payload, load_schema("stack-1"))
            self.assertEqual(errors, [], f"payload does not match stack-1: {payload}")
        return code, payload

    def detect_ok(self, root: Path, *extra: str) -> dict[str, Any]:
        """Runs detection and asserts exit 0.

        Args:
            root: The project root.
            *extra: Extra arguments after `detect`.

        Returns:
            The decoded payload.
        """
        code, payload = self.detect(root, *extra)
        self.assertEqual(code, 0, payload)
        return payload

    def app(self, payload: dict[str, Any], name: str) -> dict[str, Any]:
        """Finds one app in a payload by name.

        Args:
            payload: A `specone.stack/1` payload.
            name: The app name.

        Returns:
            The app object.
        """
        for item in payload["apps"]:
            if item["name"] == name:
                found: dict[str, Any] = item
                return found
        self.fail(f"app {name!r} not in {[a['name'] for a in payload['apps']]}")

    def dep(self, app: dict[str, Any], name: str, group: str | None = None) -> dict[str, Any]:
        """Finds one dependency of an app.

        Args:
            app: An app object.
            name: The dependency name.
            group: The group, when it matters.

        Returns:
            The dependency object.
        """
        for item in app["dependencies"]:
            if item["name"] == name and (group is None or item["group"] == group):
                found: dict[str, Any] = item
                return found
        self.fail(f"dependency {name!r} not in {[d['name'] for d in app['dependencies']]}")

    def warning_keys(self, payload: dict[str, Any]) -> list[tuple[str, str | None, list[str]]]:
        """Lists warnings as (code, app, files).

        Args:
            payload: A `specone.stack/1` payload.

        Returns:
            One tuple per warning, in output order.
        """
        return [(w["code"], w["app"], list(w["files"])) for w in payload["warnings"]]

    def codes(self, payload: dict[str, Any], app: str | None = None) -> list[str]:
        """Lists warning codes, optionally for one app.

        Args:
            payload: A `specone.stack/1` payload.
            app: Keep only warnings of this app when given.

        Returns:
            The warning codes in output order.
        """
        return [w["code"] for w in payload["warnings"] if app is None or w["app"] == app]

    def assert_subset(self, actual: Any, expected: Any, where: str) -> None:
        """Checks that every key in `expected` has the same value in `actual`.

        Args:
            actual: The value from the CLI output.
            expected: The expected value; dicts compare only their own keys,
                lists compare item by item and must have the same length.
            where: A label used in failure messages.
        """
        if isinstance(expected, dict):
            self.assertIsInstance(actual, dict, where)
            for key, value in expected.items():
                self.assertIn(key, actual, f"{where}: missing key {key!r}")
                self.assert_subset(actual[key], value, f"{where}/{key}")
        elif isinstance(expected, list):
            self.assertIsInstance(actual, list, where)
            self.assertEqual(len(actual), len(expected), f"{where}: {actual!r} vs {expected!r}")
            for index, (got, want) in enumerate(zip(actual, expected, strict=True)):
                self.assert_subset(got, want, f"{where}/{index}")
        else:
            self.assertEqual(actual, expected, where)


@contextlib.contextmanager
def patched_today(value: str) -> Iterator[None]:
    """Patches `today()` wherever the stack package keeps a reference to it.

    Args:
        value: The date string `today()` returns.

    Yields:
        Nothing; the patch is active inside the block.
    """
    import specone.stack.cmd as cmd_module
    import specone.stack.stackmd as stackmd_module

    with contextlib.ExitStack() as stack:
        for module in (stackmd_module, cmd_module):
            if hasattr(module, "today"):
                stack.enter_context(mock.patch.object(module, "today", return_value=value))
        yield


@contextlib.contextmanager
def open_spy() -> Iterator[list[str]]:
    """Records every path passed to `open` (builtins, io and os) while active.

    Yields:
        The list of opened paths, filled as files are opened.
    """
    opened: list[str] = []
    real_builtin = builtins.open
    real_io = io.open
    real_os = os.open

    def record(file: Any) -> None:
        if isinstance(file, str | bytes | os.PathLike):
            opened.append(os.fsdecode(file))

    def spy_builtin(file: Any, *args: Any, **kwargs: Any) -> Any:
        record(file)
        return real_builtin(file, *args, **kwargs)

    def spy_io(file: Any, *args: Any, **kwargs: Any) -> Any:
        record(file)
        return real_io(file, *args, **kwargs)

    def spy_os(path: Any, *args: Any, **kwargs: Any) -> Any:
        record(path)
        return real_os(path, *args, **kwargs)

    with (
        mock.patch.object(builtins, "open", spy_builtin),
        mock.patch.object(io, "open", spy_io),
        mock.patch.object(os, "open", spy_os),
    ):
        yield opened


PYPROJECT_ALL_RUNTIMES = """\
[project]
name = "proj"
requires-python = ">=3.12"
dependencies = []

[tool.poetry.dependencies]
python = "^3.12"
"""

PIPFILE_RUNTIME = """\
[packages]

[requires]
python_version = "3.13"
"""


class PythonRuntimeTest(StackTestCase):
    """CLI-STACK-AC01: Python version."""

    def test_CLI_STACK_AC01_runtime_order_and_sources(self) -> None:
        # CLI-STACK-AC01: each source is listed as {value, source, line}; runtime
        # is the first present in the order .python-version, runtime.txt,
        # Dockerfile, requires-python, Poetry python (then Pipfile [requires]).
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    ".python-version": "# pinned\n3.13.2\n",
                    "runtime.txt": "python-3.13.1\n",
                    "Dockerfile": "# base\nFROM python:3.13-slim AS base\nCOPY . /app\n",
                    "pyproject.toml": PYPROJECT_ALL_RUNTIMES,
                    "Pipfile": PIPFILE_RUNTIME,
                },
            )
            payload = self.detect_ok(root)
            app = self.app(payload, "proj")
            self.assertEqual(app["language"], "python")
            self.assertEqual(
                [
                    (c["value"], c["source"], c["line"], c["exact"])
                    for c in app["runtime_candidates"]
                ],
                [
                    ("3.13.2", ".python-version", 2, True),
                    ("3.13.1", "runtime.txt", 1, True),
                    ("3.13", "Dockerfile", 2, True),
                    (">=3.12", "pyproject.toml", 3, False),
                    ("^3.12", "pyproject.toml", 7, False),
                    ("3.13", "Pipfile", 4, True),
                ],
            )
            self.assertEqual(
                app["runtime"],
                {
                    "name": "python",
                    "value": "3.13.2",
                    "source": ".python-version",
                    "line": 2,
                    "exact": True,
                },
            )
            self.assertEqual(app["runtimes"], [app["runtime"]])
            # Same major.minor everywhere: no conflict.
            self.assertNotIn("runtime_conflict", self.codes(payload))

            steps = [
                (".python-version", ("3.13.1", "runtime.txt", 1)),
                ("runtime.txt", ("3.13", "Dockerfile", 2)),
                ("Dockerfile", (">=3.12", "pyproject.toml", 3)),
            ]
            for removed, want in steps:
                with self.subTest(removed=removed):
                    (root / removed).unlink()
                    runtime = self.app(self.detect_ok(root), "proj")["runtime"]
                    self.assertEqual((runtime["value"], runtime["source"], runtime["line"]), want)

            with self.subTest(step="poetry python after requires-python"):
                (root / "pyproject.toml").write_text(
                    '[project]\nname = "proj"\ndependencies = []\n\n'
                    '[tool.poetry.dependencies]\npython = "^3.12"\n',
                    encoding="utf-8",
                )
                runtime = self.app(self.detect_ok(root), "proj")["runtime"]
                self.assertEqual(
                    (runtime["value"], runtime["source"], runtime["line"]),
                    ("^3.12", "pyproject.toml", 6),
                )

            with self.subTest(step="Pipfile [requires] last"):
                (root / "pyproject.toml").unlink()
                runtime = self.app(self.detect_ok(root), "proj")["runtime"]
                self.assertEqual(
                    (runtime["value"], runtime["source"], runtime["line"]), ("3.13", "Pipfile", 4)
                )

    def test_CLI_STACK_AC01_range_kept_not_exact(self) -> None:
        # CLI-STACK-AC01 (Clarification): a range is kept as written with
        # exact false and is never compared for runtime_conflict.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "pyproject.toml": PYPROJECT_ALL_RUNTIMES.replace(
                        '\n[tool.poetry.dependencies]\npython = "^3.12"\n', ""
                    ),
                    "Dockerfile": "FROM python:latest\n",
                },
            )
            payload = self.detect_ok(root)
            app = self.app(payload, "proj")
            self.assertEqual(
                app["runtime"],
                {
                    "name": "python",
                    "value": ">=3.12",
                    "source": "pyproject.toml",
                    "line": 3,
                    "exact": False,
                },
            )
            # `latest` has no version, so it is not a candidate.
            self.assertEqual([c["source"] for c in app["runtime_candidates"]], ["pyproject.toml"])
            self.assertNotIn("runtime_conflict", self.codes(payload))
            self.assertNotIn("runtime_missing", self.codes(payload))

            (root / "Dockerfile").write_text("FROM python:3.11\n", encoding="utf-8")
            payload = self.detect_ok(root)
            self.assertEqual(self.app(payload, "proj")["runtime"]["value"], "3.11")
            self.assertNotIn("runtime_conflict", self.codes(payload))

    def test_CLI_STACK_AC01_conflict_names_both_files(self) -> None:
        # CLI-STACK-AC01: two exact versions that disagree give a warning naming
        # both files (root-relative); only major.minor is compared.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "api/.python-version": "3.13.2\n",
                    "api/Dockerfile": "FROM python:3.12.8-slim\n",
                    "api/requirements.txt": "requests==2.32.5\n",
                },
            )
            payload = self.detect_ok(root)
            self.assertEqual(self.app(payload, "api")["runtime"]["value"], "3.13.2")
            conflicts = [w for w in self.warning_keys(payload) if w[0] == "runtime_conflict"]
            self.assertEqual(
                conflicts, [("runtime_conflict", "api", ["api/.python-version", "api/Dockerfile"])]
            )
            message = next(
                w["message"] for w in payload["warnings"] if w["code"] == "runtime_conflict"
            )
            self.assertTrue(message)

            with self.subTest(case="same major.minor is not a conflict"):
                (root / "api/Dockerfile").write_text("FROM python:3.13.1-slim\n", encoding="utf-8")
                self.assertNotIn("runtime_conflict", self.codes(self.detect_ok(root)))

            with self.subTest(case="later FROM with another version"):
                (root / "api/.python-version").unlink()
                (root / "api/Dockerfile").write_text(
                    "FROM python:3.13 AS build\nRUN true\nFROM python:3.12-slim\n",
                    encoding="utf-8",
                )
                payload = self.detect_ok(root)
                runtime = self.app(payload, "api")["runtime"]
                self.assertEqual((runtime["value"], runtime["line"]), ("3.13", 1))
                conflicts = [w for w in self.warning_keys(payload) if w[0] == "runtime_conflict"]
                self.assertEqual(conflicts, [("runtime_conflict", "api", ["api/Dockerfile"])])

    def test_CLI_STACK_AC01_missing_runtime_warns(self) -> None:
        # CLI-STACK-AC01: no source -> runtime null with a runtime_missing warning.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"requirements.txt": "pytest==9.0.1\n"})
            payload = self.detect_ok(root)
            app = self.app(payload, "proj")
            self.assertIsNone(app["runtime"])
            self.assertEqual(app["runtimes"], [])
            self.assertEqual(app["runtime_candidates"], [])
            self.assertIn(("runtime_missing", "proj", []), self.warning_keys(payload))

    def test_CLI_STACK_AC01_pilot_dockerfile_only_314(self) -> None:
        # CLI-STACK-AC01: pilot shape (pinned requirements.txt + FROM
        # python:3.14-slim) gives runtime 3.14 from the Dockerfile.
        with temp_dir() as tmp:
            root = copy_fixture("python-requirements-pinned", tmp)
            payload = self.detect_ok(root)
            app = self.app(payload, "python-requirements-pinned")
            self.assertEqual(
                app["runtime"],
                {
                    "name": "python",
                    "value": "3.14",
                    "source": "Dockerfile",
                    "line": 1,
                    "exact": True,
                },
            )
            self.assertNotIn("runtime_missing", self.codes(payload))

    def test_CLI_STACK_AC01_no_apps_warning(self) -> None:
        # CLI-STACK-AC01 (Clarification, warning codes): no manifest -> no apps
        # and a no_apps warning; exit 0.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"README.md": "# nothing\n"})
            payload = self.detect_ok(root)
            self.assertEqual(payload["apps"], [])
            self.assertEqual(
                [(w["code"], w["app"]) for w in payload["warnings"]], [("no_apps", None)]
            )


class PythonDependencyTest(StackTestCase):
    """CLI-STACK-AC02: Python dependencies and commands."""

    def test_CLI_STACK_AC02_pep503_names(self) -> None:
        # CLI-STACK-AC02: names are normalized as in PEP 503.
        from specone.stack.files import pep503

        self.assertEqual(pep503("Flask_Login"), "flask-login")
        self.assertEqual(pep503("FastAPI"), "fastapi")
        self.assertEqual(pep503("zope.interface"), "zope-interface")
        self.assertEqual(pep503("a-._b"), "a-b")

    def test_CLI_STACK_AC02_requirements_groups_constraints_resolution(self) -> None:
        # CLI-STACK-AC02: requirements*.txt groups, constraint as declared,
        # resolved from an exact == pin else null, PEP 503 names, file lines.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "requirements.txt": (
                        "FastAPI==0.135.1  # web\n"
                        "Flask_Login>=0.6\n"
                        "-r requirements-dev.txt\n"
                        "https://example.invalid/pkg.whl\n"
                        "uvicorn[standard] >= 0.30 ; python_version > '3.8'\n"
                    ),
                    "requirements-dev.txt": "\n# tools\nruff\n",
                },
            )
            app = self.app(self.detect_ok(root), "proj")
            got = [
                (
                    d["name"],
                    d["ecosystem"],
                    d["group"],
                    d["constraint"],
                    d["resolved"],
                    d["source"],
                    d["line"],
                    d["resolved_from"],
                )
                for d in app["dependencies"]
            ]
            self.assertEqual(
                got,
                [
                    (
                        "fastapi",
                        "python",
                        "main",
                        "==0.135.1",
                        "0.135.1",
                        "requirements.txt",
                        1,
                        "requirements.txt",
                    ),
                    ("flask-login", "python", "main", ">=0.6", None, "requirements.txt", 2, None),
                    ("uvicorn", "python", "main", ">=0.30", None, "requirements.txt", 5, None),
                    ("ruff", "python", "dev", "", None, "requirements-dev.txt", 3, None),
                ],
            )

    def test_CLI_STACK_AC02_pyproject_groups_and_lockfile_first(self) -> None:
        # CLI-STACK-AC02: [project] -> main, optional extras -> extra:<e>,
        # [dependency-groups] -> <g>; the lockfile wins over a pin; transitive
        # lock entries are not listed.
        pyproject = (
            "[project]\n"  # 1
            'name = "proj"\n'  # 2
            "dependencies = [\n"  # 3
            '    "FastAPI==0.135.0",\n'  # 4
            '    "httpx>=0.28",\n'  # 5
            '    "rich==14.0.0",\n'  # 6
            "]\n"  # 7
            "\n"  # 8
            "[project.optional-dependencies]\n"  # 9
            'test = ["pytest>=9.0"]\n'  # 10
            "\n"  # 11
            "[dependency-groups]\n"  # 12
            'lint = ["ruff>=0.14", {include-group = "x"}]\n'  # 13
        )
        lock = (
            "version = 1\n\n"
            '[[package]]\nname = "fastapi"\nversion = "0.135.1"\n\n'
            '[[package]]\nname = "httpx"\nversion = "0.28.1"\n\n'
            '[[package]]\nname = "starlette"\nversion = "0.49.1"\n\n'
            '[[package]]\nname = "pytest"\nversion = "9.0.1"\n\n'
            '[[package]]\nname = "ruff"\nversion = "0.14.3"\n'
        )
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"pyproject.toml": pyproject, "uv.lock": lock})
            app = self.app(self.detect_ok(root), "proj")
            got = [
                (
                    d["name"],
                    d["group"],
                    d["constraint"],
                    d["resolved"],
                    d["source"],
                    d["line"],
                    d["resolved_from"],
                )
                for d in app["dependencies"]
            ]
            self.assertEqual(
                got,
                [
                    ("fastapi", "main", "==0.135.0", "0.135.1", "pyproject.toml", 4, "uv.lock"),
                    ("httpx", "main", ">=0.28", "0.28.1", "pyproject.toml", 5, "uv.lock"),
                    # Not in the lockfile: the exact pin still resolves it.
                    ("rich", "main", "==14.0.0", "14.0.0", "pyproject.toml", 6, "pyproject.toml"),
                    ("pytest", "extra:test", ">=9.0", "9.0.1", "pyproject.toml", 10, "uv.lock"),
                    ("ruff", "lint", ">=0.14", "0.14.3", "pyproject.toml", 13, "uv.lock"),
                ],
            )
            self.assertNotIn("starlette", [d["name"] for d in app["dependencies"]])

    def test_CLI_STACK_AC02_poetry_groups(self) -> None:
        # CLI-STACK-AC02: [tool.poetry] dependencies -> main (python skipped),
        # poetry groups use their name, dev-dependencies -> dev; table values
        # use their version; poetry.lock resolves.
        pyproject = (
            "[tool.poetry]\n"  # 1
            'name = "proj"\n'  # 2
            "\n"  # 3
            "[tool.poetry.dependencies]\n"  # 4
            'python = "^3.12"\n'  # 5
            'Django = {version = "^5.2", extras = ["argon2"]}\n'  # 6
            'celery = "^5.5"\n'  # 7
            "\n"  # 8
            "[tool.poetry.group.test.dependencies]\n"  # 9
            'pytest = "^9.0"\n'  # 10
            "\n"  # 11
            "[tool.poetry.dev-dependencies]\n"  # 12
            'mypy = "^1.18"\n'  # 13
        )
        lock = (
            '[[package]]\nname = "django"\nversion = "5.2.8"\n\n'
            '[[package]]\nname = "pytest"\nversion = "9.0.1"\n'
        )
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"pyproject.toml": pyproject, "poetry.lock": lock})
            app = self.app(self.detect_ok(root), "proj")
            got = [
                (
                    d["name"],
                    d["group"],
                    d["constraint"],
                    d["resolved"],
                    d["line"],
                    d["resolved_from"],
                )
                for d in app["dependencies"]
            ]
            self.assertEqual(
                got,
                [
                    ("django", "main", "^5.2", "5.2.8", 6, "poetry.lock"),
                    ("celery", "main", "^5.5", None, 7, None),
                    ("pytest", "test", "^9.0", "9.0.1", 10, "poetry.lock"),
                    ("mypy", "dev", "^1.18", None, 13, None),
                ],
            )
            self.assertNotIn("python", [d["name"] for d in app["dependencies"]])
            runtime = app["runtime"]
            self.assertEqual((runtime["value"], runtime["line"]), ("^3.12", 5))

    def test_CLI_STACK_AC02_lock_in_parent_folder(self) -> None:
        # CLI-STACK-AC02: a lockfile in a parent folder up to the project root
        # resolves versions; resolved_from is relative to the app folder.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "uv.lock": '[[package]]\nname = "fastapi"\nversion = "0.135.1"\n',
                    "services/api/pyproject.toml": (
                        '[project]\nname = "api"\ndependencies = ["fastapi>=0.115"]\n'
                    ),
                },
            )
            app = self.app(self.detect_ok(root), "api")
            self.assertEqual(app["path"], "services/api")
            fastapi = self.dep(app, "fastapi")
            self.assertEqual(fastapi["resolved"], "0.135.1")
            self.assertEqual(fastapi["resolved_from"], "../../uv.lock")
            self.assertEqual((fastapi["source"], fastapi["line"]), ("pyproject.toml", 3))

    def test_CLI_STACK_AC02_pipfile(self) -> None:
        # CLI-STACK-AC02 (Clarification, D0022): Pipfile [packages] -> main,
        # [dev-packages] -> dev, Pipfile.lock resolves, runtime from [requires].
        with temp_dir() as tmp:
            root = copy_fixture("python-pipfile", tmp)
            payload = self.detect_ok(root)
            app = self.app(payload, "python-pipfile")
            self.assertEqual((app["language"], app["kind"]), ("python", "other"))
            runtime = app["runtime"]
            self.assertEqual(
                (runtime["value"], runtime["source"], runtime["line"]), ("3.11", "Pipfile", 14)
            )
            got = [
                (
                    d["name"],
                    d["group"],
                    d["constraint"],
                    d["resolved"],
                    d["source"],
                    d["line"],
                    d["resolved_from"],
                )
                for d in app["dependencies"]
            ]
            self.assertEqual(
                got,
                [
                    ("requests", "main", "*", "2.32.5", "Pipfile", 7, "Pipfile.lock"),
                    ("httpx", "main", "==0.28.1", "0.28.1", "Pipfile", 8, "Pipfile.lock"),
                    ("pytest", "dev", ">=9.0", "9.0.1", "Pipfile", 11, "Pipfile.lock"),
                ],
            )
            self.assertEqual(app["commands"]["test"], "pytest")
            self.assertNotIn("no_apps", self.codes(payload))

    def test_CLI_STACK_AC02_commands_only_for_present_tools(self) -> None:
        # CLI-STACK-AC02: pytest -> `pytest`, ruff -> `ruff check .`, mypy ->
        # `mypy .`; a tool that is not present gives no command.
        cases: list[tuple[str, dict[str, str | None]]] = [
            (
                "pytest==9.0.1\nruff\nmypy>=1.18\n",
                {"test": "pytest", "lint": "ruff check .", "typecheck": "mypy ."},
            ),
            ("pytest\n", {"test": "pytest", "lint": None, "typecheck": None}),
            ("ruff\n", {"test": None, "lint": "ruff check .", "typecheck": None}),
            ("pytest-django==4.11.1\nrequests\n", {"test": None, "lint": None, "typecheck": None}),
        ]
        for index, (requirements, want) in enumerate(cases):
            with self.subTest(requirements=requirements), temp_dir() as tmp:
                root = write_files(tmp / f"p{index}", {"requirements.txt": requirements})
                payload = self.detect_ok(root)
                app = self.app(payload, f"p{index}")
                self.assertEqual(app["commands"], want)
                has_warning = ("no_test_command", f"p{index}", []) in self.warning_keys(payload)
                self.assertEqual(has_warning, want["test"] is None)

    def test_CLI_STACK_AC02_pilot_fastapi_from_pin(self) -> None:
        # CLI-STACK-AC02: the pilot fixture's FastAPI version is its == pin.
        with temp_dir() as tmp:
            root = copy_fixture("python-requirements-pinned", tmp)
            app = self.app(self.detect_ok(root), "python-requirements-pinned")
            fastapi = self.dep(app, "fastapi")
            self.assertEqual(
                (fastapi["constraint"], fastapi["resolved"], fastapi["resolved_from"]),
                ("==0.135.1", "0.135.1", "requirements.txt"),
            )
            self.assertEqual(app["commands"]["test"], "pytest")


PACKAGE_JSON = """\
{
  "name": "web",
  "private": true,
  "engines": {
    "node": ">=22"
  },
  "scripts": {
    "test": "vitest",
    "lint": "eslint .",
    "typecheck": "tsc --noEmit"
  },
  "dependencies": {
    "next": "^16.4.0",
    "left-pad": "1.3.0"
  },
  "devDependencies": {
    "typescript": "^6.0.0"
  },
  "optionalDependencies": {
    "fsevents": "^2.3.3"
  }
}
"""

PACKAGE_LOCK = """\
{
  "name": "web",
  "lockfileVersion": 3,
  "packages": {
    "": {"name": "web"},
    "node_modules/next": {"version": "16.4.6"},
    "node_modules/typescript": {"version": "6.0.3"},
    "node_modules/styled-jsx": {"version": "5.1.6"}
  }
}
"""


class NodeTest(StackTestCase):
    """CLI-STACK-AC03: Node."""

    def test_CLI_STACK_AC03_node_runtime_order_dockerfile_stage(self) -> None:
        # CLI-STACK-AC03: runtime order .nvmrc, .node-version, Dockerfile FROM
        # node:<v> (any stage), engines.node.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "web",
                {
                    "package.json": PACKAGE_JSON,
                    ".nvmrc": "v22.17.0\n",
                    ".node-version": "22.17.1\n",
                    "Dockerfile": (
                        "FROM --platform=linux/amd64 node:22.17.0-alpine AS build\n"
                        "RUN npm ci\n"
                        "FROM node:22.17.0-alpine\n"
                    ),
                },
            )
            app = self.app(self.detect_ok(root), "web")
            self.assertEqual(app["language"], "node")
            self.assertEqual(
                app["runtime"],
                {"name": "node", "value": "22.17.0", "source": ".nvmrc", "line": 1, "exact": True},
            )
            self.assertEqual(
                [(c["value"], c["source"], c["line"]) for c in app["runtime_candidates"]],
                [
                    ("22.17.0", ".nvmrc", 1),
                    ("22.17.1", ".node-version", 1),
                    ("22.17.0", "Dockerfile", 1),
                    (">=22", "package.json", 5),
                ],
            )
            for removed, want in [
                (".nvmrc", ("22.17.1", ".node-version", 1)),
                (".node-version", ("22.17.0", "Dockerfile", 1)),
                ("Dockerfile", (">=22", "package.json", 5)),
            ]:
                with self.subTest(removed=removed):
                    (root / removed).unlink()
                    runtime = self.app(self.detect_ok(root), "web")["runtime"]
                    self.assertEqual((runtime["value"], runtime["source"], runtime["line"]), want)

    def test_CLI_STACK_AC03_website_two_stage_dockerfile(self) -> None:
        # CLI-STACK-AC03: website fixture (no engines, FROM node:26.13.1-alpine
        # in two stages) -> 26.13.1 from the Dockerfile, no conflict.
        with temp_dir() as tmp:
            root = copy_fixture("node-npm-next", tmp)
            payload = self.detect_ok(root)
            self.assertEqual([a["name"] for a in payload["apps"]], ["node-npm-next"])
            runtime = self.app(payload, "node-npm-next")["runtime"]
            self.assertEqual(
                (runtime["value"], runtime["source"], runtime["line"]), ("26.13.1", "Dockerfile", 1)
            )
            self.assertNotIn("runtime_conflict", self.codes(payload))

    def test_CLI_STACK_AC03_dockerfile_stage_conflict(self) -> None:
        # CLI-STACK-AC03 (Clarification): a later FROM node with a different
        # version gives runtime_conflict naming the Dockerfile.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "web",
                {
                    "package.json": '{"name": "web"}\n',
                    "Dockerfile": "FROM node:24 AS build\nFROM node:26.1.0-slim\n",
                },
            )
            payload = self.detect_ok(root)
            self.assertEqual(self.app(payload, "web")["runtime"]["value"], "24")
            self.assertIn(("runtime_conflict", "web", ["Dockerfile"]), self.warning_keys(payload))

    def test_CLI_STACK_AC03_package_manager_and_locks(self) -> None:
        # CLI-STACK-AC03: package manager and every direct dependency with its
        # resolved version, each with source and line.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "web", {"package.json": PACKAGE_JSON, "package-lock.json": PACKAGE_LOCK}
            )
            app = self.app(self.detect_ok(root), "web")
            self.assertEqual(
                app["package_manager"],
                {"name": "npm", "version": None, "source": "package-lock.json", "line": None},
            )
            got = [
                (
                    d["name"],
                    d["ecosystem"],
                    d["group"],
                    d["constraint"],
                    d["resolved"],
                    d["source"],
                    d["line"],
                    d["resolved_from"],
                )
                for d in app["dependencies"]
            ]
            self.assertEqual(
                got,
                [
                    (
                        "next",
                        "node",
                        "main",
                        "^16.4.0",
                        "16.4.6",
                        "package.json",
                        13,
                        "package-lock.json",
                    ),
                    # Not in the lock: an exact version in package.json resolves it.
                    (
                        "left-pad",
                        "node",
                        "main",
                        "1.3.0",
                        "1.3.0",
                        "package.json",
                        14,
                        "package.json",
                    ),
                    (
                        "typescript",
                        "node",
                        "dev",
                        "^6.0.0",
                        "6.0.3",
                        "package.json",
                        17,
                        "package-lock.json",
                    ),
                    ("fsevents", "node", "optional", "^2.3.3", None, "package.json", 20, None),
                ],
            )
            self.assertNotIn("styled-jsx", [d["name"] for d in app["dependencies"]])

            with self.subTest(case="packageManager field wins"):
                data = json.loads(PACKAGE_JSON)
                data = {
                    "name": "web",
                    "packageManager": "pnpm@10.12.1+sha512.abc",
                    **{k: v for k, v in data.items() if k != "name"},
                }
                (root / "package.json").write_text(json.dumps(data, indent=2) + "\n", "utf-8")
                app = self.app(self.detect_ok(root), "web")
                self.assertEqual(
                    app["package_manager"],
                    {"name": "pnpm", "version": "10.12.1", "source": "package.json", "line": 3},
                )

            with self.subTest(case="no lockfile, no field"):
                (root / "package-lock.json").unlink()
                (root / "package.json").write_text(PACKAGE_JSON, encoding="utf-8")
                app = self.app(self.detect_ok(root), "web")
                # CLI-STACK-AC03: nothing names another manager -> npm.
                self.assertEqual(app["package_manager"]["name"], "npm")
                self.assertIsNone(self.dep(app, "next")["resolved"])

    def test_CLI_STACK_AC03_yarn_entry_with_many_specs_reads_in_linear_time(self) -> None:
        # CLI-STACK-AC03: a yarn.lock header naming many specs stays fast.
        import time

        from specone.stack.locks import read_yarn_lock

        specs = ", ".join(f'"a@^1.{n}"' for n in range(5000))
        text = f'{specs}:\n  version "1.0.0"\n  resolved "https://r/a/-/a-1.0.0.tgz"\n'
        started = time.monotonic()
        found = read_yarn_lock(text)
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(found["a@^1.4999"], "1.0.0")

    def test_CLI_STACK_AC03_pnpm_and_yarn_lockfiles(self) -> None:
        # CLI-STACK-AC03: pnpm-lock.yaml (v9) and yarn.lock (v1) resolve
        # versions; the manager comes from packageManager or the lockfile.
        with temp_dir() as tmp:
            pnpm = self.app(self.detect_ok(copy_fixture("node-pnpm", tmp)), "node-pnpm")
            self.assertEqual(
                pnpm["package_manager"],
                {"name": "pnpm", "version": "10.12.1", "source": "package.json", "line": 5},
            )
            self.assertEqual(
                [(d["name"], d["resolved"], d["resolved_from"]) for d in pnpm["dependencies"]],
                [
                    ("express", "5.1.0", "pnpm-lock.yaml"),
                    ("zod", "4.1.12", "pnpm-lock.yaml"),
                    ("typescript", "6.0.3", "pnpm-lock.yaml"),
                    ("vitest", "4.0.8", "pnpm-lock.yaml"),
                ],
            )
            yarn = self.app(self.detect_ok(copy_fixture("node-yarn", tmp)), "node-yarn")
            self.assertEqual(
                yarn["package_manager"],
                {"name": "yarn", "version": None, "source": "yarn.lock", "line": None},
            )
            self.assertEqual(
                [(d["name"], d["resolved"], d["resolved_from"]) for d in yarn["dependencies"]],
                [
                    ("vue", "3.5.22", "yarn.lock"),
                    ("vite", "7.1.12", "yarn.lock"),
                    ("vitest", "4.0.8", "yarn.lock"),
                    ("vue-tsc", "3.1.3", "yarn.lock"),
                ],
            )

    def test_CLI_STACK_AC03_scripts_to_commands(self) -> None:
        # CLI-STACK-AC03: scripts test/lint/typecheck -> `<pm> run <script>`,
        # `npm test` for npm's test script; a missing script gives no command.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "web", {"package.json": PACKAGE_JSON, "package-lock.json": PACKAGE_LOCK}
            )
            app = self.app(self.detect_ok(root), "web")
            self.assertEqual(
                app["commands"],
                {"test": "npm test", "lint": "npm run lint", "typecheck": "npm run typecheck"},
            )

            data = json.loads(PACKAGE_JSON)
            data["packageManager"] = "yarn@4.9.1"
            del data["scripts"]["lint"]
            (root / "package.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
            app = self.app(self.detect_ok(root), "web")
            self.assertEqual(
                app["commands"],
                {"test": "yarn run test", "lint": None, "typecheck": "yarn run typecheck"},
            )

            del data["scripts"]
            (root / "package.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
            payload = self.detect_ok(root)
            self.assertEqual(
                self.app(payload, "web")["commands"],
                {"test": None, "lint": None, "typecheck": None},
            )
            self.assertIn(("no_test_command", "web", []), self.warning_keys(payload))


PILOT_REQUIREMENTS = "fastapi==0.135.1\npydantic==2.12.4\npytest==9.0.1\n"


class StackMdTest(StackTestCase):
    """CLI-STACK-AC04: write stack.md."""

    def pilot(self, tmp: Path) -> Path:
        """Writes a small pilot-shaped project named `proj`.

        Args:
            tmp: The temporary parent folder.

        Returns:
            The project root.
        """
        return write_files(
            tmp / "proj",
            {"requirements.txt": PILOT_REQUIREMENTS, "Dockerfile": "FROM python:3.14-slim\n"},
        )

    def test_CLI_STACK_AC04_no_write_without_flag(self) -> None:
        # CLI-STACK-AC04: without --write nothing is written; with no previous
        # stack.md, `changed` is null.
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            payload = self.detect_ok(root, "--app", "proj")
            self.assertEqual(payload["written"], [])
            app = self.app(payload, "proj")
            self.assertIsNone(app["changed"])
            self.assertEqual(app["stack_file"], STACK_MD.format(app="proj"))
            self.assertFalse((root / ".specone").exists())

    def test_CLI_STACK_AC04_write_unconfirmed_and_confirmed(self) -> None:
        # CLI-STACK-AC04/AC06: --write creates stack.md with every value and its
        # source file:line, the date, kind, frameworks and status unconfirmed;
        # --confirmed ends with `status: confirmed <date>`; a second write replaces.
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            target = root / STACK_MD.format(app="proj")
            deps = root / DEPS_MD.format(app="proj")
            written = [STACK_MD.format(app="proj"), DEPS_MD.format(app="proj")]
            with patched_today(DATE):
                payload = self.detect_ok(root, "--app", "proj", "--write")
            self.assertEqual(payload["written"], written)
            text = target.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# Stack: proj\n"), text)
            for needle in (
                f"<!-- source: specone stack detect, updated: {DATE} -->",
                "- App: `proj` (`.`)",
                "- Kind: backend-api",
                "- Frameworks: fastapi 0.135.1",
                f"- Detected: {DATE}",
                "| python | 3.14 | Dockerfile:1 |",
                "| test | pytest |",
            ):
                self.assertIn(needle, text)
            # CLI-STACK-AC04 (step-1-4 item 23): the dependency list is in stack-deps.md.
            self.assertNotIn("| pydantic |", text)
            self.assertIn("stack-deps.md", text)
            deps_text = deps.read_text(encoding="utf-8")
            for needle in (
                "| fastapi | main | ==0.135.1 | 0.135.1 | requirements.txt:1 | requirements.txt |",
                "| pydantic | main | ==2.12.4 | 2.12.4 | requirements.txt:2 | requirements.txt |",
            ):
                self.assertIn(needle, deps_text)
            for item in (text, deps_text):
                self.assertEqual(item.rstrip("\n").splitlines()[-1], "status: unconfirmed")
                self.assertTrue(item.endswith("\n"))

            with patched_today("2026-12-02"):
                payload = self.detect_ok(root, "--app", "proj", "--write", "--confirmed")
            self.assertEqual(payload["written"], written)
            for written_path in (target, deps):
                text = written_path.read_text(encoding="utf-8")
                self.assertEqual(text.rstrip("\n").splitlines()[-1], "status: confirmed 2026-12-02")
                self.assertEqual(text.count("status:"), 1)
            self.assertEqual(self.app(payload, "proj")["changed"], [])

    def test_CLI_STACK_AC04_write_never_follows_a_symlink(self) -> None:
        # CLI-STACK-AC04 (v0.7 security review, CWE-59): a committed stack.md that
        # is a symlink is replaced, never written through; a knowledge folder
        # that leads outside the project is refused.
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            outside = tmp / "outside.txt"
            outside.write_text("keep\n", encoding="utf-8")
            target = root / STACK_MD.format(app="proj")
            target.parent.mkdir(parents=True)
            target.symlink_to(outside)
            self.detect_ok(root, "--app", "proj", "--write")
            self.assertEqual(outside.read_text(encoding="utf-8"), "keep\n")
            self.assertFalse(target.is_symlink())
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            elsewhere = tmp / "elsewhere"
            elsewhere.mkdir()
            apps = root / STACK_MD.format(app="proj")
            apps.parent.parent.mkdir(parents=True)
            apps.parent.symlink_to(elsewhere, target_is_directory=True)
            code, payload = self.detect(root, "--app", "proj", "--write")
            self.assertEqual(code, 1, payload)
            self.assertIn("outside the project", payload["error"])
            self.assertEqual(list(elsewhere.iterdir()), [])

    def test_CLI_STACK_AC04_changed_without_write(self) -> None:
        # CLI-STACK-AC04: with a previous stack.md, `changed` lists
        # {name, old, new, source} sorted by name; without --write the file is
        # not touched.
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            with patched_today(DATE):
                self.detect_ok(root, "--write")
            target = root / STACK_MD.format(app="proj")
            before = target.read_bytes()

            payload = self.detect_ok(root, "--app", "proj")
            self.assertEqual(self.app(payload, "proj")["changed"], [])

            write_files(
                root,
                {
                    "requirements.txt": "fastapi==0.136.0\npytest==9.0.1\nhttpx==0.28.1\n",
                    "Dockerfile": "FROM python:3.15-slim\n",
                },
            )
            payload = self.detect_ok(root, "--app", "proj")
            self.assertEqual(payload["written"], [])
            self.assertEqual(target.read_bytes(), before)
            code, out, _err = run_cli(["--root", str(root), "stack", "detect"])
            self.assertEqual(code, 0, out)
            self.assertIn("run with --write to update stack.md", out)
            code, _out, err = run_cli(["--root", str(root), "stack", "detect", "--app", "nope"])
            self.assertEqual(code, 2)
            self.assertIn("known apps: proj", err)
            self.assertEqual(
                self.app(payload, "proj")["changed"],
                [
                    {
                        "name": "fastapi",
                        "old": "0.135.1",
                        "new": "0.136.0",
                        "source": "requirements.txt:1",
                    },
                    {"name": "httpx", "old": None, "new": "0.28.1", "source": "requirements.txt:3"},
                    {
                        "name": "pydantic",
                        "old": "2.12.4",
                        "new": None,
                        "source": "requirements.txt:2",
                    },
                    {"name": "python", "old": "3.14", "new": "3.15", "source": "Dockerfile:1"},
                ],
            )

    def test_CLI_STACK_AC04_stack_md_round_trip(self) -> None:
        # CLI-STACK-AC04: parse_stack_md reads back what render_stack_md wrote,
        # so diff_stack against the same detection is empty.
        from specone.stack.detect import detect
        from specone.stack.stackmd import (
            diff_stack,
            parse_stack_md,
            render_stack_deps_md,
            render_stack_md,
        )

        with temp_dir() as tmp:
            root = write_files(
                tmp / "web", {"package.json": PACKAGE_JSON, "package-lock.json": PACKAGE_LOCK}
            )
            app = detect(root).apps[0]
            text = render_stack_md(app, confirmed=False, date=DATE)
            values = parse_stack_md(text + render_stack_deps_md(app, confirmed=False, date=DATE))
            self.assertEqual(values["next"], "16.4.6")
            self.assertEqual(values["package-manager"], "npm")
            self.assertIsNone(values["fsevents"])
            self.assertEqual(diff_stack(values, app), [])
            self.assertEqual(parse_stack_md("no tables here\n"), {})

    def test_CLI_STACK_AC04_usage_errors_exit_2(self) -> None:
        # CLI-STACK-AC04: --confirmed without --write, an unknown --app and a
        # missing action are usage errors (exit 2); nothing is written.
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            for argv in (
                ["--root", str(root), "stack", "detect", "--json", "--confirmed"],
                ["--root", str(root), "stack", "detect", "--json", "--app", "nope", "--write"],
                ["--root", str(root), "stack", "--json"],
            ):
                with self.subTest(argv=argv[3:]):
                    code, out, _err = run_cli(argv)
                    self.assertEqual(code, 2, out)
                    self.assertEqual(json.loads(out)["schema"], "specone.error/1")
            self.assertFalse((root / ".specone").exists())

    def test_CLI_STACK_AC04_app_selects_one_app(self) -> None:
        # CLI-STACK-AC04: --app <name> limits output and writing to that app.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            with patched_today(DATE):
                payload = self.detect_ok(root, "--app", "web", "--write")
            self.assertEqual([a["name"] for a in payload["apps"]], ["web"])
            self.assertEqual(
                payload["written"], [STACK_MD.format(app="web"), DEPS_MD.format(app="web")]
            )
            self.assertTrue((root / STACK_MD.format(app="web")).is_file())
            self.assertFalse((root / STACK_MD.format(app="api")).exists())

    def test_CLI_STACK_AC04_apps_from_config(self) -> None:
        # CLI-STACK-AC04: with a config, its [[apps]] give the app names; a bad
        # entry is an error (exit 1).
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    ".specone/config.toml": '[[apps]]\nname = "backend"\npath = "svc"\n',
                    "svc/requirements.txt": "fastapi==0.135.1\n",
                },
            )
            payload = self.detect_ok(root, "--app", "backend")
            app = self.app(payload, "backend")
            self.assertEqual(app["path"], "svc")
            self.assertEqual(app["stack_file"], STACK_MD.format(app="backend"))

            (root / ".specone/config.toml").write_text('[[apps]]\nname = "x"\n', encoding="utf-8")
            code, _payload = self.detect(root)
            self.assertEqual(code, 1)

    def test_CLI_STACK_AC04_configured_commands_win(self) -> None:
        # CLI-STACK-AC04 (with CLI-STACK-AC02): a command set under [[apps]] wins
        # over the suggestion: in the JSON, the text, the warnings and stack.md.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    ".specone/config.toml": (
                        '[[apps]]\nname = "backend"\npath = "svc"\ntest = "make test"\n'
                        'lint = "make lint"\n'
                    ),
                    "svc/requirements.txt": "fastapi==0.135.1\nruff==0.9.0\n",
                },
            )
            payload = self.detect_ok(root, "--write", "--confirmed")
            app = self.app(payload, "backend")
            self.assertEqual(app["commands"]["test"], "make test")
            self.assertEqual(app["commands"]["lint"], "make lint")
            self.assertNotIn("no_test_command", self.codes(payload, "backend"))
            stack_md = (root / STACK_MD.format(app="backend")).read_text(encoding="utf-8")
            self.assertIn("| test | make test |", stack_md)
            code, out, _err = run_cli(["--root", str(root), "stack", "detect"])
            self.assertEqual(code, 0, out)
            self.assertIn("test: make test", out)

    def test_CLI_STACK_AC04_text_output(self) -> None:
        # CLI-STACK-AC04: without --json a short text report is printed.
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            code, out, _err = run_cli(["--root", str(root), "stack", "detect"])
            self.assertEqual(code, 0)
            self.assertIn("proj (.): python backend-api", out)

    def test_CLI_STACK_AC04_old_single_file_stack_md_still_diffs(self) -> None:
        # CLI-STACK-AC04: a stack.md written before the split (dependency table inside)
        # still gives `changed` without false removals.
        from specone.stack.detect import detect
        from specone.stack.model import DEPS_FILE

        with temp_dir() as tmp:
            root = self.pilot(tmp)
            with patched_today(DATE):
                self.detect_ok(root, "--write")
            short = (root / STACK_MD.format(app="proj")).read_text(encoding="utf-8")
            deps = root / DEPS_FILE.format(name="proj")
            (root / STACK_MD.format(app="proj")).write_text(
                short + deps.read_text(encoding="utf-8"), encoding="utf-8"
            )
            deps.unlink()
            payload = self.detect_ok(root, "--app", "proj")
            self.assertEqual(self.app(payload, "proj")["changed"], [])
            self.assertEqual(detect(root).apps[0].deps_file, DEPS_MD.format(app="proj"))

    def test_CLI_CONTEXT_AC01_context_does_not_load_stack_deps(self) -> None:
        # CLI-STACK-AC04: `specone context` never loads stack-deps.md.
        with temp_dir() as tmp:
            root = self.pilot(tmp)
            code, out, _err = run_cli(["--root", str(root), "init", "--json"])
            self.assertEqual(code, 0, out)
            self.assertIn(DEPS_MD.format(app="proj"), json.loads(out)["created"])
            spec = root / "specs" / "features" / "demo" / "spec.md"
            code, out, _err = run_cli(
                ["--root", str(root), "new", "DEMO", "--title", "Demo", "--json"]
            )
            self.assertEqual(code, 0, out)
            self.assertTrue(spec.is_file())
            code, out, _err = run_cli(["--root", str(root), "context", "DEMO", "--json"])
            self.assertEqual(code, 0, out)
            paths = [k["path"] for k in json.loads(out)["knowledge"]]
            self.assertIn(STACK_MD.format(app="proj"), paths)
            self.assertNotIn(DEPS_MD.format(app="proj"), paths)


class TestCommandAC07Test(StackTestCase):
    """CLI-STACK-AC07: set a confirmed test command (step-1-4 item 12, SKILL-INIT Q1)."""

    CONFIG = (
        'autonomy = "balanced"\n\n[[apps]]\nname = "web"\npath = "."\nkind = "other"\n'
        'lint = "ruff check"\n\n[[apps]]\nname = "api"\npath = "api"\n'
        'test = "pytest"\n\n[quick]\nmax_acs = 2\n'
    )

    def project(self, tmp: Path) -> Path:
        """Writes a project with two configured apps.

        Args:
            tmp: The temporary parent folder.

        Returns:
            The project root.
        """
        return write_files(
            tmp / "proj",
            {
                ".specone/config.toml": self.CONFIG,
                "pyproject.toml": '[project]\nname = "web"\n',
                "api/requirements.txt": "fastapi==0.135.1\n",
            },
        )

    def test_CLI_STACK_AC07_sets_missing_test(self) -> None:
        import tomllib

        with temp_dir() as tmp:
            root = self.project(tmp)
            config = root / ".specone" / "config.toml"
            payload = self.detect_ok(root, "--app", "web", "--test-command", "python -m unittest")
            self.assertEqual(payload["updated"], [".specone/config.toml"])
            self.assertEqual(payload["test_command"]["action"], "set")
            text = config.read_text(encoding="utf-8")
            self.assertEqual(
                text,
                self.CONFIG.replace(
                    'lint = "ruff check"\n', 'lint = "ruff check"\ntest = "python -m unittest"\n'
                ),
            )
            apps = tomllib.loads(text)["apps"]
            self.assertEqual(apps[0]["test"], "python -m unittest")
            self.assertEqual(self.app(payload, "web")["commands"]["test"], "python -m unittest")

    def test_CLI_STACK_AC07_replace_only_with_flag(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            config = root / ".specone" / "config.toml"
            payload = self.detect_ok(root, "--app", "api", "--test-command", "python -m pytest")
            self.assertEqual(payload["updated"], [])
            self.assertEqual(payload["test_command"]["action"], "kept")
            self.assertEqual(payload["test_command"]["previous"], "pytest")
            self.assertEqual(config.read_text(encoding="utf-8"), self.CONFIG)
            _code, out, _err = run_cli(
                ["--root", str(root), "stack", "detect", "--app", "api", "--test-command", "x"]
            )
            self.assertIn("--replace", out)
            payload = self.detect_ok(
                root, "--app", "api", "--test-command", "python -m pytest", "--replace"
            )
            self.assertEqual(payload["test_command"]["action"], "replaced")
            self.assertEqual(
                config.read_text(encoding="utf-8"),
                self.CONFIG.replace('test = "pytest"', 'test = "python -m pytest"'),
            )

    def test_CLI_STACK_AC07_unknown_app_and_usage(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            before = (root / ".specone" / "config.toml").read_bytes()
            code, payload = self.detect(root, "--app", "nope", "--test-command", "x")
            self.assertEqual(code, 1, payload)
            self.assertIn("web", payload["error"])
            self.assertIn("api", payload["error"])
            for extra in (
                ["--test-command", "x"],
                ["--app", "web", "--replace"],
                ["--app", "web", "--test-command", " "],
            ):
                with self.subTest(extra=extra):
                    code, _payload = self.detect(root, *extra)
                    self.assertEqual(code, 2)
            self.assertEqual((root / ".specone" / "config.toml").read_bytes(), before)


class SecretsAndBrokenTest(StackTestCase):
    """CLI-STACK-AC05: secret files and broken manifests."""

    def test_CLI_STACK_AC05_read_text_refuses_secrets(self) -> None:
        # CLI-STACK-AC05: the only reader refuses denylisted names without
        # opening them.
        from specone.stack.files import ReadError, read_text

        with temp_dir() as tmp:
            write_files(tmp, {".env": f"TOKEN={MARKER}\n", "server.key": MARKER})
            with open_spy() as opened:
                for name in (".env", "server.key"):
                    with self.subTest(name=name), self.assertRaises(ReadError):
                        read_text(tmp / name)
            self.assertEqual(opened, [])

    def test_CLI_STACK_AC05_read_text_limits(self) -> None:
        # CLI-STACK-AC05: non-UTF-8 and over-5-MB files raise ReadError.
        from specone.stack.files import MAX_FILE_BYTES, ReadError, read_text

        with temp_dir() as tmp:
            write_files(
                tmp,
                {
                    "bad.txt": b"\xff\xfe\x00",
                    "big.txt": b"a" * (MAX_FILE_BYTES + 1),
                    "ok.txt": "\ufeffhello\n",
                },
            )
            for name in ("bad.txt", "big.txt"):
                with self.subTest(name=name), self.assertRaises(ReadError):
                    read_text(tmp / name)
            self.assertEqual(read_text(tmp / "ok.txt"), "hello\n")

    def test_CLI_STACK_AC05_secret_files_never_opened(self) -> None:
        # CLI-STACK-AC05: .env and server.key are never opened; the invalid
        # pyproject.toml gives a warning; other values are still listed; exit 0.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    ".env": f"TOKEN={MARKER}\n",
                    "server.key": f"{MARKER}\n",
                    "pyproject.toml": "[project\nname = \n",
                    "requirements.txt": "requests==2.32.5\n",
                    "Dockerfile": "FROM python:3.14-slim\n",
                },
            )
            with open_spy() as opened:
                code, out, _err = run_cli(["--root", str(root), "stack", "detect", "--json"])
            self.assertEqual(code, 0, out)
            self.assertNotIn(MARKER, out)
            self.assertEqual([p for p in opened if is_secret(Path(p).name)], [])
            payload = json.loads(out)
            self.assertIn(
                ("manifest_invalid", "proj", ["pyproject.toml"]), self.warning_keys(payload)
            )
            app = self.app(payload, "proj")
            self.assertEqual(self.dep(app, "requests")["resolved"], "2.32.5")
            self.assertEqual(app["runtime"]["value"], "3.14")

    def test_CLI_STACK_AC05_secrets_fixture_never_opened(self) -> None:
        # CLI-STACK-AC05: in the secrets fixture no denylisted file is opened,
        # also with --write, and the marker never shows up in any output.
        expected = load_expected("secret-values")
        with temp_dir() as tmp:
            root = copy_fixture("secret-values", tmp)
            self.assertTrue(all((root / rel).is_file() for rel in expected["never_open"]))
            with open_spy() as opened, patched_today(DATE):
                code, out, err = run_cli(
                    ["--root", str(root), "stack", "detect", "--json", "--write"]
                )
            self.assertEqual(code, expected["exit_code"], out)
            opened_rel = {
                Path(p).resolve().relative_to(root).as_posix()
                for p in opened
                if Path(p).is_absolute() and Path(p).resolve().is_relative_to(root)
            }
            self.assertEqual(opened_rel & set(expected["never_open"]), set())
            self.assertEqual([p for p in opened if is_secret(Path(p).name)], [])
            self.assertNotIn(MARKER, out + err)
            written = (root / STACK_MD.format(app="secret-values")).read_text(encoding="utf-8")
            self.assertNotIn(MARKER, written)

    def test_CLI_STACK_AC05_invalid_pyproject_warns_exit_0(self) -> None:
        # CLI-STACK-AC05: broken manifests (bad TOML, cut-off JSON, non-UTF-8
        # requirements, bad lockfile) each give manifest_invalid naming the
        # root-relative file; other values are kept; exit 0.
        with temp_dir() as tmp:
            root = copy_fixture("broken-manifests", tmp)
            payload = self.detect_ok(root)
            keys = self.warning_keys(payload)
            self.assertIn(("manifest_invalid", "api", ["api/pyproject.toml"]), keys)
            self.assertIn(("manifest_invalid", "web", ["web/package.json"]), keys)
            api = self.app(payload, "api")
            self.assertEqual(self.dep(api, "fastapi")["resolved"], "0.135.1")
            web = self.app(payload, "web")
            self.assertEqual(web["language"], "node")
            self.assertEqual(web["runtime"]["value"], "22.17.0")
            # Order inside an app: manifest_invalid first, no_test_command last.
            self.assertEqual(self.codes(payload, "web"), ["manifest_invalid", "no_test_command"])

        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "requirements.txt": "fastapi==0.135.1\n",
                    "requirements-dev.txt": b"pytest\xff\n",
                    "uv.lock": "[[package]\nname = ",
                },
            )
            payload = self.detect_ok(root)
            keys = self.warning_keys(payload)
            self.assertIn(("manifest_invalid", "proj", ["requirements-dev.txt"]), keys)
            self.assertIn(("manifest_invalid", "proj", ["uv.lock"]), keys)
            fastapi = self.dep(self.app(payload, "proj"), "fastapi")
            self.assertEqual(
                (fastapi["resolved"], fastapi["resolved_from"]), ("0.135.1", "requirements.txt")
            )


class KindTest(StackTestCase):
    """CLI-STACK-AC06: app kind."""

    def test_CLI_STACK_AC06_kind_rule_order_and_frameworks(self) -> None:
        # CLI-STACK-AC06: frontend-web > backend-api > docs > other; frameworks
        # lists every matched name (all kinds) with its resolved version.
        from specone.stack.detect import app_kind
        from specone.stack.model import Dependency

        def dep(name: str, resolved: str | None = "1.0.0") -> Dependency:
            node = {"react", "express", "vite", "@docusaurus/core"}
            eco: Literal["python", "node"] = "node" if name in node else "python"
            return Dependency(
                name=name,
                ecosystem=eco,
                group="main",
                constraint="",
                resolved=resolved,
                source="m",
                line=1,
                resolved_from=None,
            )

        cases: list[tuple[list[str], str, list[str]]] = [
            (["requests", "express", "react"], "frontend-web", ["express", "react"]),
            (["fastapi", "mkdocs"], "backend-api", ["fastapi", "mkdocs"]),
            (["sphinx"], "docs", ["sphinx"]),
            (["@docusaurus/core"], "docs", ["@docusaurus/core"]),
            (["vite"], "frontend-web", ["vite"]),
            (["requests", "pytest"], "other", []),
            ([], "other", []),
        ]
        for names, kind, frameworks in cases:
            with self.subTest(names=names):
                got_kind, got_frameworks = app_kind([dep(n) for n in names])
                self.assertEqual(got_kind, kind)
                self.assertEqual([f.name for f in got_frameworks], frameworks)
        _kind, found = app_kind([dep("flask", None)])
        self.assertEqual((found[0].resolved, found[0].source, found[0].line), (None, "m", 1))

    def test_CLI_STACK_AC06_mixed_python_node_folder(self) -> None:
        # CLI-STACK-AC06 (Clarification): pyproject.toml + package.json in one
        # folder is one app with both languages; kind uses all dependencies.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "pyproject.toml": (
                        '[project]\nname = "x"\ndependencies = ["fastapi==0.135.1"]\n'
                    ),
                    "package.json": '{\n  "dependencies": {\n    "react": "19.3.1"\n  }\n}\n',
                },
            )
            payload = self.detect_ok(root)
            self.assertEqual(len(payload["apps"]), 1)
            app = self.app(payload, "proj")
            self.assertEqual((app["language"], app["languages"]), ("python", ["python", "node"]))
            self.assertEqual(app["kind"], "frontend-web")
            self.assertEqual(
                app["frameworks"],
                [
                    {
                        "name": "fastapi",
                        "resolved": "0.135.1",
                        "source": "pyproject.toml",
                        "line": 3,
                    },
                    {"name": "react", "resolved": "19.3.1", "source": "package.json", "line": 3},
                ],
            )
            self.assertEqual([d["ecosystem"] for d in app["dependencies"]], ["python", "node"])

    def test_CLI_STACK_AC06_pilot_and_website_kinds(self) -> None:
        # CLI-STACK-AC06: backend pilot is backend-api (fastapi); website is
        # frontend-web (next).
        with temp_dir() as tmp:
            backend = self.app(
                self.detect_ok(copy_fixture("python-requirements-pinned", tmp)),
                "python-requirements-pinned",
            )
            self.assertEqual(backend["kind"], "backend-api")
            self.assertEqual([f["name"] for f in backend["frameworks"]], ["fastapi"])
            website = self.app(self.detect_ok(copy_fixture("node-npm-next", tmp)), "node-npm-next")
            self.assertEqual(website["kind"], "frontend-web")
            self.assertEqual(
                [(f["name"], f["resolved"]) for f in website["frameworks"]],
                [("next", "16.4.6"), ("react", "19.3.1")],
            )

    def test_CLI_STACK_AC06_library_is_other(self) -> None:
        # CLI-STACK-AC06 (owner plan D2): a framework only in dev, test or peer
        # dependencies, a package that publishes the framework, or a Python
        # project with a `Framework ::` classifier is a library: `other`.
        cases: dict[str, tuple[dict[str, str], str]] = {
            "dev-only": (
                {
                    "package.json": '{"name": "ui-kit", "peerDependencies": {"react": "19"},'
                    ' "devDependencies": {"react": "19.3.1", "vite": "7"}}\n'
                },
                "other",
            ),
            "private-app": (
                {
                    "package.json": '{"name": "site", "private": true,'
                    ' "devDependencies": {"nuxt": "4.0.0"}}\n'
                },
                "frontend-web",
            ),
            "publishes": (
                {"package.json": '{"name": "express", "dependencies": {"express": "5.0.0"}}\n'},
                "other",
            ),
            "py-publishes": (
                {"pyproject.toml": '[project]\nname = "FastAPI"\ndependencies = ["starlette"]\n'},
                "other",
            ),
            "py-test-group": (
                {
                    "pyproject.toml": '[project]\nname = "lib"\ndependencies = ["httpx"]\n'
                    '[dependency-groups]\ntests = ["fastapi"]\ndocs = ["mkdocs"]\n'
                },
                "other",
            ),
            "py-classifier": (
                {
                    "pyproject.toml": '[project]\nname = "fastapi-users"\n'
                    'dependencies = ["fastapi"]\n'
                    'classifiers = ["Framework :: FastAPI", "Typing :: Typed"]\n'
                },
                "other",
            ),
            "py-app": (
                {"pyproject.toml": '[project]\nname = "shop"\ndependencies = ["django"]\n'},
                "backend-api",
            ),
        }
        for name, (files, kind) in cases.items():
            with self.subTest(case=name), temp_dir() as tmp:
                payload = self.detect_ok(write_files(tmp / "proj", files))
                self.assertEqual(self.app(payload, payload["apps"][0]["name"])["kind"], kind)


APP_KEYS = (
    "name",
    "path",
    "language",
    "kind",
    "runtime",
    "runtime_candidates",
    "package_manager",
    "frameworks",
    "commands",
)


class FixtureMatrixTest(StackTestCase):
    """CLI-STACK-AC01 to AC06 over evals/mass/fixtures."""

    def check_fixture(self, name: str, tmp: Path) -> None:
        """Runs detection on one fixture and compares the keys in expected.json.

        Args:
            name: The fixture folder name.
            tmp: The temporary parent folder.
        """
        expected = load_expected(name)
        root = copy_fixture(name, tmp)
        code, payload = self.detect(root)
        self.assertEqual(code, expected.get("exit_code", 0))
        self.assertEqual(
            [a["name"] for a in payload["apps"]], [a["name"] for a in expected["apps"]]
        )
        for want in expected["apps"]:
            got = self.app(payload, want["name"])
            for key in APP_KEYS:
                if key in want:
                    self.assert_subset(got[key], want[key], f"{name}/{want['name']}/{key}")
            if "dependencies" in want:
                self.assert_subset(
                    got["dependencies"], want["dependencies"], f"{name}/{want['name']}/deps"
                )
            for transitive in want.get("not_direct", []):
                self.assertNotIn(transitive, [d["name"] for d in got["dependencies"]])
        self.assertEqual(
            Counter((w["code"], w.get("app")) for w in payload["warnings"]),
            Counter((w["code"], w.get("app")) for w in expected["warnings"]),
        )
        for want_warning in expected["warnings"]:
            if "files" in want_warning:
                self.assertIn(
                    (want_warning["code"], want_warning.get("app"), want_warning["files"]),
                    self.warning_keys(payload),
                )

    @POSIX_ONLY
    def test_CLI_STACK_fixture_matrix(self) -> None:
        # CLI-STACK-AC01, AC02, AC03, AC05, AC06: every fixture's expected.json
        # (keys present only) matches `specone stack detect --json`.
        names = sorted(p.parent.name for p in FIXTURES.glob("*/expected.json"))
        self.assertGreater(len(names), 10)
        for name in names:
            with self.subTest(fixture=name), temp_dir() as tmp:
                self.check_fixture(name, tmp)


def fake_programs(folder: Path, names: Mapping[str, int]) -> str:
    """Writes fake programs that answer `--version` with an exit code.

    Args:
        folder: Where to write them.
        names: Program name to its exit code.

    Returns:
        A PATH value holding only that folder.
    """
    folder.mkdir(parents=True, exist_ok=True)
    for name, code in names.items():
        script = folder / name
        script.write_text(f"#!/bin/sh\necho {name} 3.13.0\nexit {code}\n", encoding="utf-8")
        script.chmod(0o755)
    return str(folder)


STDLIB_APP = {
    "tool/mytool/__init__.py": "",
    "tool/mytool/core.py": "def f():\n    return 1\n",
    "tool/tests/test_core.py": "import unittest\n",
}


class Step17bStackTest(StackTestCase):
    """CLI-STACK-AC02, AC03, AC06, AC07 changes from step-1-7-followups items 2-4, 12."""

    @POSIX_ONLY
    def test_CLI_STACK_AC02_interpreter_first_that_answers(self) -> None:
        # CLI-STACK-AC02: `interpreter` is the first of python3, python that
        # answers `--version`, else null (Windows: py, then python).
        from specone.stack import python as py

        with temp_dir() as tmp:
            for names, want in (
                ({"python3": 0, "python": 0}, "python3"),
                ({"python3": 1, "python": 0}, "python"),
                ({"python": 0}, "python"),
                ({"python3": 1}, None),
            ):
                with self.subTest(names=names):
                    path = fake_programs(
                        tmp / "bin" / "-".join(f"{k}{v}" for k, v in names.items()), names
                    )
                    self.assertEqual(py.find_interpreter(path, windows=False), want)
            path = fake_programs(tmp / "win", {"py": 0, "python": 0})
            self.assertEqual(py.find_interpreter(path, windows=True), "py")

    @POSIX_ONLY
    def test_CLI_STACK_AC02_interpreter_in_output(self) -> None:
        # CLI-STACK-AC02: every Python app has `interpreter`; Node-only apps null.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "api/pyproject.toml": '[project]\nname = "api"\n',
                    "web/package.json": '{"name": "web"}\n',
                },
            )
            path = fake_programs(tmp / "bin", {"python3": 0})
            with mock.patch.dict(os.environ, {"PATH": path}):
                payload = self.detect_ok(root)
            self.assertEqual(self.app(payload, "api")["interpreter"], "python3")
            self.assertIsNone(self.app(payload, "web")["interpreter"])

    @POSIX_ONLY
    def test_CLI_STACK_AC02_unittest_command_without_pytest(self) -> None:
        # CLI-STACK-AC02: no pytest and tests/test_*.py -> `<interpreter> -m unittest`.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    **STDLIB_APP,
                    "api/pyproject.toml": '[project]\nname = "api"\n',
                    "api/tests/test_x.py": "",
                    "pt/pyproject.toml": (
                        '[project]\nname = "pt"\n'
                        '[project.optional-dependencies]\ndev = ["pytest"]\n'
                    ),
                    "pt/tests/test_x.py": "",
                },
            )
            path = fake_programs(tmp / "bin", {"python3": 0})
            with mock.patch.dict(os.environ, {"PATH": path}):
                payload = self.detect_ok(root)
            self.assertEqual(self.app(payload, "api")["commands"]["test"], "python3 -m unittest")
            self.assertEqual(self.app(payload, "tool")["commands"]["test"], "python3 -m unittest")
            self.assertEqual(self.app(payload, "tool")["language"], "python")
            self.assertEqual(self.app(payload, "pt")["commands"]["test"], "pytest")
            codes = [(w["code"], w["app"]) for w in payload["warnings"]]
            self.assertNotIn(("no_test_command", "tool"), codes)

    def test_CLI_STACK_AC03_npm_when_nothing_names_another(self) -> None:
        # CLI-STACK-AC03: no lockfile and no packageManager -> npm.
        with temp_dir() as tmp:
            root = write_files(tmp / "web", {"package.json": PACKAGE_JSON})
            manager = self.app(self.detect_ok(root), "web")["package_manager"]
            self.assertEqual(manager["name"], "npm")
            self.assertIsNone(manager["version"])

    def test_CLI_STACK_AC06_node_http_server_is_backend_api(self) -> None:
        # CLI-STACK-AC06: own source files that import node:http or call
        # http.createServer make a Node app `backend-api`; node_modules is ignored.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "srv/package.json": '{"name": "srv"}\n',
                    "srv/src/main.mjs": "import http from 'node:http';\nhttp.createServer();\n",
                    "cjs/package.json": '{"name": "cjs"}\n',
                    "cjs/index.js": "const http = require('http');\nhttp.createServer(f);\n",
                    "lib/package.json": '{"name": "lib"}\n',
                    "lib/index.js": "module.exports = 1;\n",
                    "lib/node_modules/x/index.js": "require('node:http')\n",
                },
            )
            payload = self.detect_ok(root)
            for name in ("srv", "cjs"):
                with self.subTest(app=name):
                    app = self.app(payload, name)
                    self.assertEqual(app["kind"], "backend-api")
                    self.assertEqual([f["name"] for f in app["frameworks"]], ["node:http"])
            srv = self.app(payload, "srv")["frameworks"][0]
            self.assertEqual((srv["source"], srv["line"]), ("src/main.mjs", 1))
            self.assertEqual(self.app(payload, "lib")["kind"], "other")

    def test_CLI_STACK_AC07_command_is_command_in_use(self) -> None:
        # CLI-STACK-AC07: `command` is the command in use after the run (the old
        # one when kept), `requested` the request, `previous` kept.
        with temp_dir() as tmp:
            root = TestCommandAC07Test().project(tmp)
            payload = self.detect_ok(root, "--app", "api", "--test-command", "python -m pytest")
            self.assertEqual(
                payload["test_command"],
                {
                    "app": "api",
                    "command": "pytest",
                    "requested": "python -m pytest",
                    "action": "kept",
                    "previous": "pytest",
                },
            )
            payload = self.detect_ok(
                root, "--app", "api", "--test-command", "python -m pytest", "--replace"
            )
            self.assertEqual(payload["test_command"]["command"], "python -m pytest")
            self.assertEqual(payload["test_command"]["requested"], "python -m pytest")


if __name__ == "__main__":
    unittest.main()
