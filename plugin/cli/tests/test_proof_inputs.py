"""Tests that the proof inputs cannot change unseen (spec: PROOF-INPUTS).

The spec's `test`/`tests` front matter is covered by the approval (AC01,
AC02), and `.specone/config.toml` counts as a feature file for done, verify
and review (AC03 to AC05).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import read_state, spec_md, spec_rel, state_file, write_state
from tests.git_support import git, git_env
from tests.test_workflow import AC1, AC2, SPEC, GuardHelpers, path_to, run

CONFIG = '[[apps]]\nname = "app"\npath = "."\ntest = "true"\n'


def spec_with(test: str | None = None, tests: str | None = None) -> str:
    """Returns DEMO's spec.md with the given `test` and `tests` front matter."""
    extra = ""
    if test is not None:
        extra += f"test: {test}\n"
    if tests is not None:
        extra += f"tests: {tests}\n"
    return spec_md(SPEC).replace("owner: tester\n", f"owner: tester\n{extra}", 1)


class ApprovalCase(GuardHelpers):
    """A DEMO spec approved with `specone approve`."""

    def approved(self, text: str) -> Path:
        """Writes DEMO with `text`, moves it to spec_review and approves it."""
        root = self.project(spec=text, config=CONFIG)
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.cli(root, "approve", SPEC, "--by", "owner")
        self.assertEqual(code, 0, payload)
        return root

    def stale_issue(self, root: Path) -> dict[str, Any] | None:
        """Returns the `approval_stale` issue of `specone validate`, if any."""
        _code, payload = self.cli(root, "validate", SPEC)
        found = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        return found[0] if found else None


class TestFieldsAC01Test(ApprovalCase):
    """PROOF-INPUTS-AC01: the approval covers the spec's `test` and `tests`."""

    def test_PROOF_INPUTS_AC01_approve_records_test_hash(self) -> None:
        root = self.approved(spec_with(test="make test"))
        approval = read_state(root, SPEC)["approval"]
        self.assertRegex(approval["test_hash"], r"^[0-9a-f]{64}$")
        self.assertIsNone(self.stale_issue(root))

    def test_PROOF_INPUTS_AC01_changed_test_is_stale_and_named(self) -> None:
        root = self.approved(spec_with(test="make test"))
        (root / spec_rel(SPEC)).write_text(spec_with(test='"true"'), encoding="utf-8")
        issue = self.stale_issue(root)
        self.assertIsNotNone(issue)
        assert issue is not None
        self.assertEqual(issue["severity"], "error")
        self.assertIn("`test`", issue["message"])
        self.assertNotIn("`tests`", issue["message"])
        code, payload = self.move(root, SPEC, "planned")
        self.assertEqual(code, 1, payload)
        self.assertIn("approval_stale", self.codes(payload["refusals"]))

    def test_PROOF_INPUTS_AC01_added_and_removed_fields_are_named(self) -> None:
        root = self.approved(spec_with(test="make test"))
        (root / spec_rel(SPEC)).write_text(spec_with(tests="[tests/]"), encoding="utf-8")
        issue = self.stale_issue(root)
        assert issue is not None
        self.assertIn("`test`", issue["message"])
        self.assertIn("`tests`", issue["message"])

    def test_PROOF_INPUTS_AC01_quoting_alone_is_not_a_change(self) -> None:
        root = self.approved(spec_with(test="make test"))
        (root / spec_rel(SPEC)).write_text(spec_with(test='"make test"'), encoding="utf-8")
        self.assertIsNone(self.stale_issue(root))

    def test_PROOF_INPUTS_AC01_approve_again_clears_it(self) -> None:
        root = self.approved(spec_with(test="make test"))
        (root / spec_rel(SPEC)).write_text(spec_with(test='"true"'), encoding="utf-8")
        code, payload = self.move(root, SPEC, "spec_review", "--note", "test changed")
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "approve", SPEC, "--by", "owner")
        self.assertEqual(code, 0, payload)
        self.assertIsNone(self.stale_issue(root))


class OldApprovalAC02Test(ApprovalCase):
    """PROOF-INPUTS-AC02: an approval without `test_hash` uses a git baseline."""

    def old_approval(self, root: Path) -> None:
        """Removes the new fields from DEMO's approval, as before this change."""
        state = read_state(root, SPEC)
        for key in ("test_hash", "test_field_hashes"):
            state["approval"].pop(key, None)
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")

    def test_PROOF_INPUTS_AC02_outside_git_not_stale(self) -> None:
        root = self.approved(spec_with(test="make test"))
        self.old_approval(root)
        (root / spec_rel(SPEC)).write_text(spec_with(test='"true"'), encoding="utf-8")
        self.assertIsNone(self.stale_issue(root))

    def test_PROOF_INPUTS_AC02_git_baseline_catches_a_later_change(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.project(spec=spec_with(test="make test"), config=CONFIG)
            git(root, "init", "-q", "-b", "main")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "spec", "--date", "2026-01-01T00:00:00Z")
            write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
            code, payload = self.cli(root, "approve", SPEC, "--by", "owner")
            self.assertEqual(code, 0, payload)
            self.old_approval(root)
            self.assertIsNone(self.stale_issue(root))
            (root / spec_rel(SPEC)).write_text(spec_with(test='"true"'), encoding="utf-8")
            issue = self.stale_issue(root)
            self.assertIsNotNone(issue)
            assert issue is not None
            self.assertIn("`test`", issue["message"])

    def test_PROOF_INPUTS_AC02_next_approve_records_test_hash(self) -> None:
        root = self.approved(spec_with(test="make test"))
        self.old_approval(root)
        state = read_state(root, SPEC)
        state["state"] = "spec_review"
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
        code, payload = self.cli(root, "approve", SPEC, "--by", "owner")
        self.assertEqual(code, 0, payload)
        self.assertIn("test_hash", read_state(root, SPEC)["approval"])


class ConfigCase(GuardHelpers):
    """DEMO committed in git, in verifying, with a passing verify run and reviews."""

    def ready(self) -> Path:
        root = self.git_ready(CONFIG)
        git(root, "add", "-A")
        git(root, "commit", "-q", "--allow-empty", "-m", "ready")
        head = git(root, "rev-parse", "HEAD")
        history = path_to("verifying")
        verify = {**run("verify", matched=True, move_index=len(history))}
        verify.update({"commit": head, "dirty": False, "command": "true"})
        knowledge = {
            "at": "2026-12-01T11:00:00Z",
            "by": "specone",
            "summary": None,
            "nothing_new": True,
            "reason": "test",
            "move_index": len(history),
        }
        write_state(
            root, SPEC, state="verifying", history=history, runs=[verify], knowledge=knowledge
        )
        source = self.tmp() / "review-input.json"
        source.write_text("[]", encoding="utf-8")
        for lens in ("spec-compliance", "security"):
            code, payload = self.cli(
                root, "findings", "add", SPEC, "--lens", lens, "--input", str(source)
            )
            self.assertEqual(code, 0, payload)
        return root


class UncommittedConfigAC03Test(ConfigCase):
    """PROOF-INPUTS-AC03: an uncommitted config change blocks done."""

    def test_PROOF_INPUTS_AC03_uncommitted_config_refuses_done(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            (root / ".specone/config.toml").write_text(CONFIG + "# changed\n", encoding="utf-8")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            refusal = self.refusal(payload, "done_uncommitted")
            self.assertTrue(refusal["forceable"])
            self.assertIn(".specone/config.toml", refusal["message"])

    def test_PROOF_INPUTS_AC03_verify_with_dirty_config_does_not_count(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            (root / ".specone/config.toml").write_text(CONFIG + "# changed\n", encoding="utf-8")
            code, payload = self.cli(root, "testrun", SPEC, "--phase", "verify", "--cmd", "true")
            self.assertEqual(code, 0, payload)
            self.assertIs(payload["run"]["dirty"], True)


class ReviewConfigAC04Test(ConfigCase):
    """PROOF-INPUTS-AC04: a committed config change is in the review scope, masked."""

    def test_PROOF_INPUTS_AC04_scope_lists_config_and_masks_secrets(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            changed = CONFIG + 'api_token = "abcdefgh123456"\n'
            (root / ".specone/config.toml").write_text(changed, encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "config")
            code, payload = self.cli(root, "findings", "scope", SPEC)
            self.assertEqual(code, 0, payload)
            self.assertIn(".specone/config.toml", payload["changed_files"])
            self.assertIs(payload["reuse"], False)
            diff = (root / payload["diff_file"]).read_text(encoding="utf-8")
            self.assertIn(".specone/config.toml", diff)
            self.assertIn("api_token", diff)
            self.assertNotIn("abcdefgh123456", diff)

    def test_PROOF_INPUTS_AC04_quick_lane_count_ignores_config(self) -> None:
        from specone.project import load_project
        from specone.state import find_spec
        from specone.workflow import branch_files

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            git(root, "switch", "-q", "-c", "feat/demo")
            (root / ".specone/config.toml").write_text(CONFIG + "# x\n", encoding="utf-8")
            project = load_project(str(root))
            files = branch_files(project, find_spec(project, SPEC)) or []
            self.assertNotIn(".specone/config.toml", files)


class CommittedConfigAC05Test(ConfigCase):
    """PROOF-INPUTS-AC05: a committed config change needs a new verify and review."""

    def test_PROOF_INPUTS_AC05_config_commit_refuses_done(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)
            state = read_state(root, SPEC)
            state["state"] = "verifying"
            state["history"] = state["history"][:-1]
            state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
            (root / ".specone/config.toml").write_text(CONFIG + "# changed\n", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "config only")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            codes = self.codes(payload["refusals"])
            self.assertIn("done_verify_missing", codes)
            self.assertIn("done_review_missing", codes)


__all__ = ["AC1", "AC2"]
