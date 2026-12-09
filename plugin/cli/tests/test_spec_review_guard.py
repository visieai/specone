"""SPEC-REVIEW-GUARD: a spec with validation errors cannot enter spec review."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import json_out, spec_md, write_state
from tests.support import make_project

SPEC = "GUARDED"
GUARDED_AC = SPEC + "-AC" + "01"  # built from parts: not a real AC (TEST-HYGIENE-AC03)
TEMPLATE_AC = (
    f"### {GUARDED_AC}: <short title>\n\n- **Given** ...\n- **When** ...\n- **Then** ...\n"
)


class SpecReviewGuardAC01Test(unittest.TestCase):
    """SPEC-REVIEW-GUARD-AC01: a draft with errors stays out of review."""

    def project(self, text: str) -> Path:
        """Builds a project with spec GUARDED in `draft`.

        Args:
            text: The spec.md text.

        Returns:
            The project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = make_project(
            tmp, {".specone/config.toml": "", f"specs/features/{SPEC.lower()}/spec.md": text}
        )
        write_state(root, SPEC, state="draft")
        return root

    def move(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone state set GUARDED spec_review`.

        Args:
            root: The project root.
            *extra: More options.

        Returns:
            The exit code and the JSON payload.
        """
        argv = ["state", "set", SPEC, "spec_review", "--by", "tester", *extra]
        return json_out([*argv, "--root", str(root)])

    def state_of(self, root: Path) -> str:
        """Reads the spec's state through the CLI.

        Args:
            root: The project root.

        Returns:
            The state name.
        """
        _code, payload = json_out(["state", "get", SPEC, "--root", str(root)])
        return str(payload["state"])

    def template_draft(self) -> Path:
        """A project whose only AC is still the template.

        Returns:
            The project root.
        """
        valid = spec_md(SPEC, acs=1)
        head, _sep, _rest = valid.partition(f"### {GUARDED_AC}")
        return self.project(head + TEMPLATE_AC)

    def test_SPEC_REVIEW_GUARD_AC01_template_draft_is_refused(self) -> None:
        # SPEC-REVIEW-GUARD-AC01: validation errors refuse the move, each one is
        # named, and the state stays `draft`.
        root = self.template_draft()
        code, payload = self.move(root)
        self.assertEqual(code, 1, payload)
        refusals = [r for r in payload.get("refusals", []) if r["code"] == "validation_errors"]
        self.assertTrue(refusals, payload)
        self.assertTrue(any("placeholder_text" in r["message"] for r in refusals), refusals)
        self.assertTrue(all(r["forceable"] is False for r in refusals), refusals)
        self.assertEqual(self.state_of(root), "draft")

    def test_SPEC_REVIEW_GUARD_AC01_force_does_not_override(self) -> None:
        # SPEC-REVIEW-GUARD Constraints: the refusal cannot be forced.
        root = self.template_draft()
        code, payload = self.move(root, "--force", "--note", "try")
        self.assertNotEqual(code, 0, payload)
        self.assertEqual(self.state_of(root), "draft")

    def test_SPEC_REVIEW_GUARD_AC01_valid_spec_moves_as_before(self) -> None:
        # SPEC-REVIEW-GUARD-AC01: no errors (warnings such as untested_ac allowed):
        # the move to spec_review works as before.
        root = self.project(spec_md(SPEC, acs=1))
        code, payload = self.move(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.state_of(root), "spec_review")

    def test_SPEC_REVIEW_GUARD_AC01_stale_approval_may_reopen(self) -> None:
        # SPEC-REVIEW-GUARD-AC01: `approval_stale` alone does not block the move;
        # moving to spec_review is what clears it (the reopen path).
        root = self.project(spec_md(SPEC, acs=1))
        self.assertEqual(self.move(root)[0], 0)
        code, payload = json_out(["approve", SPEC, "--by", "owner", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        spec = root / "specs" / "features" / SPEC.lower() / "spec.md"
        spec.write_text(
            spec.read_text(encoding="utf-8").replace("Behaviour 1", "Behaviour one"),
            encoding="utf-8",
            newline="\n",
        )
        _vcode, report = json_out(["validate", SPEC, "--root", str(root)])
        self.assertIn("approval_stale", {i["code"] for i in report["issues"]}, report)
        code, payload = self.move(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.state_of(root), "spec_review")

    def test_SPEC_REVIEW_GUARD_AC01_reopen_from_reviewing_with_untested_acs(self) -> None:
        # SPEC-REVIEW-GUARD-AC01: judged as in spec_review, `untested_ac` (an error
        # only because `reviewing` requires tests) does not block reopening.
        root = self.project(spec_md(SPEC, acs=1))
        write_state(root, SPEC, state="reviewing")
        _vcode, report = json_out(["validate", SPEC, "--root", str(root)])
        errors = {i["code"] for i in report["issues"] if i["severity"] == "error"}
        self.assertIn("untested_ac", errors, report)
        code, payload = self.move(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.state_of(root), "spec_review")


if __name__ == "__main__":
    unittest.main()
