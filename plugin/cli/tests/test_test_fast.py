"""Tests for TEST-FAST: a spec's own tests run alone, and the full suite runs in parallel.

AC01: `make test-spec SPEC=<ID>` runs only the test files that name the spec's ACs.
AC02: `make test` runs test files in parallel worker processes, strictly, and
`make check` runs lint and type checks at the same time as the tests.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from tests.test_test_hygiene import MAKEFILE, REPO, STRICT_FLAGS, make_recipe

SCRIPTS = REPO / "scripts"
PASSING = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n"
FAILING = (
    "import unittest\n\n\nclass T(unittest.TestCase):\n"
    "    def test_bad(self):\n        self.fail('MARKER-FAILURE-TEXT')\n"
)
LEAKING = (
    "import unittest\n\n\nclass T(unittest.TestCase):\n"
    "    def test_leak(self):\n        open(__file__)\n"
)
# Passes only when both modules run at the same time: each waits for the other's file.
RENDEZVOUS = """import os
import time
import unittest

HERE = os.path.dirname(__file__)


class T(unittest.TestCase):
    def test_meet(self):
        open(os.path.join(HERE, "{mine}.flag"), "w").close()
        end = time.time() + 30
        while time.time() < end:
            if os.path.exists(os.path.join(HERE, "{other}.flag")):
                return
            time.sleep(0.05)
        self.fail("the other module did not run at the same time")
"""


def load(name: str) -> ModuleType:
    """Imports scripts/<name>.py from its file."""
    path = SCRIPTS / f"{name}.py"
    if not path.is_file():
        raise AssertionError(f"scripts/{name}.py missing")
    spec = importlib.util.spec_from_file_location(f"tf_{name}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def make_project(root: Path, files: dict[str, str], where: str = "proj") -> Path:
    """Writes a scratch project with src/ and tests/test_*.py files; returns its folder."""
    project = root / where
    (project / "src").mkdir(parents=True, exist_ok=True)
    tests = project / "tests"
    tests.mkdir(parents=True, exist_ok=True)
    (tests / "__init__.py").write_text("", encoding="utf-8")
    for name, text in files.items():
        (tests / name).write_text(text, encoding="utf-8")
    return project


def quiet(func: Callable[..., int], *args: Any, **kwargs: Any) -> tuple[int, str]:
    """Calls func with stdout and stderr captured; returns (result, output)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = func(*args, **kwargs)
    return result, out.getvalue()


class TestSpecScriptTest(unittest.TestCase):
    """TEST-FAST-AC01: only the files naming the spec's ACs run."""

    def setUp(self) -> None:
        self.mod = load("test_spec")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        pass_ac = PASSING + "# FOO-BAR" + "-AC01 proves it\n"
        under = PASSING + "def test_FOO_BAR" + "_AC02_x(): pass\n"
        make_project(self.root, {"test_a.py": pass_ac, "test_b.py": under, "test_c.py": PASSING})
        make_project(
            self.root,
            {
                "test_r.py": FAILING + "# FOO-BAR" + "-AC03\n",
                "test_o.py": FAILING + "# XFOO-BAR" + "-AC01\n",
            },
            "other",
        )

    def test_TEST_FAST_AC01_finds_both_id_forms_in_each_suite(self) -> None:
        # TEST-FAST-AC01: `<ID>-AC` and `<ID_with_underscores>_AC` both match, in both suites.
        found = self.mod.find_modules("FOO-BAR", [self.root / "proj", self.root / "other"])
        names = {(p.name, m) for p, m in found}
        self.assertEqual(
            names, {("proj", "tests.test_a"), ("proj", "tests.test_b"), ("other", "tests.test_r")}
        )

    def test_TEST_FAST_AC01_does_not_match_a_longer_id(self) -> None:
        # TEST-FAST-AC01: another spec whose ID ends the same way is not this spec.
        found = self.mod.find_modules("BAR", [self.root / "proj", self.root / "other"])
        self.assertEqual(found, [])

    def test_TEST_FAST_AC01_no_match_exits_2_naming_the_spec(self) -> None:
        # TEST-FAST-AC01: no matching file: exit 2 with a message that names the spec.
        code, out = quiet(self.mod.main, ["NOPE-X"], projects=[self.root / "proj"])
        self.assertEqual(code, 2)
        self.assertIn("NOPE-X", out)

    def test_TEST_FAST_AC01_missing_id_exits_2(self) -> None:
        # TEST-FAST-AC01: no spec ID given is a usage error (exit 2).
        code, out = quiet(self.mod.main, [], projects=[self.root / "proj"])
        self.assertEqual(code, 2)
        self.assertIn("SPEC", out)

    def test_TEST_FAST_AC01_runs_only_matching_files_and_passes(self) -> None:
        # TEST-FAST-AC01: the run covers just the matching files (2 of the 3 in proj).
        code, out = quiet(self.mod.main, ["FOO-BAR"], projects=[self.root / "proj"])
        self.assertEqual(code, 0, out)
        self.assertIn("2 modules", out)
        self.assertNotIn("test_c", out)

    def test_TEST_FAST_AC01_failure_exits_non_zero_with_output(self) -> None:
        # TEST-FAST-AC01: a failing matched file fails the run and shows its output.
        code, out = quiet(self.mod.main, ["FOO-BAR"], projects=[self.root / "other"])
        self.assertEqual(code, 1, out)
        self.assertIn("MARKER-FAILURE-TEXT", out)

    def test_TEST_FAST_AC01_repo_default_projects_are_cli_and_review(self) -> None:
        # TEST-FAST-AC01: by default the CLI and review suites are searched.
        self.assertTrue(any(p.name == "cli" for p in self.mod.default_projects()))
        self.assertTrue(any(p.name == "review" for p in self.mod.default_projects()))

    def test_TEST_FAST_AC01_finds_this_spec_in_the_real_suite(self) -> None:
        # TEST-FAST-AC01: the real CLI suite has a file naming TEST-FAST.
        found = self.mod.find_modules("TEST-FAST", self.mod.default_projects())
        self.assertIn("tests.test_test_fast", [m for _, m in found])


class ParallelRunnerTest(unittest.TestCase):
    """TEST-FAST-AC02: test files run in parallel worker processes, strictly."""

    def setUp(self) -> None:
        self.mod = load("par_tests")
        # SLOW-TESTS Constraints: a test that starts par_tests.py clears `CI`
        # itself, so it gives the same result locally and in CI.
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CI", None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_TEST_FAST_AC02_discovers_one_module_per_test_file(self) -> None:
        # TEST-FAST-AC02: one worker module per test*.py file; helpers are not run.
        project = make_project(self.root, {"test_a.py": PASSING, "test_b.py": PASSING})
        (project / "tests" / "support.py").write_text("X = 1\n", encoding="utf-8")
        self.assertEqual(sorted(self.mod.discover(project)), ["tests.test_a", "tests.test_b"])

    def test_TEST_FAST_AC02_largest_files_start_first(self) -> None:
        # TEST-FAST-AC02: the biggest file is queued first so the last worker ends early.
        project = make_project(self.root, {"test_small.py": PASSING, "test_big.py": PASSING * 5})
        self.assertEqual(self.mod.discover(project)[0], "tests.test_big")

    def test_TEST_FAST_AC02_default_jobs_is_the_cpu_count(self) -> None:
        # TEST-FAST-AC02: one worker per CPU.
        self.assertEqual(self.mod.default_jobs(), os.cpu_count() or 1)
        with mock.patch("os.cpu_count", return_value=None):
            self.assertEqual(self.mod.default_jobs(), 1)

    def test_TEST_FAST_AC02_worker_uses_the_strict_settings(self) -> None:
        # TEST-FAST-AC02: workers run strict_tests.py with -X dev and ResourceWarning fatal.
        cmd = " ".join(self.mod.worker_command("tests.test_a", coverage=False))
        self.assertIn("strict_tests.py", cmd)
        for flag in STRICT_FLAGS:
            self.assertIn(flag, cmd)
        self.assertLess(cmd.index("-X dev"), cmd.index("strict_tests.py"))
        self.assertNotIn("coverage", cmd)

    def test_TEST_FAST_AC02_coverage_workers_write_parallel_data(self) -> None:
        # TEST-FAST-AC02: with --coverage each worker runs under `coverage run --parallel-mode`.
        cmd = " ".join(self.mod.worker_command("tests.test_a", coverage=True))
        self.assertIn("-m coverage run --parallel-mode", cmd)
        self.assertLess(cmd.index("coverage run"), cmd.index("strict_tests.py"))

    def test_TEST_FAST_AC02_failing_module_fails_the_run_and_shows_output(self) -> None:
        # TEST-FAST-AC02: one failing file fails the run; only its output is shown.
        project = make_project(self.root, {"test_ok.py": PASSING, "test_bad.py": FAILING})
        code, out = quiet(self.mod.run_all, [project], jobs=2, coverage=False)
        self.assertEqual(code, 1, out)
        self.assertIn("MARKER-FAILURE-TEXT", out)
        self.assertIn("tests.test_bad", out)
        self.assertIn("1 of 2 modules failed", out)

    def test_TEST_FAST_AC02_passing_run_exits_zero_with_a_summary(self) -> None:
        # TEST-FAST-AC02: all files pass: exit 0 and a one-line summary with the test count.
        project = make_project(self.root, {"test_a.py": PASSING, "test_b.py": PASSING})
        code, out = quiet(self.mod.run_all, [project], jobs=2, coverage=False)
        self.assertEqual(code, 0, out)
        self.assertIn("2 modules", out)
        self.assertIn("2 tests", out)
        self.assertNotIn("MARKER", out)

    def test_TEST_FAST_AC02_a_leak_fails_its_module(self) -> None:
        # TEST-FAST-AC02: the strict settings still catch a leaked file inside a worker.
        project = make_project(self.root, {"test_leak.py": LEAKING})
        code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        self.assertEqual(code, 1, out)
        self.assertIn("resource left open", out)

    def test_TEST_FAST_AC02_modules_run_at_the_same_time(self) -> None:
        # TEST-FAST-AC02: each module waits for the other's file, so both must run together.
        project = make_project(
            self.root,
            {
                "test_x.py": RENDEZVOUS.format(mine="x", other="y"),
                "test_y.py": RENDEZVOUS.format(mine="y", other="x"),
            },
        )
        code, out = quiet(self.mod.run_all, [project], jobs=2, coverage=False)
        self.assertEqual(code, 0, out)

    def test_TEST_FAST_AC02_a_module_with_no_tests_or_a_crash_fails(self) -> None:
        # TEST-FAST-AC02: an import error in a file is a failure, never silently skipped.
        project = make_project(self.root, {"test_broken.py": "raise RuntimeError('boom')\n"})
        code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        self.assertEqual(code, 1, out)
        self.assertIn("boom", out)

    def test_TEST_FAST_AC02_no_modules_is_an_error(self) -> None:
        # TEST-FAST-AC02: a project with no test files cannot pass by running nothing.
        project = make_project(self.root, {})
        code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        self.assertEqual(code, 1, out)
        self.assertIn("no test files", out)

    def test_TEST_FAST_AC02_main_parses_options(self) -> None:
        # TEST-FAST-AC02: `par_tests.py [--coverage] [--jobs N] PROJECT...`.
        project = make_project(self.root, {"test_a.py": PASSING})
        with mock.patch.object(self.mod, "run_all", return_value=0) as run:
            self.assertEqual(self.mod.main(["--jobs", "3", "--coverage", str(project)]), 0)
        run.assert_called_once_with(
            [project.resolve()], jobs=3, coverage=True, note=None, shard=None
        )
        # In CI the default stays one worker per CPU (TEST-WORKERS).
        with (
            mock.patch.dict(os.environ, {"CI": "1", "SPECONE_TEST_JOBS": ""}),
            mock.patch.object(self.mod, "run_all", return_value=0) as run,
        ):
            self.mod.main([])
        run.assert_called_once_with(
            [Path.cwd()], jobs=self.mod.default_jobs(), coverage=False, note=None, shard=None
        )

    def test_TEST_FAST_AC02_runs_in_a_thread_safe_order(self) -> None:
        # TEST-FAST-AC02: results print once per module even when workers end out of order.
        project = make_project(self.root, {f"test_{n}.py": PASSING for n in "abcd"})
        seen: list[str] = []
        lock = threading.Lock()
        real = self.mod.run_module

        def spy(*args: object, **kwargs: object) -> object:
            with lock:
                seen.append(str(args[1]))
            return real(*args, **kwargs)

        with mock.patch.object(self.mod, "run_module", spy):
            code, _ = quiet(self.mod.run_all, [project], jobs=4, coverage=False)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(seen), [f"tests.test_{n}" for n in "abcd"])


class MakefileTest(unittest.TestCase):
    """TEST-FAST-AC01 and AC02: the Makefile wires the scripts in."""

    def test_TEST_FAST_AC01_make_test_spec_target_runs_the_script(self) -> None:
        # TEST-FAST-AC01: `make test-spec SPEC=<ID>` calls scripts/test_spec.py with the ID.
        recipe = " ".join(make_recipe("test-spec"))
        self.assertIn("scripts/test_spec.py", recipe)
        self.assertIn("$(SPEC)", recipe)
        self.assertIn("test-spec", MAKEFILE.read_text(encoding="utf-8").split(".PHONY:")[1][:300])

    def test_TEST_FAST_AC01_make_test_spec_without_spec_exits_2(self) -> None:
        # TEST-FAST-AC01: `make test-spec` with no SPEC fails with exit 2, running nothing.
        result = subprocess.run(
            ["make", "-s", "test-spec"], cwd=REPO, capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("SPEC", result.stdout + result.stderr)

    def test_TEST_FAST_AC01_make_test_spec_unknown_spec_exits_2(self) -> None:
        # TEST-FAST-AC01: a spec no test names exits 2 through make, naming the spec.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("COVERAGE", "MAKE"))}
        result = subprocess.run(
            ["make", "-s", "test-spec", "SPEC=TEST-HYGIENE-AC03-NOPE"],
            cwd=REPO,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("TEST-HYGIENE-AC03-NOPE", result.stdout + result.stderr)

    def test_TEST_FAST_AC02_make_test_uses_the_parallel_runner(self) -> None:
        # TEST-FAST-AC02: `make test` runs both suites through scripts/par_tests.py.
        recipe = " ".join(make_recipe("test"))
        self.assertIn("scripts/par_tests.py", recipe)
        self.assertIn("$(CLI)", recipe)
        self.assertIn("$(REVIEW)", recipe)

    def test_TEST_FAST_AC02_coverage_runs_both_suites_in_parallel_with_combine(self) -> None:
        # TEST-FAST-AC02: coverage uses the runner with --coverage and still combines
        # (one shell command since PARALLEL-CHECK, so split it into its commands).
        text = " ".join(line.rstrip("\\") for line in make_recipe("coverage"))
        lines = re.split(r"&&|;", text)
        runs = [line for line in lines if "par_tests.py" in line]
        self.assertEqual(len(runs), 2, "one parallel coverage run per suite")
        for line in runs:
            self.assertIn("--coverage", line)
        self.assertTrue(any("coverage combine" in line for line in lines))

    def test_TEST_FAST_AC02_check_runs_lint_typecheck_and_tests_together(self) -> None:
        # TEST-FAST-AC02: `make check` starts lint, typecheck and coverage as background jobs.
        recipe = "\n".join(make_recipe("check"))
        for target in ("lint", "typecheck", "coverage"):
            self.assertIn(f"$(MAKE) --no-print-directory {target}", recipe)
        self.assertGreaterEqual(recipe.count("&"), 3)
        self.assertIn("wait", recipe)
        self.assertIn("exit", recipe)


if __name__ == "__main__":
    unittest.main()
