"""REVIEW-BASE: a reopened spec's review covers only its own branch."""

from __future__ import annotations

import unittest

from tests.git_support import commit_all, git
from tests.test_skill_review import ReviewCase


class ReviewBaseAC01Test(ReviewCase):
    """REVIEW-BASE-AC01: an older last review does not widen the review."""

    def review_on_branch(self) -> str:
        """Builds and reviews a first change on the spec's branch, then merges it.

        Returns:
            The commit of that first review.
        """
        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "src" / "app.py").write_text("print('one')\n", encoding="utf-8")
        reviewed = commit_all(self.root, "one")
        self.assertEqual(self.add("spec-compliance", [])[0], 0)
        commit_all(self.root, "review")
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--ff-only", "specone/demo")
        git(self.root, "branch", "-q", "-D", "specone/demo")
        return reviewed

    def test_REVIEW_BASE_AC01_older_last_review_uses_the_merge_base(self) -> None:
        # REVIEW-BASE-AC01: main moved on after the last review; the reopened
        # spec's new branch is reviewed from its merge base with main, so only
        # the branch's own files are in scope.
        reviewed = self.review_on_branch()
        (self.root / "other.py").write_text("x = 1\n", encoding="utf-8")
        newer_main = commit_all(self.root, "other work on main")
        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "src" / "fix.py").write_text("y = 2\n", encoding="utf-8")
        commit_all(self.root, "fix")

        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["last_review"]["commit"], reviewed)
        self.assertEqual((payload["base"], payload["base_from"]), (newer_main, "merge_base:main"))
        self.assertEqual(payload["changed_files"], ["src/fix.py"])

    def test_REVIEW_BASE_AC01_last_review_at_the_merge_base_stays(self) -> None:
        # REVIEW-BASE-AC01: when the last review is the merge base itself (a
        # review before the branch's first commit), the base stays the last review.
        git(self.root, "switch", "-q", "-c", "specone/demo")
        self.assertEqual(self.add("spec-compliance", [])[0], 0)
        (self.root / "src" / "fix.py").write_text("y = 2\n", encoding="utf-8")
        git(self.root, "add", "src/fix.py")
        git(self.root, "commit", "-q", "-m", "fix")

        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["base"], payload["base_from"]), (self.main, "last_review"))
        self.assertIn("src/fix.py", payload["changed_files"])

    def test_REVIEW_BASE_AC01_newer_last_review_stays(self) -> None:
        # REVIEW-BASE-AC01: a last review made on the branch (newer than the
        # merge base) stays the base, as before.
        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "src" / "app.py").write_text("print('one')\n", encoding="utf-8")
        reviewed = commit_all(self.root, "one")
        self.assertEqual(self.add("spec-compliance", [])[0], 0)
        commit_all(self.root, "review")
        (self.root / "src" / "fix.py").write_text("y = 2\n", encoding="utf-8")
        commit_all(self.root, "fix")

        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["base"], payload["base_from"]), (reviewed, "last_review"))


if __name__ == "__main__":
    unittest.main()
