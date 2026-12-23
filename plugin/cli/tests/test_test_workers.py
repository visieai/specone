"""Tests for TEST-WORKERS: the test worker count fits the machine.

AC01: SPECONE_TEST_JOBS sets the worker count; `--jobs` wins.
AC02: a bad value stops the run with exit 2 before any test runs.
AC03: the default is CPUs minus the 1-minute load, at least half the CPUs, except in CI.
"""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_test_fast import PASSING, load, make_project, quiet

ENV = "SPECONE_TEST_JOBS"


class WorkersTest(unittest.TestCase):
    """Worker choice in scripts/par_tests.py and scripts/test_spec.py."""

    def setUp(self) -> None:
        self.par = load("par_tests")
        self.spec = load("test_spec")
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CI", None)
        os.environ.pop(ENV, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        cpus = mock.patch("os.cpu_count", return_value=10)
        cpus.start()
        self.addCleanup(cpus.stop)

    def jobs_of_main(self, argv: list[str]) -> int:
        """Runs par_tests.main with run_all faked; returns the jobs it got."""
        with mock.patch.object(self.par, "run_all", return_value=0) as run:
            self.assertEqual(self.par.main(argv), 0)
        jobs: int = run.call_args.kwargs["jobs"]
        return jobs

    def test_TEST_WORKERS_AC01_variable_sets_the_count_in_both_scripts(self) -> None:
        # TEST-WORKERS-AC01: SPECONE_TEST_JOBS=3 gives 3 workers and `3 workers` in the summary.
        os.environ[ENV] = "3"
        project = make_project(self.root, {"test_a.py": PASSING + "# FOO" + "-AC01\n"})
        code, out = quiet(self.par.main, [str(project)])
        self.assertEqual(code, 0, out)
        self.assertIn("1 tests, 3 workers\n", out)
        runner = self.spec.par_tests
        with mock.patch.object(runner, "run_modules", return_value=0) as run:
            self.assertEqual(self.spec.main(["FOO"], [project]), 0)
        self.assertEqual(run.call_args.args[1], 3)

    def test_TEST_WORKERS_AC01_flag_wins_and_skips_the_variable(self) -> None:
        # TEST-WORKERS-AC01: --jobs 5 beats SPECONE_TEST_JOBS=3, and a bad variable is not read.
        os.environ[ENV] = "3"
        self.assertEqual(self.jobs_of_main(["--jobs", "5"]), 5)
        os.environ[ENV] = "two"
        self.assertEqual(self.jobs_of_main(["--jobs", "5"]), 5)

    def test_TEST_WORKERS_AC01_blank_value_counts_as_not_set(self) -> None:
        # TEST-WORKERS-AC01: an empty or all-space value falls back to the default.
        os.environ["CI"] = "1"
        for value in ("", "  "):
            os.environ[ENV] = value
            self.assertEqual(self.jobs_of_main([]), 10, repr(value))

    def test_TEST_WORKERS_AC02_bad_variable_exits_2_before_any_test(self) -> None:
        # TEST-WORKERS-AC02: 0, 2.5, two and a non-ASCII digit stop both scripts with exit 2.
        for value in ("0", "2.5", "two", "\u0663"):
            os.environ[ENV] = value
            with mock.patch.object(self.par, "run_all") as run:
                code, out = quiet(self.par.main, [])
            self.assertEqual(code, 2, value)
            run.assert_not_called()
            self.assertIn(
                f"par_tests: {ENV} must be a whole number of 1 or more, got {value!r}", out
            )
        os.environ[ENV] = "0"
        with mock.patch.object(self.spec.par_tests, "run_modules") as run:
            code, out = quiet(self.spec.main, ["FOO"], [self.root])
        self.assertEqual(code, 2)
        run.assert_not_called()
        self.assertIn(f"par_tests: {ENV} must be a whole number of 1 or more, got '0'", out)

    def test_TEST_WORKERS_AC02_bad_flag_gives_argparse_usage(self) -> None:
        # TEST-WORKERS-AC02: --jobs 0 prints the usage line and an error naming --jobs and '0'.
        err = io.StringIO()
        with (
            mock.patch.object(self.par, "run_all") as run,
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            self.par.main(["--jobs", "0"])
        self.assertEqual(stop.exception.code, 2)
        run.assert_not_called()
        self.assertIn("usage:", err.getvalue())
        self.assertIn(
            "argument --jobs: must be a whole number of 1 or more, got '0'", err.getvalue()
        )

    def test_TEST_WORKERS_AC03_default_is_cpus_minus_the_load(self) -> None:
        # TEST-WORKERS-AC03: on 10 CPUs, load 0.0, 3.2, 8.4 and 290.0 give 10, 7,
        # 5 and 5 workers: never fewer than half the CPUs (owner decision 2026-12-23).
        for load_1m, want in ((0.0, 10), (3.2, 7), (8.4, 5), (290.0, 5)):
            with mock.patch("os.getloadavg", create=True, return_value=(load_1m, 0.0, 0.0)):
                self.assertEqual(self.par.pick_jobs(os.environ)[0], want, load_1m)

    def test_TEST_WORKERS_AC03_summary_names_the_load_only_when_it_lowered(self) -> None:
        # TEST-WORKERS-AC03: `5 workers (load 8.4 on 10 CPUs)`; else today's summary.
        with mock.patch("os.getloadavg", create=True, return_value=(8.4, 0.0, 0.0)):
            jobs, note = self.par.pick_jobs(os.environ)
        outcome = self.par.Outcome(self.root, "tests.test_a", 0, "Ran 1 test\n")
        _, out = quiet(self.par.report, [outcome], jobs, note=note)
        self.assertIn("5 workers (load 8.4 on 10 CPUs)", out)
        with mock.patch("os.getloadavg", create=True, return_value=(0.5, 0.0, 0.0)):
            self.assertEqual(self.par.pick_jobs(os.environ), (10, None))
        os.environ[ENV] = "2"
        with mock.patch("os.getloadavg", create=True, return_value=(8.4, 0.0, 0.0)):
            self.assertEqual(self.par.pick_jobs(os.environ), (2, None))

    def test_TEST_WORKERS_AC03_ci_reads_no_load(self) -> None:
        # TEST-WORKERS-AC03: with CI set, one worker per CPU at any load, and no load read.
        os.environ["CI"] = "true"
        with mock.patch("os.getloadavg", create=True, return_value=(290.0, 0.0, 0.0)) as loadavg:
            self.assertEqual(self.par.pick_jobs(os.environ), (10, None))
        loadavg.assert_not_called()

    def test_TEST_WORKERS_AC03_unreadable_load_gives_one_per_cpu(self) -> None:
        # TEST-WORKERS-AC03: no os.getloadavg (Windows) or an OSError gives 10 workers.
        with mock.patch("os.getloadavg", create=True, side_effect=OSError("no load")):
            self.assertEqual(self.par.pick_jobs(os.environ), (10, None))
        no_load = mock.Mock(spec=["cpu_count"], cpu_count=mock.Mock(return_value=10))
        with mock.patch.object(self.par, "os", no_load):
            self.assertEqual(self.par.pick_jobs(os.environ), (10, None))


if __name__ == "__main__":
    unittest.main()
