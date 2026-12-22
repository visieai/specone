"""Tests for the merge queue's os-tests runners (spec: CI-QUEUE-MACOS).

Reads `.github/workflows/ci.yml` as text; no workflow runs. Failure
messages stay short.
"""

from __future__ import annotations

import re
from unittest import TestCase

from tests.test_ci_fast import ci_text
from tests.test_ci_tool_check import job_block

# CI-DOCS-FAST-AC01 extends this expression: a docs-only pull request also
# runs the macOS entry on Linux; the merge queue still does.
RUNS_ON = (
    "${{ matrix.os == 'macos-latest' && (github.event_name == 'merge_group'"
    " || needs.changes.outputs.code == 'false') && 'ubuntu-latest' || matrix.os }}"
)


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
    """CI-QUEUE-MACOS-AC01: the merge queue runs the macOS check on Linux."""

    def test_CI_QUEUE_MACOS_AC01_matrix_keeps_both_systems(self) -> None:
        text = "\n".join(os_tests())
        self.assertRegex(text, r"os:\s*\[macos-latest,\s*windows-latest\]", "matrix changed")
        self.assertFalse("exclude:" in text, "the matrix drops a job (required check)")

    def test_CI_QUEUE_MACOS_AC01_runs_on_linux_in_queue(self) -> None:
        self.assertEqual(runs_on(os_tests()), RUNS_ON, "runs-on is not the CI-DOCS-FAST expression")

    def test_CI_QUEUE_MACOS_AC01_comment_says_why(self) -> None:
        comments = " ".join(
            line.strip().lstrip("#").strip().lower()
            for line in os_tests()
            if line.strip().startswith("#")
        )
        found = re.search(r"merge queue.*macos runner", comments)
        self.assertTrue(found, "no comment on the merge queue and the macOS runner wait")
        self.assertTrue("not tested on macos" in comments, "residual risk not named")
