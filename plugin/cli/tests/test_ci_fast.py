"""CI-FAST: parallel OS tests, cached pip downloads, no CI run on a push to main.

Reads `.github/workflows/ci.yml`, `release.yml` and `README.md` as text (no
YAML library), like test_ci_tool_check.py and test_ci_hygiene.py.
"""

from __future__ import annotations

import re
from pathlib import Path
from unittest import TestCase

from tests.test_ci_hygiene import STEP_IF, step_if
from tests.test_ci_tool_check import job_block, steps

REPO = Path(__file__).resolve().parents[3]
CI = REPO / ".github" / "workflows" / "ci.yml"
RELEASE = REPO / ".github" / "workflows" / "release.yml"
README = REPO / "README.md"
INSTALL = "python -m pip install --require-hashes -r requirements-dev.txt"
SETUP_PYTHON = "uses: actions/setup-python@"


def ci_text() -> str:
    return CI.read_text(encoding="utf-8")


def top_block(text: str, key: str) -> list[str]:
    """Returns the indented lines under a top-level `key:` (CI-FAST-AC03, CI-CACHE)."""
    found = re.search(rf"^{key}:[ \t]*\n((?:[ \t]+.*\n|[ \t]*\n)*)", text, re.MULTILINE)
    return found.group(1).splitlines() if found else []


def top_keys(text: str, key: str) -> list[str]:
    """Returns the least-indented keys directly under a top-level `key:`."""
    lines = [
        line for line in top_block(text, key) if line.strip() and not line.strip().startswith("#")
    ]
    if not lines:
        return []
    indent = min(len(line) - len(line.lstrip()) for line in lines)
    return [
        line.strip().split(":", 1)[0] for line in lines if len(line) - len(line.lstrip()) == indent
    ]


def on_block(text: str) -> list[str]:
    """Returns the lines of the top-level `on:` block (CI-FAST-AC03)."""
    return top_block(text, "on")


def on_events(text: str) -> list[str]:
    """Returns the event names directly under `on:` (the least-indented keys)."""
    return top_keys(text, "on")


def suite_step(block: list[str]) -> list[str]:
    """Returns the os-tests step that runs the test suites (CI-FAST-AC01)."""
    for step in steps(block):
        if any("unittest" in line or "par_tests.py" in line for line in step):
            return step
    return []


def run_lines(step: list[str]) -> list[str]:
    """Returns the command lines of a step's `run:` (inline or `|` block)."""
    out: list[str] = []
    in_run = False
    for line in step:
        found = re.fullmatch(r"run:\s*(.*)", line)
        if found:
            in_run = True
            value = found.group(1).strip()
            if value and value not in ("|", ">"):
                out.append(value)
            continue
        if in_run:
            out.append(line)
    return out


def setup_python_steps(block: list[str]) -> list[list[str]]:
    return [step for step in steps(block) if step and step[0].startswith(SETUP_PYTHON)]


class CiFastOsTestsTest(TestCase):
    """CI-FAST-AC01: the os-tests job runs both suites with par_tests.py."""

    def setUp(self) -> None:
        self.block = job_block(ci_text(), "os-tests")
        self.assertTrue(self.block, "ci.yml has no os-tests job")

    def test_CI_FAST_AC01_os_tests_runs_par_tests_for_both_suites(self) -> None:
        # CI-FAST-AC01: the test step runs scripts/par_tests.py for plugin/cli and review.
        step = suite_step(self.block)
        self.assertTrue(step, "os-tests has no test step")
        commands = run_lines(step)
        par = [line for line in commands if "scripts/par_tests.py" in line]
        self.assertTrue(par, f"os-tests test step does not run scripts/par_tests.py: {commands}")
        args = par[0].split("scripts/par_tests.py", 1)[1].split()
        self.assertIn("plugin/cli", args, "par_tests.py is not given plugin/cli")
        self.assertIn("review", args, "par_tests.py is not given review")

    def test_CI_FAST_AC01_os_tests_runs_no_unittest_discover(self) -> None:
        # CI-FAST-AC01: no `python -m unittest discover` left in the os-tests job.
        found = [line.strip() for line in self.block if "unittest discover" in line]
        self.assertEqual(found, [], "os-tests still runs python -m unittest discover")

    def test_CI_FAST_AC01_test_step_keeps_its_if(self) -> None:
        # CI-FAST-AC01: the step keeps the os-tests step condition (CI-SPEED-AC01:
        # `github.event_name != 'pull_request'`).
        step = suite_step(self.block)
        self.assertTrue(step, "os-tests has no test step")
        self.assertEqual(step_if(step), STEP_IF)
        self.assertTrue(
            any("par_tests.py" in line for line in step), "test step does not use par_tests.py"
        )

    def test_CI_FAST_AC01_job_keeps_matrix_python_and_hashed_install(self) -> None:
        # CI-FAST-AC01: matrix (macOS, Windows), name, Python 3.11, --require-hashes install.
        text = "\n".join(self.block)
        from tests.test_ci_cache import matrix_entries

        self.assertEqual(
            {e["os"] for e in matrix_entries(self.block)}, {"macos-latest", "windows-latest"}
        )
        # The runner is the matrix OS; CI-SPEED-AC01 moves every entry to Linux,
        # steps skipped, on a pull request only.
        self.assertRegex(
            text,
            r"runs-on:\s*\$\{\{\s*(github\.event_name == 'pull_request' &&"
            r" 'ubuntu-latest' \|\| )?matrix\.os\s*\}\}",
        )
        self.assertIn("os-tests:", ci_text())
        pythons = [
            line
            for step in setup_python_steps(self.block)
            for line in step
            if line.startswith("python-version:")
        ]
        self.assertEqual(pythons, ['python-version: "3.11"'])
        self.assertTrue(
            any(line.strip().endswith(INSTALL) for line in self.block), "hashed install missing"
        )
        # The par_tests.py command is the new test runner (fails until it lands).
        self.assertTrue(
            "scripts/par_tests.py" in text, "os-tests does not run scripts/par_tests.py"
        )


class CiFastPipCacheTest(TestCase):
    """CI-FAST-AC02: pip downloads are cached in the jobs that install the dev tools."""

    def test_CI_FAST_AC02_check_and_os_tests_cache_pip(self) -> None:
        # CI-FAST-AC02: setup-python in check and os-tests has cache: pip and the dependency path.
        text = ci_text()
        for job in ("check", "os-tests"):
            found = setup_python_steps(job_block(text, job))
            self.assertTrue(found, f"{job} has no setup-python step")
            for step in found:
                self.assertIn("cache: pip", step, f"{job}: setup-python has no cache: pip")
                self.assertIn(
                    "cache-dependency-path: requirements-dev.txt",
                    step,
                    f"{job}: setup-python has no cache-dependency-path: requirements-dev.txt",
                )

    def test_CI_FAST_AC02_mass_has_no_cache(self) -> None:
        # CI-FAST-AC02: the mass job has no cache: key (CI-SPEED-AC01 removed `changes`).
        text = ci_text()
        for job in ("mass",):
            block = job_block(text, job)
            self.assertTrue(block, f"ci.yml has no {job} job")
            found = [
                line.strip() for line in block if re.match(r"\s*cache(-dependency-path)?:", line)
            ]
            self.assertEqual(found, [], f"{job} has a cache key")
        # The cache must exist somewhere (fails until check/os-tests get it).
        self.assertTrue(re.search(r"(?m)^\s+cache: pip\s*$", text), "ci.yml has no cache: pip")

    def test_CI_FAST_AC02_every_pip_install_uses_require_hashes(self) -> None:
        # CI-FAST-AC02: every pip install still uses --require-hashes.
        text = ci_text()
        installs = [line.strip() for line in text.splitlines() if "pip install" in line]
        self.assertTrue(installs, "ci.yml has no pip install")
        for line in installs:
            self.assertIn("--require-hashes", line)
        # Caching must not replace hashing (fails until the cache lands).
        self.assertTrue(
            re.search(r"(?m)^\s+cache-dependency-path: requirements-dev\.txt\s*$", text),
            "ci.yml has no cache-dependency-path: requirements-dev.txt",
        )


class CiFastTriggersTest(TestCase):
    """CI-FAST-AC03: no CI run on a push to main."""

    def test_CI_FAST_AC03_ci_triggers_are_pull_request_and_merge_group(self) -> None:
        # CI-FAST-AC03 (amended): on: has pull_request to main, merge_group and a manual
        # workflow_dispatch (GUARD-WINDOWS-AC03), and no push.
        text = ci_text()
        self.assertEqual(
            sorted(on_events(text)), ["merge_group", "pull_request", "workflow_dispatch"]
        )
        block = "\n".join(on_block(text))
        self.assertRegex(block, r"pull_request:\s*\n\s+branches:\s*\[main\]")

    def test_CI_FAST_AC03_ci_has_no_push_trigger(self) -> None:
        # CI-FAST-AC03: no push trigger in ci.yml.
        self.assertTrue(on_block(ci_text()), "ci.yml has no on: block")
        self.assertNotIn("push", on_events(ci_text()))

    def test_CI_FAST_AC03_readme_badge_uses_merge_group(self) -> None:
        # CI-FAST-AC03: README CI badge is badge.svg?event=merge_group, not ?branch=main.
        text = README.read_text(encoding="utf-8")
        badge = [line for line in text.splitlines() if "actions/workflows/ci.yml/badge.svg" in line]
        self.assertTrue(badge, "README has no CI badge")
        self.assertIn("badge.svg?event=merge_group", badge[0])
        self.assertNotIn("?branch=main", badge[0])

    def test_CI_FAST_AC03_release_still_runs_on_v_tags(self) -> None:
        # CI-FAST-AC03: release.yml still has push with tags: ["v*"] (unchanged),
        # while ci.yml no longer runs on push (fails until the push trigger goes).
        release = RELEASE.read_text(encoding="utf-8")
        self.assertEqual(on_events(release), ["push"])
        self.assertRegex("\n".join(on_block(release)), r'push:\s*\n\s+tags:\s*\["v\*"\]')
        self.assertNotIn("push", on_events(ci_text()))
