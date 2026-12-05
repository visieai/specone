"""Hardening from the v0.7 security review (FORK-SECURITY-AC05, AC06)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from specone_review import inputs, specone_cli
from specone_review.errors import ReviewError
from specone_review.gitcmd import Git

PR_FILE_NAME = "src/private-name.py"


class RunnerErrorsTest(unittest.TestCase):
    """FORK-SECURITY-AC06: a failed child gives one ReviewError line, no traceback."""

    def test_FORK_SECURITY_AC06_missing_program_is_a_review_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ReviewError) as caught:
            specone_cli.subprocess_runner(
                ["no-such-program-xyz", PR_FILE_NAME], cwd=Path(tmp), timeout=5
            )
        self.assertNotIn(PR_FILE_NAME, str(caught.exception))

    def test_FORK_SECURITY_AC06_timeout_is_a_review_error(self) -> None:
        argv = [sys.executable, "-c", "import time; time.sleep(5)", PR_FILE_NAME]
        with tempfile.TemporaryDirectory() as tmp:
            for run in (
                lambda: specone_cli.subprocess_runner(argv, cwd=Path(tmp), timeout=0.2),
                lambda: specone_cli.subprocess_bytes_runner(
                    argv, cwd=Path(tmp), timeout=0.2, stdin=b""
                ),
            ):
                with self.subTest(run=run), self.assertRaises(ReviewError) as caught:
                    run()
                self.assertNotIn(PR_FILE_NAME, str(caught.exception))


class FetchShaTest(unittest.TestCase):
    """FORK-SECURITY-AC05: only commit SHAs reach `git fetch`, never an option."""

    def test_FORK_SECURITY_AC05_fetch_refuses_a_non_sha(self) -> None:
        calls: list[list[str]] = []

        def runner(argv, *, cwd, timeout):  # type: ignore[no-untyped-def]
            calls.append(list(argv))
            return specone_cli.Completed(0, "", "")

        git = Git(Path("."), runner=runner)
        with self.assertRaises(ReviewError):
            git.fetch("--upload-pack=touch x")
        self.assertEqual(calls, [])
        git.fetch("a" * 40)
        self.assertEqual(len(calls), 1)


class ConfigSymlinkTest(unittest.TestCase):
    """FORK-SECURITY-AC05: the workspace config is never read through a symlink."""

    def test_FORK_SECURITY_AC05_symlinked_config_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.toml"
            outside.write_text('specs_dir = "elsewhere"\n', encoding="utf-8")
            (root / ".specone").mkdir()
            (root / ".specone" / "config.toml").symlink_to(outside)
            self.assertIsNone(inputs.config_specs_dir(root))
