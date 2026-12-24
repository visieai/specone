"""Tests for red and green runs of only the spec's own tests (spec: RUN-SCOPE).

RUN-SCOPE-AC01: with no front matter `test` and a known runner as the app's
`test`, red and green runs add the spec's test files (those naming its AC
IDs, inside the app folder) to the command and record `scope: "spec"`.
RUN-SCOPE-AC02: the red-green guard accepts spec-scoped runs.
RUN-SCOPE-AC03: verify never narrows; a scoped run is no done proof.
RUN-SCOPE-AC04: the implement and fix skills run red and green on the
spec's own tests and the full suite once, in verify.
RUN-SCOPE-AC05: an app's `test_spec` runs in red and green with `{id}`
replaced; its runs count by hash.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import re
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from specone.workflow import collection_error, narrow_command
from tests.flow_support import read_state, spec_md, write_state
from tests.git_support import git, git_env
from tests.schema_check import check
from tests.support import POSIX_ONLY, run_cli
from tests.test_plugin_files import normalize
from tests.test_run_hash import RUN_SCHEMAS, run_record, run_schema
from tests.test_verify_once import APP_CONFIG, OTHER, SharedProofCase
from tests.test_workflow import AC1, AC2, SPEC, GuardHelpers, path_to, run, with_test

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts"))

import test_spec  # noqa: E402

APP_TEST = "python3 -m unittest"
CONFIG = f'[[apps]]\nname = "app"\npath = "app"\ntest = "{APP_TEST}"\n'
FAILING = "import unittest\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        {body}\n"
GREEN_INDEX = len(path_to("implementing"))
# FIX-BATCH-FOUR-AC04's no-tests signature; kept off assertion lines so a
# failing assertion's traceback does not look like a collection error.
NO_TESTS = "No tests found"


def sha(text: str) -> str:
    """Returns a command's `command_sha256`."""
    return hashlib.sha256(text.strip(" \t\n").encode("utf-8", "surrogateescape")).hexdigest()


def cited_file(acs: str, *, passing: bool = False) -> str:
    """Builds a unittest file that cites some AC IDs and fails unless `passing`."""
    body = "pass" if passing else "self.fail('red')"
    return f"# covers {acs}\n" + FAILING.format(body=body)


def scoped(phase: str, command: str, *, matched: bool = True, **extra: Any) -> dict[str, Any]:
    """Builds a run of a narrowed command with `scope: "spec"`."""
    return {
        **run(phase, matched=matched, move_index=GREEN_INDEX),
        "command": command,
        "command_sha256": sha(command),
        "scope": "spec",
        **extra,
    }


class ScopeCase(GuardHelpers):
    """A project whose app `app` runs `python3 -m unittest`, with DEMO's tests."""

    def scope_project(self, spec: str | None = None, *, cites: bool = True) -> Path:
        acs = f"{AC1}" if cites else "no spec"
        extra = {
            "app/tests/test_b.py": cited_file(acs),
            "app/tests/test_a.py": cited_file(f"{AC2}"),
            "app/tests/test_other.py": cited_file("no spec"),
            "elsewhere/test_out.py": cited_file(AC1),
        }
        if not cites:
            extra["app/tests/test_a.py"] = cited_file("no spec either")
        root = self.project(spec=spec, config=CONFIG, extra=extra)
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        return root

    def record(self, root: Path, *args: str) -> dict[str, Any]:
        _code, payload = self.cli(root, "testrun", SPEC, *args)
        return dict(payload["run"])


@POSIX_ONLY
class NarrowAC01Test(ScopeCase):
    """RUN-SCOPE-AC01: red and green run the spec's own tests."""

    def test_RUN_SCOPE_AC01_red_and_green_run_spec_files_with_scope(self) -> None:
        root = self.scope_project()
        narrowed = f"{APP_TEST} tests/test_a.py tests/test_b.py"
        red = self.record(root, "--phase", "red")
        self.assertEqual(
            (red["command"], red.get("scope"), red["matched"]), (narrowed, "spec", True)
        )
        self.assertIn("FAILED (failures=2)", red["output_tail"])  # only the two spec files ran
        green = self.record(root, "--phase", "green")
        self.assertEqual((green["command"], green.get("scope")), (narrowed, "spec"))

    def test_RUN_SCOPE_AC01_paths_are_sorted_quoted_and_go_packages_replace_dots(self) -> None:
        self.assertEqual(
            narrow_command("A=1 pytest -q", ["z_test.py", "a b/test_x.py"]),
            "A=1 pytest -q 'a b/test_x.py' z_test.py",
        )
        self.assertEqual(
            narrow_command("go test ./...", ["pkg/b_test.go", "a_test.go", "pkg/c_test.go"]),
            "go test . ./pkg",
        )

    def test_RUN_SCOPE_AC01_only_files_of_the_runners_language_are_added(self) -> None:
        # RUN-SCOPE-AC01 (release audit): a Python runner never gets a `.spec.ts`
        # file; with no file of its language left, the whole `test` runs.
        files = ["e2e/x.spec.ts", "tests/test_demo.py", "pkg/a_test.go"]
        self.assertEqual(
            narrow_command("python3 -m unittest", files), "python3 -m unittest tests/test_demo.py"
        )
        self.assertEqual(narrow_command("npx jest", files), "npx jest e2e/x.spec.ts")
        self.assertEqual(narrow_command("go test ./...", files), "go test ./pkg")
        self.assertIsNone(narrow_command("pytest", ["e2e/x.spec.ts"]))

    def test_RUN_SCOPE_AC01_text_line_names_the_narrowed_command(self) -> None:
        root = self.scope_project()
        _code, out, _err = run_cli(["testrun", SPEC, "--phase", "red", "--root", str(root)])
        self.assertIn(f"`{APP_TEST} tests/test_a.py tests/test_b.py`", out.splitlines()[1])

    def test_RUN_SCOPE_AC01_cmd_with_the_narrowed_hash_gets_scope_other_cmd_none(self) -> None:
        root = self.scope_project()
        same = self.record(
            root, "--phase", "red", "--cmd", f"{APP_TEST} tests/test_a.py tests/test_b.py"
        )
        self.assertEqual(same.get("scope"), "spec")
        other = self.record(root, "--phase", "red", "--cmd", f"{APP_TEST} tests/test_a.py")
        self.assertNotIn("scope", other)

    def test_RUN_SCOPE_AC01_skip_proven_green_with_the_narrowed_cmd_gets_scope(self) -> None:
        # RUN-SCOPE-AC01: `--skip-proven` does not drop the scope of a narrowed
        # `--cmd`, so that run is never another spec's proof.
        root = self.scope_project()
        found = self.record(
            root,
            "--phase",
            "green",
            "--skip-proven",
            "--cmd",
            f"{APP_TEST} tests/test_a.py tests/test_b.py",
        )
        self.assertEqual(found.get("scope"), "spec")

    def test_RUN_SCOPE_AC01_front_matter_test_or_no_cited_file_runs_whole_test(self) -> None:
        own = "python3 -m unittest discover -s tests"
        root = self.scope_project(spec=with_test(spec_md(SPEC), own))
        red = self.record(root, "--phase", "red")
        self.assertEqual((red["command"], "scope" in red), (own, False))
        root = self.scope_project(cites=False)
        red = self.record(root, "--phase", "red")
        self.assertEqual((red["command"], "scope" in red), (APP_TEST, False))

    def test_RUN_SCOPE_AC01_unknown_runner_or_long_command_is_not_narrowed(self) -> None:
        for command in (
            "npm test",
            "make test",
            "pytest -k slow",
            "pytest && rm -rf x",
            "python -m unittest discover",
            "go test ./pkg/...",
            "npx jest --config x.js",
        ):
            with self.subTest(command=command):
                self.assertIsNone(narrow_command(command, ["tests/test_a.py"]))
        self.assertIsNone(narrow_command("pytest", [f"t/test_{n:04d}.py" for n in range(800)]))
        for command, file in (("python -m unittest", "test_a.py"), ("npx vitest run", "a.test.ts"),
                              ("jest", "a.test.ts"), ("vitest run", "a.test.ts")):  # fmt: skip
            with self.subTest(command=command):
                self.assertEqual(narrow_command(command, [file]), f"{command} {file}")

    def test_RUN_SCOPE_AC01_scope_is_an_optional_string_in_every_run_schema(self) -> None:
        for name in RUN_SCHEMAS:
            with self.subTest(schema=name):
                schema = run_schema(name)
                self.assertEqual(check(run_record(scope="spec"), schema), [])
                self.assertEqual(schema["properties"]["scope"]["type"], "string")
                self.assertNotIn("scope", schema.get("required", []))
        cli_json = normalize((REPO / "docs" / "cli-json.md").read_text(encoding="utf-8"))
        self.assertTrue('`scope: "spec"`' in cli_json, "cli-json.md does not list scope")


class GuardAC02Test(ScopeCase):
    """RUN-SCOPE-AC02: the red-green guard accepts spec-scoped runs."""

    def guard(self, runs: list[dict[str, Any]]) -> tuple[int, dict[str, Any]]:
        root = self.project(config=CONFIG)
        write_state(root, SPEC, state="implementing", history=path_to("implementing"), runs=runs)
        return self.move(root, SPEC, "reviewing")

    def test_RUN_SCOPE_AC02_scoped_red_then_scoped_green_with_other_files_pass(self) -> None:
        red = scoped("red", f"{APP_TEST} tests/test_a.py")
        green = scoped("green", f"{APP_TEST} tests/test_a.py tests/test_new.py")
        code, payload = self.guard([red, green])
        self.assertEqual(code, 0, payload)

    def test_RUN_SCOPE_AC02_unscoped_other_command_still_refused(self) -> None:
        red = {k: v for k, v in scoped("red", "python3 -c 1").items() if k != "scope"}
        green = scoped("green", f"{APP_TEST} tests/test_a.py")
        code, payload = self.guard([red, green])
        self.assertEqual(code, 1, payload)
        self.refusal(payload, "red_green_missing")

    def test_RUN_SCOPE_AC02_scoped_verify_run_never_counts_as_red_or_green(self) -> None:
        red = scoped("red", f"{APP_TEST} tests/test_a.py")
        verify = {**scoped("verify", f"{APP_TEST} tests/test_a.py"), "exit_code": 0}
        code, payload = self.guard([red, verify])
        self.assertEqual(code, 1, payload)
        self.refusal(payload, "red_green_missing")

    def test_RUN_SCOPE_AC02_test_spec_with_no_file_prints_no_tests_found(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = test_spec.main(["NOPE"], projects=[])
        self.assertEqual(code, 2)
        self.assertTrue(NO_TESTS in err.getvalue(), "test-spec printed no no-tests line")
        command = "make -C ../.. test-spec SPEC=NOPE"
        self.assertTrue(collection_error(command, code, err.getvalue()))


@POSIX_ONLY
class VerifyAC03Test(ScopeCase):
    """RUN-SCOPE-AC03: verify and done keep the full command."""

    def test_RUN_SCOPE_AC03_verify_never_narrows(self) -> None:
        root = self.scope_project()
        verify = self.record(root, "--phase", "verify")
        self.assertEqual((verify["command"], "scope" in verify), (APP_TEST, False))

    def test_RUN_SCOPE_AC03_scoped_green_at_head_is_no_done_proof(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, git_env(), clear=True))
        root = self.project(config=CONFIG, extra={"app/tests/test_d.py": f"# {AC1} {AC2}\n"})
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        head = git(root, "rev-parse", "HEAD").strip()
        self.ready_for_done(root)
        state = read_state(root, SPEC)
        proof = scoped("green", f"{APP_TEST} tests/test_d.py", commit=head, dirty=False)
        write_state(root, SPEC, **{**state, "runs": [proof]})
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        self.refusal(payload, "done_verify_missing")


class SkillsAC04Test(unittest.TestCase):
    """RUN-SCOPE-AC04: the skills stop asking for the full suite in red and green."""

    FILES = (
        REPO / "plugin" / "skills" / "implement" / "SKILL.md",
        REPO / "plugin" / "skills" / "implement" / "when-stuck.md",
        REPO / "plugin" / "skills" / "fix" / "SKILL.md",
    )

    def text(self, path: Path) -> str:
        return normalize(path.read_text(encoding="utf-8"))

    def test_RUN_SCOPE_AC04_red_green_cover_spec_tests_full_suite_in_verify(self) -> None:
        for path in (self.FILES[0], self.FILES[2]):
            with self.subTest(path=path.name):
                text = self.text(path)
                self.assertTrue("the spec's own tests" in text, "red/green scope missing")
                self.assertTrue("full suite runs once, in verify" in text, "verify line missing")

    def test_RUN_SCOPE_AC04_no_step_runs_full_suite_before_verify(self) -> None:
        bad = re.compile(r"\brun (?:the full suite|`make test`|`check`|the app's whole)", re.I)
        for path in self.FILES:
            with self.subTest(path=path.name):
                self.assertIsNone(bad.search(self.text(path)))


# RUN-SCOPE-AC05: an app's spec-scoped test command; `{id}` becomes the spec ID.
SPEC_CMD = 'python3 -c "import sys; sys.exit(1)" {id}'
RESOLVED = SPEC_CMD.replace("{id}", SPEC)
SPEC_CONFIG = CONFIG + f"test_spec = '{SPEC_CMD}'\n"


class TestSpecAC05Test(ScopeCase):
    """RUN-SCOPE-AC05: an app may set a spec-scoped test command."""

    def spec_cmd_project(self, spec: str | None = None) -> Path:
        extra = {"app/tests/test_b.py": cited_file(AC1)}
        root = self.project(spec=spec, config=SPEC_CONFIG, extra=extra)
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        return root

    def test_RUN_SCOPE_AC05_red_and_green_run_the_resolved_command_with_scope(self) -> None:
        root = self.spec_cmd_project()
        for phase in ("red", "green"):
            with self.subTest(phase=phase):
                found = self.record(root, "--phase", phase)
                self.assertEqual((found["command"], found.get("scope")), (RESOLVED, "spec"))

    def test_RUN_SCOPE_AC05_cmd_with_its_hash_gets_scope_front_matter_still_default(self) -> None:
        own = "python3 -m unittest discover -s tests"
        root = self.spec_cmd_project(spec=with_test(spec_md(SPEC), own))
        default = self.record(root, "--phase", "red")
        self.assertEqual((default["command"], "scope" in default), (own, False))
        passed = self.record(root, "--phase", "red", "--cmd", RESOLVED)
        self.assertEqual(passed.get("scope"), "spec")

    def test_RUN_SCOPE_AC05_skip_proven_green_with_the_resolved_cmd_gets_scope(self) -> None:
        # RUN-SCOPE-AC05: `--skip-proven --cmd <resolved>` records `scope: "spec"`.
        root = self.spec_cmd_project()
        found = self.record(root, "--phase", "green", "--skip-proven", "--cmd", RESOLVED)
        self.assertEqual(found.get("scope"), "spec")

    def test_RUN_SCOPE_AC05_guard_counts_unscoped_runs_of_the_resolved_command(self) -> None:
        root = self.project(
            spec=with_test(spec_md(SPEC), "python3 -m unittest discover"), config=SPEC_CONFIG
        )
        runs = []
        for phase in ("red", "green"):
            item = scoped(phase, RESOLVED)
            del item["scope"]  # recorded before AC05
            runs.append(item)
        write_state(root, SPEC, state="implementing", history=path_to("implementing"), runs=runs)
        code, payload = self.move(root, SPEC, "reviewing")
        self.assertEqual(code, 0, payload)

    def test_RUN_SCOPE_AC05_verify_skips_it_and_a_value_without_id_is_refused(self) -> None:
        root = self.spec_cmd_project()
        verify = self.record(root, "--phase", "verify")
        self.assertEqual((verify["command"], "scope" in verify), (APP_TEST, False))
        bad = self.project(
            config=CONFIG + 'test_spec = "make test-spec"\n',
            extra={"app/tests/test_b.py": cited_file(AC1)},
        )
        code, out, err = run_cli(["testrun", SPEC, "--phase", "red", "--root", str(bad)])
        self.assertNotEqual(code, 0)
        self.assertIn("test_spec", out + err)


@POSIX_ONLY
class ProofAC03Test(SharedProofCase):
    """RUN-SCOPE-AC03: a scoped run is no --skip-proven proof and no VERIFY-ONCE source."""

    def test_RUN_SCOPE_AC03_scoped_run_is_no_skip_proven_or_shared_proof(self) -> None:
        for holder in (SPEC, OTHER):
            with self.subTest(holder=holder):
                self.marker.unlink(missing_ok=True)
                root = self.committed(config=APP_CONFIG + f"test = '''{self.cmd}'''\n")
                proof = {
                    **scoped("green", f"{self.cmd} tests/test_demo.py"),
                    "cwd": ".",
                    "commit": self.head(root),
                    "dirty": False,
                    "exit_code": 0,
                }
                self.other(root, [proof] if holder == OTHER else [])
                self.verifying(root, [proof] if holder == SPEC else [])
                code, payload = self.skip(root)
                self.assertEqual(code, 0, payload)
                self.assertTrue(self.marker.exists(), payload)
                self.assertNotIn("skipped", payload)


if __name__ == "__main__":
    unittest.main()
