"""Tests for FLOW-TRIM: fewer steps from setup to a shipped PR.

AC01: `specone owner --exit-zero` shows a refusal cleanly and the owner skills
pass it. AC02: `specone init --json` gives the `commit` command. AC03: the
spec and fix skills ask for approval once. AC04: `testrun --skip-proven`
works without `check`. AC05: verify reuses the end review. AC06: done commits
before it moves.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import json_out, read_state, spec_md, write_state
from tests.git_support import commit_all, git, git_env
from tests.support import PY, run_cli
from tests.test_approve import ApproveCase, path_to
from tests.test_done_lean import GitProject, proof_run, sha
from tests.test_owner_commands_cli import owner, owner_env
from tests.test_skill_review import ReviewCase
from tests.test_workflow import AC1, AC2, SPEC

CLI = Path(__file__).resolve().parents[1]
PLUGIN = CLI.parent
SKILLS = PLUGIN / "skills"
PORTABLE = CLI / "src" / "specone" / "templates" / "skills"
DEMO = "DEMO"
PASS = f'{PY} -c "raise SystemExit(0)"'


def flat(text: str) -> str:
    """Collapses every run of whitespace into one space."""
    return " ".join(text.split())


def skill_copies(name: str, file: str = "SKILL.md") -> dict[str, str]:
    """Returns the normalized plugin skill file and its portable copy, when one exists."""
    copies = {"plugin": flat((SKILLS / name / file).read_text(encoding="utf-8"))}
    portable = PORTABLE / f"specone-{name}" / file
    if portable.is_file():
        copies["portable"] = flat(portable.read_text(encoding="utf-8"))
    return copies


def section(text: str, start: str, end: str) -> str:
    """Returns the part of `text` from `start` up to `end` (or the end of the text)."""
    begin = text.find(start)
    if begin < 0:
        return ""
    stop = text.find(end, begin + len(start))
    return text[begin:] if stop < 0 else text[begin:stop]


# ---------------------------------------------------------------- AC01


class OwnerExitZeroTest(ApproveCase):
    """FLOW-TRIM-AC01: `specone owner <action> --exit-zero` shows a refusal cleanly."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, owner_env(), clear=True))

    def waiting(self) -> Path:
        root = self.project()
        write_state(root, DEMO, state="spec_review", history=path_to("spec_review"))
        git(root, "init", "-q", "-b", "main")
        return root

    def next_shown(self, root: Path) -> str:
        _c, out, _e = run_cli(["next", "--root", str(root), "--json"])
        step = json.loads(out)
        owner_step = None if step.get("action") == "fix blockers" else step.get("owner_command")
        return str(owner_step or step.get("command") or step.get("cli_command"))

    def test_FLOW_TRIM_AC01_refusal_text_exits_zero_with_refused_line_and_next(self) -> None:
        root = self.waiting()
        plain_code, plain_out, plain_err = owner(root, "approve", "NOPE\n")
        self.assertNotEqual(plain_code, 0, (plain_out, plain_err))
        error = "unknown spec: NOPE"
        self.assertIn(error, plain_out + plain_err)
        code, out, err = owner(root, "approve", "NOPE\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        text = out + err
        self.assertIn(error, text)
        refused = f"refused (exit {plain_code})"
        self.assertIn(refused, text)
        self.assertLess(text.index(error), text.index(refused), text)
        after = text[text.index(refused) + len(refused) :]
        self.assertIn(self.next_shown(root), after, text)

    def test_FLOW_TRIM_AC01_usage_error_exits_zero_with_code_2(self) -> None:
        root = self.waiting()
        plain_code, _o, _e = owner(root, "approve", f"{DEMO} --by Mallory")
        self.assertEqual(plain_code, 2)
        code, out, err = owner(root, "approve", f"{DEMO} --by Mallory", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertIn("refused (exit 2)", out + err)
        self.assertIn("/specone:approve", out + err)
        self.assertEqual(read_state(root, DEMO)["state"], "spec_review")

    def test_FLOW_TRIM_AC01_json_payload_adds_exit_code(self) -> None:
        root = self.waiting()
        plain_code, plain_out, _e = owner(root, "approve", "NOPE\n", "--json")
        plain = json.loads(plain_out)
        code, out, err = owner(root, "approve", "NOPE\n", "--json", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        try:
            payload = json.loads(out)
        except ValueError:
            self.fail(f"--exit-zero --json printed no JSON payload: {out!r} {err!r}")
        self.assertEqual(payload.get("exit_code"), plain_code, payload)
        self.assertIs(payload.get("ok"), False, payload)
        rest = {k: v for k, v in payload.items() if k != "exit_code"}
        self.assertEqual(rest, plain)

    def test_FLOW_TRIM_AC01_without_exit_zero_codes_unchanged(self) -> None:
        root = self.waiting()
        code, _o, _e = owner(root, "approve", "NOPE\n")
        self.assertEqual(code, 1)
        code, _o, _e = owner(root, "approve", f"{DEMO} --by Mallory")
        self.assertEqual(code, 2)
        # The flag itself must be known to the CLI.
        code, out, err = owner(root, "approve", f"{DEMO}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(read_state(root, DEMO)["state"], "approved")
        self.assertNotIn("refused (exit", out + err)

    def test_FLOW_TRIM_AC01_missing_config_exits_zero_with_refused_line_and_next(self) -> None:
        # FLOW-TRIM-AC01: the no-config refusal is covered by --exit-zero too.
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        plain_code, plain_out, plain_err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(plain_code, 2, (plain_out, plain_err))
        code, out, err = owner(root, "approve", f"{DEMO}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        text = out + err
        self.assertIn("config.toml found", text)
        refused = "refused (exit 2)"
        self.assertIn(refused, text)
        after = text[text.index(refused) + len(refused) :]
        self.assertIn(f"Next: {self.next_shown(root)}", after, text)

    def test_FLOW_TRIM_AC01_exit_zero_never_passed_to_launcher(self) -> None:
        if os.name == "nt":
            self.skipTest("the fake launcher is a POSIX shell script")
        root = self.waiting()
        launcher = root / ".specone" / "bin" / "specone"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text(
            '#!/bin/sh\ncat >/dev/null\necho "launcher args: $*" >&2\nexit 3\n',
            encoding="utf-8",
        )
        launcher.chmod(0o755)
        code, out, err = owner(root, "approve", f"{DEMO}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        text = out + err
        self.assertIn("launcher args: owner approve", text)
        self.assertNotIn("--exit-zero", text.replace("refused", ""))
        self.assertIn("refused (exit 3)", text)


class OwnerSkillsExitZeroTest(unittest.TestCase):
    """FLOW-TRIM-AC01: the approve, waive and accept skills pass `--exit-zero`."""

    def test_FLOW_TRIM_AC01_owner_skills_pass_exit_zero(self) -> None:
        for action in ("approve", "waive", "accept"):
            with self.subTest(action=action):
                text = (SKILLS / action / "SKILL.md").read_text(encoding="utf-8")
                lines = [ln for ln in text.splitlines() if f"owner {action}" in ln]
                command = [ln for ln in lines if "<<'SPECONE_OWNER_WORDS_END'" in ln]
                self.assertEqual(len(command), 1, lines)
                self.assertIn("--exit-zero", command[0])
                body = flat(text)
                self.assertIn("refused (exit", body)
                self.assertIn("`Next:`", body)


# ---------------------------------------------------------------- AC02


class InitCommitTest(unittest.TestCase):
    """FLOW-TRIM-AC02: `specone init --json` has `commit`, the printed git add command."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, git_env(), clear=True))

    def app(self, parent: Path, name: str, *, in_git: bool) -> Path:
        root = parent / name
        root.mkdir()
        (root / "app.py").write_text("print(1)\n", encoding="utf-8")
        if in_git:
            git(root, "init", "-q", "-b", "main")
        return root

    def init_json(self, root: Path, *extra: str) -> dict[str, Any]:
        code, out, err = run_cli(["--root", str(root), "init", "--json", *extra])
        self.assertEqual(code, 0, (out, err))
        payload: dict[str, Any] = json.loads(out)
        return payload

    def test_FLOW_TRIM_AC02_json_commit_is_the_printed_git_add(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp).resolve()
            text_root = self.app(parent, "one", in_git=True)
            json_root = self.app(parent, "two", in_git=True)
            code, out, _err = run_cli(["--root", str(text_root), "init"])
            self.assertEqual(code, 0, out)
            line = next((ln for ln in out.splitlines() if "commit: git add " in ln), "")
            printed = line.split("commit: ", 1)[1].strip() if line else ""
            self.assertTrue(printed.startswith("git add "), out)
            payload = self.init_json(json_root)
            self.assertIn("commit", payload)
            self.assertEqual(payload["commit"], printed)

    def test_FLOW_TRIM_AC02_commit_null_on_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self.app(Path(tmp).resolve(), "one", in_git=True)
            payload = self.init_json(root, "--dry-run")
            self.assertIn("commit", payload)
            self.assertIsNone(payload["commit"])

    def test_FLOW_TRIM_AC02_commit_null_outside_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self.app(Path(tmp).resolve(), "one", in_git=False)
            payload = self.init_json(root)
            self.assertIn("commit", payload)
            self.assertIsNone(payload["commit"])

    def test_FLOW_TRIM_AC02_init_skill_ends_with_commit_and_commits_nothing(self) -> None:
        for name, text in skill_copies("init").items():
            with self.subTest(copy=name):
                self.assertIn("`commit`", text)
                low = text.lower()
                self.assertTrue(
                    any(
                        phrase in low
                        for phrase in (
                            "commit nothing",
                            "commits nothing",
                            "never commit",
                            "never run `git commit`",
                            "do not commit",
                        )
                    ),
                    "the init skill must say it commits nothing itself",
                )


# ---------------------------------------------------------------- AC03


class ApproveOnceTest(unittest.TestCase):
    """FLOW-TRIM-AC03: on the self route the skills ask no separate approval question."""

    def test_FLOW_TRIM_AC03_spec_self_route_asks_no_extra_yes(self) -> None:
        for name, text in skill_copies("spec", "review-and-approval.md").items():
            with self.subTest(copy=name):
                self_route = section(text, "- Self:", "- Developer:")
                self.assertTrue(self_route, "self route missing")
                self.assertNotIn("get an explicit yes", self_route)
                self.assertNotIn("Ask for an explicit yes on the self route", text)
                self.assertIn("AC list", self_route)
                self.assertIn("`Next:`", self_route)
                self.assertIn("owner_command", self_route)

    def test_FLOW_TRIM_AC03_fix_asks_no_extra_approve_question(self) -> None:
        for name, text in skill_copies("fix").items():
            with self.subTest(copy=name):
                approval = section(text, "5. **Approval.**", "6. **")
                self.assertTrue(approval, "fix Approval step missing")
                self.assertIsNone(re.search(r"Approve <ID>-ACnn\?", approval), approval)
                self.assertNotIn("Recommended: yes", approval)
                self.assertIn("`Next:`", approval)
                self.assertIn("owner_command", approval)


# ---------------------------------------------------------------- AC04

TEST_ONLY_CONFIG = f'[[apps]]\nname = "app"\npath = "."\ntest = \'{PASS}\'\n'


class SkipProvenNoCheckTest(GitProject):
    """FLOW-TRIM-AC04: `--skip-proven` reuses a proven run when the app sets no `check`."""

    def committed_test_only(self) -> tuple[Path, str]:
        root = self.project(
            spec=spec_md(SPEC),
            config=TEST_ONLY_CONFIG,
            extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n", "src.py": "x = 1\n"},
        )
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        return root, git(root, "rev-parse", "HEAD").strip()

    def skip_proven(self, root: Path) -> tuple[int, dict[str, Any]]:
        argv = ["testrun", SPEC, "--phase", "verify", "--skip-proven", "--root", str(root)]
        return json_out(argv)

    def test_FLOW_TRIM_AC04_proven_app_test_skipped_without_check(self) -> None:
        root, head = self.committed_test_only()
        runs = [proof_run("green", PASS, head)]
        write_state(root, SPEC, state="verifying", history=path_to("verifying"), runs=runs)
        code, payload = self.skip_proven(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload.get("skipped"), "proven", payload)
        self.assertEqual(read_state(root, SPEC)["runs"], runs)

    def test_FLOW_TRIM_AC04_no_proven_run_runs_as_before(self) -> None:
        root, _head = self.committed_test_only()
        write_state(root, SPEC, state="verifying", history=path_to("verifying"), runs=[])
        code, payload = self.skip_proven(root)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("skipped", payload)
        recorded = read_state(root, SPEC)["runs"]
        self.assertEqual(len(recorded), 1, recorded)
        self.assertEqual(recorded[-1]["command_sha256"], sha(PASS))


class VerifySkipProvenTextTest(unittest.TestCase):
    """FLOW-TRIM-AC04: the verify skill passes `--skip-proven` for the test command."""

    def test_FLOW_TRIM_AC04_verify_step2_test_uses_skip_proven(self) -> None:
        for name, text in skill_copies("verify").items():
            with self.subTest(copy=name):
                step2 = section(text, "2. **Run each check once", "3. **Spec sync")
                self.assertTrue(step2, "verify step 2 missing")
                self.assertIn("--skip-proven", step2)


# ---------------------------------------------------------------- AC05


class VerifyReusesEndReviewTest(unittest.TestCase):
    """FLOW-TRIM-AC05: verify skips the spec sync on a current end review."""

    def test_FLOW_TRIM_AC05_sync_skipped_on_reuse(self) -> None:
        for name, text in skill_copies("verify").items():
            with self.subTest(copy=name):
                sync = section(text, "3. **Spec sync", "4. **Pass")
                self.assertTrue(sync, "verify spec sync step missing")
                low = sync.lower()
                self.assertIn("`reuse`", sync)
                self.assertIn("merge base", low)
                self.assertIn("spec-compliance finding", low)
                self.assertIn("one line", low)
                self.assertIn("skip", low)


class EndReviewBaseTest(ReviewCase):
    """FLOW-TRIM-AC05: the last review record names the end review's base."""

    def test_FLOW_TRIM_AC05_last_review_stores_base_from(self) -> None:
        git(self.root, "switch", "-q", "-c", "specone/demo")
        (self.root / "src" / "fix.py").write_text("y = 2\n", encoding="utf-8")
        commit_all(self.root, "fix")
        self.assertEqual(self.add("spec-compliance", [])[0], 0)
        self.assertEqual(self.add("security", [])[0], 0)  # same round keeps the base
        code, payload = self.scope()
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["last_review"]["base_from"], "merge_base:main")
        (self.root / "src" / "more.py").write_text("z = 3\n", encoding="utf-8")
        commit_all(self.root, "more")
        self.assertEqual(self.add("spec-compliance", [])[0], 0)
        self.assertEqual(self.scope()[1]["last_review"]["base_from"], "last_review")


# ---------------------------------------------------------------- AC06


class DoneCommitsFirstTest(unittest.TestCase):
    """FLOW-TRIM-AC06: done commits while `verifying`, then moves, then amends."""

    def test_FLOW_TRIM_AC06_commit_before_move_to_done(self) -> None:
        for name, text in skill_copies("done").items():
            with self.subTest(copy=name):
                self.assertNotIn("Only after the move to done", text)
                self.assertIn("nothing to commit", text)
                move = text.find("specone state set <ID> done")
                self.assertGreater(move, 0)
                self.assertLess(text.index("nothing to commit"), move, "commit must come first")

    def test_FLOW_TRIM_AC06_amend_only_when_head_is_this_commit(self) -> None:
        for name, text in skill_copies("done").items():
            with self.subTest(copy=name):
                self.assertIn("git commit --amend --no-edit", text)
                amend = text.index("git commit --amend --no-edit")
                around = text[max(0, amend - 400) : amend + 400]
                self.assertIn("HEAD", around)
                self.assertIn("new commit", around)

    def test_FLOW_TRIM_AC06_commit_failure_refused_with_git_lines(self) -> None:
        for name, text in skill_copies("done").items():
            with self.subTest(copy=name):
                low = text.lower()
                self.assertRegex(low, r"first commit fails.{0,300}verifying")
                self.assertRegex(low, r"amend.{0,40}fails.{0,300}`git add")
                self.assertRegex(low, r"amend.{0,40}fails.{0,300}`git commit")
                self.assertRegex(low, r"fails.{0,300}status `refused`")


if __name__ == "__main__":
    unittest.main()
