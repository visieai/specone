"""Two `make check` runs in one folder both pass (spec: PARALLEL-CHECK).

AC01: the Makefile `coverage` recipe keeps all coverage data of one run in its
own `mktemp -d` folder under the system temp folder; floors still fail.
AC02: two runs at once on one project both pass with the right total, and
ignore stray `.coverage*` files in the project.
AC03: the `trap` deletes the folder on every exit (pass, test failure,
combine failure, floor miss, TERM to the process group); the status is that
of the first failing step.

Every fixture run is the real Makefile recipe: `make -C <repo> coverage` with
the fixture folders given as the `CLI` and `REVIEW` make variables and `BIN`
pointing at small wrappers for this interpreter. TMPDIR points at a
test-owned folder, so "the folder is gone" means that folder is empty after.
make reports a failed recipe as `Error N`, N being the recipe's exit status.
"""

from __future__ import annotations

import importlib.util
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

from tests.test_test_hygiene import REPO, make_recipe

HAS_COVERAGE = importlib.util.find_spec("coverage") is not None
HAS_MAKE = shutil.which("make") is not None and os.name != "nt"
PYPROJECT = """\
[tool.coverage.run]
branch = true
source = ["src"]
patch = ["subprocess"]

[tool.coverage.report]
fail_under = 90
show_missing = true
"""
# The CLI part always runs the guard.py floor, so every fixture has a guard.py
# that tests/__init__.py imports (fully covered) unless a test brings its own.
GUARD = "VALUE = 1\n"
TESTS_INIT = "import guard  # noqa: F401\n"
# 24 statements and 2 branches; `pick(False)` never runs `return 0`. With the
# one-line guard.py: 25 of 27 = 92.6%, which coverage shows as 93% in TOTAL.
SPLIT = (
    "def pick(flag):\n    if flag:\n        return 0\n"
    + "".join(f"    v{i} = {i}\n" for i in range(20))
    + "    return 19\n"
)
EXPECTED_TOTAL = "93%"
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
LOW = "def unused(x):\n    if x:\n        return 1\n    return 2\n"


def make_fixture(root: Path, name: str, src: dict[str, str], tests: dict[str, str]) -> Path:
    """Writes a project folder with pyproject.toml, src/ and tests/; returns it."""
    project = root / name
    (project / "src").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (project / "tests/__init__.py").write_text(TESTS_INIT, encoding="utf-8")
    for file, text in {"guard.py": GUARD, **src}.items():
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


def totals(output: str) -> list[str]:
    """Returns the percent of every TOTAL line of the coverage reports, in order."""
    return re.findall(r"^TOTAL\s.*?(\d+(?:\.\d+)?%)\s*$", output, re.M)


def recipe_status(output: str) -> int | None:
    """Returns the recipe's exit status as make reports it (`Error N`), or None."""
    found = re.findall(r"\[[^\]]*coverage\] Error (\d+)", output)
    return int(found[-1]) if found else None


@unittest.skipUnless(HAS_MAKE, "make is not available (macOS and Linux only)")
@unittest.skipUnless(HAS_COVERAGE, "coverage is not installed for this interpreter")
class FixtureRunCase(unittest.TestCase):
    """Runs the real Makefile `coverage` recipe on fixture projects with a private temp folder."""

    def setUp(self) -> None:
        # The fixture paths reach the recipe as make variables, so it must use them.
        recipe = " ".join(make_recipe("coverage"))
        for name in ("$(CLI)", "$(REVIEW)"):
            self.assertIn(name, recipe, f"the coverage recipe does not use {name}")
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.temp = self.root / "systemp"
        self.temp.mkdir()
        self.marker = self.root / "marker.txt"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, extra in (("python", ""), ("coverage", " -m coverage")):
            wrapper = self.bin / name
            wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}"{extra} "$@"\n', "utf-8")
            wrapper.chmod(0o755)

    def env(self, temp: Path | None = None) -> dict[str, str]:
        """The run's environment: no outer make or coverage settings, a private TMPDIR."""
        drop = ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES")
        env = {
            k: v for k, v in os.environ.items() if k not in drop and not k.startswith("COVERAGE_")
        }
        env["TMPDIR"] = str(temp or self.temp)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PC_MARKER"] = str(self.marker)
        return env

    def start(self, cli: Path, review: Path, temp: Path | None = None) -> subprocess.Popen[str]:
        """Starts `make coverage` on the two fixture folders in its own process group."""
        argv = [
            "make",
            "-C",
            str(REPO),
            "--no-print-directory",
            "coverage",
            f"CLI={cli}",
            f"REVIEW={review}",
            f"BIN={self.bin}/",
        ]
        return subprocess.Popen(
            argv,
            cwd=self.root,
            env=self.env(temp),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )

    def run_make(self, cli: Path, review: Path, temp: Path | None = None) -> tuple[int, str]:
        with self.start(cli, review, temp) as proc:
            out, _ = proc.communicate(timeout=300)
        return proc.returncode, out

    def review_fixture(self) -> Path:
        """A passing review part that writes the marker when it runs."""
        return make_fixture(self.root, "review", {"split.py": SPLIT}, {"test_m.py": MARKER_TEST})

    def assert_temp_empty(self, out: str) -> None:
        left = sorted(p.name for p in self.temp.iterdir())
        self.assertEqual(left, [], f"the run left its temporary folder behind:\n{out}")


class OwnFolderTest(FixtureRunCase):
    """PARALLEL-CHECK-AC01: data goes to one temp folder per run, floors still fail."""

    def test_PARALLEL_CHECK_AC01_child_process_data_stays_in_the_run_folder(self) -> None:
        # PARALLEL-CHECK-AC01: COVERAGE_FILE is <temp>/<run folder>/cli/.coverage; a child
        # process started by a test is measured there, and nothing lands in the project.
        cli = make_fixture(
            self.root, "cli", {"child_only.py": CHILD_ONLY}, {"test_c.py": CHILD_TEST}
        )
        review = make_fixture(self.root, "review", {"split.py": SPLIT}, {"test_s.py": SLEEPY_TEST})
        before = (snapshot(cli), snapshot(review))
        code, out = self.run_make(cli, review)
        self.assertEqual(code, 0, out)
        seen = Path(self.marker.read_text(encoding="utf-8"))
        self.assertEqual(seen.name, ".coverage")
        self.assertEqual(seen.parent.name, "cli")
        self.assertEqual(seen.parent.parent.parent.resolve(), self.temp.resolve(), seen)
        # child_only.py runs only in the child process; 100% means it was measured.
        self.assertRegex(out, r"(?m)^src/child_only\.py\s.*\s100%")
        self.assertEqual((snapshot(cli), snapshot(review)), before, "the run wrote into a project")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC01_two_runs_use_two_folders(self) -> None:
        # PARALLEL-CHECK-AC01: one new temporary folder per run.
        cli = make_fixture(
            self.root, "cli", {"child_only.py": CHILD_ONLY}, {"test_c.py": CHILD_TEST}
        )
        review = make_fixture(self.root, "review", {"split.py": SPLIT}, {"test_s.py": SLEEPY_TEST})
        seen = []
        for _ in range(2):
            code, out = self.run_make(cli, review)
            self.assertEqual(code, 0, out)
            seen.append(self.marker.read_text(encoding="utf-8"))
        self.assertNotEqual(seen[0], seen[1])

    def test_PARALLEL_CHECK_AC01_overall_floor_miss_fails(self) -> None:
        # PARALLEL-CHECK-AC01: a fixture below the 90% floor exits non-zero, as before.
        cli = make_fixture(
            self.root, "cli", {"split.py": SPLIT, "low.py": LOW}, {"test_s.py": SLEEPY_TEST}
        )
        code, out = self.run_make(cli, self.review_fixture())
        self.assertNotEqual(code, 0, out)
        self.assertFalse(self.marker.exists(), "the review part ran after a floor miss")

    def test_PARALLEL_CHECK_AC01_guard_floor_miss_fails(self) -> None:
        # PARALLEL-CHECK-AC01: overall >= 90% but guard.py < 90% exits non-zero (GUARD-COVERAGE).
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
        cli = make_fixture(
            self.root, "cli", {"big.py": big, "guard.py": guard}, {"test_g.py": test}
        )
        code, out = self.run_make(cli, self.review_fixture())
        self.assertNotEqual(code, 0, out)
        self.assertEqual(recipe_status(out), 2, out)
        overall = totals(out)
        self.assertTrue(overall, out)
        self.assertGreaterEqual(float(overall[0].rstrip("%")), 90, "the overall floor passed")
        self.assertFalse(self.marker.exists(), "the review part ran after the guard floor miss")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC01_no_temp_folder_fails_before_any_test(self) -> None:
        # PARALLEL-CHECK-AC01 (Constraint): no temp folder -> non-zero, no test runs, error shown.
        cli = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_m.py": MARKER_TEST})
        code, out = self.run_make(cli, cli, temp=self.root / "missing")
        self.assertNotEqual(code, 0, out)
        self.assertFalse(self.marker.exists(), "a test ran without a temporary folder")
        self.assertIn("mktemp", out)


class TwoRunsTest(FixtureRunCase):
    """PARALLEL-CHECK-AC02: two runs at once on one project both pass."""

    def test_PARALLEL_CHECK_AC02_two_runs_at_once_both_report_the_total(self) -> None:
        # PARALLEL-CHECK-AC02: both exit 0 with exactly 93% for each part (the guard
        # floor report shows 100%); stray files untouched; no new files in the project.
        project = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_s.py": SLEEPY_TEST})
        (project / ".coverage").write_bytes(b"stray data, not sqlite")
        (project / ".coverage.stray.1.1").write_bytes(b"stray parallel data")
        before = snapshot(project)
        first_at = time.monotonic()
        with self.start(project, project) as one:
            second_at = time.monotonic()
            with self.start(project, project) as two:
                out_two, _ = two.communicate(timeout=300)
            out_one, _ = one.communicate(timeout=300)
        self.assertLess(second_at - first_at, 0.2, "the two runs did not start together")
        for proc, out in ((one, out_one), (two, out_two)):
            with self.subTest(pid=proc.pid):
                self.assertEqual(proc.returncode, 0, out)
                self.assertEqual(totals(out), [EXPECTED_TOTAL, "100%", EXPECTED_TOTAL], out)
        self.assertEqual(snapshot(project), before, "stray files changed or new files appeared")
        self.assert_temp_empty(out_one + out_two)


class CleanUpTest(FixtureRunCase):
    """PARALLEL-CHECK-AC03: the folder is removed on every exit."""

    def test_PARALLEL_CHECK_AC03_passing_run_removes_the_folder(self) -> None:
        # PARALLEL-CHECK-AC03: pass -> exit 0, both parts ran, no folder left.
        cli = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_s.py": SLEEPY_TEST})
        code, out = self.run_make(cli, self.review_fixture())
        self.assertEqual(code, 0, out)
        self.assertTrue(self.marker.exists(), "the review part did not run")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_test_failure_skips_later_parts(self) -> None:
        # PARALLEL-CHECK-AC03: a CLI test failure gives status 1, skips the review part,
        # and the folder is removed.
        cli = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_f.py": FAILING_TEST})
        code, out = self.run_make(cli, self.review_fixture())
        self.assertNotEqual(code, 0, out)
        self.assertEqual(recipe_status(out), 1, out)
        self.assertEqual(totals(out), [], "a report ran after the test failure")
        self.assertFalse(self.marker.exists(), "the review part ran after a CLI test failure")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_combine_failure_stops_the_run(self) -> None:
        # PARALLEL-CHECK-AC03: `coverage combine` with no data fails; its status is the
        # run's status, nothing later runs, the folder is removed.
        cli = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_n.py": NO_DATA_TEST})
        code, out = self.run_make(cli, self.review_fixture())
        self.assertNotEqual(code, 0, out)
        self.assertEqual(recipe_status(out), 1, out)
        self.assertEqual(totals(out), [], "a report ran after the combine failure")
        self.assertFalse(self.marker.exists(), "the review part ran after a combine failure")
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_floor_miss_keeps_the_report_status(self) -> None:
        # PARALLEL-CHECK-AC03: a floor miss gives coverage report's status (2), folder gone.
        cli = make_fixture(
            self.root, "cli", {"split.py": SPLIT, "low.py": LOW}, {"test_s.py": SLEEPY_TEST}
        )
        code, out = self.run_make(cli, self.review_fixture())
        self.assertNotEqual(code, 0, out)
        self.assertEqual(recipe_status(out), 2, out)
        self.assert_temp_empty(out)

    def test_PARALLEL_CHECK_AC03_term_to_the_process_group_removes_the_folder(self) -> None:
        # PARALLEL-CHECK-AC03: TERM to the run's process group during the test run ->
        # non-zero exit, and the folder is deleted once the running step has stopped.
        cli = make_fixture(self.root, "cli", {"split.py": SPLIT}, {"test_l.py": LONG_TEST})
        with self.start(cli, cli) as proc:
            end = time.monotonic() + 60
            while not self.marker.exists() and time.monotonic() < end and proc.poll() is None:
                time.sleep(0.05)
            self.assertTrue(self.marker.exists(), "the fixture test never started")
            self.assertTrue(any(self.temp.iterdir()), "no temporary folder while running")
            os.killpg(proc.pid, signal.SIGTERM)
            out, _ = proc.communicate(timeout=30)
        self.assertNotEqual(proc.returncode, 0, out)
        end = time.monotonic() + 10
        while any(self.temp.iterdir()) and time.monotonic() < end:
            time.sleep(0.05)
        self.assert_temp_empty(out)


if __name__ == "__main__":
    unittest.main()
