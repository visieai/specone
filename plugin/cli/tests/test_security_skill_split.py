"""Tests for SECURITY-SKILL-SPLIT: the security skill loads fix details only for a fix.

Every test name carries the AC it covers. The text tests read the plugin skill
and its portable copy with whitespace joined, so line wrapping never matters.
The rules of the steps that did not move are pinned by the older security
skill tests (`test_skill_secure.py` and the files that use
`with_linked_parts`). The init tests run the CLI at `HEAD`, on a new project
and on one the previous release set up.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.git_support import REPO, commit_all, git, git_env
from tests.test_skill_wording import copies
from tests.test_upgrade_release import (
    HEAD_SKILLS,
    HEAD_SRC,
    extract_old_cli,
    old_step,
    previous_release,
    tree,
)

COPIES = copies("security")
CODEX_SKILL = ".agents/skills/specone-security"
MAX_LINES = 480
# Characters around a pointer's own words in which `fix.md` must be named.
NEAR = 250
# A Markdown link to a `.md` file, and a `.md` path in code form.
MD_LINK = re.compile(r"\]\(([^)\s#]+\.md)(?:#[^)]*)?\)")
MD_CODE = re.compile(r"`((?:\.\./)*[A-Za-z0-9_./-]+\.md)`")

# The rules of step 6 of v0.35.0, by the part of the step that holds them.
MOVED_RULES: dict[str, tuple[str, ...]] = {
    "clean tree": (
        "Run `git status --porcelain`.",
        "There are uncommitted changes; please commit or stash them.",
        "start no fix while it is not clean",
        "never take a reply as proof the tree is clean",
        'On "no", make no fix and go to step 8 (report) and step 9',
        "the plan is stale: show a fresh complete plan",
        "Record the start branch (`git branch --show-current`)",
    ),
    "code finding": (
        "that a local test can reproduce or that changes behavior",
        "switch to the start branch and load `specone:fix`",
        "(in other tools `specone-fix`; without a Skill tool, read that skill file and follow it)",
        "test locally only, never contact a running system",
        "Skip the fix flow's Finish",
        "one fix-flow run on that spec, one AC each",
        'A "stop" at a finding ends only that finding',
    ),
    "no fixed version": (
        "where every picked advisory has `upgrade_to: null`",
        '`replace` "Replace or remove <package>"',
        '`mitigate` "Mitigate in code" and `waive` "Waive"',
        'none marked "(Recommended)"',
        "A bare `yes` never answers it",
        "after the clean-tree check and before the first fix-flow run, up to 4 per message",
        "for a Go `stdlib` row `replace` is not offered",
        "is never in the upgrade plan, and nothing is installed for it",
    ),
    "audit branch": (
        "only when at least one picked item is an untested finding or an upgrade",
        "`git switch -c fix/secure-<YYYYMMDD>`",
        "never commit or push; the changes stay uncommitted for the user",
        "with `Untested: <reason>` in its `fix` text",
    ),
    "scope of a fix": (
        "Change only what that finding needs",
        "Never change the behavior of other routes, endpoints or files",
        "that no picked finding names, even to make them safer",
        "becomes a new finding in the report, not an extra fix",
    ),
    "owner's choice": (
        "Never pick a choice that is the owner's",
        "`Not fixed: waiting for your choice`",
    ),
    "dependency advisory": (
        "propose the CLI's `upgrade_to`, never a version you picked",
        "Read the major flag from the CLI, never work it out",
        "then each major upgrade alone",
        "ask which advisory's `upgrade_to` to install",
        "may skip the 14-day release-age rule only because they fix the listed advisories",
        '"Install this upgrade plan?"',
        "`yes except <package> ...`",
        "`go get toolchain@go<upgrade_to>`",
        "is not in the upgrade plan and no command is run for it",
        "excepting every row counts as `no`",
        "nothing is installed and its advisory stays an open item",
        "when one fails, its error is shown and the remaining rows still run",
    ),
    "major upgrade": (
        "in its own message, never in a batch",
        "This is a major-version upgrade that may break the project",
        'End it with "No recommended answer"',
        "`npm install --ignore-scripts <pkg>@<v>`",
        "change the pin on the manifest line the CLI names",
        "`go get <module>@<upgrade_to>`, then `go mod tidy`",
        "Install nothing else",
    ),
    "transitive package": ("it is never installed as a new direct dependency",),
    "node install": ("every npm, pnpm or yarn command of this step skips install scripts",),
    "python install": ("every pip or uv command of this step refuses source builds",),
}

# The rules of step 7 of v0.35.0; they may stay in `SKILL.md`.
SUITE_RULES = (
    "Run the `test` of each changed app from `.specone/config.toml`",
    "Still missing: say so and run nothing",
    "Show pass or fail",
    "A failure is reported, not hidden, and no fix is undone without asking",
)

# The rules `SKILL.md` keeps in its own fix step (case ignored).
SAFETY_RULES = (
    r"fix only what the user picked",
    # The sentence ends there, or after the pointer: an exception is no safety rule.
    r"start no fix while there are uncommitted changes( \(`fix\.md` says when to check\))?\.",
    r"never commit or push",
    r"install nothing without the user's yes",
    r"skip install scripts and source builds",
)

# File to the words of each pointer to a moved rule.
POINTERS = {
    "SKILL.md": (
        "this skill never runs `specone new`",
        "directive `config`, the fix is",
        "`waive` choice of step 6: each input waiver",
    ),
    "triage.md": (
        "still asks the upgrade plan, major, transitive and no-fix questions",
        "asks each as before, with its own typed reason on `waive`",
    ),
    "upgrades.md": (
        "only for a row named here",
        "keep the code-finding rules of",
        "the major rules of",
    ),
}


def flat(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def pointed_files(text: str) -> set[str]:
    """The `.md` files a skill file points to, relative to its folder.

    Args:
        text: The skill file's text.

    Returns:
        Each link target, and each code-form name that is a bare file name or
        starts with `../` or `references/`; project paths such as `docs/x.md`
        are left out.
    """
    named = {
        n for n in MD_CODE.findall(text) if n.startswith(("../", "references/")) or "/" not in n
    }
    return {n for n in MD_LINK.findall(text) if "://" not in n} | named


class SplitCase(unittest.TestCase):
    """Reads files of both copies; a missing file is a failed assertion."""

    def text(self, skill_md: Path, name: str) -> str:
        """One file of a skill folder, whitespace joined."""
        path = skill_md.with_name(name)
        self.assertTrue(path.is_file(), f"{path.relative_to(REPO)} missing")
        return flat(path.read_text(encoding="utf-8"))

    def fix_step(self, skill_md: Path) -> str:
        """Step 6 as `SKILL.md` itself has it, whitespace joined."""
        match = re.search(
            r"^6\. (\*\*Fix\*\*.*?)(?=^7\. \*\*)",
            skill_md.read_text(encoding="utf-8"),
            re.M | re.S,
        )
        assert match is not None, "no step 6 **Fix** before step 7"
        return flat(match.group(1))

    def after(self, text: str, start: str, length: int = 300) -> str:
        """The text from the first match of `start` on, at most `length` characters more."""
        match = re.search(rf"(?:{start}).{{0,{length}}}", text, re.I)
        if match is None:
            self.fail(f"the fix step does not say {start!r}")
        return match.group(0)


class FixLoadsOnlyForAFixAC01(SplitCase):
    """SECURITY-SKILL-SPLIT-AC01: the fix instructions load only for a fix."""

    def test_SECURITY_SKILL_SPLIT_AC01_short_and_reads_fix_md_first(self) -> None:
        # SECURITY-SKILL-SPLIT-AC01 (Then): at most 480 lines; with something
        # picked, fix.md is read and followed before any change.
        for label, path in COPIES.items():
            with self.subTest(copy=label, check="lines"):
                lines = len(path.read_text(encoding="utf-8").splitlines())
                self.assertLessEqual(lines, MAX_LINES)
            with self.subTest(copy=label, check="reads fix.md"):
                step = self.fix_step(path)
                self.assertRegex(step, r"^\*\*Fix\*\*, only when something was picked")
                self.assertRegex(
                    step, r"(?i)read \[fix\.md\]\(fix\.md\) and follow it before any change"
                )

    def test_SECURITY_SKILL_SPLIT_AC01_nothing_picked_goes_on_without_it(self) -> None:
        # SECURITY-SKILL-SPLIT-AC01 (And): nothing picked: no fix.md; report or summary.
        for label, path in COPIES.items():
            with self.subTest(copy=label):
                branch = self.after(self.fix_step(path), r"nothing (?:was |is )?picked", 200)
                self.assertRegex(branch, r"(?i)(do not|never) read (it|\S*fix\.md)|without \S*fix")
                self.assertRegex(branch, r"step 8 \(report\)")
                self.assertRegex(branch, r"step 9")

    def test_SECURITY_SKILL_SPLIT_AC01_unreadable_fix_md_fixes_nothing(self) -> None:
        # SECURITY-SKILL-SPLIT-AC01 (And): fix.md cannot be read.
        for label, path in COPIES.items():
            with self.subTest(copy=label):
                branch = self.after(self.fix_step(path), r"fix\.md\S* (?:cannot|can't) be read")
                for words in (
                    r"tell the user",
                    r"fix nothing",
                    r"keep every picked item open",
                    r"steps? 8\b.{0,30}\b9\b",
                ):
                    self.assertRegex(branch, re.compile(words, re.I))


class NoRuleIsLostAC02(SplitCase):
    """SECURITY-SKILL-SPLIT-AC02: every rule is still there, and pointers name its file."""

    def test_SECURITY_SKILL_SPLIT_AC02_moved_rules_are_in_fix_md(self) -> None:
        # SECURITY-SKILL-SPLIT-AC02 (Then): step 6 is in fix.md, step 7 in one of the two.
        for label, path in COPIES.items():
            with self.subTest(copy=label):
                fix = self.text(path, "fix.md")
                for part, rules in MOVED_RULES.items():
                    for rule in rules:
                        with self.subTest(part=part, rule=rule):
                            self.assertIn(rule, fix)
                both = f"{self.text(path, 'SKILL.md')} {fix}"
                for rule in SUITE_RULES:
                    with self.subTest(part="full test suite", rule=rule):
                        self.assertIn(rule, both)

    def test_SECURITY_SKILL_SPLIT_AC02_skill_md_keeps_the_safety_rules(self) -> None:
        # SECURITY-SKILL-SPLIT-AC02 (And): five rules hold even when fix.md is not read.
        for label, path in COPIES.items():
            step = self.fix_step(path)
            for rule in SAFETY_RULES:
                with self.subTest(copy=label, rule=rule):
                    self.assertRegex(step, re.compile(rule, re.I))

    def test_SECURITY_SKILL_SPLIT_AC02_pointers_name_fix_md(self) -> None:
        # SECURITY-SKILL-SPLIT-AC02 (And): each pointer to a moved rule names fix.md.
        for label, path in COPIES.items():
            for name, anchors in POINTERS.items():
                text = self.text(path, name)
                for anchor in anchors:
                    with self.subTest(copy=label, file=name, pointer=anchor):
                        self.assertIn(anchor, text)
                        at = text.index(anchor)
                        near = text[max(0, at - NEAR) : at + len(anchor) + NEAR]
                        self.assertIn("fix.md", near)


class InitCase(unittest.TestCase):
    """Runs the CLI at `HEAD` in a temp project with its own home folder."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home, self.project = self.tmp / "home", self.tmp / "project"
        home.mkdir()
        self.project.mkdir()
        self.variables = git_env({"HOME": str(home), "USERPROFILE": str(home)})
        self.variables["SPECONE_NO_UPDATE_CHECK"] = "1"
        git(self.project, "init", "-q", env=self.variables)
        self.skill = self.project / CODEX_SKILL

    def init_codex(self) -> dict[str, str]:
        """Runs `init --tools codex`; returns each skill path with its method."""
        proc = subprocess.run(
            [sys.executable, "-m", "specone", "init", "--tools", "codex", "--json"],
            cwd=self.project,
            env={**self.variables, "PYTHONPATH": str(HEAD_SRC)},
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out: dict[str, Any] = json.loads(proc.stdout)
        return {item["path"]: item["method"] for item in out["tools"]}

    def assert_whole_skill(self) -> None:
        """Asserts the project has HEAD's skill with `fix.md`, and no dead file pointer."""
        files = tree(self.skill)
        self.assertEqual(files, tree(HEAD_SKILLS / "specone-security"))
        self.assertLessEqual({"SKILL.md", "fix.md"}, set(files))
        for name in ("SKILL.md", "fix.md"):
            pointed = pointed_files(files[name].decode("utf-8"))
            self.assertTrue(pointed, f"{name} points to no file")
            for target in sorted(pointed):
                with self.subTest(file=name, target=target):
                    self.assertTrue((self.skill / target).is_file(), f"{target} missing")


class NewProjectAC03(InitCase):
    """SECURITY-SKILL-SPLIT-AC03: a new project gets both files."""

    def test_SECURITY_SKILL_SPLIT_AC03_init_codex_writes_fix_md(self) -> None:
        # SECURITY-SKILL-SPLIT-AC03 (Then): init on a new project.
        self.init_codex()
        self.assert_whole_skill()


class UpgradedProjectAC03(InitCase):
    """SECURITY-SKILL-SPLIT-AC03: a project the previous release set up."""

    def setUp(self) -> None:
        super().setUp()
        tag = previous_release(REPO, self.variables)
        old = self.tmp / "old"
        old.mkdir()
        old_src = extract_old_cli(tag, old, self.variables)
        argv = [sys.executable, "-m", "specone", "init", "--tools", "codex", "--json"]
        old_variables = {**self.variables, "PYTHONPATH": str(old_src)}
        old_step(tag, "old init", argv, self.project, old_variables)

    def test_SECURITY_SKILL_SPLIT_AC03_unedited_old_copy_is_updated(self) -> None:
        # SECURITY-SKILL-SPLIT-AC03 (Then): init upgrades an unedited copy.
        commit_all(self.project, "set up with the previous release")
        self.assertNotEqual(self.init_codex()[CODEX_SKILL], "conflict")
        self.assert_whole_skill()

    def test_SECURITY_SKILL_SPLIT_AC03_edited_old_copy_is_kept(self) -> None:
        # SECURITY-SKILL-SPLIT-AC03 (And): an edited copy is a conflict, byte for byte kept.
        path = self.skill / "SKILL.md"
        path.write_bytes(path.read_bytes() + b"\nA local note.\n")
        commit_all(self.project, "set up with the previous release, then edited")
        before = tree(self.skill)
        self.assertEqual(self.init_codex()[CODEX_SKILL], "conflict")
        self.assertEqual(tree(self.skill), before)


if __name__ == "__main__":
    unittest.main()
