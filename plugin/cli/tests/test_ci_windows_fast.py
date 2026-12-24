"""CI-WINDOWS-FAST: one test queue across projects, and 8 Windows workers.

par_tests runs every project's modules in one queue, biggest first; the
Windows test jobs use 8 workers and 2 shards (CI-SPEED-AC03).
"""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_ci_fast import ci_text, run_lines, suite_step
from tests.test_ci_tool_check import job_block
from tests.test_test_fast import PASSING, load


def project(root: Path, name: str, files: dict[str, int]) -> Path:
    """Makes a project folder whose test files have the given sizes."""
    folder = root / name
    (folder / "src").mkdir(parents=True)
    (folder / "tests").mkdir()
    (folder / "tests" / "__init__.py").write_text("")
    for stem, size in files.items():
        body = PASSING + "#" * max(0, size - len(PASSING)) + "\n"
        (folder / "tests" / f"{stem}.py").write_text(body)
    return folder


class WorkListTest(unittest.TestCase):
    """CI-WINDOWS-FAST-AC01: one queue across projects, biggest first."""

    def setUp(self) -> None:
        self.mod = load("par_tests")
        # SLOW-TESTS Constraints: a test that starts par_tests.py clears `CI`
        # itself, so it gives the same result locally and in CI.
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CI", None)
        self.tmp = Path(tempfile.mkdtemp())
        self.a = project(self.tmp, "a", {"test_a_small": 200, "test_a_mid": 400})
        self.b = project(self.tmp, "b", {"test_b_big": 4000, "test_b_tiny": 100})

    def test_CI_WINDOWS_FAST_AC01_big_module_of_second_project_runs_first(self) -> None:
        # CI-WINDOWS-FAST-AC01: B's big module comes before A's small ones.
        pairs = self.mod.work_list([self.a, self.b])
        self.assertEqual(
            [(p.name, m) for p, m in pairs],
            [
                ("b", "tests.test_b_big"),
                ("a", "tests.test_a_mid"),
                ("a", "tests.test_a_small"),
                ("b", "tests.test_b_tiny"),
            ],
        )

    def test_CI_WINDOWS_FAST_AC01_ties_by_project_relative_path(self) -> None:
        # CI-WINDOWS-FAST-AC01: equal sizes order by project-relative POSIX path.
        c = project(self.tmp, "c", {"test_y": 300})
        d = project(self.tmp, "d", {"test_x": 300})
        pairs = self.mod.work_list([c, d])
        self.assertEqual([m for _, m in pairs], ["tests.test_x", "tests.test_y"])

    def test_CI_WINDOWS_FAST_AC01_discover_keeps_its_result(self) -> None:
        # CI-WINDOWS-FAST-AC01: discover(project) is unchanged.
        self.assertEqual(self.mod.discover(self.a), ["tests.test_a_mid", "tests.test_a_small"])

    def test_CI_WINDOWS_FAST_AC01_each_module_runs_in_its_own_project(self) -> None:
        # CI-WINDOWS-FAST-AC01: run_all runs every module in its own project folder.
        seen: list[tuple[str, str]] = []

        def fake(project: Path, module: str, coverage: bool) -> object:
            seen.append((project.name, module))
            return self.mod.Outcome(project, module, 0, "Ran 1 test\n")

        with (
            mock.patch.object(self.mod, "run_module", fake),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            code = self.mod.run_all([self.a, self.b], jobs=1, coverage=False)
        self.assertEqual(code, 0)
        self.assertEqual(seen[0], ("b", "tests.test_b_big"))
        self.assertEqual(
            sorted(seen),
            sorted(
                [
                    ("a", "tests.test_a_mid"),
                    ("a", "tests.test_a_small"),
                    ("b", "tests.test_b_big"),
                    ("b", "tests.test_b_tiny"),
                ]
            ),
        )

    def test_CI_WINDOWS_FAST_AC01_empty_project_still_fails(self) -> None:
        # CI-WINDOWS-FAST-AC01: a project with no test files still exits 1.
        empty = self.tmp / "e"
        (empty / "tests").mkdir(parents=True)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = self.mod.run_all([self.a, empty], jobs=1, coverage=False)
        self.assertEqual(code, 1)
        self.assertIn("par_tests: no test files found", err.getvalue())


class WindowsJobsTest(unittest.TestCase):
    """CI-WINDOWS-FAST-AC02 (amended by CI-SPEED-AC03): the Windows test jobs use 8 workers."""

    def test_CI_WINDOWS_FAST_AC02_jobs_8_and_shard_only_on_windows(self) -> None:
        # CI-WINDOWS-FAST-AC02: `--jobs 8 --shard <n>/2` on the windows-latest
        # entries, neither elsewhere; both folders still listed.
        from tests.test_ci_speed import OS_ENTRIES, context, render

        commands = run_lines(suite_step(job_block(ci_text(), "os-tests")))
        par = [line for line in commands if "scripts/par_tests.py" in line]
        self.assertEqual(len(par), 1, commands)
        for entry in OS_ENTRIES:
            with self.subTest(entry=entry):
                args = render(par[0], context("merge_group", entry)).split()[2:]
                self.assertEqual(args[-2:], ["plugin/cli", "review"])
                if entry["os"] == "windows-latest":
                    self.assertEqual(args[:-2], ["--jobs", "8", "--shard", f"{entry['shard']}/2"])
                else:
                    self.assertEqual(args[:-2], [])
