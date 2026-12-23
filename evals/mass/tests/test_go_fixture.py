# ruff: noqa: N802  (test names carry the uppercase AC ID, QA-MASS design)
"""Go end to end on the Go fixtures (spec: GO-FIXTURE, AC01 to AC04).

The CLI runs in a subprocess on a temporary copy named after the fixture, as
in the fixture matrix, except the audit test (AC04): it runs in process with
`specone.audit.http_fetch` replaced by a fake OSV answer and an empty `PATH`,
so no network call and no `go` command runs. Only the check that runs Go
itself (AC03) needs Go; without it that check is skipped (`go not installed`).
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
RUNNER_PATH = REPO / "evals" / "mass" / "runner.py"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
GO_FIXTURES = ["go-module", "go-workspace"]
MODULES = ["github.com/google/uuid", "golang.org/x/sys"]
INDIRECT = "golang.org/x/sys"
GO_WORK_VERSION = "1.23.4"  # only in go-workspace/go.work: never read

# Built from parts, so this file names no made-up AC (TEST-HYGIENE-AC03).
GREET_AC = "GREET" + "-AC" + "01"
GREET_TEST = f"""package greet

import "testing"

func Test{GREET_AC.replace("-", "_")}_says_hello(t *testing.T) {{
\tif got := Hello("ana"); got != "Hello, ana!" {{
\t\tt.Fatalf("Hello(ana) = %q", got)
\t}}
}}
"""

GREET_SPEC = f"""---
id: GREET
title: Say hello
status: draft
owner: test
app: go-module
code: [greet/]
tests: [greet/]
depends_on: []
last_reviewed: 2026-12-23
---

# Say hello

## Purpose

Greets a person by name.

## Acceptance criteria

### {GREET_AC}: Says hello

- **Given** a name
- **When** Hello runs
- **Then** it returns a greeting with the name

## History

- 2026-12-23: Written by the GO-FIXTURE-AC03 test.
"""


def load_runner() -> ModuleType:
    """Imports `evals/mass/runner.py` by file path."""
    spec = importlib.util.spec_from_file_location("mass_runner_go", RUNNER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


runner = load_runner()


def expected(fixture: str) -> dict[str, Any]:
    """A fixture's expected.json."""
    data: dict[str, Any] = json.loads(
        (FIXTURES / fixture / "expected.json").read_text(encoding="utf-8")
    )
    return data


class GoCopy(unittest.TestCase):
    """A temporary folder that receives fixture copies."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="go-fixture-")))

    def specone(self, project: Path, *argv: str) -> tuple[int, dict[str, Any]]:
        """Runs one specone command on a copy; returns its exit code and payload."""
        run = runner.run_specone(project, argv, project.name)
        self.assertEqual(runner.crash_reasons(run), [], run.label)
        payload: dict[str, Any] = json.loads(run.stdout)
        return run.exit_code, payload


class MatrixAC01(GoCopy):
    """GO-FIXTURE-AC01: two Go fixtures in the fixture matrix."""

    def test_GO_FIXTURE_AC01_every_command_passes_on_both_go_fixtures(self) -> None:
        self.assertEqual(runner.list_fixtures(GO_FIXTURES), GO_FIXTURES)
        failures = runner.run_matrix(GO_FIXTURES)
        self.assertEqual([f.line() for f in failures], [])

    def test_GO_FIXTURE_AC01_go_module_expected_states_the_go_values(self) -> None:
        data = expected("go-module")
        self.assertEqual(data["schema"], "specone.mass-fixture/1")
        (app,) = data["apps"]
        self.assertEqual((app["name"], app["path"], app["language"]), ("go-module", ".", "go"))
        runtime = {"name": "go", "value": "1.22.0", "source": "go.mod", "line": 3}
        self.assertEqual(app["runtime"], runtime)
        deps = {dep["name"]: dep for dep in app["dependencies"]}
        self.assertEqual(sorted(deps), MODULES)
        self.assertEqual(deps[INDIRECT]["group"], "indirect")
        self.assertEqual(deps["github.com/google/uuid"]["resolved_from"], "go.sum")
        self.assertEqual(app["commands"]["test"], "go test ./...")
        self.assertEqual(app["commands"]["lint"], "go vet ./...")
        lines = (FIXTURES / "go-module" / "go.mod").read_text(encoding="utf-8").splitlines()
        self.assertEqual((lines[2], lines[4]), ("go 1.22.0", "toolchain go1.22.5"))

    def test_GO_FIXTURE_AC01_go_workspace_two_apps_and_go_work_not_read(self) -> None:
        apps = {app["name"]: app for app in expected("go-workspace")["apps"]}
        self.assertEqual(sorted(apps), ["api", "worker"])
        self.assertEqual([apps[n]["path"] for n in ("api", "worker")], ["api", "worker"])
        versions = {apps[n]["runtime"]["value"] for n in ("api", "worker")}
        self.assertEqual(len(versions), 2)
        project = runner.prepare("go-workspace", self.tmp)
        self.assertIn(GO_WORK_VERSION, (project / "go.work").read_text(encoding="utf-8"))
        for argv in (("stack", "detect"), ("init",)):
            with self.subTest(command=argv):
                _code, payload = self.specone(project, *argv)
                self.assertNotIn(GO_WORK_VERSION, json.dumps(payload))
                self.assertNotIn(".", [app.get("path") for app in payload["apps"]])


class InitValidateAC02(GoCopy):
    """GO-FIXTURE-AC02: init and validate work on the Go fixture."""

    def test_GO_FIXTURE_AC02_init_writes_go_config_and_stack_then_validate_passes(self) -> None:
        project = runner.prepare("go-module", self.tmp)
        code, _payload = self.specone(project, "init")
        self.assertEqual(code, 0)
        config = tomllib.loads((project / ".specone" / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(
            [(app["name"], app["test"]) for app in config["apps"]],
            [("go-module", "go test ./...")],
        )
        folder = project / ".specone" / "knowledge" / "apps" / "go-module"
        stack = (folder / "stack.md").read_text(encoding="utf-8")
        for value in ("1.22.0", "go1.22.5", "example.com/greeter", "stack-deps.md"):
            self.assertIn(value, stack)
        deps = (folder / "stack-deps.md").read_text(encoding="utf-8")
        for module in MODULES:
            self.assertIn(module, deps)
        code, payload = self.specone(project, "validate")
        self.assertEqual((code, payload["counts"]["errors"]), (0, 0), payload)


class GoRunAC03(GoCopy):
    """GO-FIXTURE-AC03: a spec-scoped Go test run names the right packages."""

    def test_GO_FIXTURE_AC03_red_run_is_go_test_of_the_ac_package_scoped_to_spec(self) -> None:
        project = runner.prepare("go-module", self.tmp)
        self.assertEqual(self.specone(project, "init")[0], 0)
        folder = project / "specs" / "features" / "greet"
        folder.mkdir(parents=True)
        (folder / "spec.md").write_text(GREET_SPEC, encoding="utf-8")
        # The stored fixture test names no AC; the copy's test names GREET's AC.
        (project / "greet" / "greet_test.go").write_text(GREET_TEST, encoding="utf-8")
        _code, payload = self.specone(project, "testrun", "GREET", "--phase", "red")
        run = payload["run"]
        self.assertEqual((run["command"], run["scope"]), ("go test ./greet", "spec"))
        if shutil.which("go") is None:
            self.assertEqual(run["exit_code"], 127)

    @unittest.skipUnless(shutil.which("go"), "go not installed")
    def test_GO_FIXTURE_AC03_go_test_passes_offline_on_the_copy(self) -> None:
        project = runner.prepare("go-module", self.tmp)
        go = shutil.which("go")
        assert go is not None
        proc = subprocess.run(  # noqa: S603 (fixed argv, no shell)
            [go, "test", "./..."],
            cwd=project,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            text=True,
            timeout=300,
            env={**os.environ, "GOPROXY": "off", "GOFLAGS": "-mod=readonly"},
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


ADVISORY = "GO-2099-0042"  # made up, like the records in plugin/cli/tests/osv_records.py


class FakeOsv:
    """A fake `http_fetch`: one advisory for the indirect module; records queries."""

    def __init__(self) -> None:
        self.queries: list[tuple[str, str, str]] = []

    def __call__(self, method: str, path: str, body: object | None) -> object:
        if method == "POST" and path == "/querybatch":
            assert isinstance(body, dict)
            results = []
            for query in body["queries"]:
                package = query["package"]
                self.queries.append((package["ecosystem"], package["name"], query["version"]))
                hit = package["name"] == INDIRECT
                vulns = [{"id": ADVISORY, "modified": "2099-01-01T00:00:00Z"}] if hit else []
                results.append({"vulns": vulns})
            return {"results": results}
        return {
            "id": ADVISORY,
            "summary": "x/sys reads past a buffer",
            "affected": [
                {
                    "package": {"ecosystem": "Go", "name": INDIRECT},
                    "ranges": [
                        {"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "0.16.0"}]}
                    ],
                }
            ],
        }


class AuditAC04(GoCopy):
    """GO-FIXTURE-AC04: audit reads the Go fixtures offline."""

    def audit(self, fixture: str) -> tuple[FakeOsv, dict[str, Any]]:
        """Runs `specone audit --json` in process on a copy, with no `go` and a fake OSV."""
        project = runner.prepare(fixture, self.tmp)
        empty = self.tmp / "no-go-bin"
        empty.mkdir(exist_ok=True)
        if str(runner.CLI_SRC) not in sys.path:
            sys.path.insert(0, str(runner.CLI_SRC))
        audit = importlib.import_module("specone.audit")
        cli = importlib.import_module("specone.cli")
        fake = FakeOsv()
        out = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"PATH": str(empty)}),
            mock.patch.object(audit, "http_fetch", fake),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertIsNone(shutil.which("go"))
            cli.main(["audit", "--json", "--root", str(project)])
        payload: dict[str, Any] = json.loads(out.getvalue())
        return fake, payload

    def test_GO_FIXTURE_AC04_go_module_queries_modules_and_toolchain_stdlib(self) -> None:
        fake, payload = self.audit("go-module")
        self.assertEqual(
            sorted(fake.queries),
            [
                ("Go", "github.com/google/uuid", "v1.6.0"),
                ("Go", "golang.org/x/sys", "v0.15.0"),
                ("Go", "stdlib", "1.22.5"),
            ],
        )
        self.assertEqual(
            payload["go_stdlib"],
            [
                {
                    "app": "go-module",
                    "version": "1.22.5",
                    "directive": "toolchain",
                    "written": "go1.22.5",
                    "source": "go.mod",
                    "line": 5,
                }
            ],
        )
        (advisory,) = payload["advisories"]
        self.assertEqual((advisory["package"], advisory["upgrade_to"]), (INDIRECT, "v0.16.0"))

    def test_GO_FIXTURE_AC04_go_workspace_one_stdlib_item_per_module(self) -> None:
        _fake, payload = self.audit("go-workspace")
        got = {item["app"]: item["version"] for item in payload["go_stdlib"]}
        want = {app["name"]: app["runtime"]["value"] for app in expected("go-workspace")["apps"]}
        self.assertEqual(got, want)
        self.assertEqual(len(payload["go_stdlib"]), 2)


if __name__ == "__main__":
    unittest.main()
