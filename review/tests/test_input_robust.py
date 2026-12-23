"""Tests for the review Action's bad input handling (spec: INPUT-ROBUST-AC09).

A whole-number input with too many digits, and an event payload of the wrong
shape, end in one clear error line, never a traceback; `python3 -m
specone_review.cli --version` prints the version.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from specone_review import __version__, cli
from specone_review.errors import InputError
from specone_review.inputs import parse_inputs
from tests.test_action_io import input_env, pull_request_payload

SRC = Path(__file__).resolve().parents[1] / "src"


class ReviewInputsAC09Test(unittest.TestCase):
    """INPUT-ROBUST-AC09: the review Action refuses bad input without a traceback."""

    def test_INPUT_ROBUST_AC09_long_number_is_invalid_input(self) -> None:
        for name, minimum in (("max-files", 1), ("max-comments", 0)):
            with self.subTest(name=name):
                env = input_env(**{name.replace("-", "_"): "9" * 5000})
                with self.assertRaises(InputError) as caught:
                    parse_inputs(env, None)
                self.assertEqual(caught.exception.exit_code, 2)
                message = str(caught.exception)
                self.assertIn(f"`{name}`", message)
                self.assertIn(f"a whole number of at least {minimum}", message)
        self.assertEqual(parse_inputs(input_env(max_files="999999999"), None).max_files, 999999999)

    def run_main(self, payload: Any) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "event.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            env = {
                **input_env(),
                "GITHUB_EVENT_NAME": "pull_request",
                "GITHUB_EVENT_PATH": str(path),
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_WORKSPACE": tmp,
            }
            err = io.StringIO()
            with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stderr(err):
                code = cli.main([])
        return code, err.getvalue()

    def test_INPUT_ROBUST_AC09_bad_payload_shapes_one_line_exit_1(self) -> None:
        no_head = pull_request_payload(fork=False)
        del no_head["pull_request"]["head"]
        no_sha = pull_request_payload(fork=False)
        del no_sha["pull_request"]["base"]["sha"]
        bad_number = pull_request_payload(fork=False)
        bad_number["pull_request"]["number"] = "7x"
        for name, payload in (
            ("list", [1, 2]),
            ("no head", no_head),
            ("no base sha", no_sha),
            ("bad number", bad_number),
        ):
            with self.subTest(name=name):
                code, err = self.run_main(payload)
                self.assertEqual(code, 1, err)
                lines = err.splitlines()
                self.assertEqual(len(lines), 1, err)
                self.assertTrue(
                    lines[0].startswith("specone-review: error: cannot read the event payload: "),
                    err,
                )

    def test_INPUT_ROBUST_AC09_module_version(self) -> None:
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        done = subprocess.run(
            [sys.executable, "-m", "specone_review.cli", "--version"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
            timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(__version__, done.stdout)
