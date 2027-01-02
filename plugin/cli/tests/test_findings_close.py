"""Tests that a finding closes only when its code changed (spec: FINDINGS-CLOSE).

An empty review must not close open findings whose code did not change, and
every closure names the review that closed it.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import spec_rel
from tests.git_support import git, git_env
from tests.test_workflow import AC1, SPEC, GuardHelpers

CONFIG = '[[apps]]\nname = "app"\npath = "."\ntest = "true"\n'


def finding(**fields: Any) -> dict[str, Any]:
    """One reviewer finding in src/a.py, line 1, unless overridden."""
    item: dict[str, Any] = {
        "severity": "blocker",
        "slug": "bad-check",
        "file": "src/a.py",
        "line": 1,
        "summary": "The check is wrong.",
        "evidence": "x = 1",
        "verified": False,
    }
    item.update(fields)
    return item


class CloseCase(GuardHelpers):
    """DEMO with src/a.py and src/b.py committed in a new git repository."""

    def repo(self) -> Path:
        root = self.project(
            config=CONFIG,
            extra={"src/a.py": "x = 1\n", "src/b.py": "y = 1\n", "tests/t.py": f"# {AC1}\n"},
        )
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        return root

    def add(
        self, root: Path, items: list[dict[str, Any]], lens: str = "security"
    ) -> dict[str, Any]:
        source = self.tmp() / "input.json"
        source.write_text(json.dumps(items), encoding="utf-8")
        code, payload = self.cli(
            root, "findings", "add", SPEC, "--lens", lens, "--input", str(source)
        )
        self.assertEqual(code, 0, payload)
        return payload

    def edit_finding(self, root: Path, **changes: Any) -> None:
        path = root / spec_rel(SPEC, "review.sarif")
        sarif = json.loads(path.read_text("utf-8"))
        props = sarif["runs"][0]["results"][0]["properties"]
        for key, value in changes.items():
            if value is None:
                props.pop(key, None)
            else:
                props[key] = value
        path.write_text(json.dumps(sarif), encoding="utf-8")

    def status(self, payload: dict[str, Any], finding_id: str = "F1") -> dict[str, Any]:
        return dict(next(f for f in payload["findings"] if f["id"] == finding_id))


class UnchangedAC01Test(CloseCase):
    """FINDINGS-CLOSE-AC01: unchanged code keeps a finding open."""

    def test_FINDINGS_CLOSE_AC01_empty_review_keeps_blocker_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "file unchanged"}])
            self.assertEqual(payload["fixed"], [])
            self.assertIn("F1", payload["open_blockers"])

    def test_FINDINGS_CLOSE_AC01_uncommitted_file_unchanged_stays_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            (root / "src/a.py").write_text("x = 2\n", encoding="utf-8")
            self.add(root, [finding()])
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")


class ChangedAC02Test(CloseCase):
    """FINDINGS-CLOSE-AC02: changed code closes a finding."""

    def test_FINDINGS_CLOSE_AC02_changed_file_closes(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            (root / "src/a.py").write_text("x = 3\n", encoding="utf-8")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")
            self.assertEqual(payload["fixed"], ["F1"])
            self.assertEqual(payload["kept_open"], [])

    def test_FINDINGS_CLOSE_AC02_deleted_file_closes(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            (root / "src/a.py").unlink()
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")


class AcOnlyAC03Test(CloseCase):
    """FINDINGS-CLOSE-AC03: a finding without a file."""

    def test_FINDINGS_CLOSE_AC03_ac_only_needs_a_feature_change(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            item = finding(ac=AC1)
            del item["file"], item["line"]
            self.add(root, [item])
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(
                payload["kept_open"], [{"id": "F1", "reason": "no feature file changed"}]
            )
            (root / "src/b.py").write_text("y = 2\n", encoding="utf-8")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")


class FixedByAC04Test(CloseCase):
    """FINDINGS-CLOSE-AC04: each closure names its review."""

    def test_FINDINGS_CLOSE_AC04_fixed_by_names_the_review(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            payload = self.add(root, [finding()])
            self.assertIsNone(self.status(payload)["fixed_by"])
            (root / "src/a.py").write_text("x = 3\n", encoding="utf-8")
            payload = self.add(root, [])
            closed = self.status(payload)
            head = git(root, "rev-parse", "HEAD")
            self.assertEqual(
                closed["fixed_by"],
                {"lens": "security", "task": None, "at": closed["fixed_at"], "commit": head},
            )
            sarif = json.loads((root / spec_rel(SPEC, "review.sarif")).read_text("utf-8"))
            props = sarif["runs"][0]["results"][0]["properties"]
            self.assertEqual(props["fixed_by"]["lens"], "security")

    def test_FINDINGS_CLOSE_AC04_waived_finding_has_null_fixed_by(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            code, payload = self.cli(
                root, "findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", "owner",
                "--reason", "ok",
            )  # fmt: skip
            self.assertEqual(code, 0, payload)
            self.assertIsNone(self.status(payload)["fixed_by"])
            self.assertEqual(payload["kept_open"], [])


class ResetAC05Test(CloseCase):
    """FINDINGS-CLOSE-AC05: the baseline moves with each report."""

    def test_FINDINGS_CLOSE_AC05_reopened_needs_a_new_change(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            (root / "src/a.py").write_text("x = 3\n", encoding="utf-8")
            self.add(root, [])
            payload = self.add(root, [finding()])
            reopened = self.status(payload)
            self.assertEqual(reopened["status"], "open")
            self.assertIsNone(reopened["fixed_at"])
            self.assertIsNone(reopened["fixed_by"])
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")


class OlderAC06Test(CloseCase):
    """FINDINGS-CLOSE-AC06: findings recorded before this change."""

    def test_FINDINGS_CLOSE_AC06_older_unchanged_stays_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.edit_finding(root, baseline=None, first_seen="2099-01-01T00:00:00Z")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")

    def test_FINDINGS_CLOSE_AC06_older_changed_closes(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.edit_finding(root, baseline=None, first_seen="2099-01-01T00:00:00Z")
            (root / "src/a.py").write_text("x = 3\n", encoding="utf-8")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")

    def test_FINDINGS_CLOSE_AC06_older_moved_out_of_the_code_closes(self) -> None:
        # FINDINGS-CLOSE-AC06: the old path of a move counts as changed, also when
        # the new path is a specone file that never counts.
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            item = finding(ac=AC1)
            del item["file"], item["line"]
            self.add(root, [item])
            self.edit_finding(root, baseline=None, first_seen="2098-01-01T00:00:00Z")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "review")
            (root / ".specone/knowledge").mkdir(parents=True, exist_ok=True)
            git(root, "mv", "src/a.py", ".specone/knowledge/a.md")
            later = {**os.environ, "GIT_COMMITTER_DATE": "2099-01-01T00:00:00Z"}
            subprocess.run(["git", "commit", "-qm", "move"], cwd=root, env=later, check=True)
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")

    def test_FINDINGS_CLOSE_AC06_older_without_commit_closes_as_before(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.edit_finding(root, baseline=None, first_seen="2000-01-01T00:00:00Z")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")

    def test_FINDINGS_CLOSE_AC06_invalid_baseline_stays_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.edit_finding(root, baseline="garbage")
            (root / "src/a.py").write_text("x = 3\n", encoding="utf-8")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "baseline unknown"}])


class ReviewFixesTest(CloseCase):
    """FINDINGS-CLOSE-AC02 to FINDINGS-CLOSE-AC06: cases the reviews found."""

    def test_FINDINGS_CLOSE_AC03_other_specs_review_file_counts(self) -> None:
        # Only this spec's own review.sarif is left out of the feature state.
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            item = finding(ac=AC1)
            del item["file"], item["line"]
            self.add(root, [item])
            other = root / "specs/features/other/review.sarif"
            other.parent.mkdir(parents=True)
            other.write_text("{}\n", encoding="utf-8")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")

    def test_FINDINGS_CLOSE_AC03_new_commit_closes_ac_only(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            item = finding(ac=AC1)
            del item["file"], item["line"]
            self.add(root, [item])
            (root / "src/b.py").write_text("y = 2\n", encoding="utf-8")
            git(root, "add", "src/b.py")
            git(root, "commit", "-q", "-m", "change b")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")

    def test_FINDINGS_CLOSE_AC06_bad_baseline_value_stays_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.edit_finding(root, baseline={"file_sha256": 5})
            (root / "src/a.py").write_text("x = 3\n", encoding="utf-8")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "baseline unknown"}])

    def test_FINDINGS_CLOSE_AC02_symlinked_file_closes_after_change(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            (root / "src/link.py").symlink_to("a.py")
            self.add(root, [finding(file="src/link.py")])
            (root / "src/a.py").write_text("x = 9\n", encoding="utf-8")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "fixed")

    def test_FINDINGS_CLOSE_AC06_stored_path_outside_project_stays_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            self.edit_finding(root, file="../outside.py")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "baseline unknown"}])

    def test_FINDINGS_CLOSE_AC06_older_outside_path_stays_open(self) -> None:
        # FINDINGS-CLOSE-AC06 with the FIX-BATCH-THREE Constraints (F32): a first
        # sighting before any commit would close the finding "as before", so
        # only the rule "a stored path that leaves the project keeps a finding
        # open" can keep it open here.
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            (root.parent / "outside.py").write_text("z = 1\n", encoding="utf-8")
            self.add(root, [finding()])
            self.edit_finding(
                root, baseline=None, file="../outside.py", first_seen="2000-01-01T00:00:00Z"
            )
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "baseline unknown"}])

    def test_FINDINGS_CLOSE_AC06_older_unreadable_git_state_stays_open(self) -> None:
        from specone.workflow import DIRTY_UNKNOWN

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            item = finding(ac=AC1)
            del item["file"], item["line"]
            self.add(root, [item])
            self.edit_finding(root, baseline=None, first_seen="2099-01-01T00:00:00Z")
            with mock.patch("specone.context.uncommitted_files", return_value=[DIRTY_UNKNOWN]):
                payload = self.add(root, [])
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "baseline unknown"}])

    def test_FINDINGS_CLOSE_AC04_task_and_waive_and_sarif_null(self) -> None:
        # FINDINGS-CLOSE-AC04 (amended by WAIVE-ONE): accept removed; a waived finding.
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            source = self.tmp() / "task.json"
            source.write_text(json.dumps([finding(lens="task")]), encoding="utf-8")
            code, payload = self.cli(
                root,
                "findings",
                "add",
                SPEC,
                "--lens",
                "task",
                "--task",
                "1.1",
                "--input",
                str(source),
            )
            self.assertEqual(code, 0, payload)
            (root / "src/a.py").write_text("x = 3\n", encoding="utf-8")
            source.write_text("[]", encoding="utf-8")
            code, payload = self.cli(
                root,
                "findings",
                "add",
                SPEC,
                "--lens",
                "task",
                "--task",
                "1.1",
                "--input",
                str(source),
            )
            self.assertEqual(self.status(payload)["fixed_by"]["task"], "1.1")
            payload = self.add(root, [finding(slug="other", severity="major")])
            code, payload = self.cli(
                root, "findings", "waive", SPEC, "F2", "--type", "accepted-risk", "--by",
                "owner", "--reason", "ok",
            )  # fmt: skip
            self.assertEqual(code, 0, payload)
            self.assertIsNone(self.status(payload, "F2")["fixed_by"])
            sarif = json.loads((root / spec_rel(SPEC, "review.sarif")).read_text("utf-8"))
            props = {r["properties"]["id"]: r["properties"] for r in sarif["runs"][0]["results"]}
            self.assertIn("fixed_by", props["F2"])
            self.assertIsNone(props["F2"]["fixed_by"])

    def test_FINDINGS_CLOSE_AC06_older_ac_only_and_outside_git(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            item = finding(ac=AC1)
            del item["file"], item["line"]
            self.add(root, [item])
            self.edit_finding(root, baseline=None, first_seen="2099-01-01T00:00:00Z")
            payload = self.add(root, [])
            self.assertEqual(self.status(payload)["status"], "open")
        plain = self.project(config=CONFIG, extra={"src/a.py": "x = 1\n"})
        self.add(plain, [finding()])
        self.edit_finding(plain, baseline=None)
        payload = self.add(plain, [])
        self.assertEqual(self.status(payload)["status"], "fixed")

    def test_FINDINGS_CLOSE_AC06_ac_only_with_baseline_outside_git_stays_open(self) -> None:
        # FINDINGS-CLOSE-AC06 with the FIX-BATCH-THREE Constraints (F33): outside
        # git an AC-only finding that keeps its baseline has no feature state to
        # compare, so an empty review of its lens keeps it open.
        with mock.patch.dict(os.environ, git_env(), clear=True):
            plain = self.project(config=CONFIG, extra={"src/a.py": "x = 1\n"})
            item = finding(ac=AC1)
            del item["file"], item["line"]
            self.add(plain, [item])
            payload = self.add(plain, [])
            self.assertEqual(self.status(payload)["status"], "open")
            self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "baseline unknown"}])
