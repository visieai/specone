"""Tests that CI and the test suites stay healthy (spec: TEST-HYGIENE).

AC01: every CI job has a time limit, so a stuck job cannot run for hours.
AC02: the guard's speed tests keep no absolute limit a slow machine can miss.
AC03: test files name no made-up AC IDs, so `validate` stays clean.
AC04: the test suites run with leaks made fatal, so an open file fails a test.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import run_cli

REPO = Path(__file__).resolve().parents[3]
CI_YML = REPO / ".github/workflows/ci.yml"
HUMAN_ONLY_TESTS = REPO / "plugin/cli/tests/test_human_only.py"
SPEED_TESTS = (
    "test_HUMAN_ONLY_AC01_near_cap_commands_checked_fast",
    "test_HUMAN_ONLY_AC01_huge_command_checked_fast",
)
FLOOR_SECONDS = 10
MAX_RATIO = 20
MAKEFILE = REPO / "Makefile"
STRICT_RUNNER = REPO / "scripts/strict_tests.py"
STRICT_FLAGS = ("-X dev", "-W error::ResourceWarning")
RUNNER_TIMEOUT = 120
LIMIT_ASSERTS = {"assertLess": 1, "assertLessEqual": 1, "assertGreater": 0, "assertGreaterEqual": 0}


def ci_jobs() -> dict[str, str]:
    """Returns each job under `jobs:` in ci.yml as name -> its own lines."""
    if not CI_YML.is_file():
        return {}
    text = CI_YML.read_text(encoding="utf-8")
    start = re.search(r"^jobs:\n", text, re.M)
    if start is None:
        return {}
    body = text[start.end() :]
    end = re.search(r"^\S", body, re.M)
    if end is not None:
        body = body[: end.start()]
    jobs: dict[str, str] = {}
    name: str | None = None
    for line in body.splitlines():
        header = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if header:
            name = header.group(1)
            jobs[name] = ""
        elif name is not None and not re.match(r"^  \S", line):
            jobs[name] += line + "\n"
    return jobs


def job_timeout(job: str) -> str | None:
    """Returns the job-level `timeout-minutes` value, or None when unset."""
    match = re.search(r"^    timeout-minutes:\s*(\S+)\s*$", job, re.M)
    return match.group(1) if match else None


class CiTimeLimitTest(unittest.TestCase):
    """Every CI job sets timeout-minutes (TEST-HYGIENE-AC01)."""

    def test_TEST_HYGIENE_AC01_ci_yml_has_jobs(self) -> None:
        # TEST-HYGIENE-AC01: the jobs the AC names are all there to check.
        self.assertTrue(CI_YML.is_file(), ".github/workflows/ci.yml missing")
        jobs = ci_jobs()
        for name in ("check", "os-tests", "mass", "review-smoke"):
            self.assertIn(name, jobs, f"no {name} job in ci.yml")

    def test_TEST_HYGIENE_AC01_every_job_sets_timeout_minutes(self) -> None:
        # TEST-HYGIENE-AC01: no job runs without a time limit, `mass` included.
        jobs = ci_jobs()
        self.assertTrue(jobs, "no jobs found in ci.yml")
        missing = sorted(name for name, job in jobs.items() if job_timeout(job) is None)
        self.assertEqual(missing, [], f"jobs without timeout-minutes: {missing}")

    def test_TEST_HYGIENE_AC01_every_timeout_is_a_positive_number(self) -> None:
        # TEST-HYGIENE-AC01: a limit that is not a positive whole number is no limit.
        for name, job in ci_jobs().items():
            value = job_timeout(job)
            if value is None:
                continue
            with self.subTest(job=name):
                self.assertRegex(value, r"^[1-9][0-9]*$")

    def test_TEST_HYGIENE_AC01_mass_job_limit_is_30_minutes(self) -> None:
        # TEST-HYGIENE-AC01: `mass` sets timeout-minutes 30.
        jobs = ci_jobs()
        self.assertIn("mass", jobs, "no mass job in ci.yml")
        self.assertEqual(job_timeout(jobs["mass"]), "30", "mass job must set timeout-minutes: 30")


def speed_test_functions() -> dict[str, ast.FunctionDef]:
    """Returns the two HUMAN-ONLY speed tests, parsed with ast, by name."""
    if not HUMAN_ONLY_TESTS.is_file():
        return {}
    tree = ast.parse(HUMAN_ONLY_TESTS.read_text(encoding="utf-8"))
    return {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name in SPEED_TESTS
    }


def module_numbers() -> dict[str, float]:
    """Returns module-level `NAME = <number>` constants of test_human_only.py."""
    tree = ast.parse(HUMAN_ONLY_TESTS.read_text(encoding="utf-8"))
    numbers: dict[str, float] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            value = node.value.value
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        numbers[target.id] = value
    return numbers


def number(node: ast.expr, names: dict[str, float]) -> float | None:
    """Returns the number a bare constant (or a module constant name) stands for."""
    value = node.value if isinstance(node, ast.Constant) else None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    if isinstance(node, ast.Name):
        return names.get(node.id)
    return None


def uses_clock(node: ast.AST) -> bool:
    """Says whether an expression reads a clock (time.monotonic, perf_counter, ...)."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Attribute) and sub.attr in {"monotonic", "perf_counter", "time"}:
            return True
        if isinstance(sub, ast.Name) and sub.id in {"elapsed", "took", "duration", "seconds"}:
            return True
    return False


def absolute_limits(func: ast.FunctionDef, names: dict[str, float]) -> list[tuple[int, float]]:
    """Returns (line, seconds) for each fixed time limit asserted in a test.

    A fixed limit is a bare number (or module constant) that a timed value
    is compared with: `assertLess(time.monotonic() - started, 5)`, or the
    same in an `assert`/`assertTrue` comparison. A ratio limit such as
    `assertLess(long, 20 * short)` is not a fixed limit.
    """
    limits: list[tuple[int, float]] = []
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            side = LIMIT_ASSERTS.get(node.func.attr)
            if side is not None and len(node.args) >= 2:
                bound = number(node.args[side], names)
                if bound is not None and uses_clock(node.args[1 - side]):
                    limits.append((node.lineno, bound))
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = node.left, node.comparators[0]
            op = node.ops[0]
            if isinstance(op, (ast.Lt, ast.LtE)):
                timed, bound_node = left, right
            elif isinstance(op, (ast.Gt, ast.GtE)):
                timed, bound_node = right, left
            else:
                continue
            bound = number(bound_node, names)
            if bound is not None and uses_clock(timed):
                limits.append((node.lineno, bound))
    return limits


def ratio_factors(func: ast.FunctionDef, names: dict[str, float]) -> list[tuple[int, float]]:
    """Returns (line, factor) for each `N * x` bound a timed value is checked against."""
    factors: list[tuple[int, float]] = []
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            side = LIMIT_ASSERTS.get(node.func.attr)
            if side is None or len(node.args) < 2:
                continue
            bound = node.args[side]
            if isinstance(bound, ast.BinOp) and isinstance(bound.op, ast.Mult):
                for operand in (bound.left, bound.right):
                    factor = number(operand, names)
                    if factor is not None:
                        factors.append((node.lineno, factor))
    return factors


class SpeedTestFloorTest(unittest.TestCase):
    """The guard's speed tests do not depend on the machine (TEST-HYGIENE-AC02)."""

    def test_TEST_HYGIENE_AC02_both_speed_tests_exist(self) -> None:
        # TEST-HYGIENE-AC02: the two speed tests the AC names are still there.
        self.assertTrue(HUMAN_ONLY_TESTS.is_file(), "plugin/cli/tests/test_human_only.py missing")
        found = speed_test_functions()
        for name in SPEED_TESTS:
            self.assertIn(name, found, f"{name} missing from test_human_only.py")

    def test_TEST_HYGIENE_AC02_speed_tests_still_time_the_check(self) -> None:
        # TEST-HYGIENE-AC02: the tests still time the guard (a clock is read).
        for name, func in speed_test_functions().items():
            with self.subTest(test=name):
                self.assertTrue(uses_clock(func), f"{name} no longer times the check")

    def test_TEST_HYGIENE_AC02_no_absolute_limit_below_10_seconds(self) -> None:
        # TEST-HYGIENE-AC02: neither speed test asserts a fixed limit under 10 s.
        found = speed_test_functions()
        self.assertEqual(sorted(found), sorted(SPEED_TESTS), "speed tests missing")
        names = module_numbers()
        for name, func in found.items():
            with self.subTest(test=name):
                low = [
                    f"line {line}: {bound} s"
                    for line, bound in absolute_limits(func, names)
                    if bound < FLOOR_SECONDS
                ]
                self.assertEqual(low, [], f"{name} keeps an absolute limit under 10 s: {low}")

    def test_TEST_HYGIENE_AC02_ratio_check_is_at_most_20_times(self) -> None:
        # TEST-HYGIENE-AC02: a ratio check, when kept, allows at most 20x the short command.
        names = module_numbers() if HUMAN_ONLY_TESTS.is_file() else {}
        for name, func in speed_test_functions().items():
            with self.subTest(test=name):
                wide = [
                    f"line {line}: {factor}x"
                    for line, factor in ratio_factors(func, names)
                    if factor > MAX_RATIO
                ]
                self.assertEqual(wide, [], f"{name} allows more than 20x: {wide}")


def is_test_file(path: str) -> bool:
    """Says whether a repo-relative path is a test file (under a tests/ folder or test_*.py)."""
    parts = Path(path).parts
    return "tests" in parts[:-1] or (bool(parts) and parts[-1].startswith("test_"))


class NoMadeUpAcIdsTest(unittest.TestCase):
    """Test files name no made-up AC IDs (TEST-HYGIENE-AC03)."""

    def validate_issues(self) -> list[dict[str, object]]:
        """Runs `validate --json` on this repository in-process and returns its issues."""
        _code, out, _err = run_cli(["--root", str(REPO), "validate", "--json"])
        try:
            report = json.loads(out)
        except ValueError:
            self.fail("validate --json printed no JSON report")
        self.assertIsInstance(
            report.get("issues"), list, "validate --json report has no issues list"
        )
        issues: list[dict[str, object]] = report["issues"]
        return issues

    def test_TEST_HYGIENE_AC03_is_test_file_matches_test_paths(self) -> None:
        # TEST-HYGIENE-AC03: the helper sees both suites' test files, and not spec files.
        self.assertTrue(is_test_file("plugin/cli/tests/test_audit.py"))
        self.assertTrue(is_test_file("review/tests/support/fork_case.py"))
        self.assertFalse(is_test_file("specs/features/test-hygiene/spec.md"))
        self.assertFalse(is_test_file("plugin/cli/src/specone/cli.py"))

    def test_TEST_HYGIENE_AC03_validate_reports_no_unknown_ac_from_a_test_file(self) -> None:
        # TEST-HYGIENE-AC03: `validate --json` on this repo has no unknown_ac error in a test file.
        found = [
            f"{issue.get('file')}:{issue.get('line')}: {issue.get('message')}"
            for issue in self.validate_issues()
            if issue.get("code") == "unknown_ac" and is_test_file(str(issue.get("file") or ""))
        ]
        self.assertEqual(found, [], f"test files name AC IDs no spec defines: {found}")


def make_recipe(target: str) -> list[str]:
    """Returns the recipe lines of a Makefile target (tab-indented lines after `target:`)."""
    if not MAKEFILE.is_file():
        return []
    lines: list[str] = []
    inside = False
    for line in MAKEFILE.read_text(encoding="utf-8").splitlines():
        if re.match(rf"^{re.escape(target)}\s*:", line):
            inside = True
            continue
        if inside:
            if line.startswith("\t"):
                lines.append(line.strip())
            elif line.strip() and not line.startswith("#"):
                break
    return lines


def suite_lines(target: str) -> list[str]:
    """Returns the recipe lines of a target that run a test suite (`discover`)."""
    return [line for line in make_recipe(target) if "discover" in line]


SCRATCH_CLEAN = """import unittest


class ScratchTest(unittest.TestCase):
    def test_clean_closes_its_file(self):
        with open(__file__, encoding="utf-8") as handle:
            self.assertTrue(handle.read())
"""

# The open file sits in a reference cycle, so only a garbage collection frees
# it: plain unittest would never report it while the test runs.
SCRATCH_CYCLE_LEAK = """import unittest


class ScratchTest(unittest.TestCase):
    def test_a_leaks_one_file(self):
        cycle = []
        cycle.append(cycle)
        cycle.append(open(__file__, encoding="utf-8"))

    def test_b_clean_after_the_leak(self):
        with open(__file__, encoding="utf-8") as handle:
            self.assertTrue(handle.read())
"""

# The open file is dropped at once: its ResourceWarning is raised in __del__,
# which `-W error` alone only prints and never turns into a failed test.
SCRATCH_DROPPED_LEAK = """import unittest


class ScratchTest(unittest.TestCase):
    def test_a_leaks_one_file(self):
        open(__file__, encoding="utf-8")

    def test_b_clean_after_the_leak(self):
        with open(__file__, encoding="utf-8") as handle:
            self.assertTrue(handle.read())
"""


def scratch_env() -> dict[str, str]:
    """Returns this process's env without the settings that would change the scratch run."""
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("COVERAGE", "PYTHON"))
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class StrictTestRunTest(unittest.TestCase):
    """Test suites leave nothing open (TEST-HYGIENE-AC04)."""

    def test_TEST_HYGIENE_AC04_make_test_runs_both_suites_strictly(self) -> None:
        # TEST-HYGIENE-AC04: `make test` runs plugin/cli and review through the strict runner.
        self.assert_target_is_strict("test")

    def test_TEST_HYGIENE_AC04_make_coverage_runs_both_suites_strictly(self) -> None:
        # TEST-HYGIENE-AC04: `make coverage` (what `make check` runs) does the same.
        self.assert_target_is_strict("coverage")
        for line in suite_lines("coverage"):
            with self.subTest(line=line):
                self.assertIn("coverage run", line, "coverage target no longer measures coverage")

    def test_TEST_HYGIENE_AC04_runner_fails_a_test_leaking_a_file_in_a_cycle(self) -> None:
        # TEST-HYGIENE-AC04: a leak only a forced gc finds fails the leaking test.
        self.assert_leak_reported(SCRATCH_CYCLE_LEAK)

    def test_TEST_HYGIENE_AC04_runner_fails_a_test_dropping_an_open_file(self) -> None:
        # TEST-HYGIENE-AC04: a ResourceWarning raised in __del__ fails the test.
        self.assert_leak_reported(SCRATCH_DROPPED_LEAK)

    def test_TEST_HYGIENE_AC04_runner_passes_a_clean_test(self) -> None:
        # TEST-HYGIENE-AC04: a test that closes its file passes under the same setting.
        code, out = self.run_scratch(SCRATCH_CLEAN)
        self.assertEqual(code, 0, f"strict runner failed a clean test:\n{out}")
        self.assertIn("Ran 1 test", out)
        self.assertRegex(out, r"(?m)^OK\b")

    def assert_target_is_strict(self, target: str) -> None:
        """Checks both suites run in `target` through the runner with leaks fatal."""
        self.assertTrue(MAKEFILE.is_file(), "Makefile missing")
        self.assertTrue(make_recipe(target), f"no `{target}` target in the Makefile")
        lines = suite_lines(target)
        for suite in ("$(CLI)", "$(REVIEW)"):
            with self.subTest(suite=suite):
                runs = [line for line in lines if f"cd {suite}" in line]
                self.assertTrue(runs, f"`make {target}` does not run the {suite} suite")
        for line in lines:
            with self.subTest(line=line):
                bypass = f"`make {target}` bypasses the strict runner"
                self.assertIn("strict_tests.py", line, bypass)
                runner_at = line.index("strict_tests.py")
                for flag in STRICT_FLAGS:
                    self.assertIn(flag, line, f"`make {target}` runs a suite without {flag}")
                    late = f"{flag} must be an interpreter option"
                    self.assertLess(line.index(flag), runner_at, late)
                self.assertNotIn("-m unittest", line, f"`make {target}` still runs plain unittest")

    def assert_leak_reported(self, source: str) -> None:
        """Runs a leaking scratch test and checks the run fails on that test only."""
        code, out = self.run_scratch(source, "-v")
        self.assertNotEqual(code, 0, f"strict runner passed a test that leaks a file:\n{out}")
        self.assertIn("Ran 2 tests", out, f"scratch run did not run both tests:\n{out}")
        leaking = r"(?m)^(FAIL|ERROR): test_a_leaks_one_file\b"
        clean = r"(?m)^(FAIL|ERROR): test_b_clean_after_the_leak\b"
        self.assertRegex(out, leaking, "leak not reported for the leaking test")
        self.assertNotRegex(out, clean, "leak blamed on the clean test")
        self.assertIn("ResourceWarning", out, "failure does not name the ResourceWarning")

    def run_scratch(self, source: str, *extra: str) -> tuple[int, str]:
        """Runs one scratch test module through the strict runner in a subprocess."""
        self.assertTrue(STRICT_RUNNER.is_file(), "scripts/strict_tests.py missing")
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        folder = Path(scratch.name)
        (folder / "test_scratch.py").write_text(source, encoding="utf-8")
        argv = [sys.executable, *" ".join(STRICT_FLAGS).split(), str(STRICT_RUNNER)]
        argv += ["discover", "-s", str(folder), "-t", str(folder), *extra]
        done = subprocess.run(
            argv,
            cwd=folder,
            env=scratch_env(),
            capture_output=True,
            text=True,
            timeout=RUNNER_TIMEOUT,
            check=False,
        )
        return done.returncode, done.stdout + done.stderr


if __name__ == "__main__":
    unittest.main()
