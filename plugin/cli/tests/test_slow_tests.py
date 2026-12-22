"""Tests for SLOW-TESTS: the test run names its 10 slowest tests; re-runs are written down.

AC01: strict_tests.py writes each test's wall time to the timing file named by an option.
AC02: par_tests.py prints the 10 slowest tests after the summary when `CI` is set.
AC03: missing or broken timings never hide the result; one temp folder per run.
AC04: CONTRIBUTING.md item 2 holds the re-run rule.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_test_fast import FAILING, LEAKING, PASSING, load, make_project, quiet
from tests.test_test_hygiene import REPO, STRICT_FLAGS, STRICT_RUNNER

LINE = re.compile(r"^(\S+) (\d+(?:\.\d+)?(?:e-?\d+)?)$")
MIXED = """import time
import unittest


class T(unittest.TestCase):
    def setUp(self):
        if self._testMethodName == "test_slow_setup":
            time.sleep(0.3)

    def tearDown(self):
        if self._testMethodName == "test_slow_teardown":
            time.sleep(0.3)

    def test_slow_setup(self):
        pass

    def test_slow_teardown(self):
        pass

    def test_fails(self):
        self.fail("MARKER")

    def test_errors(self):
        raise RuntimeError("boom")

    @unittest.skip("not now")
    def test_skipped(self):
        pass
"""
# test_b reads the timing file while it runs: test_a's line must be there already.
FLUSHED = """import os
import unittest


class T(unittest.TestCase):
    def test_a_first(self):
        pass

    def test_b_sees_the_first_line(self):
        with open(os.environ["SLOW_TESTS_PROBE"], encoding="utf-8") as f:
            self.assertIn("test_a_first ", f.read())
"""
NON_ASCII = (
    "import unittest\n\n\nclass T(unittest.TestCase):\n"
    "    def test_\u00fcber(self):\n        pass\n"
)
# The test starts its own strict_tests.py run; that run gets no timing file.
NESTED = """import os
import subprocess
import sys
import unittest


class T(unittest.TestCase):
    def test_outer(self):
        here = os.path.dirname(os.path.dirname(__file__))
        done = subprocess.run(
            [sys.executable, os.environ["SLOW_TESTS_STRICT"], "tests.inner_ok", "-q"],
            cwd=here, capture_output=True, text=True, check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
"""


def strict(
    project: Path, module: str, *extra: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Runs scripts/strict_tests.py on one module of a scratch project."""
    argv = [sys.executable, *STRICT_FLAGS, str(STRICT_RUNNER), *extra, module, "-q"]
    return subprocess.run(
        argv,
        cwd=project,
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def timings(path: Path) -> dict[str, float]:
    """Reads a timing file into {test id: seconds}, checking every line's form."""
    found = {}
    text = path.read_bytes().decode("utf-8")
    for line in text.splitlines():
        match = LINE.match(line)
        if match is None:
            raise AssertionError(f"bad timing line: {line!r}")
        found[match.group(1)] = float(match.group(2))
    return found


class StrictTimingTest(unittest.TestCase):
    """SLOW-TESTS-AC01: each test's wall time goes to the timing file named by an option."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "timing.txt"

    def test_SLOW_TESTS_AC01_every_outcome_gets_one_line_with_setup_and_teardown(self) -> None:
        # SLOW-TESTS-AC01: pass, fail, error and skip each write `<test id> <seconds>`;
        # the time includes setUp and tearDown.
        project = make_project(self.root, {"test_mixed.py": MIXED})
        done = strict(project, "tests.test_mixed", "--timing-file", str(self.out))
        self.assertEqual(done.returncode, 1, done.stderr)
        found = timings(self.out)
        base = "tests.test_mixed.T."
        names = ["test_slow_setup", "test_slow_teardown", "test_fails", "test_errors"]
        self.assertEqual(set(found), {base + n for n in [*names, "test_skipped"]})
        self.assertGreaterEqual(found[base + "test_slow_setup"], 0.29)
        self.assertGreaterEqual(found[base + "test_slow_teardown"], 0.29)
        self.assertNotRegex(done.stdout + done.stderr, r"tests\.test_mixed\.T\.\w+ \d")

    def test_SLOW_TESTS_AC01_lines_are_flushed_when_each_test_ends(self) -> None:
        # SLOW-TESTS-AC01: a later test already sees the earlier test's line.
        project = make_project(self.root, {"test_flush.py": FLUSHED})
        env = {"SLOW_TESTS_PROBE": str(self.out)}
        done = strict(project, "tests.test_flush", "--timing-file", str(self.out), env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(timings(self.out)), 2)

    def test_SLOW_TESTS_AC01_lines_are_utf8(self) -> None:
        # SLOW-TESTS-AC01: the file is UTF-8, whatever the locale.
        project = make_project(self.root, {"test_name.py": NON_ASCII})
        done = strict(
            project, "tests.test_name", "--timing-file", str(self.out), env={"LC_ALL": "C"}
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("tests.test_name.T.test_\u00fcber", timings(self.out))

    def test_SLOW_TESTS_AC01_lines_are_appended(self) -> None:
        # SLOW-TESTS-AC01: lines are appended, never overwriting what is there.
        self.out.write_text("earlier.test 1.0\n", encoding="utf-8")
        project = make_project(self.root, {"test_ok.py": PASSING})
        strict(project, "tests.test_ok", "--timing-file", str(self.out))
        self.assertEqual(set(timings(self.out)), {"earlier.test", "tests.test_ok.T.test_ok"})

    def test_SLOW_TESTS_AC01_option_form_with_equals_sign(self) -> None:
        # SLOW-TESTS-AC01: `--timing-file=PATH` names the file too.
        project = make_project(self.root, {"test_ok.py": PASSING})
        done = strict(project, "tests.test_ok", f"--timing-file={self.out}")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(set(timings(self.out)), {"tests.test_ok.T.test_ok"})

    def test_SLOW_TESTS_AC01_no_option_writes_nothing(self) -> None:
        # SLOW-TESTS-AC01: run directly, the runner writes no timing anywhere.
        project = make_project(self.root, {"test_ok.py": PASSING})
        before = sorted(p.relative_to(project) for p in project.rglob("*"))
        done = strict(project, "tests.test_ok")
        self.assertEqual(done.returncode, 0, done.stderr)
        after = sorted(
            p.relative_to(project) for p in project.rglob("*") if "__pycache__" not in p.parts
        )
        self.assertEqual(after, before)
        self.assertNotRegex(done.stdout + done.stderr, r"test_ok \d")

    def test_SLOW_TESTS_AC01_never_an_environment_variable(self) -> None:
        # SLOW-TESTS-AC01: a nested strict_tests.py run never writes into the outer file.
        project = make_project(self.root, {"test_nest.py": NESTED, "inner_ok.py": PASSING})
        env = {"SLOW_TESTS_STRICT": str(STRICT_RUNNER)}
        done = strict(project, "tests.test_nest", "--timing-file", str(self.out), env=env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(set(timings(self.out)), {"tests.test_nest.T.test_outer"})

    def test_SLOW_TESTS_AC01_unwritable_file_never_changes_results(self) -> None:
        # SLOW-TESTS-AC01: a file that cannot be opened keeps every result and exit code.
        bad = self.root / "missing-dir" / "timing.txt"
        project = make_project(self.root, {"test_ok.py": PASSING, "test_bad.py": FAILING})
        ok = strict(project, "tests.test_ok", "--timing-file", str(bad))
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("OK", ok.stderr)
        failing = strict(project, "tests.test_bad", "--timing-file", str(bad))
        self.assertEqual(failing.returncode, 1, failing.stderr)
        self.assertIn("MARKER-FAILURE-TEXT", failing.stderr)
        folder = strict(project, "tests.test_ok", "--timing-file", str(self.root))
        self.assertEqual(folder.returncode, 0, folder.stderr)

    def test_SLOW_TESTS_AC01_leak_checks_are_unchanged(self) -> None:
        # SLOW-TESTS-AC01: with a timing file the leaking test still fails, and is timed.
        project = make_project(self.root, {"test_leak.py": LEAKING})
        done = strict(project, "tests.test_leak", "--timing-file", str(self.out))
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("resource left open", done.stderr)
        self.assertEqual(set(timings(self.out)), {"tests.test_leak.T.test_leak"})


def slowest_tail(case: unittest.TestCase, out: str) -> list[str]:
    """Returns the lines from `10 slowest tests:` to the end; the header must appear once."""
    lines = out.rstrip("\n").splitlines()
    heads = [i for i, line in enumerate(lines) if line.startswith("10 slowest tests:")]
    case.assertEqual(len(heads), 1, out)
    return lines[heads[0] :]


def set_ci(case: unittest.TestCase, value: str | None) -> None:
    """Sets (or, with None, removes) the CI variable for one test; par_tests.py reads it."""
    env = mock.patch.dict(os.environ)
    env.start()
    case.addCleanup(env.stop)
    os.environ.pop("CI", None)
    if value is not None:
        os.environ["CI"] = value


def recording_mkdtemp(made: list[Path]) -> object:
    """Returns a tempfile.mkdtemp stand-in that adds every folder it makes to `made`."""
    real = tempfile.mkdtemp

    def spy(*args: object, **kwargs: object) -> str:
        folder = real(*args, **kwargs)  # type: ignore[call-overload]
        made.append(Path(folder))
        return str(folder)

    return spy


def slow_module(times: dict[str, float]) -> str:
    """Builds a test module whose tests sleep the given seconds."""
    lines = ["import time", "import unittest", "", "", "class T(unittest.TestCase):"]
    for name, sec in times.items():
        lines += [f"    def test_{name}(self):", f"        time.sleep({sec})", ""]
    return "\n".join(lines)


class SlowestListTest(unittest.TestCase):
    """SLOW-TESTS-AC02: par_tests.py prints the 10 slowest tests as its last output."""

    def setUp(self) -> None:
        self.mod = load("par_tests")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        set_ci(self, "true")

    def test_SLOW_TESTS_AC02_list_follows_a_failed_run_and_keeps_its_exit_code(self) -> None:
        # SLOW-TESTS-AC02: after failed output and the FAILED summary; failed and
        # skipped tests are listed; the exit code is unchanged.
        project = make_project(self.root, {"test_mixed.py": MIXED, "test_ok.py": PASSING})
        code, out = quiet(self.mod.run_all, [project], jobs=2, coverage=False)
        self.assertEqual(code, 1, out)
        self.assertLess(out.index("FAILED: 1 of 2"), out.index("10 slowest tests:"))
        self.assertLess(out.index("MARKER"), out.index("10 slowest tests:"))
        tail = slowest_tail(self, out)
        self.assertEqual(tail[0], "10 slowest tests:")
        rows = tail[1:]
        self.assertEqual(len(rows), 6, out)
        for row in rows:
            self.assertRegex(row, r"^\d+\.\d\ds proj: tests\.test_\w+\.T\.test_\w+$")
        joined = "\n".join(rows)
        for name in ("test_fails", "test_errors", "test_skipped", "test_ok"):
            self.assertIn(name, joined)
        self.assertIn("test_slow_", rows[0])
        self.assertIn("test_slow_", rows[1])

    def test_SLOW_TESTS_AC02_passing_run_lists_after_ok_and_exits_zero(self) -> None:
        # SLOW-TESTS-AC02: after `OK:`; slowest first; exit 0.
        times = {"a": 0.0, "b": 0.25, "c": 0.1}
        project = make_project(self.root, {"test_s.py": slow_module(times)})
        code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("OK:"), out.index("10 slowest tests:"))
        rows = slowest_tail(self, out)[1:]
        self.assertEqual([r.rsplit(".", 1)[1] for r in rows], ["test_b", "test_c", "test_a"])

    def test_SLOW_TESTS_AC02_top_ten_slowest_first_ties_by_id(self) -> None:
        # SLOW-TESTS-AC02: at most 10 lines, two decimals, ties ordered by test ID.
        folder = self.root / "t"
        folder.mkdir()
        lines = "".join(f"tests.m.T.test_{n:02d} {n / 10}\n" for n in range(12))
        lines += "tests.m.T.test_zz 1.1\ntests.m.T.test_aa 1.1\n"
        (folder / "0.txt").write_text(lines, encoding="utf-8")
        project = self.root / "proj"
        code, out = quiet(self.mod.print_slowest, [(project, "tests.m", folder / "0.txt")])
        self.assertIsNone(code)
        rows = slowest_tail(self, out)[1:]
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0], "1.10s proj: tests.m.T.test_11")
        self.assertEqual(rows[1], "1.10s proj: tests.m.T.test_aa")
        self.assertEqual(rows[2], "1.10s proj: tests.m.T.test_zz")
        self.assertEqual(rows[3], "1.00s proj: tests.m.T.test_10")
        self.assertEqual(rows[-1], "0.40s proj: tests.m.T.test_04")

    def test_SLOW_TESTS_AC02_lists_across_files_and_projects(self) -> None:
        # SLOW-TESTS-AC02: one list for all test files of the run, with each project's name.
        folder = self.root / "t"
        folder.mkdir()
        (folder / "0.txt").write_text("tests.a.T.test_x 0.5\n", encoding="utf-8")
        (folder / "1.txt").write_text("tests.b.T.test_y 0.7\n", encoding="utf-8")
        runs = [
            (self.root / "cli", "tests.a", folder / "0.txt"),
            (self.root / "review", "tests.b", folder / "1.txt"),
        ]
        _, out = quiet(self.mod.print_slowest, runs)
        self.assertEqual(
            slowest_tail(self, out)[1:],
            ["0.70s review: tests.b.T.test_y", "0.50s cli: tests.a.T.test_x"],
        )

    def test_SLOW_TESTS_AC02_none_recorded(self) -> None:
        # SLOW-TESTS-AC02: no timing read: `10 slowest tests: none recorded`.
        empty = self.root / "0.txt"
        empty.write_text("", encoding="utf-8")
        _, out = quiet(self.mod.print_slowest, [(self.root, "tests.a", empty)])
        self.assertEqual(out.strip().splitlines()[-1], "10 slowest tests: none recorded")
        _, out = quiet(self.mod.print_slowest, [])
        self.assertEqual(out.strip(), "10 slowest tests: none recorded")

    def test_SLOW_TESTS_AC02_workers_get_the_timing_option(self) -> None:
        # SLOW-TESTS-AC02: with and without --coverage the worker names its timing file.
        for coverage in (False, True):
            with self.subTest(coverage=coverage):
                cmd = self.mod.worker_command("tests.a", coverage, timing=Path("/t/0.txt"))
                self.assertIn("--timing-file", cmd)
                at = cmd.index("--timing-file")
                self.assertEqual(Path(cmd[at + 1]), Path("/t/0.txt"))
                self.assertLess(cmd.index(str(self.mod.STRICT)), at)
                self.assertLess(at, cmd.index("tests.a"))

    def test_SLOW_TESTS_AC02_coverage_run_prints_the_list(self) -> None:
        # SLOW-TESTS-AC02: `--coverage` runs (make check) print the list too.
        try:
            import coverage  # noqa: F401
        except ImportError:
            self.skipTest("coverage is not installed")
        project = make_project(self.root, {"test_ok.py": PASSING})
        code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=True)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(slowest_tail(self, out)), 2, out)


class NoCiTest(unittest.TestCase):
    """SLOW-TESTS-AC01, AC02: with `CI` unset or empty nothing is measured or printed."""

    def setUp(self) -> None:
        self.mod = load("par_tests")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_without_ci(self, value: str | None, files: dict[str, str]) -> tuple[int | None, str]:
        """Runs a project with CI unset or empty; checks no timing file or folder was made."""
        set_ci(self, value)
        project = make_project(self.root / f"p{value!r}", files)
        made: list[Path] = []
        named: list[Path | None] = []
        real = self.mod.worker_command

        def spy(module: str, coverage: bool, timing: Path | None = None) -> list[str]:
            named.append(timing)
            return list(real(module, coverage, timing))

        with (
            mock.patch.object(self.mod.tempfile, "mkdtemp", recording_mkdtemp(made)),
            mock.patch.object(self.mod, "worker_command", spy),
        ):
            code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        self.assertTrue(named, "no worker ran")
        self.assertEqual(named, [None] * len(named), "a timing file was named without CI")
        self.assertEqual(made, [], "a timing folder was made without CI")
        return code, out

    def test_SLOW_TESTS_AC02_without_ci_output_is_as_before(self) -> None:
        # SLOW-TESTS-AC02: CI unset or empty: no list; the summary is the last output.
        for value in (None, ""):
            with self.subTest(CI=value):
                code, out = self.run_without_ci(value, {"test_ok.py": PASSING})
                self.assertEqual(code, 0, out)
                self.assertNotIn("slowest", out)
                self.assertTrue(out.rstrip().splitlines()[-1].startswith("OK:"), out)

    def test_SLOW_TESTS_AC02_without_ci_failed_run_keeps_its_output(self) -> None:
        # SLOW-TESTS-AC02: a failed run without CI ends with its FAILED summary, exit 1.
        code, out = self.run_without_ci(None, {"test_bad.py": FAILING})
        self.assertEqual(code, 1, out)
        self.assertNotIn("slowest", out)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAILED:"), out)

    def test_SLOW_TESTS_AC01_without_ci_no_timing_is_written(self) -> None:
        # SLOW-TESTS-AC01: par_tests.py run without CI names no timing file (checked in
        # run_without_ci), so no worker writes one.
        code, out = self.run_without_ci("", {"test_ok.py": PASSING})
        self.assertEqual(code, 0, out)


class MissingTimingTest(unittest.TestCase):
    """SLOW-TESTS-AC03: missing timings never hide the result; one temp folder per run."""

    def setUp(self) -> None:
        self.mod = load("par_tests")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        set_ci(self, "true")

    def test_SLOW_TESTS_AC03_missing_file_is_named_empty_file_is_not(self) -> None:
        # SLOW-TESTS-AC03: a missing timing file names its module; an empty one does not.
        good = self.root / "0.txt"
        good.write_text("tests.a.T.test_x 0.5\n", encoding="utf-8")
        empty = self.root / "1.txt"
        empty.write_text("", encoding="utf-8")
        runs = [
            (self.root / "cli", "tests.a", good),
            (self.root / "cli", "tests.empty", empty),
            (self.root / "cli", "tests.crashed", self.root / "2.txt"),
        ]
        _, out = quiet(self.mod.print_slowest, runs)
        named = [line for line in out.splitlines() if "tests.crashed" in line]
        self.assertEqual(len(named), 1, out)
        self.assertNotIn("tests.empty", out)
        self.assertEqual(slowest_tail(self, out)[1:], ["0.50s cli: tests.a.T.test_x"])

    def test_SLOW_TESTS_AC03_broken_lines_and_any_line_ending(self) -> None:
        # SLOW-TESTS-AC03: CRLF, CR and LF all read; broken, non-UTF-8 and partial lines skipped.
        data = (
            b"tests.a.T.test_lf 0.1\n"
            b"tests.a.T.test_crlf 0.2\r\n"
            b"tests.a.T.test_cr 0.3\r"
            b"no-number-here\n"
            b"tests.a.T.test_word abc\n"
            b"tests.a.T.test_bad\xff 0.9\n"
            b"\n"
            b"tests.a.T.test_partial 0.8"
        )
        rows = dict(self.mod.timing_lines(data))
        self.assertEqual(
            rows,
            {"tests.a.T.test_lf": 0.1, "tests.a.T.test_crlf": 0.2, "tests.a.T.test_cr": 0.3},
        )

    def test_SLOW_TESTS_AC03_crashed_worker_keeps_the_exit_code(self) -> None:
        # SLOW-TESTS-AC03: a worker that writes no timing file is named; exit code unchanged.
        project = make_project(self.root, {"test_a.py": PASSING})

        def fake(project: Path, module: str, coverage: bool) -> object:
            return self.mod.Outcome(project, module, 0, "Ran 1 test\n")

        with mock.patch.object(self.mod, "run_module", fake):
            code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.rstrip().splitlines()[-1], "10 slowest tests: none recorded")
        self.assertEqual(len([ln for ln in out.splitlines() if "tests.test_a" in ln]), 1, out)

    def run_and_record(self) -> tuple[list[Path], int | None, str]:
        """Runs a one-module project, recording every temp folder the run made."""
        made: list[Path] = []
        project = make_project(self.root, {"test_a.py": PASSING})
        with mock.patch.object(self.mod.tempfile, "mkdtemp", recording_mkdtemp(made)):
            code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        return made, code, out

    def test_SLOW_TESTS_AC03_one_temp_folder_per_run_removed_after(self) -> None:
        # SLOW-TESTS-AC03: each run makes its own folder in the system temp folder and removes it.
        first, code, out = self.run_and_record()
        self.assertEqual(code, 0, out)
        second, _, _ = self.run_and_record()
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertNotEqual(first[0], second[0])
        for folder in (*first, *second):
            self.assertEqual(folder.parent.resolve(), Path(tempfile.gettempdir()).resolve())
            self.assertFalse(folder.exists(), "timing folder left behind")
        self.assertIn("tests.test_a.T.test_ok", out)

    def test_SLOW_TESTS_AC03_ctrl_c_still_removes_the_folder(self) -> None:
        # SLOW-TESTS-AC03: an interrupted run removes its folder in a finally block.
        made: list[Path] = []

        def boom(*_: object) -> object:
            raise KeyboardInterrupt

        project = make_project(self.root, {"test_a.py": PASSING})
        with (
            mock.patch.object(self.mod.tempfile, "mkdtemp", recording_mkdtemp(made)),
            mock.patch.object(self.mod, "run_module", boom),
            self.assertRaises(KeyboardInterrupt),
        ):
            quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        self.assertEqual(len(made), 1)
        self.assertFalse(made[0].exists())

    def test_SLOW_TESTS_AC03_undeletable_file_is_skipped_silently(self) -> None:
        # SLOW-TESTS-AC03: a delete that fails never raises or changes the exit code.
        project = make_project(self.root, {"test_a.py": PASSING})
        real = os.unlink

        def refuse(path: object, *args: object, **kwargs: object) -> None:
            if str(path).endswith(".txt"):
                raise PermissionError("locked")
            real(path, *args, **kwargs)  # type: ignore[arg-type]

        made: list[Path] = []
        with (
            mock.patch.object(self.mod.tempfile, "mkdtemp", recording_mkdtemp(made)),
            mock.patch("os.unlink", refuse),
            mock.patch("os.remove", refuse),
        ):
            code, out = quiet(self.mod.run_all, [project], jobs=1, coverage=False)
        for folder in made:
            shutil.rmtree(folder, ignore_errors=True)
        self.assertEqual(code, 0, out)
        self.assertNotIn("locked", out)


class ReRunRuleTest(unittest.TestCase):
    """SLOW-TESTS-AC04: CONTRIBUTING.md item 2 says how a re-run is written down."""

    def item_two(self) -> str:
        """Returns item 2 (Tests first) of "How changes are made", whitespace folded."""
        text = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
        match = re.search(r"(?ms)^2\. \*\*Tests first\.\*\*(.*?)^\d+\. \*\*", text)
        self.assertIsNotNone(match, "item 2 (Tests first) missing")
        assert match is not None
        return " ".join(match.group(1).split())

    def test_SLOW_TESTS_AC04_failed_test_is_never_rerun_silently(self) -> None:
        # SLOW-TESTS-AC04: the rule forbids a silent re-run.
        self.assertRegex(self.item_two(), r"(?i)never re-?run silently")

    def test_SLOW_TESTS_AC04_rerun_adds_a_progress_line(self) -> None:
        # SLOW-TESTS-AC04: a docs/PROGRESS.md line with the test ID, the failure and the date.
        text = self.item_two()
        self.assertIn("docs/PROGRESS.md", text)
        for word in ("test ID", "failure", "date"):
            self.assertIn(word, text)

    def test_SLOW_TESTS_AC04_rerun_gets_a_fix_item(self) -> None:
        # SLOW-TESTS-AC04: a fix item: a draft spec, a fix commit or a proposal file.
        text = self.item_two()
        self.assertIn("fix item", text)
        for kind in ("draft spec", "fix commit", "docs/proposals/"):
            self.assertIn(kind, text)

    def test_SLOW_TESTS_AC04_points_to_the_slowest_list(self) -> None:
        # SLOW-TESTS-AC04: the rule points to the `10 slowest tests:` list in the CI log,
        # or `CI=1 make test` locally.
        text = self.item_two()
        self.assertIn("10 slowest tests:", text)
        self.assertRegex(text, r"\bCI log\b")
        self.assertIn("CI=1 make test", text)


if __name__ == "__main__":
    unittest.main()
