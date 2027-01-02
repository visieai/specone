"""Tests that CI and the test suites stay healthy (spec: TEST-HYGIENE).

AC01: every CI job has a time limit, so a stuck job cannot run for hours.
AC02: the guard's speed tests keep no absolute limit a slow machine can miss.
AC03: test files name no made-up AC IDs, so `validate` stays clean.
AC04: the test suites run with leaks made fatal, so an open file fails a test.
"""

from __future__ import annotations

import ast
import contextlib
import functools
import gc
import importlib.util
import io
import json
import operator
import os
import re
import subprocess
import sys
import tempfile
import unittest
import warnings
from collections.abc import Callable
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest import mock

from tests import SLOW_MACHINE
from tests.speed import assert_linear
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


def module_numbers(path: Path = HUMAN_ONLY_TESTS) -> dict[str, float]:
    """Returns the module-level `NAME = <number>` constants of `path`."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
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


class SpeedHelperTest(unittest.TestCase):
    """TEST-HYGIENE-AC02: `tests/speed.py` judges the growth, not the machine."""

    def check(self, seconds: Callable[[int], float]) -> str:
        """Runs `assert_linear` on a fake clock; returns the failure or ""."""
        now = 0.0

        def func(size: object) -> None:
            nonlocal now
            assert isinstance(size, int)
            now += seconds(size)

        try:
            assert_linear(self, func, lambda n: n, 1000, timer=lambda: now)
        except AssertionError as err:
            return str(err)
        return ""

    def test_TEST_HYGIENE_AC02_a_slow_spell_does_not_fail_it(self) -> None:
        # TEST-HYGIENE-AC02: a busy CI machine slowed the large input in the first 4 tries.
        large_calls = 0

        def seconds(size: int) -> float:
            nonlocal large_calls
            large_calls += size > 1000
            return size * 1e-4 * (3 if size > 1000 and large_calls <= 4 else 1)

        self.assertEqual(self.check(seconds), "")

    def test_TEST_HYGIENE_AC02_growth_and_10_s_floor_decide(self) -> None:
        for machine in (1, 30):  # a fast machine and one 30 times slower
            with self.subTest(machine=machine):
                self.assertEqual(self.check(functools.partial(operator.mul, machine * 1e-6)), "")
                squared = functools.partial(lambda m, n: m * n * n * 1e-9, machine)
                self.assertIn("not less than 8", self.check(squared))
        too_long = self.check(lambda n: n * 3e-3 * SLOW_MACHINE)
        self.assertIn(f"not less than {10 * SLOW_MACHINE}", too_long)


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

# The file is left open in module teardown, after the last test has stopped:
# only the runner's check after the run can catch it (task-review F1).
SCRATCH_TEARDOWN_MODULE_LEAK = """import unittest

_kept = []


def tearDownModule():
    _kept.append(open(__file__, encoding="utf-8"))
    _kept.clear()


class ScratchTest(unittest.TestCase):
    def test_clean(self):
        with open(__file__, encoding="utf-8") as handle:
            self.assertTrue(handle.read())
"""

# Same, but in tearDownClass of the last class (task-review F1).
SCRATCH_TEARDOWN_CLASS_LEAK = """import unittest


class ScratchTest(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        cycle = []
        cycle.append(cycle)
        cycle.append(open(__file__, encoding="utf-8"))

    def test_clean(self):
        with open(__file__, encoding="utf-8") as handle:
            self.assertTrue(handle.read())
"""

# A __del__ that raises a ValueError is not a leak: the run passes and Python
# still prints its usual "Exception ignored" text (task-review F2).
SCRATCH_OTHER_UNRAISABLE = """import unittest


class Noisy:
    def __del__(self):
        raise ValueError("noisy del")


class ScratchTest(unittest.TestCase):
    def test_drops_a_noisy_object(self):
        Noisy()
"""


def load_strict_runner() -> ModuleType | None:
    """Imports `scripts/strict_tests.py` from its file; None when it cannot load."""
    try:
        spec = importlib.util.spec_from_file_location("specone_strict_tests", STRICT_RUNNER)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except (OSError, ImportError, SyntaxError):
        return None
    return module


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
        self.assert_parallel_runner_is_strict()

    def test_TEST_HYGIENE_AC04_make_coverage_runs_both_suites_strictly(self) -> None:
        # TEST-HYGIENE-AC04: `make coverage` (what `make check` runs) does the same.
        self.assert_target_is_strict("coverage")
        self.assert_parallel_runner_is_strict()
        text = " ".join(line.rstrip("\\") for line in make_recipe("coverage"))
        runs = [c for c in re.split(r"&&|;", text) if "par_tests.py" in c]
        # CHECK-SPEED-BACK-AC02: both suites run once, in one strict runner call.
        self.assertEqual(len(runs), 1, "both suites run once through the strict runner")
        for line in runs:
            with self.subTest(line=line):
                self.assertIn("--coverage", line, "coverage target no longer measures coverage")
                self.assertIn("$(CLI)", line)
                self.assertIn("$(REVIEW)", line)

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

    def test_TEST_HYGIENE_AC04_runner_fails_a_leak_in_module_teardown(self) -> None:
        # TEST-HYGIENE-AC04 (task-review F1): a file left open in tearDownModule fails the run.
        self.assert_late_leak_reported(SCRATCH_TEARDOWN_MODULE_LEAK)

    def test_TEST_HYGIENE_AC04_runner_fails_a_leak_in_last_class_teardown(self) -> None:
        # TEST-HYGIENE-AC04 (task-review F1): a file left open in tearDownClass fails the run.
        self.assert_late_leak_reported(SCRATCH_TEARDOWN_CLASS_LEAK)

    def test_TEST_HYGIENE_AC04_runner_passes_a_non_resource_error_in_del(self) -> None:
        # TEST-HYGIENE-AC04 (task-review F2): only leaks fail; other __del__ errors print as usual.
        code, out = self.run_scratch(SCRATCH_OTHER_UNRAISABLE)
        self.assertEqual(code, 0, f"strict runner failed on a non-leak __del__ error:\n{out}")
        self.assertIn("Exception ignored", out, "Python's usual unraisable text was swallowed")
        self.assertIn("ValueError", out, "the ValueError from __del__ is not shown")
        self.assertNotIn("resource left open", out)

    def test_TEST_HYGIENE_AC04_hook_records_only_resource_warnings(self) -> None:
        # TEST-HYGIENE-AC04 (F2, in process): the hook keeps a ResourceWarning and hands
        # any other unraisable to Python's usual hook.
        strict = self.strict_runner()
        shown: list[object] = []
        with mock.patch.object(strict, "_default_hook", shown.append):
            leak = SimpleNamespace(
                exc_type=ResourceWarning, exc_value=ResourceWarning("unclosed file"), object="f"
            )
            other = SimpleNamespace(
                exc_type=ValueError, exc_value=ValueError("noisy del"), object="o"
            )
            strict._hook(leak)
            strict._hook(other)
        self.assertEqual(shown, [other], "a non-ResourceWarning was not passed on")
        found = strict._leaks()
        self.assertIn("ResourceWarning: unclosed file", found)
        self.assertNotIn("ValueError", found)
        self.assertEqual(strict._leaks(), "", "reported leaks were not cleared")

    def test_TEST_HYGIENE_AC04_leaks_shows_other_warnings_from_collection(self) -> None:
        # TEST-HYGIENE-AC04 (F2, in process): a non-ResourceWarning warned during the
        # collection is shown as usual and is not a leak.
        strict = self.strict_runner()

        class WarnsOnCollect:
            def __init__(self) -> None:
                self.me = self

            def __del__(self) -> None:
                warnings.warn("not a leak", UserWarning, stacklevel=1)

        WarnsOnCollect()
        with mock.patch("warnings.showwarning") as show:
            found = strict._leaks()
        self.assertEqual(found, "", "a UserWarning was counted as a leak")
        shown = [call.args[1] for call in show.call_args_list]
        self.assertIn(UserWarning, shown, "the UserWarning from the collection was swallowed")

    def test_TEST_HYGIENE_AC04_leaks_counts_a_resource_warning_from_collection(self) -> None:
        # TEST-HYGIENE-AC04 (in process): a ResourceWarning warned (not raised) during the
        # collection is a leak. The filter is "always" here so it is recorded, never raised.
        strict = self.strict_runner()

        class WarnsOnCollect:
            def __init__(self) -> None:
                self.me = self

            def __del__(self) -> None:
                warnings.warn("unclosed scratch handle", ResourceWarning, stacklevel=1)

        with warnings.catch_warnings():
            warnings.simplefilter("always")
            WarnsOnCollect()
            found = strict._leaks()
        self.assertIn("ResourceWarning: unclosed scratch handle", found)

    def test_TEST_HYGIENE_AC04_main_fails_a_leak_after_the_last_test(self) -> None:
        # TEST-HYGIENE-AC04 (F1, in process): a leak reported once unittest has finished
        # turns a passing run into exit 1 with "resource left open".
        strict = self.strict_runner()

        def run_then_leak(*args: object, **kwargs: object) -> None:
            strict._reported.append("ResourceWarning: unclosed file (in teardown)")
            raise SystemExit(0)

        err = io.StringIO()
        with (
            mock.patch.object(strict.unittest, "main", run_then_leak),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            strict.main()
        self.assertEqual(stop.exception.code, 1, "a late leak did not fail the run")
        self.assertIn("resource left open", err.getvalue())
        self.assertIn("unclosed file (in teardown)", err.getvalue())

    def test_TEST_HYGIENE_AC04_main_keeps_the_exit_code_without_a_leak(self) -> None:
        # TEST-HYGIENE-AC04 (in process): with nothing left open the run's own exit code stands.
        strict = self.strict_runner()
        with (
            mock.patch.object(strict.unittest, "main", side_effect=SystemExit(0)),
            self.assertRaises(SystemExit) as stop,
        ):
            strict.main()
        self.assertEqual(stop.exception.code, 0)

    def test_TEST_HYGIENE_AC04_result_fails_the_test_that_leaked(self) -> None:
        # TEST-HYGIENE-AC04 (in process): a leak reported during a test fails that test.
        strict = self.strict_runner()
        result = strict.StrictResult(io.StringIO(), True, 0)
        test = unittest.FunctionTestCase(lambda: None)
        result.startTest(test)
        strict._reported.append("ResourceWarning: unclosed file")
        result.stopTest(test)
        self.assertEqual(len(result.failures), 1, "the leaking test did not fail")
        self.assertIn("resource left open", result.failures[0][1])
        clean = unittest.FunctionTestCase(lambda: None)
        result.startTest(clean)
        result.stopTest(clean)
        self.assertEqual(len(result.failures), 1, "a clean test was failed")

    def strict_runner(self) -> ModuleType:
        """Loads the runner in this process and restores the hooks it may change."""
        hook = sys.unraisablehook
        self.addCleanup(setattr, sys, "unraisablehook", hook)
        gc.collect()
        strict = load_strict_runner()
        if strict is None:
            self.fail("scripts/strict_tests.py missing or does not load")
        self.addCleanup(strict._reported.clear)
        return strict

    def assert_late_leak_reported(self, source: str) -> None:
        """Runs a scratch module whose only leak is after its last test; the run must fail."""
        code, out = self.run_scratch(source, "-v")
        self.assertNotEqual(code, 0, f"strict runner passed a leak after the last test:\n{out}")
        self.assertIn("resource left open", out, f"late leak not reported:\n{out}")
        self.assertIn("ResourceWarning", out, "failure does not name the ResourceWarning")

    def assert_target_is_strict(self, target: str) -> None:
        """Checks both suites run in `target` through the parallel runner (TEST-FAST-AC02)."""
        self.assertTrue(MAKEFILE.is_file(), "Makefile missing")
        self.assertTrue(make_recipe(target), f"no `{target}` target in the Makefile")
        text = " ".join(make_recipe(target))
        self.assertIn("par_tests.py", text, f"`make {target}` bypasses the strict runner")
        self.assertNotIn("-m unittest", text, f"`make {target}` still runs plain unittest")
        for suite in ("$(CLI)", "$(REVIEW)"):
            with self.subTest(suite=suite):
                self.assertIn(suite, text, f"`make {target}` does not run the {suite} suite")

    def assert_parallel_runner_is_strict(self) -> None:
        """Checks every worker of scripts/par_tests.py is the strict runner with leaks fatal."""
        source = (REPO / "scripts/par_tests.py").read_text(encoding="utf-8")
        self.assertIn("strict_tests.py", source, "workers bypass the strict runner")
        self.assertIn('STRICT_FLAGS = ["-X", "dev", "-W", "error::ResourceWarning"]', source)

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
