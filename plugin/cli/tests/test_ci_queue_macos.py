"""Tests for the os-tests runners (spec: CI-QUEUE-MACOS, amended by CI-SPEED-AC01/AC02).

Reads `.github/workflows/ci.yml` as text; no workflow runs. Failure
messages stay short.
"""

from __future__ import annotations

import re
from unittest import TestCase

from tests.test_ci_cache import matrix_entries
from tests.test_ci_fast import ci_text
from tests.test_ci_tool_check import job_block

# CI-SPEED-AC01: every pull request runs os-tests on Linux with its steps
# skipped; any other event (the merge queue) runs on the matrix OS.
RUNS_ON = "${{ github.event_name == 'pull_request' && 'ubuntu-latest' || matrix.os }}"


def os_tests() -> list[str]:
    """The lines of the os-tests job of ci.yml."""
    return job_block(ci_text(), "os-tests")


def runs_on(block: list[str]) -> str:
    """The one runs-on value of a job block, whitespace normalized."""
    found = [line.strip() for line in block if line.strip().startswith("runs-on:")]
    if len(found) != 1:
        raise AssertionError(f"os-tests needs one runs-on: {found}")
    return " ".join(found[0].removeprefix("runs-on:").split())


class QueueMacosAC01Test(TestCase):
    """CI-QUEUE-MACOS-AC01: the merge queue runs macOS on macOS; a pull request on Linux."""

    def test_CI_QUEUE_MACOS_AC01_matrix_has_the_three_entries(self) -> None:
        entries = matrix_entries(os_tests())
        self.assertEqual(
            entries,
            [
                {"os": "macos-latest"},
                {"os": "windows-latest", "shard": "1"},
                {"os": "windows-latest", "shard": "2"},
            ],
        )
        self.assertNotIn("exclude:", "\n".join(os_tests()), "the matrix drops a job")

    def test_CI_QUEUE_MACOS_AC01_runner_by_event(self) -> None:
        self.assertEqual(runs_on(os_tests()), RUNS_ON, "runs-on is not the CI-SPEED expression")

    def test_CI_QUEUE_MACOS_AC01_comment_says_why(self) -> None:
        comments = " ".join(
            line.strip().lstrip("#").strip().lower()
            for line in os_tests()
            if line.strip().startswith("#")
        )
        found = re.search(r"merge queue.*macos runner", comments)
        self.assertTrue(found, "no comment on the merge queue and the macOS runner wait")
        self.assertIn("no macos", comments, "the pull request's residual risk is not named")
