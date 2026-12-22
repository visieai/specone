"""Coverage counts the guard hook run as a separate process (spec: GUARD-COVERAGE).

AC01: `make coverage` (what `make check` runs) counts code run in child
`specone` processes: coverage patches `subprocess`, the Makefile gives child
processes the config and data file as absolute paths, erases stale data, and
combines the parallel data files (without `--keep`) before the report.
AC02: after combining, `guard.py` has its own 90% branch floor.

The checks read the Makefile `coverage` recipe and the `pyproject.toml`
files. PARALLEL-CHECK made the recipe one shell command whose data files live
in the run's `mktemp -d` folder (`$$dir`); the review part's steps stay erase,
run, combine, report.
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests.test_test_hygiene import MAKEFILE, REPO, make_recipe

CLI_PYPROJECT = REPO / "plugin/cli/pyproject.toml"
REVIEW_PYPROJECT = REPO / "review/pyproject.toml"
GUARD_FLOOR = "coverage report --include=*/guard.py --fail-under=90"
# TEST-FAST-AC02: the measured run is the parallel runner, whose workers run under `coverage run`.
RUN = "par_tests.py --coverage"
# PARALLEL-CHECK: the run's own folder, made by `mktemp -d` in the recipe.
RUN_FOLDER = "$$dir/"
CLI_DIR = REPO / "plugin/cli"
HAS_COVERAGE = importlib.util.find_spec("coverage") is not None
CHILD_SCRIPT = """\
import subprocess
import sys

subprocess.run(
    [sys.executable, "-m", "specone", "guard"],
    input="{}",
    text=True,
    capture_output=True,
    cwd=sys.argv[1],
    check=False,
    timeout=60,
)
"""


def coverage_run_config(path: Path) -> dict[str, object]:
    """Returns the [tool.coverage.run] table of a pyproject.toml ({} when absent)."""
    if not path.is_file():
        return {}
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    run = data.get("tool", {}).get("coverage", {}).get("run", {})
    return run if isinstance(run, dict) else {}


def make_variables() -> dict[str, str]:
    """Returns the simple `NAME := value` (or `=`, `?=`) assignments in the Makefile."""
    if not MAKEFILE.is_file():
        return {}
    found: dict[str, str] = {}
    for line in MAKEFILE.read_text(encoding="utf-8").splitlines():
        match = re.match(
            r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*(?::=|\?=|=)\s*(.*?)\s*$", line
        )
        if match:
            found[match.group(1)] = match.group(2)
    return found


def expand(text: str, keep: tuple[str, ...] = ("CURDIR", "CLI", "REVIEW", "BIN", "PY")) -> str:
    """Expands Makefile variables in `text`, leaving the names in `keep` as written."""
    variables = make_variables()
    for _ in range(10):
        changed = False
        for name, value in variables.items():
            if name in keep:
                continue
            ref = f"$({name})"
            if ref in text:
                text = text.replace(ref, value)
                changed = True
        if not changed:
            break
    return text


def recipe_commands() -> list[str]:
    """Returns the `coverage` recipe's simple commands (split at `&&` and `;`), expanded."""
    text = " ".join(line.rstrip("\\").strip() for line in make_recipe("coverage"))
    return [c for c in (expand(part.strip()) for part in re.split(r"&&|;", text)) if c]


def part_lines(folder: str) -> list[str]:
    """Returns the commands run after `cd` into `$(CLI)` or `$(REVIEW)`, up to the next `cd`."""
    lines: list[str] = []
    inside = False
    for command in recipe_commands():
        if command.startswith("cd "):
            inside = folder in command
            continue
        if inside:
            lines.append(command)
    return lines


def cli_lines() -> list[str]:
    """Returns the `make coverage` commands for the CLI suite, variables expanded."""
    return part_lines("$(CLI)")


def review_lines() -> list[str]:
    """Returns the `make coverage` commands for the review suite, variables expanded."""
    return part_lines("$(REVIEW)")


def env_value(line: str, name: str) -> str | None:
    """Returns the value given to `name=` on a recipe command, or None.

    The value ends at the first space outside make's `$(...)`, so
    `$(abspath $(CLI))/pyproject.toml` is one value.
    """
    match = re.search(rf"(?:^|\s){re.escape(name)}=", line)
    if match is None:
        return None
    value, depth = "", 0
    for char in line[match.end() :]:
        if char.isspace() and depth == 0:
            break
        depth += (char == "(") - (char == ")")
        value += char
    return value.strip("'\"")


def first_index(lines: list[str], needle: str) -> int:
    """Returns the index of the first line containing `needle`, or -1."""
    return next((i for i, line in enumerate(lines) if needle in line), -1)


class ChildProcessesCountTest(unittest.TestCase):
    """GUARD-COVERAGE-AC01: child `specone` processes count toward coverage."""

    def run_line(self) -> str:
        lines = [line for line in cli_lines() if RUN in line]
        self.assertEqual(
            len(lines), 1, "`make coverage` must run the CLI suite once under coverage"
        )
        return lines[0]

    def test_GUARD_COVERAGE_AC01_pyproject_patches_subprocess(self) -> None:
        # GUARD-COVERAGE-AC01: coverage measures child processes (`patch = ["subprocess"]`).
        run = coverage_run_config(CLI_PYPROJECT)
        self.assertTrue(run, "plugin/cli/pyproject.toml has no [tool.coverage.run]")
        patch = run.get("patch", [])
        assert isinstance(patch, list), "[tool.coverage.run] patch must be a list"
        self.assertIn(
            "subprocess", patch, '[tool.coverage.run] patch does not include "subprocess"'
        )

    def test_GUARD_COVERAGE_AC01_pyproject_keeps_branch_and_floor(self) -> None:
        # GUARD-COVERAGE-AC01: the overall 90% branch floor still applies.
        self.assertIs(coverage_run_config(CLI_PYPROJECT).get("branch"), True)
        data = tomllib.loads(CLI_PYPROJECT.read_text(encoding="utf-8"))
        self.assertEqual(data["tool"]["coverage"]["report"].get("fail_under"), 90)

    def test_GUARD_COVERAGE_AC01_run_sets_rcfile_as_absolute_path(self) -> None:
        # GUARD-COVERAGE-AC01: a child process finds the config through an absolute path.
        value = env_value(self.run_line(), "COVERAGE_RCFILE")
        self.assertIsNotNone(value, "the CLI coverage run does not set COVERAGE_RCFILE")
        assert value is not None
        self.assertTrue(
            value.startswith(("$(CURDIR)/", "$(abspath $(CLI))/")),
            f"COVERAGE_RCFILE is not absolute: {value}",
        )
        self.assertTrue(
            value.endswith("pyproject.toml"), f"COVERAGE_RCFILE is not the pyproject: {value}"
        )

    def test_GUARD_COVERAGE_AC01_run_sets_data_file_as_absolute_path(self) -> None:
        # GUARD-COVERAGE-AC01: every child process writes to one data file location.
        value = env_value(self.run_line(), "COVERAGE_FILE")
        self.assertIsNotNone(value, "the CLI coverage run does not set COVERAGE_FILE")
        assert value is not None
        # The run folder comes from `mktemp -d`, which prints an absolute path.
        self.assertTrue(value.startswith(RUN_FOLDER), f"COVERAGE_FILE is not absolute: {value}")
        self.assertIn("dir=$$(mktemp -d ", " ".join(make_recipe("coverage")))

    def test_GUARD_COVERAGE_AC01_combine_and_report_read_the_same_data_file(self) -> None:
        # GUARD-COVERAGE-AC01: combine and report see the data the run wrote.
        run_file = env_value(self.run_line(), "COVERAGE_FILE")
        self.assertIsNotNone(run_file, "the CLI coverage run does not set COVERAGE_FILE")
        for line in cli_lines():
            if "coverage combine" not in line and "coverage report" not in line:
                continue
            with self.subTest(line=line):
                self.assertEqual(
                    env_value(line, "COVERAGE_FILE"), run_file, "combine/report read another file"
                )

    def test_GUARD_COVERAGE_AC01_erases_stale_data_before_the_run(self) -> None:
        # GUARD-COVERAGE-AC01: old .coverage.* files from an earlier run are not combined.
        lines = cli_lines()
        erase = first_index(lines, "coverage erase")
        run = first_index(lines, RUN)
        self.assertNotEqual(erase, -1, "`make coverage` does not run `coverage erase` for the CLI")
        self.assertLess(erase, run, "`coverage erase` must come before `coverage run`")

    def test_GUARD_COVERAGE_AC01_combines_before_the_report(self) -> None:
        # GUARD-COVERAGE-AC01: child-process data is combined before any report.
        lines = cli_lines()
        run = first_index(lines, RUN)
        combine = first_index(lines, "coverage combine")
        report = first_index(lines, "coverage report")
        self.assertNotEqual(
            combine, -1, "`make coverage` does not run `coverage combine` for the CLI"
        )
        self.assertGreater(combine, run, "`coverage combine` must come after `coverage run`")
        self.assertNotEqual(report, -1, "`make coverage` has no CLI `coverage report`")
        self.assertLess(combine, report, "`coverage combine` must come before `coverage report`")

    def test_GUARD_COVERAGE_AC01_combine_leaves_no_stray_files(self) -> None:
        # GUARD-COVERAGE-AC01: combine deletes the parallel files (no `--keep`).
        lines = [line for line in cli_lines() if "coverage combine" in line]
        self.assertTrue(lines, "`make coverage` does not run `coverage combine` for the CLI")
        for line in lines:
            with self.subTest(line=line):
                self.assertNotIn(
                    "--keep", line, "`coverage combine --keep` leaves .coverage.* files"
                )

    def test_GUARD_COVERAGE_AC01_overall_report_still_runs(self) -> None:
        # GUARD-COVERAGE-AC01: the overall report (90% floor from pyproject) still runs.
        reports = [
            line for line in cli_lines() if "coverage report" in line and "--include" not in line
        ]
        self.assertTrue(reports, "`make coverage` no longer runs the overall CLI report")

    def test_GUARD_COVERAGE_AC01_review_coverage_unchanged(self) -> None:
        # GUARD-COVERAGE-AC01: the review Action's steps are unchanged (erase, run, combine,
        # report); only its data file moved to the run's folder (PARALLEL-CHECK).
        lines = review_lines()
        order = ["coverage erase", RUN, "coverage combine -q", "coverage report"]
        self.assertEqual(len(lines), len(order), lines)
        for line, needle in zip(lines, order, strict=True):
            with self.subTest(step=needle):
                self.assertIn(needle, line)
                data = env_value(line, "COVERAGE_FILE") or ""
                self.assertTrue(data.startswith(RUN_FOLDER), f"review data file: {data}")
        self.assertNotIn("patch", coverage_run_config(REVIEW_PYPROJECT))


@unittest.skipUnless(HAS_COVERAGE, "coverage is not installed for this interpreter")
class ChildProcessMeasuredTest(unittest.TestCase):
    """GUARD-COVERAGE-AC01: at run time, a child `specone` process is measured."""

    def test_GUARD_COVERAGE_AC01_child_guard_counted_after_combine(self) -> None:
        # GUARD-COVERAGE-AC01: code in a child `specone guard` process is counted after
        # `coverage combine`, and combine leaves no stray `.coverage.*` files.
        import coverage

        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as work:
            tmp_path = Path(tmp)
            script = tmp_path / "run_guard.py"
            script.write_text(CHILD_SCRIPT, encoding="utf-8")
            data_file = tmp_path / ".coverage"
            env = {k: v for k, v in os.environ.items() if not k.startswith("COVERAGE_")}
            env["COVERAGE_RCFILE"] = str(CLI_PYPROJECT.resolve())
            env["COVERAGE_FILE"] = str(data_file)
            env["PYTHONPATH"] = str((CLI_DIR / "src").resolve())
            for args in (["run", str(script), work], ["combine", "-q"]):
                result = subprocess.run(
                    [sys.executable, "-m", "coverage", *args],
                    cwd=CLI_DIR,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=120,
                )
                output = (result.stdout + result.stderr).strip()
                # Without `patch = ["subprocess"]` no parallel file is written, and
                # `coverage combine` fails with "No data to combine".
                self.assertEqual(result.returncode, 0, f"coverage {args[0]}: {output}")
            stray = sorted(p.name for p in tmp_path.glob(".coverage.*"))
            self.assertEqual(stray, [], "coverage combine left parallel data files")
            self.assertTrue(data_file.is_file(), "no combined coverage data file")
            data = coverage.CoverageData(basename=str(data_file))
            data.read()
            guard = [
                f for f in data.measured_files() if Path(f).as_posix().endswith("specone/guard.py")
            ]
            self.assertTrue(guard, "the child `specone guard` process was not measured")
            self.assertTrue(data.lines(guard[0]), "no guard.py lines counted from the child")


class GuardFloorTest(unittest.TestCase):
    """GUARD-COVERAGE-AC02: `make check` fails when guard.py is below 90%."""

    def test_GUARD_COVERAGE_AC02_guard_has_its_own_floor(self) -> None:
        # GUARD-COVERAGE-AC02: `coverage report --include=*/guard.py --fail-under=90` runs.
        floors = [line for line in cli_lines() if GUARD_FLOOR in line]
        self.assertTrue(floors, f"`make coverage` does not run `{GUARD_FLOOR}` for the CLI")

    def test_GUARD_COVERAGE_AC02_guard_floor_runs_after_combine(self) -> None:
        # GUARD-COVERAGE-AC02: the floor reads the combined data, with child processes.
        lines = cli_lines()
        floor = first_index(lines, GUARD_FLOOR)
        combine = first_index(lines, "coverage combine")
        self.assertNotEqual(floor, -1, f"`make coverage` does not run `{GUARD_FLOOR}`")
        self.assertNotEqual(combine, -1, "`make coverage` does not run `coverage combine`")
        self.assertGreater(floor, combine, "the guard floor must run after `coverage combine`")

    def test_GUARD_COVERAGE_AC02_guard_file_exists(self) -> None:
        # GUARD-COVERAGE-AC02: the floor's `*/guard.py` matches the real guard module.
        self.assertTrue((REPO / "plugin/cli/src/specone/guard.py").is_file())

    def test_GUARD_COVERAGE_AC02_review_has_no_guard_floor(self) -> None:
        # GUARD-COVERAGE-AC02: the guard floor is for the CLI only.
        for line in review_lines():
            with self.subTest(line=line):
                self.assertNotIn("guard.py", line)


if __name__ == "__main__":
    unittest.main()
