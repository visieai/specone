"""Two `make check` runs in one folder both pass (spec: PARALLEL-CHECK).

AC01: `make coverage` calls `scripts/coverage_run.py`, which keeps all coverage
data of one run in its own temporary folder under the system temp folder.
AC02: two runs at once on one project both pass with the right total, and
ignore stray `.coverage*` files in the project.
AC03: the folder is deleted on every exit (pass, test failure, combine
failure, floor miss, TERM); the status is that of the first failing step.

Fixture runs start the script as a child process with TMPDIR pointing at a
test-owned folder, so "the folder is gone" means that folder is empty after.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.test_test_fast import load
from tests.test_test_hygiene import REPO, make_recipe

SCRIPT = REPO / "scripts/coverage_run.py"
HAS_COVERAGE = importlib.util.find_spec("coverage") is not None
PYPROJECT = """\
[tool.coverage.run]
branch = true
source = ["src"]
patch = ["subprocess"]

[tool.coverage.report]
fail_under = 90
show_missing = true
"""
# 24 statements and 2 branches; `pick(False)` never runs `return 0`: 24 of 26 = 92.3%,
# which coverage shows as 92% in its TOTAL line.
SPLIT = (
    "def pick(flag):\n    if flag:\n        return 0\n"
    + "".join(f"    v{i} = {i}\n" for i in range(20))
    + "    return 19\n"
)
EXPECTED_TOTAL = "92%"
SLEEPY_TEST = """\
import time
import unittest

import split


class T(unittest.TestCase):
    def test_pick(self):
        time.sleep(1)
        self.assertEqual(split.pick(False), 19)
"""
# Records the COVERAGE_FILE a test sees, then runs `child_only` in a child process.
CHILD_TEST = """\
import os
import subprocess
import sys
import unittest
from pathlib import Path


class T(unittest.TestCase):
    def test_child(self):
        Path(os.environ["PC_MARKER"]).write_text(os.environ.get("COVERAGE_FILE", ""))
        result = subprocess.run(
            [sys.executable, "-c", "import child_only; child_only.go()"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
"""
CHILD_ONLY = "def go():\n    return 1\n\n\nVALUE = go()\n"
FAILING_TEST = """\
import unittest


class T(unittest.TestCase):
    def test_bad(self):
        self.fail("PC-FAILURE")
"""
# Exits before coverage saves its data: the run passes, `coverage combine` has no data.
NO_DATA_TEST = """\
import os
import unittest


class T(unittest.TestCase):
    def test_gone(self):
        os._exit(0)
"""
# Writes a marker, so a test can tell whether this part ran at all.
MARKER_TEST = """\
import os
import unittest
from pathlib import Path

import split


class T(unittest.TestCase):
    def test_mark(self):
        Path(os.environ["PC_MARKER"]).write_text("ran")
        self.assertEqual(split.pick(False), 19)
"""
LONG_TEST = """\
import os
import time
import unittest
from pathlib import Path


class T(unittest.TestCase):
    def test_wait(self):
        Path(os.environ["PC_MARKER"]).write_text("started")
        time.sleep(60)
"""


def make_fixture(root: Path, name: str, src: dict[str, str], tests: dict[str, str]) -> Path:
    """Writes a project folder with pyproject.toml, src/ and tests/; returns it."""
    project = root / name
    (project / "src").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (project / "tests/__init__.py").write_text("", encoding="utf-8")
    for file, text in src.items():
        (project / "src" / file).write_text(text, encoding="utf-8")
    for file, text in tests.items():
        (project / "tests" / file).write_text(text, encoding="utf-8")
    return project


def snapshot(folder: Path) -> dict[str, bytes]:
    """Returns every file under `folder` as relative path -> bytes."""
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def total(output: str) -> str | None:
    """Returns the percent on the last TOTAL line of a coverage report, or None."""
    found = re.findall(r"^TOTAL\s.*?(\d+(?:\.\d+)?%)\s*$", output, re.M)
    return found[-1] if found else None


@unittest.skipUnless(HAS_COVERAGE, "coverage is not installed for this interpreter")
class FixtureRunCase(unittest.TestCase):
    """Runs scripts/coverage_run.py on fixture projects with a private temp folder."""

    def setUp(self) -> None:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.temp = self.root / "systemp"
        self.temp.mkdir()
        self.marker = self.root / "marker.txt"

    def env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["TMPDIR"] = str(self.temp)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PC_MARKER"] = str(self.marker)
        return env

    def start(self, *parts: str) -> subprocess.Popen[str]:
        return subprocess.Popen(
            [sys.executable, str(SCRIPT), *parts],
            cwd=self.root,
            env=self.env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def run_script(self, *parts: str) -> tuple[int, str]:
        with self.start(*parts) as proc:
            out, _ = proc.communicate(timeout=300)
        return proc.returncode, out

    def assert_temp_empty(self, out: str) -> None:
        left = sorted(p.name for p in self.temp.iterdir())
        self.assertEqual(left, [], f"the run left its temporary folder behind:\n{out}")


class ScriptWiringTest(unittest.TestCase):
    """PARALLEL-CHECK-AC01: `make coverage` is one script with its own data folder."""

    def test_PARALLEL_CHECK_AC01_makefile_coverage_calls_the_script(self) -> None:
        # PARALLEL-CHECK-AC01: the target calls scripts/coverage_run.py and holds no recipe.
        recipe = " ".join(make_recipe("coverage"))
        self.assertIn("scripts/coverage_run.py", recipe)
        for gone in ("coverage erase", "coverage combine", "coverage report", ".coverage"):
            with self.subTest(text=gone):
                self.assertNotIn(gone, recipe, "the Makefile still holds part of the recipe")

    def test_PARALLEL_CHECK_AC01_default_parts_are_cli_with_guard_floor_and_review(self) -> None:
        # PARALLEL-CHECK-AC01: the CLI part (with the guard.py floor) and the review part.
        mod = load("coverage_run")
        parts = mod.default_parts()
        self.assertEqual([p.name for p in parts], ["cli", "review"])
        self.assertEqual(parts[0].path, (REPO / "plugin/cli").resolve())
        self.assertEqual(parts[1].path, (REPO / "review").resolve())
        self.assertEqual(tuple(parts[0].floors), ("*/guard.py",))
        self.assertEqual(tuple(parts[1].floors), ())

    def test_PARALLEL_CHECK_AC01_every_step_uses_the_run_folder(self) -> None:
        # PARALLEL-CHECK-AC01: erase, run, combine and every report use <folder>/<part>/.coverage.
        mod = load("coverage_run")
        folder = Path(tempfile.gettempdir()) / "pc-example"
        for part in mod.default_parts():
            with self.subTest(part=part.name):
                steps = mod.steps(part, folder)
                data = str(folder / part.name / ".coverage")
                self.assertTrue(steps)
                for step in steps:
                    self.assertEqual(dict(step.env)["COVERAGE_FILE"], data, step.argv)
                    self.assertNotIn(str(part.path / ".coverage"), " ".join(step.argv))

    def test_PARALLEL_CHECK_AC01_main_fails_before_tests_when_no_temp_folder(self) -> None:
        # PARALLEL-CHECK-AC01 (Constraint): no temp folder -> non-zero, no step runs, error printed.
        mod = load("coverage_run")
        out = io.StringIO()
        with (
            mock.patch.object(mod.tempfile, "mkdtemp", side_effect=OSError("disk full")),
            mock.patch.object(mod.subprocess, "Popen") as popen,
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            code = mod.main([])
        self.assertNotEqual(code, 0)
        popen.assert_not_called()
        self.assertIn("disk full", out.getvalue())


class OwnFolderTest(FixtureRunCase):
    """PARALLEL-CHECK-AC01: data goes to one temp folder per run, floors still fail."""

    def test_PARALLEL_CHECK_AC01_child_process_data_stays_in_the_run_folder(self) -> None:
        # PARALLEL-CHECK-AC01: COVERAGE_FILE is <temp>/<run folder>/cli/.coverage; a child
        # process started by a test is measured there, and nothing lands in the project.
        project = make_fixture(
            self.root, "cli", {"child_only.py": CHILD_ONLY}, {"test_c.py": CHILD_TEST}
        )
        before = snapshot(project)
        code, out = self.run_script(str(project))
        self.assertEqual(code, 0, out)
        seen = Path(self.marker.read_text(encoding="utf-8"))
        self.assertEqual(seen.name, ".coverage")
        self.assertEqual(seen.parent.name, "cli")
        self.assertEqual(seen.parent.parent.parent.resolve(), self.temp.resolve(), seen)
        self.assertEqual(snapshot(project), before, "the run wrote into the project folder")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC01_two_runs_use_two_folders(self) -> None:
        # PARALLEL-CHECK-AC01: one new temporary folder per run.
        project = make_fixture(
            self.root, "cli", {"child_only.py": CHILD_ONLY}, {"test_c.py": CHILD_TEST}
        )
        seen = []
        for _ in range(2):
            code, out = self.run_script(str(project))
            self.assertEqual(code, 0, out)
            seen.append(self.marker.read_text(encoding="utf-8"))
        self.assertNotEqual(seen[0], seen[1])

    def test_PARALLEL_CHECK_AC01_overall_floor_miss_fails(self) -> None:
        # PARALLEL-CHECK-AC01: a fixture below the 90% floor exits non-zero, as before.
        low = "def unused(x):\n    if x:\n        return 1\n    return 2\n"
        project = make_fixture(
            self.root, "cli", {"split.py": SPLIT, "low.py": low}, {"test_s.py": SLEEPY_TEST}
        )
        code, out = self.run_script(str(project))
        self.assertNotEqual(code, 0, out)

    def test_PARALLEL_CHECK_AC01_guard_floor_miss_fails(self) -> None:
        # PARALLEL-CHECK-AC01: overall >= 90% but guard.py < 90% exits non-zero with the floor.
        big = "".join(f"V{i} = {i}\n" for i in range(200))
        guard = (
            "def check(x):\n    if x:\n        a = 1\n        b = 2\n"
            "        return a + b\n    return 0\n"
        )
        test = (
            "import unittest\n\nimport big\nimport guard\n\n\n"
            "class T(unittest.TestCase):\n    def test_g(self):\n"
            "        self.assertEqual(guard.check(False), 0)\n"
        )
        project = make_fixture(
            self.root, "cli", {"big.py": big, "guard.py": guard}, {"test_g.py": test}
        )
        code, out = self.run_script(str(project))
        self.assertEqual(code, 0, f"without the guard floor the fixture must pass:\n{out}")
        code, out = self.run_script(f"{project}=*/guard.py")
        self.assertNotEqual(code, 0, out)
        self.assert_temp_empty(out)


class TwoRunsTest(FixtureRunCase):
    """PARALLEL-CHECK-AC02: two runs at once on one project both pass."""

    def test_PARALLEL_CHECK_AC02_two_runs_at_once_both_report_the_total(self) -> None:
        # PARALLEL-CHECK-AC02: both exit 0 with exactly 92%; stray files untouched; no new files.
        project = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_s.py": SLEEPY_TEST})
        (project / ".coverage").write_bytes(b"stray data, not sqlite")
        (project / ".coverage.stray.1.1").write_bytes(b"stray parallel data")
        before = snapshot(project)
        first_at = time.monotonic()
        with self.start(str(project)) as one:
            second_at = time.monotonic()
            with self.start(str(project)) as two:
                out_two, _ = two.communicate(timeout=300)
            out_one, _ = one.communicate(timeout=300)
        self.assertLess(second_at - first_at, 0.2, "the two runs did not start together")
        for proc, out in ((one, out_one), (two, out_two)):
            with self.subTest(pid=proc.pid):
                self.assertEqual(proc.returncode, 0, out)
                self.assertEqual(total(out), EXPECTED_TOTAL, out)
        self.assertEqual(snapshot(project), before, "stray files changed or new files appeared")
        self.assert_temp_empty(out_one + out_two)


class CleanUpTest(FixtureRunCase):
    """PARALLEL-CHECK-AC03: the folder is removed on every exit."""

    def test_PARALLEL_CHECK_AC03_passing_run_removes_the_folder(self) -> None:
        # PARALLEL-CHECK-AC03: pass -> exit 0 and no folder left.
        project = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_s.py": SLEEPY_TEST})
        code, out = self.run_script(str(project))
        self.assertEqual(code, 0, out)
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_test_failure_skips_later_parts(self) -> None:
        # PARALLEL-CHECK-AC03: a CLI test failure exits 1, skips the review part, cleans up.
        cli = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_f.py": FAILING_TEST})
        review = make_fixture(self.root, "review", {"split.py": SPLIT}, {"test_m.py": MARKER_TEST})
        code, out = self.run_script(str(cli), str(review))
        self.assertEqual(code, 1, out)
        self.assertFalse(self.marker.exists(), "the review part ran after a CLI test failure")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_combine_failure_stops_the_run(self) -> None:
        # PARALLEL-CHECK-AC03: `coverage combine` with no data fails; its status is the
        # run's status, nothing later runs, the folder is removed.
        cli = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_n.py": NO_DATA_TEST})
        review = make_fixture(self.root, "review", {"split.py": SPLIT}, {"test_m.py": MARKER_TEST})
        code, out = self.run_script(str(cli), str(review))
        self.assertEqual(code, 1, out)
        self.assertIsNone(total(out), "a report ran after the combine failure")
        self.assertFalse(self.marker.exists(), "the review part ran after a combine failure")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_floor_miss_keeps_the_report_status(self) -> None:
        # PARALLEL-CHECK-AC03: a floor miss exits with coverage report's status (2), folder gone.
        low = "def unused(x):\n    if x:\n        return 1\n    return 2\n"
        project = make_fixture(
            self.root, "cli", {"split.py": SPLIT, "low.py": low}, {"test_s.py": SLEEPY_TEST}
        )
        code, out = self.run_script(str(project))
        self.assertEqual(code, 2, out)
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_term_removes_the_folder(self) -> None:
        # PARALLEL-CHECK-AC03: TERM during the test run -> non-zero exit, folder deleted.
        project = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_l.py": LONG_TEST})
        with self.start(str(project)) as proc:
            end = time.monotonic() + 60
            while not self.marker.exists() and time.monotonic() < end and proc.poll() is None:
                time.sleep(0.05)
            self.assertTrue(self.marker.exists(), "the fixture test never started")
            self.assertTrue(any(self.temp.iterdir()), "no temporary folder while running")
            proc.send_signal(signal.SIGTERM)
            out, _ = proc.communicate(timeout=30)
        self.assertNotEqual(proc.returncode, 0, out)
        self.assert_temp_empty(out)


class SignalWindowTest(unittest.TestCase):
    """PARALLEL-CHECK-AC03: INT/TERM never leave the folder, and clean-up errors are told."""

    def setUp(self) -> None:
        self.mod = load("coverage_run")
        self.base = Path(tempfile.mkdtemp(prefix="pc-window-"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.got: list[int] = []
        old = signal.signal(signal.SIGTERM, lambda signum, _frame: self.got.append(signum))
        self.addCleanup(signal.signal, signal.SIGTERM, old)
        self.real_mkdtemp = tempfile.mkdtemp

    def make_folder(self, **kwargs: str) -> str:
        return self.real_mkdtemp(dir=self.base, **kwargs)

    def test_PARALLEL_CHECK_AC03_term_while_making_the_folder_removes_it(self) -> None:
        # PARALLEL-CHECK-AC03: TERM that comes while the folder is made still stops the run
        # with 128 + TERM and deletes the folder.
        def make_and_term(**kwargs: str) -> str:
            folder = self.make_folder(**kwargs)
            os.kill(os.getpid(), signal.SIGTERM)
            return folder

        err = io.StringIO()
        with (
            mock.patch.object(self.mod.tempfile, "mkdtemp", side_effect=make_and_term),
            mock.patch.object(self.mod, "run", return_value=0),
            contextlib.redirect_stderr(err),
        ):
            code = self.mod.main([])
        self.assertEqual(code, 128 + signal.SIGTERM, err.getvalue())
        self.assertEqual(list(self.base.iterdir()), [])
        self.assertEqual(self.got, [])

    def test_PARALLEL_CHECK_AC03_term_cannot_stop_the_clean_up(self) -> None:
        # PARALLEL-CHECK-AC03: INT and TERM are held back while the folder is deleted.
        held: list[set[int]] = []
        real_rmtree = self.mod.shutil.rmtree

        def rmtree(path: str, *args: object, **kwargs: object) -> None:
            held.append(set(signal.pthread_sigmask(signal.SIG_BLOCK, [])))
            real_rmtree(path, *args, **kwargs)

        with (
            mock.patch.object(self.mod.tempfile, "mkdtemp", side_effect=self.make_folder),
            mock.patch.object(self.mod, "run", return_value=0),
            mock.patch.object(self.mod.shutil, "rmtree", side_effect=rmtree),
        ):
            code = self.mod.main([])
        self.assertEqual(code, 0)
        self.assertEqual(len(held), 1)
        self.assertLessEqual({signal.SIGINT, signal.SIGTERM}, held[0])
        self.assertEqual(list(self.base.iterdir()), [])
        self.assertNotIn(signal.SIGTERM, signal.pthread_sigmask(signal.SIG_BLOCK, []))

    def test_PARALLEL_CHECK_AC03_failed_clean_up_is_reported(self) -> None:
        # PARALLEL-CHECK-AC03 (convention: never swallow an error): a folder that cannot be
        # deleted is named on stderr with the error.
        err = io.StringIO()
        with (
            mock.patch.object(self.mod.tempfile, "mkdtemp", side_effect=self.make_folder),
            mock.patch.object(self.mod, "run", return_value=0),
            mock.patch.object(self.mod.shutil, "rmtree", side_effect=OSError("folder busy")),
            contextlib.redirect_stderr(err),
        ):
            self.mod.main([])
        self.assertIn("folder busy", err.getvalue())
        self.assertIn(str(self.base), err.getvalue())


if __name__ == "__main__":
    unittest.main()
