"""Tests for SECURE-VIA-SPEC: security audit fixes go through the spec flow."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests.flow_support import with_linked_parts

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
COPIES = {
    "plugin": REPO / "plugin" / "skills" / "security" / "SKILL.md",
    "portable": CLI_DIR
    / "src"
    / "specone"
    / "templates"
    / "skills"
    / "specone-security"
    / "SKILL.md",
}


def flat(path: Path) -> str:
    """Returns the skill text, linked parts included, with all whitespace runs made one space."""
    return " ".join(with_linked_parts(path).split())


def step(text: str, number: int) -> str:
    """Returns numbered step `number` of the normalized skill text."""
    match = re.search(rf"(?:^| ){number}\. \*\*(.*?)(?= {number + 1}\. \*\*| ## |\Z)", text)
    assert match is not None, f"no step {number}"
    return match.group(1)


def finish(text: str) -> str:
    """Returns the Finish section of the normalized skill text."""
    return text.split("## Finish", 1)[1]


class SecureViaSpecTest(unittest.TestCase):
    def assert_all(self, where: str, needles: tuple[str, ...], name: str) -> None:
        for needle in needles:
            with self.subTest(copy=name, needle=needle):
                self.assertIn(needle, where)

    def test_SECURE_VIA_SPEC_AC01_clean_tree_and_start_branch(self) -> None:
        for name, path in COPIES.items():
            fix = step(flat(path), 6)
            self.assert_all(
                fix,
                (
                    "`git status --porcelain`",
                    "commit or stash",
                    "start no fix while it is not clean",
                    "Record the start branch",
                ),
                name,
            )

    def test_SECURE_VIA_SPEC_AC01_testable_code_findings_use_fix_flow(self) -> None:
        for name, path in COPIES.items():
            # Only this bullet: the joined upgrades.md holds some of the same words.
            fix = step(flat(path), 6).split("**Code finding", 1)[1]
            self.assert_all(
                fix.split("**No fixed version", 1)[0],
                (
                    "that a local test can reproduce or that changes behavior",
                    "switch to the start branch and load `specone:fix`",
                    "(in other tools `specone-fix`; without a Skill tool, read that skill file "
                    "and follow it)",
                    "`file:line`, summary, CWE, secrets masked",
                    '"test locally only, never contact a running system; change only what this '
                    'finding needs; report a related problem as a new finding"',
                    "Skip the fix flow's Finish",
                    "same owning spec in one fix-flow run on that spec, one AC each",
                    "`F<n>: <status>` and the picked IDs left",
                    "after an approval reply go on with the next one",
                    'A "stop" at a finding ends only that finding',
                ),
                name,
            )

    def test_SECURE_VIA_SPEC_AC01_old_direct_code_fix_text_gone(self) -> None:
        for name, path in COPIES.items():
            fix = step(flat(path), 6)
            with self.subTest(copy=name):
                self.assertNotIn("Write no source fix before the failing run.", fix)
                self.assertNotIn("write a regression test that reproduces the risk", fix)

    def test_SECURE_VIA_SPEC_AC02_untested_fixes_and_upgrades_on_audit_branch(self) -> None:
        for name, path in COPIES.items():
            text = flat(path)
            fix = step(text, 6)
            self.assert_all(
                fix,
                (
                    "When the code findings are done, switch to the start branch",
                    "`git switch -c fix/secure-<YYYYMMDD>`",
                    "no local test can reproduce and that changes no behavior "
                    "(deploy, CI, server config, docs)",
                    "`Untested: <reason>`",
                    "then the picked dependency upgrades",
                    "Never pick a choice that is the owner's",
                    "`Not fixed: waiting for your choice`",
                ),
                name,
            )
            # The untested fixes come after the fix flow, upgrades after them.
            self.assertLess(fix.index("`specone:fix`"), fix.index("fix/secure-<YYYYMMDD>"))
            self.assertLess(
                fix.index("`Untested: <reason>`"), fix.index("**Dependency advisory:**")
            )
            suite = step(text, 7)
            self.assert_all(suite, ("test suite", "on `fix/secure-<YYYYMMDD>`"), name)

    def test_SECURE_VIA_SPEC_AC03_report_names_the_proof(self) -> None:
        for name, path in COPIES.items():
            report = step(flat(path), 8)
            self.assert_all(
                report,
                (
                    "`Fixed by <SPEC-ID>-ACnn`",
                    "`Not fixed: <reason>` (with its spec ID when it has one)",
                    "`Untested: <reason>`",
                    "also when the run stops before every picked item is done",
                ),
                name,
            )

    def test_SECURE_VIA_SPEC_AC03_summary_and_finish_name_every_branch(self) -> None:
        for name, path in COPIES.items():
            text = flat(path)
            for where, part in (("summary", step(text, 9)), ("finish", finish(text))):
                self.assert_all(
                    part, ("each spec branch", "`fix/secure-<YYYYMMDD>`"), f"{name}/{where}"
                )


if __name__ == "__main__":
    unittest.main()


class SecureViaSpecReviewFixesTest(unittest.TestCase):
    """SECURE-VIA-SPEC-AC01, AC02, AC03: a dirty tree and the audit branch."""

    def test_SECURE_VIA_SPEC_AC01_no_to_clean_tree_skips_fixes(self) -> None:
        for name, path in COPIES.items():
            with self.subTest(copy=name):
                self.assertIn(
                    'On "no", make no fix and go to step 8 (report) and step 9', step(flat(path), 6)
                )

    def test_SECURE_VIA_SPEC_AC02_audit_branch_only_with_a_picked_item(self) -> None:
        for name, path in COPIES.items():
            text = flat(path)
            with self.subTest(copy=name):
                self.assertIn(
                    "only when at least one picked item is an untested finding or an upgrade",
                    step(text, 6),
                )
                made = "the branch `fix/secure-<YYYYMMDD>` when step 6 made it"
                self.assertIn(made, finish(text))
