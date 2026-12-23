"""Tests that a full review closes a finding fixed before it was recorded (spec: FIX-FIRST).

A reviewer may claim an open finding fixed (`"fixed": true`, `same_as`,
evidence) in an end review at a commit newer than the finding's last report;
the claim closes the finding once both lenses have a clean end review at that
commit (AC01). Every other case keeps it open with a reason, and a bad claim
is refused (AC02). Unclaimed findings keep the FINDINGS-CLOSE rule (AC03).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import spec_rel
from tests.git_support import git, git_env
from tests.test_findings_close import CONFIG, CloseCase, finding
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
EVIDENCE = "src/a.py:1 now reads `x = 1`; the check is gone."


def claim(target: str = "F1", **fields: Any) -> dict[str, Any]:
    """One fixed claim on `target`."""
    item: dict[str, Any] = {"fixed": True, "same_as": target, "evidence": EVIDENCE}
    item.update(fields)
    return item


class ClaimCase(CloseCase):
    """CloseCase with commits, a raw add and the stored finding."""

    def commit(self, root: Path, name: str = "src/b.py", env: dict[str, str] | None = None) -> str:
        path = root / name
        path.write_text(path.read_text("utf-8") + "z = 0\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "change", env=env)
        return git(root, "rev-parse", "HEAD")

    def raw(
        self, root: Path, items: list[dict[str, Any]], lens: str = "security", *extra: str
    ) -> tuple[int, dict[str, Any]]:
        source = self.tmp() / "input.json"
        source.write_text(json.dumps(items), encoding="utf-8")
        args = ("findings", "add", SPEC, "--lens", lens, "--input", str(source), *extra)
        return self.cli(root, *args)

    def sarif(self, root: Path) -> str:
        return (root / spec_rel(SPEC, "review.sarif")).read_text("utf-8")

    def claimed(self, root: Path) -> tuple[str, dict[str, Any]]:
        """F1 recorded at the base commit, then claimed by security at a new commit R."""
        self.add(root, [finding()])
        head = self.commit(root)
        return head, self.add(root, [claim()])


class CloseAC01Test(ClaimCase):
    """FIX-FIRST-AC01: a fixed claim closes after a full two-lens review."""

    def test_FIX_FIRST_AC01_claim_stored_then_other_lens_at_r_closes(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            head, payload = self.claimed(root)
            f1 = self.status(payload)
            self.assertEqual(f1["status"], "open")
            stored = f1["fix_claim"]
            self.assertEqual(
                (stored["lens"], stored["commit"], stored["evidence"]), ("security", head, EVIDENCE)
            )
            self.assertTrue(stored["at"])
            payload = self.add(root, [], lens="spec-compliance")
            f1 = self.status(payload)
            self.assertEqual(f1["status"], "fixed")
            self.assertEqual(payload["fixed"], ["F1"])
            self.assertEqual(f1["fixed_by"]["commit"], head)
            self.assertIs(f1["fixed_by"]["claim"], True)

    def test_FIX_FIRST_AC01_other_lens_already_at_r_closes_at_once(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            head = self.commit(root)
            self.add(root, [], lens="spec-compliance")
            payload = self.add(root, [claim()])
            f1 = self.status(payload)
            self.assertEqual(f1["status"], "fixed")
            self.assertEqual(f1["fixed_by"]["lens"], "security")
            self.assertEqual(f1["fixed_by"]["commit"], head)
            self.assertIs(f1["fixed_by"]["claim"], True)

    def test_FIX_FIRST_AC01_changed_code_closes_at_once_as_today(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.commit(root, "src/a.py")
            payload = self.add(root, [claim()])
            self.assertEqual(self.status(payload)["status"], "fixed")
            self.assertEqual(payload["fixed"], ["F1"])

    def test_FIX_FIRST_AC01_seen_commit_is_the_reporting_head(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            base = git(root, "rev-parse", "HEAD")
            payload = self.add(root, [finding()])
            self.assertEqual(self.status(payload)["seen_commit"], base)
            head = self.commit(root)
            payload = self.add(root, [finding()])
            self.assertEqual(self.status(payload)["seen_commit"], head)

    def test_FIX_FIRST_AC01_without_seen_commit_uses_first_seen_commit(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.edit_finding(root, seen_commit=None)
            later = {**git_env(), "GIT_COMMITTER_DATE": "2099-01-01T00:00:00Z"}
            head = self.commit(root, env=later)  # after first_seen: base is S
            payload = self.add(root, [claim()])
            self.assertEqual(self.status(payload)["fix_claim"]["commit"], head)


class KeptOpenAC02Test(ClaimCase):
    """FIX-FIRST-AC02: a claim that cannot close keeps the finding open."""

    def test_FIX_FIRST_AC02_claim_at_the_reported_commit(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            payload = self.add(root, [claim()])
            f1 = self.status(payload)
            self.assertEqual(f1["status"], "open")
            self.assertNotIn("fix_claim", f1)
            reason = "claim at the reported commit"
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": reason}])

    def test_FIX_FIRST_AC02_claim_waits_for_the_other_lens(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            _, payload = self.claimed(root)
            reason = "claim waits for the other lens"
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": reason}])

    def test_FIX_FIRST_AC02_claim_dropped_at_another_commit_or_dirty(self) -> None:
        cases = ("another commit", "dirty")
        for case in cases:
            with self.subTest(case=case), mock.patch.dict(os.environ, git_env(), clear=True):
                root = self.repo()
                self.claimed(root)
                if case == "another commit":
                    self.commit(root)
                else:
                    (root / "src/b.py").write_text("y = 9\n", encoding="utf-8")
                payload = self.add(root, [], lens="spec-compliance")
                f1 = self.status(payload)
                self.assertEqual(f1["status"], "open")
                self.assertNotIn("fix_claim", f1)
                self.assertIn({"id": "F1", "reason": "claim dropped"}, payload["kept_open"])

    def test_FIX_FIRST_AC02_claim_in_a_dirty_review_is_dropped(self) -> None:
        # FIX-FIRST-AC02: the claiming end review itself is dirty: no claim is stored.
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.commit(root)
            (root / "src/b.py").write_text("y = 9\n", encoding="utf-8")
            payload = self.add(root, [claim()])
            f1 = self.status(payload)
            self.assertEqual(f1["status"], "open")
            self.assertNotIn("fix_claim", f1)
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "claim dropped"}])

    def test_FIX_FIRST_AC02_claim_needs_git(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.project(config=CONFIG, extra={"src/a.py": "x = 1\n"})
            self.add(root, [finding()])
            payload = self.add(root, [claim()])
            self.assertEqual(self.status(payload)["status"], "open")
            reason = "claim needs git"
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": reason}])

    def test_FIX_FIRST_AC02_bad_claims_are_refused_and_nothing_written(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.add(root, [finding(slug="other-lens")], lens="spec-compliance")
            self.add(root, [finding(slug="gone", file="src/b.py")])
            self.commit(root, "src/b.py")
            self.add(root, [finding()])  # F3 (src/b.py) is now fixed
            before = self.sarif(root)
            cases: dict[str, tuple[dict[str, Any], tuple[str, ...]]] = {
                "task run": (claim(), ("--task", "1.1")),
                "no same_as": ({"fixed": True, "evidence": EVIDENCE}, ()),
                "empty evidence": (claim(evidence=" "), ()),
                "not open": (claim("F3"), ()),
                "other lens": (claim("F2"), ()),
                "not true": (claim(fixed="yes"), ()),
            }
            for name, (item, extra) in cases.items():
                with self.subTest(case=name):
                    code, payload = self.raw(root, [item], "security", *extra)
                    self.assertEqual(code, 1, payload)
                    self.assertIn("fixed", [e["field"] for e in payload["errors"]])
                    self.assertEqual(self.sarif(root), before)

    def test_FIX_FIRST_AC02_report_or_silence_removes_the_claim(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            head, _ = self.claimed(root)
            payload = self.add(root, [finding()])
            f1 = self.status(payload)
            self.assertNotIn("fix_claim", f1)
            self.assertEqual(f1["seen_commit"], head)
            self.commit(root)
            self.add(root, [claim()])
            payload = self.add(root, [])
            self.assertNotIn("fix_claim", self.status(payload))
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "file unchanged"}])


class UnclaimedAC03Test(ClaimCase):
    """FIX-FIRST-AC03: unclaimed findings keep today's rule."""

    def test_FIX_FIRST_AC03_full_review_without_claim_keeps_it_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.commit(root)
            self.add(root, [], lens="spec-compliance")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "file unchanged"}])

    def test_FIX_FIRST_AC03_reviewers_recheck_open_findings(self) -> None:
        skill = " ".join((REPO / "plugin/skills/review/SKILL.md").read_text("utf-8").split())
        self.assertIn("open_findings", skill)
        self.assertIn('"fixed": true', skill)
        copies = (
            "plugin/agents/reviewer-spec-compliance.md",
            "plugin/agents/reviewer-security.md",
            "plugin/cli/src/specone/templates/skills/specone-review/references/"
            "reviewer-spec-compliance.md",
            "plugin/cli/src/specone/templates/skills/specone-review/references/"
            "reviewer-security.md",
        )
        for rel in copies:
            text = " ".join((REPO / rel).read_text("utf-8").split())
            for phrase in ("re-check each open finding at its `file:line`", '"fixed": true'):
                self.assertIn(phrase, text, rel)
