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


class TestFieldsMoreAC01Test(ApprovalCase):
    """PROOF-INPUTS-AC01: a single-string `tests` and an approval with only `test_hash`."""

    def test_PROOF_INPUTS_AC01_single_string_tests_edit_is_stale(self) -> None:
        root = self.approved(spec_with(tests="tests/a/"))
        (root / spec_rel(SPEC)).write_text(spec_with(tests="tests/b/"), encoding="utf-8")
        issue = self.stale_issue(root)
        self.assertIsNotNone(issue)
        assert issue is not None
        self.assertIn("`tests`", issue["message"])

    def test_PROOF_INPUTS_AC01_test_hash_alone_is_compared(self) -> None:
        root = self.approved(spec_with(test="make test"))
        state = read_state(root, SPEC)
        state["approval"].pop("test_field_hashes")
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
        self.assertIsNone(self.stale_issue(root))
        (root / spec_rel(SPEC)).write_text(spec_with(test='"true"'), encoding="utf-8")
        issue = self.stale_issue(root)
        self.assertIsNotNone(issue)
        assert issue is not None
        # Only the combined hash: it cannot tell which field changed.
        self.assertIn("`test` or `tests`", issue["message"])


class OldApprovalCase(ApprovalCase):
    """Helpers for approvals made before `test_hash` existed."""

    def old_approval(self, root: Path) -> None:
        """Removes the new fields from DEMO's approval, as before this change."""
        state = read_state(root, SPEC)
        for key in ("test_hash", "test_field_hashes"):
            state["approval"].pop(key, None)
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")


class OldApprovalAC02Test(OldApprovalCase):
    """PROOF-INPUTS-AC02: an approval without `test_hash` uses a git baseline."""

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
            self.assertNotIn("`tests`", issue["message"])

    def test_PROOF_INPUTS_AC02_next_approve_records_test_hash(self) -> None:
        root = self.approved(spec_with(test="make test"))
        self.old_approval(root)
        state = read_state(root, SPEC)
        state["state"] = "spec_review"
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
        code, payload = self.cli(root, "approve", SPEC, "--by", "owner")
        self.assertEqual(code, 0, payload)
        self.assertIn("test_hash", read_state(root, SPEC)["approval"])


class OldApprovalMoreAC02Test(OldApprovalCase):
    """PROOF-INPUTS-AC02: no commit before the approval; a refused move."""

    def git_approved(self, commit_date: str) -> Path:
        """DEMO committed at `commit_date`, approved now, approval made old."""
        root = self.project(spec=spec_with(test="make test"), config=CONFIG)
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        dated = {**git_env(), "GIT_COMMITTER_DATE": commit_date}
        git(root, "commit", "-q", "-m", "spec", "--date", commit_date, env=dated)
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.cli(root, "approve", SPEC, "--by", "owner")
        self.assertEqual(code, 0, payload)
        self.old_approval(root)
        (root / spec_rel(SPEC)).write_text(spec_with(test='"true"'), encoding="utf-8")
        return root

    def test_PROOF_INPUTS_AC02_no_commit_before_approval_not_stale(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_approved("2099-01-01T00:00:00Z")
            self.assertIsNone(self.stale_issue(root))

    def test_PROOF_INPUTS_AC02_old_approval_change_refuses_moves(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_approved("2026-01-01T00:00:00Z")
            code, payload = self.move(root, SPEC, "planned")
            self.assertEqual(code, 1, payload)
            self.assertIn("approval_stale", self.codes(payload["refusals"]))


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


class ConfigMoreTest(ConfigCase):
    """PROOF-INPUTS-AC03 to AC05: the rest of each AC's Then."""

    SECRET = "abcdefgh123456"  # noqa: S105 - a fake value the mask must hide

    def secret_config(self) -> str:
        return CONFIG + f'api_token = "{self.SECRET}"\n'

    def test_PROOF_INPUTS_AC03_dirty_runs_still_refused_after_commit(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            state = read_state(root, SPEC)
            state["runs"] = []
            state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
            (root / ".specone/config.toml").write_text(CONFIG + "# changed\n", encoding="utf-8")
            code, payload = self.cli(root, "testrun", SPEC, "--phase", "verify", "--cmd", "true")
            self.assertEqual(code, 0, payload)
            source = self.tmp() / "review-input.json"
            source.write_text("[]", encoding="utf-8")
            for lens in ("spec-compliance", "security"):
                code, payload = self.cli(
                    root, "findings", "add", SPEC, "--lens", lens, "--input", str(source)
                )
                self.assertEqual(code, 0, payload)
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "config")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            codes = self.codes(payload["refusals"])
            self.assertIn("done_verify_missing", codes)
            self.assertIn("done_review_missing", codes)

    def test_PROOF_INPUTS_AC03_review_with_dirty_config_does_not_count(self) -> None:
        # The config is changed, the review recorded, then the change undone:
        # HEAD never moves, so only the review's dirty mark can refuse done.
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            config = root / ".specone/config.toml"
            config.write_text(CONFIG + "# changed\n", encoding="utf-8")
            source = self.tmp() / "review-input.json"
            source.write_text("[]", encoding="utf-8")
            for lens in ("spec-compliance", "security"):
                code, payload = self.cli(
                    root, "findings", "add", SPEC, "--lens", lens, "--input", str(source)
                )
                self.assertEqual(code, 0, payload)
            config.write_text(CONFIG, encoding="utf-8")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            self.assertIn("done_review_missing", self.codes(payload["refusals"]))

    def test_PROOF_INPUTS_AC04_multiline_private_key_is_masked(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            key = (
                "-----BEGIN PRIVATE KEY-----\nMIIBVQIBADANBgkqhkiG9w0BAQ\n-----END PRIVATE KEY-----"
            )
            (root / ".specone/config.toml").write_text(
                CONFIG + f'cert = """\n{key}\n"""\n', encoding="utf-8"
            )
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "config")
            _payload, diff = self.scope_diff(root)
            self.assertNotIn("MIIBVQIBADANBgkqhkiG9w0BAQ", diff)

    def test_PROOF_INPUTS_AC05_new_verify_and_review_allow_done(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            (root / ".specone/config.toml").write_text(CONFIG + "# changed\n", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "config only")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            git(root, "add", "-A")
            git(root, "commit", "-q", "--allow-empty", "-m", "state")
            code, payload = self.cli(root, "testrun", SPEC, "--phase", "verify", "--cmd", "true")
            self.assertEqual(code, 0, payload)
            source = self.tmp() / "review-input.json"
            source.write_text("[]", encoding="utf-8")
            for lens in ("spec-compliance", "security"):
                code, payload = self.cli(
                    root, "findings", "add", SPEC, "--lens", lens, "--input", str(source)
                )
                self.assertEqual(code, 0, payload)
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)

    def scope_diff(self, root: Path, *extra: str) -> tuple[dict[str, Any], str]:
        code, payload = self.cli(root, "findings", "scope", SPEC, *extra)
        self.assertEqual(code, 0, payload)
        return payload, (root / payload["diff_file"]).read_text(encoding="utf-8")

    def test_PROOF_INPUTS_AC04_value_replaced_by_stars(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            (root / ".specone/config.toml").write_text(self.secret_config(), encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "config")
            _payload, diff = self.scope_diff(root)
            self.assertIn("api_token", diff)
            self.assertIn("***", diff)
            self.assertNotIn(self.SECRET, diff)

    def test_PROOF_INPUTS_AC04_untracked_config_is_masked(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            git(root, "rm", "-q", "--cached", ".specone/config.toml")
            git(root, "commit", "-q", "-m", "untrack config")
            (root / ".specone/config.toml").write_text(self.secret_config(), encoding="utf-8")
            payload, diff = self.scope_diff(root)
            self.assertIn(".specone/config.toml", payload["changed_files"])
            self.assertIn("api_token", diff)
            self.assertNotIn(self.SECRET, diff)

    def test_PROOF_INPUTS_AC04_config_added_in_a_commit_is_masked(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            git(root, "rm", "-q", "--cached", ".specone/config.toml")
            git(root, "commit", "-q", "-m", "untrack config")
            (root / ".specone/config.toml").write_text(self.secret_config(), encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "add config")
            _payload, diff = self.scope_diff(root, "--base", "HEAD~1")
            self.assertIn("new file mode", diff)
            self.assertIn("api_token", diff)
            self.assertNotIn(self.SECRET, diff)

    def test_PROOF_INPUTS_AC04_masked_with_git_noprefix(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            git(root, "config", "diff.noprefix", "true")
            (root / ".specone/config.toml").write_text(self.secret_config(), encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "config")
            _payload, diff = self.scope_diff(root)
            self.assertIn("api_token", diff)
            self.assertNotIn(self.SECRET, diff)

    def test_PROOF_INPUTS_AC04_task_scope_lists_and_masks_config(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            (root / ".specone/config.toml").write_text(self.secret_config(), encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", f"feat({SPEC}): config", "-m", "Task: 1.1")
            payload, diff = self.scope_diff(root, "--task", "1.1")
            self.assertIn(".specone/config.toml", payload["changed_files"])
            self.assertNotIn(self.SECRET, diff)

    def test_PROOF_INPUTS_AC04_map_fill_ignores_config(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            git(root, "switch", "-q", "-c", "feat/demo")
            (root / ".specone/config.toml").write_text(CONFIG + "# x\n", encoding="utf-8")
            (root / "extra.py").write_text("y = 1\n", encoding="utf-8")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "work")
            code, payload = self.cli(root, "map", "--fill", SPEC)
            self.assertEqual(code, 0, payload)
            self.assertNotIn(".specone/config.toml", payload["fill"]["added"])


class StateCommitTest(ConfigCase):
    """PROOF-INPUTS-AC05: the run commit read from state.json is checked before git sees it."""

    def test_PROOF_INPUTS_AC05_option_shaped_commit_is_refused(self) -> None:
        from specone.project import load_project
        from specone.state import find_spec
        from specone.workflow import unchanged_since

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.ready()
            out = self.tmp() / "written-by-git.txt"
            project = load_project(str(root))
            spec = find_spec(project, SPEC)
            head = git(root, "rev-parse", "HEAD")
            self.assertFalse(unchanged_since(project, spec, f"--output={out}", head))
            self.assertFalse(out.exists())


__all__ = ["AC1", "AC2"]
