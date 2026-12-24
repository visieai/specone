"""Tests for FLOW-SHIP: from approval to an open PR without extra steps.

Every test name carries the AC it covers. `specone pr` runs against a real
git repository with a local bare remote as `origin`; `git` and `gh` on
`PATH` are small Python scripts that log their arguments (git then runs the
real git). No test reaches the network or a real GitHub.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests import test_audit as audit_tests
from tests import test_init as init_tests
from tests.flow_support import spec_md, spec_rel, write_state
from tests.git_support import commit_all, git, git_env
from tests.osv_records import FakeOsv
from tests.support import POSIX_ONLY, run_cli
from tests.test_scheduled_audit import (
    PIP_LINE,
    PROJECT,
    SHA_RE,
    auto_mode_checks,
    before_section,
    blocks,
    child_keys,
    commands,
    run_scripts,
    step_items,
)
from tests.test_scheduled_audit import QUESTION as WEEKLY_QUESTION
from tests.test_scheduled_audit import SKILLS as INIT_SKILLS

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"


def flat(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def skill(name: str) -> str:
    """The whitespace-flattened text of `plugin/skills/<name>/SKILL.md`."""
    return flat((SKILLS / name / "SKILL.md").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- AC01


class ApproveContinuesTests(unittest.TestCase):
    """FLOW-SHIP-AC01: the approve skill goes on with the build."""

    def test_FLOW_SHIP_AC01_approve_skill_loads_spec_skill_for_the_approved_id(self) -> None:
        # FLOW-SHIP-AC01: on success, no --pr, next step `/specone:spec <ID>` for the
        # approved ID: load the spec skill and continue the build in the same reply.
        text = skill("approve")
        self.assertIn("/specone:spec <ID>", text)
        self.assertIn("--pr", text)
        self.assertRegex(
            text.lower(), r"load\w* the spec skill|skill: ?spec|load\w* `?spec`? skill"
        )
        self.assertRegex(text.lower(), r"continue\w*[^.]*build")
        self.assertRegex(text.lower(), r"same reply")
        self.assertRegex(text.lower(), r"(just )?approved")

    def test_FLOW_SHIP_AC01_refusal_pr_or_other_next_step_ends_with_next(self) -> None:
        # FLOW-SHIP-AC01: a refusal (`refused (exit <N>)`), --pr or any other next
        # step ends with the `Next:` line as before.
        text = skill("approve")
        self.assertIn("refused (exit", text)
        self.assertIn("Next:", text)
        self.assertRegex(text.lower(), r"other next step|any other")

    def test_FLOW_SHIP_AC01_waive_does_not_continue(self) -> None:
        # FLOW-SHIP-AC01 (amended by WAIVE-ONE): waive is unchanged and never loads the
        # spec skill; the accept skill is removed.
        self.assertFalse((REPO / "plugin" / "skills" / "accept").exists())
        for name in ("waive",):
            with self.subTest(skill=name):
                self.assertNotRegex(skill(name).lower(), r"load\w* the spec skill")
        self.assertIn("/specone:spec <ID>", skill("approve"))

    def test_FLOW_SHIP_AC01_fix_spec_continues_with_the_fix_skill(self) -> None:
        # FLOW-SHIP-AC01 (amended 2026-12-23): the approve skill reads the change
        # type from the CLI and loads the fix skill for `fix`, else the spec skill.
        text = skill("approve")
        self.assertIn("state.change_type", text)
        self.assertIn("specone context <ID> --json", text)
        self.assertIn("`specone:fix`", text)
        self.assertIn("`specone:spec`", text)
        fix_at = text.index("`specone:fix`")
        self.assertRegex(text[max(0, fix_at - 200) : fix_at], r"`fix`")
        self.assertRegex(text.lower(), r"else[^.]*`specone:spec`")
        self.assertRegex(text.lower(), r"reproduce")

    def test_FLOW_SHIP_AC01_fix_skill_resumes_an_approved_spec_at_reproduce(self) -> None:
        # FLOW-SHIP-AC01: the fix skill, loaded with an approved spec's ID, goes
        # straight to its branch and state step and then the reproduce step: one
        # test for the fix AC, and the evidence request when the bug does not
        # reproduce. It never rewrites the AC or asks for approval again.
        text = skill("fix")
        resume = text[text.index("**Resume") :]
        resume = resume[: resume.index("1. **Owning spec.**")]
        self.assertRegex(resume, r"`approved`")
        self.assertRegex(resume, r"step 6")
        self.assertRegex(resume.lower(), r"skip[^.]*steps? 1 to 5|steps? 1 to 5[^.]*skip")
        self.assertIn("specone state get <ID> --json", resume)
        self.assertRegex(resume.lower(), r"reproduce")
        steps = text[text.index("7. **Reproduce.**") :]
        self.assertIn("Bug not reproduced", steps)
        self.assertRegex(steps, r"Write one test for the fix AC")


# --------------------------------------------------------------------------- AC02

SPEC_ID = "DEMO"
BRANCH = "feat/demo"
PR_URL = "https://github.com/example/demo/pull/42"
OLD_URL = "https://github.com/example/demo/pull/7"
TITLE = "Add the demo $(touch pwned) `touch pwned2` feature"
BODY = "## What\n\nThe demo works.\n\n- one\n- two\n"

FAKE_GH = """#!{python}
import json, os, sys
args = sys.argv[1:]
entry = {{"argv": args}}
if "--body-file" in args:
    i = args.index("--body-file")
    try:
        with open(args[i + 1], encoding="utf-8") as f:
            entry["body"] = f.read()
    except OSError as err:
        entry["body_error"] = str(err)
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(entry) + "\\n")
existing = os.environ.get("FAKE_GH_EXISTING")
if args[:2] == ["pr", "create"]:
    if os.environ.get("FAKE_GH_FAIL"):
        sys.stderr.write("GraphQL: fake create failure (createPullRequest)\\n")
        sys.exit(1)
    print("{url}")
    sys.exit(0)
if args[:2] == ["pr", "list"]:
    if "--json" in args:
        print(json.dumps([{{"url": existing, "number": 7, "headRefName": "{branch}",
                           "state": "OPEN"}}] if existing else []))
    elif existing:
        print(existing)
    sys.exit(0)
if args[:2] == ["pr", "view"]:
    if existing:
        if "--json" in args:
            print(json.dumps({{"url": existing, "number": 7, "state": "OPEN"}}))
        else:
            print(existing)
        sys.exit(0)
    sys.stderr.write('no pull requests found for branch "{branch}"\\n')
    sys.exit(1)
sys.exit(0)
"""

FAKE_GIT = """#!{python}
import json, os, sys
with open(os.environ["FAKE_GIT_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
os.execv({git!r}, [{git!r}, *sys.argv[1:]])
"""


@POSIX_ONLY
class PrCommandTests(unittest.TestCase):
    """FLOW-SHIP-AC02: `specone pr <ID>` pushes and opens the PR."""

    def setUp(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.tmp = tmp
        self.root = tmp / "work"
        self.remote = tmp / "remote.git"
        self.bin = tmp / "bin"
        self.gh_log = tmp / "gh.log"
        self.git_log = tmp / "git.log"
        self.bin.mkdir()
        real_git = shutil.which("git")
        if real_git is None:
            self.skipTest("git is not installed")
        self.real_git = real_git
        self.write_tool("git", FAKE_GIT.format(python=sys.executable, git=real_git))
        self.write_tool("gh", FAKE_GH.format(python=sys.executable, url=PR_URL, branch=BRANCH))
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        git(tmp, "init", "-q", "--bare", "-b", "main", str(self.remote))
        (self.root / ".specone").mkdir()
        (self.root / ".specone" / "config.toml").write_text(
            'specs_dir = "specs/features"\n', encoding="utf-8"
        )
        spec = self.root / spec_rel(SPEC_ID)
        spec.parent.mkdir(parents=True)
        spec.write_text(spec_md(SPEC_ID, status="done"), encoding="utf-8")
        self.set_state("done")
        commit_all(self.root, "init")
        git(self.root, "remote", "add", "origin", str(self.remote))
        git(self.root, "push", "-q", "origin", "main")
        git(self.root, "checkout", "-q", "-b", BRANCH)
        self.write_pr_md(TITLE + "\n" + BODY)
        commit_all(self.root, "done")

    def write_tool(self, name: str, text: str) -> None:
        path = self.bin / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def set_state(self, state: str) -> None:
        history = [
            {"from": "draft", "to": "approved", "by": "a", "at": "1", "note": "ok"},
            {"from": "approved", "to": "planned", "by": "a", "at": "2", "note": "plan"},
        ]
        if state == "done":
            history.append({"from": "verified", "to": "done", "by": "a", "at": "3", "note": "d"})
        write_state(self.root, SPEC_ID, state=state, history=history)

    def write_pr_md(self, text: str) -> None:
        (self.root / spec_rel(SPEC_ID, "pr.md")).write_text(text, encoding="utf-8")

    def run_pr(self, *, gh: bool = True, **extra: str) -> tuple[int, str]:
        """Runs `specone pr DEMO` in the project with the fake tools on PATH."""
        if not gh:
            (self.bin / "gh").unlink()
        env = git_env(
            {
                "PATH": str(self.bin),
                "FAKE_GH_LOG": str(self.gh_log),
                "FAKE_GIT_LOG": str(self.git_log),
                **extra,
            }
        )
        old = Path.cwd()
        os.chdir(self.root)
        try:
            with mock.patch.dict(os.environ, env, clear=True):
                code, out, err = run_cli(["--root", str(self.root), "pr", SPEC_ID])
        finally:
            os.chdir(old)
        self.assertNotEqual(code, 2, f"`specone pr` is not a command yet: {err[-300:]}")
        return code, out + err

    def gh_calls(self) -> list[dict[str, Any]]:
        if not self.gh_log.exists():
            return []
        return [json.loads(line) for line in self.gh_log.read_text().splitlines() if line]

    def git_calls(self) -> list[list[str]]:
        if not self.git_log.exists():
            return []
        return [json.loads(line) for line in self.git_log.read_text().splitlines() if line]

    def creates(self) -> list[dict[str, Any]]:
        return [c for c in self.gh_calls() if c["argv"][:2] == ["pr", "create"]]

    def remote_has_branch(self) -> bool:
        heads = git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads")
        return f"refs/heads/{BRANCH}" in heads.split()

    def arg(self, argv: list[str], flag: str) -> str | None:
        for i, word in enumerate(argv):
            if word == flag and i + 1 < len(argv):
                return argv[i + 1]
            if word.startswith(flag + "="):
                return word.split("=", 1)[1]
        return None

    def assert_nothing_pushed(self) -> None:
        self.assertFalse(self.remote_has_branch(), "the branch was pushed")
        self.assertEqual(self.creates(), [], "a PR was opened")
        pushes = [c for c in self.git_calls() if c and c[0] == "push"]
        self.assertEqual(pushes, [], "git push ran")

    def test_FLOW_SHIP_AC02_fix_spec_pushes_its_fix_branch(self) -> None:
        # FLOW-SHIP-AC02: a spec built by /specone:fix lives on fix/<id>; `specone pr`
        # takes that as the spec's branch after the move to done.
        history = [
            {"from": "done", "to": "draft", "by": "a", "at": "4", "note": "fix: a bug"},
            {"from": "draft", "to": "approved", "by": "a", "at": "5", "note": "ok"},
            {"from": "verifying", "to": "done", "by": "a", "at": "6", "note": "done"},
        ]
        write_state(self.root, SPEC_ID, state="done", history=history)
        fix_branch = f"fix/{SPEC_ID.lower()}"
        git(self.root, "checkout", "-q", "-b", fix_branch)
        commit_all(self.root, "fix done")
        code, out = self.run_pr()
        self.assertEqual(code, 0, out)
        heads = git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads")
        self.assertIn(f"refs/heads/{fix_branch}", heads.split(), out)

    def test_FLOW_SHIP_AC02_pushes_branch_and_creates_pr_with_title_and_body(self) -> None:
        # FLOW-SHIP-AC02: git push -u origin <branch>, then gh pr create --base main
        # --title <first line of pr.md> --body-file <the rest>; prints the link.
        code, out = self.run_pr()
        self.assertEqual(code, 0, out)
        self.assertIn(PR_URL, out)
        self.assertTrue(self.remote_has_branch(), "the branch is not on origin")
        pushes = [c for c in self.git_calls() if c and c[0] == "push"]
        self.assertIn(["push", "-u", "origin", BRANCH], pushes)
        creates = self.creates()
        self.assertEqual(len(creates), 1, self.gh_calls())
        argv = creates[0]["argv"]
        self.assertEqual(self.arg(argv, "--base"), "main")
        self.assertEqual(self.arg(argv, "--title"), TITLE)
        self.assertIsNotNone(self.arg(argv, "--body-file"), argv)
        self.assertEqual(creates[0].get("body", "").strip(), BODY.strip())

    def test_FLOW_SHIP_AC02_no_shell_and_never_force(self) -> None:
        # FLOW-SHIP-AC02: argument lists, no shell (a title with `$(...)` runs
        # nothing) and never --force.
        code, out = self.run_pr()
        self.assertEqual(code, 0, out)
        for name in ("pwned", "pwned2"):
            self.assertFalse((self.root / name).exists(), f"the title ran a shell: {name}")
            self.assertFalse((self.tmp / name).exists(), f"the title ran a shell: {name}")
        for call in self.git_calls():
            if call and call[0] == "push":
                for word in call:
                    self.assertNotIn(word, {"-f", "--force", "--force-with-lease"})
                    self.assertFalse(word.startswith("+"), call)
        for entry in self.gh_calls():
            self.assertNotIn("--force", entry["argv"])

    def test_FLOW_SHIP_AC02_existing_pr_prints_link_and_creates_none(self) -> None:
        # FLOW-SHIP-AC02: a PR for the branch exists: print its link, create none.
        code, out = self.run_pr(FAKE_GH_EXISTING=OLD_URL)
        self.assertEqual(code, 0, out)
        self.assertIn(OLD_URL, out)
        self.assertEqual(self.creates(), [])

    def test_FLOW_SHIP_AC02_refuses_on_another_branch(self) -> None:
        # FLOW-SHIP-AC02: not the spec's branch: exit 1, nothing pushed.
        git(self.root, "checkout", "-q", "-b", "feat/other")
        code, out = self.run_pr()
        self.assertEqual(code, 1, out)
        self.assert_nothing_pushed()

    def test_FLOW_SHIP_AC02_refuses_on_the_main_branch(self) -> None:
        # FLOW-SHIP-AC02: on the main branch: exit 1, nothing pushed.
        git(self.root, "checkout", "-q", "main")
        code, out = self.run_pr()
        self.assertEqual(code, 1, out)
        self.assert_nothing_pushed()
        self.assertEqual(
            git(self.remote, "for-each-ref", "--format=%(refname)", "refs/heads"),
            "refs/heads/main",
        )

    def test_FLOW_SHIP_AC02_refuses_when_spec_not_done(self) -> None:
        # FLOW-SHIP-AC02: the command is for a spec in done; any other state: exit 1.
        self.set_state("planned")
        commit_all(self.root, "back to planned")
        code, out = self.run_pr()
        self.assertEqual(code, 1, out)
        self.assert_nothing_pushed()

    def test_FLOW_SHIP_AC02_without_gh_prints_manual_commands(self) -> None:
        # FLOW-SHIP-AC02: without gh: exit 1, the commands to run by hand.
        code, out = self.run_pr(gh=False)
        self.assertEqual(code, 1, out)
        text = flat(out)
        self.assertIn(f"git push -u origin {BRANCH}", text)
        self.assertIn("gh pr create", text)
        self.assertEqual(self.creates(), [])

    def test_FLOW_SHIP_AC02_without_origin_prints_manual_commands(self) -> None:
        # FLOW-SHIP-AC02: without origin: exit 1, the commands to run by hand.
        git(self.root, "remote", "remove", "origin")
        code, out = self.run_pr()
        self.assertEqual(code, 1, out)
        text = flat(out)
        self.assertIn(f"git push -u origin {BRANCH}", text)
        self.assertIn("gh pr create", text)
        self.assertEqual(self.creates(), [])

    def test_FLOW_SHIP_AC02_failed_command_error_shown_as_is(self) -> None:
        # FLOW-SHIP-AC02: a failing command: its error as it is, the manual
        # commands, exit 1.
        code, out = self.run_pr(FAKE_GH_FAIL="1")
        self.assertEqual(code, 1, out)
        self.assertIn("GraphQL: fake create failure (createPullRequest)", out)
        self.assertIn("gh pr create", flat(out))


class ShipSkillTests(unittest.TestCase):
    """FLOW-SHIP-AC02: the spec and fix skills ask before `specone pr`."""

    QUESTION = "Push `<branch>` and open a PR? Recommended: yes"  # CLEAR-QUESTIONS

    def test_FLOW_SHIP_AC02_spec_and_fix_ask_then_run_specone_pr_done_never_pushes(self) -> None:
        # FLOW-SHIP-AC02: the question, and `specone pr <ID>` only on yes.
        for name in ("spec", "fix"):
            with self.subTest(skill=name):
                text = skill(name)
                self.assertIn(self.QUESTION, text)
                self.assertIn("specone pr <ID>", text)
                self.assertRegex(text.lower(), r"only (on|after|when)[^.]*yes")
        # FLOW-SHIP-AC02: the done step never pushes or opens the PR itself.
        text = skill("done")
        self.assertRegex(text, r"Never push and never open the PR|Never run `git push`")
        self.assertNotIn("specone pr <ID>", text)
        self.assertNotIn(self.QUESTION, text)


# --------------------------------------------------------------------------- AC03

CHECK = ".github/workflows/specone-check.yml"
CHECK_QUESTION = (
    "Add a pull request check that runs specone validate in GitHub Actions? Recommended: yes"
)


class PrCheckInitTests(init_tests.InitTestCase):
    """FLOW-SHIP-AC03: `specone init --pr-check` writes the PR check workflow."""

    def test_FLOW_SHIP_AC03_pr_check_writes_and_lists_workflow(self) -> None:
        # FLOW-SHIP-AC03: written, listed in created, first line names the version.
        from specone import __version__

        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            code, payload = self.init(root, "--pr-check")
            self.assertEqual(code, 0, payload)
            self.assertIn(CHECK, payload["created"])
            path = root / CHECK
            self.assertTrue(path.is_file(), "the PR check workflow was not written")
            first = path.read_text(encoding="utf-8").splitlines()[0]
            self.assertEqual(first.strip(), f"# written by specone {__version__}")

    def test_FLOW_SHIP_AC03_dry_run_lists_but_writes_nothing(self) -> None:
        # FLOW-SHIP-AC03: --dry-run lists the file and writes nothing.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            before = init_tests.snapshot(root)
            code, payload = self.init(root, "--pr-check", "--dry-run")
            self.assertEqual(code, 0, payload)
            self.assertIn(CHECK, payload["created"])
            self.assertEqual(init_tests.snapshot(root), before)
            self.assertFalse((root / ".github").exists())

    def test_FLOW_SHIP_AC03_foreign_file_kept_with_exists_warning(self) -> None:
        # FLOW-SHIP-AC03: a file not written by specone stays, warning pr_check_workflow_exists.
        own = "name: our own check\non: push\n"
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", {**PROJECT, CHECK: own})
            code, payload = self.init(root, "--pr-check")
            self.assertEqual(code, 0, payload)
            self.assertEqual((root / CHECK).read_text(encoding="utf-8"), own)
            self.assertNotIn(CHECK, payload["created"])
            self.assertNotIn(CHECK, payload["updated"])
            codes = [w["code"] for w in payload["warnings"]]
            self.assertIn("pr_check_workflow_exists", codes)

    def test_FLOW_SHIP_AC03_older_version_kept_with_outdated_warning(self) -> None:
        # FLOW-SHIP-AC03: an older specone file stays, warning pr_check_workflow_outdated.
        old = "# written by specone 0.0.1\nname: specone check\n"
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", {**PROJECT, CHECK: old})
            code, payload = self.init(root, "--pr-check")
            self.assertEqual(code, 0, payload)
            self.assertEqual((root / CHECK).read_text(encoding="utf-8"), old)
            self.assertNotIn(CHECK, payload["updated"])
            found = [w for w in payload["warnings"] if w["code"] == "pr_check_workflow_outdated"]
            self.assertEqual(len(found), 1, payload["warnings"])
            self.assertIn("specone init --pr-check", flat(found[0]["message"]))

    def test_FLOW_SHIP_AC03_plain_init_never_writes_or_changes_it(self) -> None:
        # FLOW-SHIP-AC03: init without the flags never writes or changes the file.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            code, payload = self.init(root, "--pr-check", "--dry-run")
            self.assertEqual(code, 0, payload)
            payload = self.init_ok(root)
            self.assertFalse((root / CHECK).exists())
            self.assertNotIn(CHECK, payload["created"])
            old = "# written by specone 0.0.1\nname: specone check\n"
            init_tests.write_files(root, {CHECK: old})
            self.init_ok(root)
            self.assertEqual((root / CHECK).read_text(encoding="utf-8"), old)

    def test_FLOW_SHIP_AC03_no_pr_check_saves_the_answer(self) -> None:
        # FLOW-SHIP-AC03: --no-pr-check writes `[ci] pr_check = false`, no file.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            code, payload = self.init(root, "--no-pr-check")
            self.assertEqual(code, 0, payload)
            self.assertIs(self.config(root).get("ci", {}).get("pr_check"), False)
            self.assertFalse((root / CHECK).exists())

    def test_FLOW_SHIP_AC03_both_flags_are_a_usage_error(self) -> None:
        # FLOW-SHIP-AC03: --pr-check with --no-pr-check exits 2 and writes nothing.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            single, _o, err = run_cli(["--root", str(root), "init", "--pr-check", "--dry-run"])
            self.assertNotEqual(single, 2, f"--pr-check is not an option: {err[-200:]}")
            code, _out, _err = run_cli(["--root", str(root), "init", "--pr-check", "--no-pr-check"])
            self.assertEqual(code, 2)
            self.assertFalse((root / CHECK).exists())

    def test_FLOW_SHIP_AC03_git_add_line_names_the_workflow(self) -> None:
        # FLOW-SHIP-AC03: init's commit command lists the file when written.
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            for extra, listed in ((("--pr-check",), True), ((), False)):
                with self.subTest(extra=extra):
                    code, out, err = run_cli(["--root", str(root), "init", *extra])
                    self.assertEqual(code, 0, out + err)
                    line = next(ln for ln in out.splitlines() if "commit: git add " in ln)
                    self.assertEqual(CHECK in line.split(), listed, line)

    def test_FLOW_SHIP_AC03_git_add_line_omits_a_kept_workflow(self) -> None:
        # FLOW-SHIP-AC03: a file init kept (exists or outdated) is not in the commit command.
        for kept in ("name: our own check\non: push\n", "# written by specone 0.0.1\n"):
            with self.subTest(kept=kept), init_tests.temp_dir() as tmp:
                root = init_tests.write_files(tmp / "demo", {**PROJECT, CHECK: kept})
                code, out, err = run_cli(["--root", str(root), "init", "--pr-check"])
                self.assertEqual(code, 0, out + err)
                line = next(ln for ln in out.splitlines() if "commit: git add " in ln)
                self.assertNotIn(CHECK, line.split(), line)

    def test_FLOW_SHIP_AC03_init_skill_asks_the_pr_check_question(self) -> None:
        # FLOW-SHIP-AC03: the init skill asks the question with its own key and flags.
        text = skill("init")
        self.assertIn(CHECK_QUESTION, text)
        self.assertIn("specone init --pr-check", text)
        self.assertIn("specone init --no-pr-check", text)
        self.assertRegex(text, r"\[ci\]\s*`?\s*`?pr_check")

    def test_FLOW_SHIP_AC03_auto_setup_asks_no_pr_check_question(self) -> None:
        # FLOW-SHIP-AC03 (amended 2026-12-22 with SCHEDULED-AUDIT-AC04): the
        # automatic first-run setup asks no CI question and names the init skill.
        for path in INIT_SKILLS:
            with self.subTest(skill=str(path.relative_to(REPO))):
                auto_mode_checks(self, path)

    def test_FLOW_SHIP_AC03_direct_run_asks_both_in_one_batch(self) -> None:
        # FLOW-SHIP-AC03 (amended 2026-12-22): a direct init run asks the PR check
        # question in the same batch as the weekly check question.
        for path in INIT_SKILLS:
            with self.subTest(skill=str(path.relative_to(REPO))):
                direct = before_section(path.read_text(encoding="utf-8"), "Auto mode")
                self.assertIn(CHECK_QUESTION, direct)
                self.assertIn(WEEKLY_QUESTION, direct)
                self.assertRegex(direct, r"(?i)same batch")


class PrCheckSafetyTests(init_tests.InitTestCase):
    """FLOW-SHIP-AC03: the PR check workflow is safe by default."""

    def workflow(self) -> str:
        with init_tests.temp_dir() as tmp:
            root = init_tests.write_files(tmp / "demo", PROJECT)
            code, payload = self.init(root, "--pr-check")
            self.assertEqual(code, 0, payload)
            path = root / CHECK
            if not path.is_file():
                self.fail("specone init --pr-check did not write the PR check workflow")
            return path.read_text(encoding="utf-8")

    def test_FLOW_SHIP_AC03_triggers_pull_request_and_dispatch_only(self) -> None:
        # FLOW-SHIP-AC03: on: pull_request and workflow_dispatch only.
        top = blocks(self.workflow(), "on")
        self.assertEqual(len(top), 1, "one `on:` block")
        self.assertEqual(set(child_keys(top[0][1])), {"pull_request", "workflow_dispatch"})

    def test_FLOW_SHIP_AC03_permissions_contents_read_only(self) -> None:
        # FLOW-SHIP-AC03: permissions are contents: read only.
        found = blocks(self.workflow(), "permissions")
        self.assertTrue(found, "no permissions block")
        union: dict[str, str] = {}
        for value, children in found:
            self.assertEqual(value, "", "permissions must be a mapping, not a shortcut")
            union.update(child_keys(children))
        self.assertEqual(union, {"contents": "read"})

    def test_FLOW_SHIP_AC03_concurrency_per_ref_and_timeout(self) -> None:
        # FLOW-SHIP-AC03: concurrency per ref and a job timeout.
        text = self.workflow()
        found = blocks(text, "concurrency")
        self.assertTrue(found, "no concurrency block")
        self.assertIn("ref", child_keys(found[0][1]).get("group", ""))
        self.assertRegex(text, r"timeout-minutes:\s*\d+")

    def test_FLOW_SHIP_AC03_pinned_actions_full_history_no_token(self) -> None:
        # FLOW-SHIP-AC03: every uses: pinned to a SHA; checkout of the PR head with
        # fetch-depth 0 and persist-credentials false.
        text = self.workflow()
        uses = [v.strip("'\"") for v, _c in blocks(text, "uses")]
        self.assertTrue(any(u.startswith("actions/checkout@") for u in uses), uses)
        for value in uses:
            with self.subTest(uses=value):
                self.assertRegex(value, SHA_RE)
        checkout = [s for s in step_items(text) if "actions/checkout@" in "\n".join(s)]
        self.assertEqual(len(checkout), 1)
        step = "\n".join(checkout[0])
        self.assertRegex(step, r"persist-credentials:\s*false")
        self.assertRegex(step, r"fetch-depth:\s*['\"]?0['\"]?\s*$|fetch-depth:\s*['\"]?0\b")
        self.assertIn("pull_request.head.sha", step)

    def test_FLOW_SHIP_AC03_installs_the_writing_version(self) -> None:
        # FLOW-SHIP-AC03: pip install from the v<version> tag, as SCHEDULED-AUDIT-AC02.
        self.assertIn(PIP_LINE, commands(self.workflow(), "pip install"))

    def test_FLOW_SHIP_AC03_no_expressions_in_run(self) -> None:
        # FLOW-SHIP-AC03: no ${{ }} inside a run: script.
        scripts = run_scripts(self.workflow())
        self.assertTrue(scripts, "no run: steps")
        for script in scripts:
            with self.subTest(script=script[:60]):
                self.assertNotIn("${{", script)

    def test_FLOW_SHIP_AC03_runs_validate_require_tests_and_fails_on_error(self) -> None:
        # FLOW-SHIP-AC03: one step runs specone validate --require-tests; it fails the job.
        text = self.workflow()
        lines = commands(text, "specone validate --require-tests")
        self.assertTrue(lines, "no step runs specone validate --require-tests")
        for line in lines:
            self.assertNotRegex(line, r"\|\|\s*(true|:)")
        self.assertNotRegex(text, r"continue-on-error:\s*true")
        self.assertNotIn("set +e", text)


# --------------------------------------------------------------------------- AC04


def stored(status: str, **extra: Any) -> dict[str, Any]:
    """A stored finding as in review.sarif."""
    data: dict[str, Any] = {
        **audit_tests.code_finding(file="src/db.py"),
        "id": "F1",
        "status": status,
        "first_seen": "2026-12-01T10:00:00Z",
        "fixed_at": None,
        "waiver": None,
    }
    data.update(extra)
    return data


class FixedSarifTests(audit_tests.AuditTestCase):
    """FLOW-SHIP-AC04: fixed findings are not errors in SARIF."""

    def test_FLOW_SHIP_AC04_fixed_is_pass_none_others_unchanged(self) -> None:
        # FLOW-SHIP-AC04: status fixed gives kind pass, level none, properties.status fixed.
        from specone.findings import sarif_result

        result = sarif_result(stored("fixed", fixed_at="2026-12-02T10:00:00Z"))
        self.assertEqual(result.get("kind"), "pass", result)
        self.assertEqual(result.get("level"), "none", result)
        self.assertEqual(result["properties"]["status"], "fixed")
        # FLOW-SHIP-AC04: open and waived are written as before (an old `accepted`
        # finding is read as waived before it is written, WAIVE-ONE-AC04).
        cases = {
            "open": stored("open"),
            "waived": stored("waived", waiver={"by": "a", "reason": "b", "at": "1"}),
        }
        for status, item in cases.items():
            with self.subTest(status=status):
                result = sarif_result(item)
                self.assertEqual(result["level"], "error")
                self.assertNotEqual(result.get("kind"), "pass")
                self.assertEqual(result["properties"]["status"], status)
                self.assertEqual("suppressions" in result, status != "open")

    def audit_report(self, items: list[dict[str, Any]]) -> tuple[int, str, str, Any]:
        with audit_tests.temp_dir() as tmp:
            root = audit_tests.write(tmp, audit_tests.PROJECT)
            data = json.dumps({"findings": items})
            with mock.patch("sys.stdin", io.StringIO(data)), audit_tests.chdir(root):
                code, out, err = self.cli(
                    root,
                    "--sarif",
                    "r.sarif",
                    "--input",
                    "-",
                    "--json",
                    fake=FakeOsv(),
                )
            path = root / "r.sarif"
            written = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        return code, out, err, written

    def test_FLOW_SHIP_AC04_audit_input_fixed_written_as_pass_unknown_rejected(self) -> None:
        # FLOW-SHIP-AC04: a code finding with "status": "fixed" in the audit input.
        items = [
            audit_tests.code_finding(status="fixed"),
            audit_tests.code_finding(slug="xss", status="open"),
            audit_tests.code_finding(slug="csrf"),
        ]
        code, out, err, written = self.audit_report(items)
        self.assertEqual(code, 0, out + err)
        self.assertIsNotNone(written)
        results = {r["ruleId"]: r for r in written["runs"][0]["results"]}
        fixed = results["security/sql-injection"]
        self.assertEqual((fixed.get("kind"), fixed["level"]), ("pass", "none"))
        self.assertEqual(fixed["properties"]["status"], "fixed")
        for rule in ("security/xss", "security/csrf"):
            with self.subTest(rule=rule):
                self.assertEqual(results[rule]["level"], "error")
                self.assertEqual(results[rule]["properties"]["status"], "open")
        # FLOW-SHIP-AC04: only fixed or open: another status is exit 1 with errors.
        for status in ("waived", "bogus"):
            with self.subTest(status=status):
                code, out, _err, written = self.audit_report(
                    [audit_tests.code_finding(status=status)]
                )
                self.assertEqual(code, 1, out)
                self.assertIn("status", [e["field"] for e in json.loads(out)["errors"]])
                self.assertIsNone(written)

    def test_FLOW_SHIP_AC04_security_skill_passes_status_fixed(self) -> None:
        # FLOW-SHIP-AC04: the security skill passes "status": "fixed" for a fixed code finding.
        text = skill("security")
        self.assertRegex(text, r"\"status\": ?\"fixed\"")


if __name__ == "__main__":
    unittest.main()
