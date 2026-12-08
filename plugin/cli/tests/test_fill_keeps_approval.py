"""FILL-KEEPS-APPROVAL: `map --fill` never makes an approval stale."""

from __future__ import annotations

import contextlib
import json
import unittest
from pathlib import Path
from typing import Any

from tests.support import run_cli
from tests.test_map import FillAC05Test, spec_file


class FillKeepsApprovalAC01Test(FillAC05Test):
    """FILL-KEEPS-APPROVAL-AC01: an approved spec's tests list is kept."""

    def cli(self, root: Path, *argv: str) -> tuple[int, dict[str, Any]]:
        """Runs a specone command with `--json` in the project.

        Args:
            root: The project root.
            *argv: The command and its arguments.

        Returns:
            The exit code and the payload.
        """
        with contextlib.chdir(root):
            code, out, _err = run_cli([*argv, "--json"])
        payload: dict[str, Any] = json.loads(out)
        return code, payload

    def approve(self, root: Path) -> None:
        """Moves DEMO to spec_review and approves it."""
        code, payload = self.cli(root, "state", "set", "DEMO", "spec_review", "--by", "t")
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "approve", "DEMO", "--by", "owner")
        self.assertEqual(code, 0, payload)

    def test_FILL_KEEPS_APPROVAL_AC01_approved_spec_keeps_tests(self) -> None:
        # FILL-KEEPS-APPROVAL-AC01: tests stays as approved, the test file is
        # reported, the approval is not stale, and code is still filled.
        root = self.branch_project()
        self.approve(root)
        before = (root / spec_file("DEMO")).read_text(encoding="utf-8")
        code, payload = self.fill(root)
        self.assertEqual(code, 0, payload)
        fill = payload["fill"]
        self.assertEqual(fill["code"], ["src/b.py"])
        self.assertEqual(fill["tests"], [])
        self.assertEqual(fill["tests_left_out"], ["tests/test_b.py"])
        after = (root / spec_file("DEMO")).read_text(encoding="utf-8")
        self.assertIn("tests: []", after)
        self.assertEqual(after, before.replace("code: [src/a.py]", "code: [src/a.py, src/b.py]"))
        _code, report = self.cli(root, "validate", "DEMO")
        self.assertNotIn("approval_stale", {i["code"] for i in report["issues"]}, report)

    def test_FILL_KEEPS_APPROVAL_AC01_unapproved_spec_fills_tests(self) -> None:
        # FILL-KEEPS-APPROVAL-AC01: with no approval, tests is filled as before
        # and nothing is left out.
        root = self.branch_project()
        code, payload = self.fill(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["fill"]["tests"], ["tests/test_b.py"])
        self.assertEqual(payload["fill"].get("tests_left_out"), [])


if __name__ == "__main__":
    unittest.main()
