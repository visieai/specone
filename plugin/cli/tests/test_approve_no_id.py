"""Tests for `specone approve` without an ID (spec: APPROVE-NO-ID).

AC IDs of fixture specs come from `flow_support.ac_ids`, so tracing this
repository does not count them as mentions of real ACs. The `/specone:approve`
skill (AC06) is checked as files; its headless run is recorded in the change note.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import ac_ids, design_md, read_state, spec_md, spec_rel, write_state
from tests.schema_check import check, load_schema
from tests.support import make_project
from tests.test_approve import ApproveCase, path_to
from tests.test_human_only import bash, denied
from tests.test_spec_pr_sync import PR, ImportCase


def waiting_project(
    unit: unittest.TestCase, specs: dict[str, str], *, branch: str | None = None
) -> Path:
    """Writes a project whose specs are in the given states.

    Args:
        unit: The test case (owns the temporary folder).
        specs: Spec ID to state.
        branch: When set, `git init` on this branch name.

    Returns:
        The project root.
    """
    tmp = Path(unit.enterContext(tempfile.TemporaryDirectory())).resolve()
    files: dict[str, str | bytes] = {}
    for spec_id in specs:
        first, second = ac_ids(spec_id, 2)
        files[spec_rel(spec_id)] = spec_md(spec_id)
        files[spec_rel(spec_id, "design.md")] = design_md(spec_id, [first, second])
    root = make_project(tmp, files)
    for spec_id, state in specs.items():
        write_state(root, spec_id, state=state, history=path_to(state))
    if branch is not None:
        subprocess.run(["git", "init", "-q", "-b", branch], cwd=root, check=True)
    return root


class NoIdCase(ApproveCase):
    """Base: runs `specone approve` with no ID."""

    def approve_none(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        return self.cli(root, "approve", "--by", "anna", *extra)

    def assert_untouched(self, root: Path, spec_id: str, state: str) -> None:
        data = read_state(root, spec_id)
        self.assertEqual(data["state"], state)
        self.assertIsNone(data.get("approval"))


class OnlyWaitingTest(NoIdCase):
    def test_APPROVE_NO_ID_AC01_one_waiting_is_approved(self) -> None:
        # APPROVE-NO-ID-AC01: the one spec in spec_review is approved; others are not waiting.
        root = waiting_project(self, {"ONE": "spec_review", "TWO": "approved", "THREE": "draft"})
        code, payload = self.approve_none(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertEqual(payload["id"], "ONE")
        self.assertEqual(payload["title"], "A test spec")
        self.assertEqual(payload["picked_by"], "only_waiting")
        self.assertTrue(payload["approved"])
        self.assertEqual(read_state(root, "ONE")["state"], "approved")
        self.assertEqual(read_state(root, "THREE")["state"], "draft")

    def test_APPROVE_NO_ID_AC01_text_names_the_spec(self) -> None:
        # APPROVE-NO-ID-AC01: the report for people says which spec was approved.
        from tests.support import run_cli

        root = waiting_project(self, {"ONE": "spec_review"})
        code, out, _err = run_cli(["approve", "--by", "anna", "--root", str(root)])
        self.assertEqual(code, 0, out)
        self.assertIn("ONE", out)

    def test_APPROVE_NO_ID_AC01_same_refusals_as_with_id(self) -> None:
        # APPROVE-NO-ID-AC01: a waiting spec with an open question is refused like `approve <ID>`.
        root = waiting_project(self, {"ONE": "spec_review"})
        path = root / spec_rel("ONE")
        path.write_text(
            spec_md("ONE", open_questions=["which one?"]), encoding="utf-8", newline="\n"
        )
        code, payload = self.approve_none(root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["id"], "ONE")
        self.assertEqual(payload["picked_by"], "only_waiting")
        self.assertIn("open_questions", self.codes(payload["refusals"]))
        self.assert_untouched(root, "ONE", "spec_review")

    def test_APPROVE_NO_ID_AC01_id_form_unchanged(self) -> None:
        # APPROVE-NO-ID-AC01: with an ID there is no title or picked_by.
        root = waiting_project(self, {"ONE": "spec_review", "TWO": "spec_review"})
        code, payload = self.cli(root, "approve", "TWO", "--by", "anna")
        self.assertEqual(code, 0, payload)
        self.assertNotIn("picked_by", payload)
        self.assertNotIn("title", payload)
        self.assertEqual(read_state(root, "ONE")["state"], "spec_review")


class SeveralWaitingTest(NoIdCase):
    def test_APPROVE_NO_ID_AC02_current_branch_picks(self) -> None:
        # APPROVE-NO-ID-AC02: each of feat/, fix/, specone/ names the spec by its ID.
        for prefix in ("feat", "fix", "specone"):
            with self.subTest(prefix=prefix):
                root = waiting_project(
                    self, {"ONE": "spec_review", "TWO": "spec_review"}, branch=f"{prefix}/two"
                )
                code, payload = self.approve_none(root)
                self.assertEqual(code, 0, payload)
                self.assertEqual(payload["id"], "TWO")
                self.assertEqual(payload["picked_by"], "current_branch")
                self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
                self.assert_untouched(root, "ONE", "spec_review")

    def test_APPROVE_NO_ID_AC02_no_match_is_refused(self) -> None:
        # APPROVE-NO-ID-AC02: other branch, folder-name branch, no git, detached HEAD: refused.
        cases = {"main": "main", "folder name": "feat/two-x", "no git": None}
        for label, branch in cases.items():
            with self.subTest(label=label):
                root = waiting_project(
                    self, {"ONE": "spec_review", "TWO": "spec_review"}, branch=branch
                )
                self.assert_several(root)

    def test_APPROVE_NO_ID_AC02_detached_head_is_refused(self) -> None:
        # APPROVE-NO-ID-AC02: a detached HEAD has no branch name.
        root = waiting_project(self, {"ONE": "spec_review", "TWO": "spec_review"}, branch="main")
        env = ["-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", *env, "commit", "-q", "--allow-empty", "-m", "x"], cwd=root)
        subprocess.run(["git", "checkout", "-q", "--detach"], cwd=root, check=True)
        self.assert_several(root)

    def assert_several(self, root: Path) -> None:
        code, payload = self.approve_none(root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertFalse(payload["approved"])
        self.assertEqual(self.codes(payload["refusals"]), ["several_waiting"])
        self.assertEqual(
            payload["candidates"],
            [{"id": "ONE", "title": "A test spec"}, {"id": "TWO", "title": "A test spec"}],
        )
        for spec_id in ("ONE", "TWO"):
            self.assert_untouched(root, spec_id, "spec_review")

    def test_APPROVE_NO_ID_AC02_stale_approved_is_not_waiting(self) -> None:
        # APPROVE-NO-ID-AC02: only spec_review counts, so approved + one waiting = one waiting.
        root = waiting_project(self, {"ONE": "spec_review", "TWO": "approved"})
        code, payload = self.approve_none(root)
        self.assertEqual((code, payload["id"]), (0, "ONE"), payload)

    def test_APPROVE_NO_ID_AC02_git_read_only_when_several_wait(self) -> None:
        # APPROVE-NO-ID-AC02: one waiting is approved even on an unrelated branch.
        root = waiting_project(self, {"ONE": "spec_review"}, branch="feat/other")
        code, payload = self.approve_none(root)
        self.assertEqual((code, payload["picked_by"]), (0, "only_waiting"), payload)


class GuardTest(unittest.TestCase):
    def test_APPROVE_NO_ID_AC03_guard_blocks_all_three_forms(self) -> None:
        # APPROVE-NO-ID-AC03: the HUMAN-ONLY guard blocks the ID-less forms too.
        for command in (
            "specone approve",
            "specone approve --pr 5",
            "specone approve --by X",
            ".specone/bin/specone --root . approve",
            "specone approve <ID>",
        ):
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn("`approve`", reason)


class NothingWaitingTest(NoIdCase):
    def test_APPROVE_NO_ID_AC04_nothing_waiting_is_refused(self) -> None:
        # APPROVE-NO-ID-AC04: no spec in spec_review: refusal, exit 1, nothing written.
        for specs in ({}, {"ONE": "draft", "TWO": "approved", "THREE": "done"}):
            with self.subTest(specs=specs):
                root = waiting_project(self, specs)
                before = {s: read_state(root, s) for s in specs}
                code, payload = self.approve_none(root)
                self.assertEqual(code, 1, payload)
                self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
                self.assertEqual(self.codes(payload["refusals"]), ["no_spec_waiting"])
                self.assertFalse(payload["approved"])
                self.assertEqual({s: read_state(root, s) for s in specs}, before)


class PrWithoutIdTest(ImportCase):
    def run_pr(self) -> tuple[int, dict[str, Any]]:
        from tests.support import run_cli

        code, out, _err = run_cli(["approve", "--pr", str(PR), "--root", str(self.root), "--json"])
        return code, json.loads(out)

    def test_APPROVE_NO_ID_AC05_pr_picks_the_waiting_spec(self) -> None:
        # APPROVE-NO-ID-AC05: the one waiting spec is picked, then the PR approves it.
        code, payload = self.run_pr()
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["id"], "DEMO")
        self.assertEqual(payload["picked_by"], "only_waiting")
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)

    def test_APPROVE_NO_ID_AC05_pr_not_touching_spec_refused(self) -> None:
        # APPROVE-NO-ID-AC05: the PR never picks the spec; pr_not_for_spec still applies.
        self.set_files(["src/app.py"])
        code, payload = self.run_pr()
        self.assertEqual(code, 1, payload)
        self.assertEqual([r["code"] for r in payload["refusals"]], ["pr_not_for_spec"])
        self.assertEqual(read_state(self.root, "DEMO")["state"], "spec_review")

    def test_APPROVE_NO_ID_AC05_pr_with_nothing_waiting(self) -> None:
        # APPROVE-NO-ID-AC05: nothing waiting: no_spec_waiting, and gh is never called.
        write_state(self.root, "DEMO", state="draft")
        code, payload = self.run_pr()
        self.assertEqual(code, 1, payload)
        self.assertEqual([r["code"] for r in payload["refusals"]], ["no_spec_waiting"])
        self.assertEqual(self.gh.calls(), [])


class NextTest(NoIdCase):
    def test_APPROVE_NO_ID_AC01_next_shows_short_command_when_alone(self) -> None:
        # APPROVE-NO-ID-AC01: `specone next` drops the ID only when one spec waits.
        root = waiting_project(self, {"ONE": "spec_review"})
        _code, payload = self.cli(root, "next", "ONE")
        self.assertEqual(payload["cli_command"], "specone approve")
        self.assertIn("`specone approve`", payload["reason"])
        root = waiting_project(self, {"ONE": "spec_review", "TWO": "spec_review"})
        _code, payload = self.cli(root, "next", "ONE")
        self.assertEqual(payload["cli_command"], "specone approve ONE")
        self.assertIn("`specone approve ONE`", payload["reason"])


class SkillTest(unittest.TestCase):
    REPO = Path(__file__).resolve().parents[3]

    def test_APPROVE_NO_ID_AC06_skill_cannot_be_model_invoked(self) -> None:
        # APPROVE-NO-ID-AC06: the skill is user-only and injects the command; the hook is set.
        text = (self.REPO / "plugin/skills/approve/SKILL.md").read_text(encoding="utf-8")
        front = text.split("---")[1]
        self.assertRegex(front, r"(?m)^disable-model-invocation: true$")
        self.assertRegex(front, r"(?m)^argument-hint:")
        self.assertRegex(text, r"(?m)^!`[^`\n]*specone[^`\n]* approve \$ARGUMENTS`")
        hooks = json.loads((self.REPO / "plugin/hooks/hooks.json").read_text(encoding="utf-8"))
        entry = hooks["hooks"]["PreSkillShellCommand"][0]
        self.assertIn("skill-user-only", json.dumps(entry))

    def test_APPROVE_NO_ID_AC06_hook_blocks_unless_the_user_typed_it(self) -> None:
        # APPROVE-NO-ID-AC06: the PreSkillShellCommand hook allows only invoked_by "user".
        script = self.REPO / "plugin/hooks/skill-user-only.sh"
        base = {"hook_event_name": "PreSkillShellCommand", "command_name": "specone:approve"}
        cases = [
            ({"invoked_by": "user"}, 0),
            ({"invoked_by": "claude"}, 2),
            ({"invoked_by": "other"}, 2),
            ({}, 2),
        ]
        for extra, code in cases:
            with self.subTest(extra=extra):
                done = subprocess.run(
                    ["sh", str(script)],
                    input=json.dumps({**base, **extra}),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(done.returncode, code, done.stderr)
        for bad in ("", "not json", "[]"):
            with self.subTest(stdin=bad):
                done = subprocess.run(
                    ["sh", str(script)], input=bad, capture_output=True, text=True, check=False
                )
                self.assertEqual(done.returncode, 0)  # no command_name: not this skill's call
        other = {**base, "command_name": "other:skill", "invoked_by": "claude"}
        done = subprocess.run(
            ["sh", str(script)], input=json.dumps(other), capture_output=True, text=True
        )
        self.assertEqual(done.returncode, 0)
