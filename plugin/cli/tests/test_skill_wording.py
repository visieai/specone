"""Tests for the skill wording fixes (spec: SKILL-WORDING).

Every test name carries the AC it covers. The skills and agents are plain
text, so these tests read them: the plugin source and the portable
`specone-*` copy that `make skills` renders, one subTest per copy.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests.flow_support import parts_text
from tests.test_plugin_files import normalize
from tests.test_skill_review16 import FREE_TEXT_OPTION, OWNER_TYPED, QUOTE_RULE, QUOTED_SKILLS
from tests.test_skill_spec import section

CLI_DIR = Path(__file__).resolve().parents[1]
PLUGIN = CLI_DIR.parent
SKILLS = PLUGIN / "skills"
AGENTS = PLUGIN / "agents"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills"
REFERENCE = re.compile(r"references/([A-Za-z0-9_.-]+\.md)")
FINDINGS_LIST = "`specone findings list <ID> --json`"
REVIEWER_COPIES = {
    "plugin": AGENTS / "spec-reviewer.md",
    "portable": PORTABLE / "specone-spec" / "references" / "spec-reviewer.md",
}
APP_TEST = ("the app's `test`", "`app.test`", "`[[apps]].test`")


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return path.read_text(encoding="utf-8")


def copies(name: str) -> dict[str, Path]:
    """Names the plugin source and the portable copy of one skill's `SKILL.md`.

    Args:
        name: The plugin skill folder name, such as `verify`.

    Returns:
        Copy label to the `SKILL.md` path.
    """
    return {
        "plugin": SKILLS / name / "SKILL.md",
        "portable": PORTABLE / f"specone-{name}" / "SKILL.md",
    }


def free_text_block(path: Path) -> str:
    """Returns the shared free-text block of a skill, whitespace collapsed.

    Args:
        path: The skill's `SKILL.md`.

    Returns:
        The text from the free-text rule up to the next heading.

    Raises:
        AssertionError: When the skill has no free-text rule.
    """
    text = normalize(read(path))
    start = text.find(normalize(QUOTE_RULE))
    if start < 0:
        raise AssertionError(f"{path}: no free-text rule")
    end = text.find(" ## ", start)
    return text[start : end if end >= 0 else len(text)]


def numbered_step(steps: str, number: int) -> str:
    """Cuts one numbered step out of a normalized Steps section.

    Args:
        steps: The normalized Steps text.
        number: The step number.

    Returns:
        The step text, up to the next step (empty when missing).
    """
    start = steps.find(f"{number}. **")
    if start < 0:
        return ""
    end = steps.find(f"{number + 1}. **", start)
    return steps[start : end if end >= 0 else len(steps)]


class PortableReferencesAC01Test(unittest.TestCase):
    """SKILL-WORDING-AC01: every reference a portable copy names ships in it."""

    def test_SKILL_WORDING_AC01_named_references_exist_in_each_copy(self) -> None:
        # SKILL-WORDING-AC01: each `references/<file>` named in a copy's `.md`
        # files exists in that copy's `references/` folder.
        folders = sorted(PORTABLE.glob("specone-*"))
        self.assertTrue(folders, "no portable skill copies")
        for folder in folders:
            for path in sorted(folder.rglob("*.md")):
                for name in sorted(set(REFERENCE.findall(read(path)))):
                    with self.subTest(copy=folder.name, file=path.name, reference=name):
                        self.assertTrue(
                            (folder / "references" / name).is_file(),
                            f"{folder.name}/{path.name} names references/{name}, not shipped",
                        )

    def test_SKILL_WORDING_AC01_fix_ships_test_writer(self) -> None:
        # SKILL-WORDING-AC01: the named case, `specone-fix/references/test-writer.md`.
        copy = PORTABLE / "specone-fix"
        self.assertIn("references/test-writer.md", read(copy / "SKILL.md"))
        self.assertTrue(
            (copy / "references" / "test-writer.md").is_file(),
            "specone-fix/references/test-writer.md missing",
        )


class StdinRuleAC02Test(unittest.TestCase):
    """SKILL-WORDING-AC02: one rule for what goes on stdin."""

    def test_SKILL_WORDING_AC02_free_text_block_allows_literals_only(self) -> None:
        # SKILL-WORDING-AC02: the shared block says a fixed literal note (such as
        # `"start"`) may stay on the command line, and text from a user, a file,
        # an agent or a `<placeholder>` goes on stdin.
        for name in QUOTED_SKILLS:
            for label, path in copies(name).items():
                with self.subTest(skill=name, copy=label):
                    block = free_text_block(path)
                    self.assertNotIn("shown in quotes below", block)
                    for needle in (
                        "literal",
                        '`"start"`',
                        "may stay on the command line",
                        "a file",
                        "`<placeholder>`",
                        "on stdin",
                    ):
                        self.assertIn(needle, block, f"the free-text block lacks {needle!r}")

    def test_SKILL_WORDING_AC02_no_placeholder_in_quoted_option(self) -> None:
        # SKILL-WORDING-AC02 (glossary): none of the six free-text options in a
        # command the agent runs holds a `<placeholder>` inside its quoted value.
        sources = {
            "plugin": [*sorted(SKILLS.rglob("*.md")), *sorted(AGENTS.glob("*.md"))],
            "portable": sorted(PORTABLE.rglob("*.md")),
        }
        for label, files in sources.items():
            self.assertTrue(files, label)
            for path in files:
                for match in FREE_TEXT_OPTION.finditer(read(path)):
                    with self.subTest(copy=label, file=str(path.relative_to(PLUGIN))):
                        self.assertIn(
                            match.group(1),
                            OWNER_TYPED,
                            f"quoted placeholder in {match.group(0)!r}",
                        )


class VerifyTestCommandsAC03Test(unittest.TestCase):
    """SKILL-WORDING-AC03: verify names both test commands."""

    def test_SKILL_WORDING_AC03_step_one_names_both_commands(self) -> None:
        # SKILL-WORDING-AC03: with neither test command set, step 1 names the
        # spec's front matter `test` and the app's `test`, not "Both are null".
        for label, path in copies("verify").items():
            with self.subTest(copy=label):
                step = numbered_step(normalize(section(read(path), "Steps")), 1)
                self.assertTrue(step, "no step 1")
                self.assertNotIn("Both are null", step)
                bullets = [b for b in step.split(" - ") if "fails at once" in b]
                self.assertTrue(bullets, "step 1 has no bullet where verify fails at once")
                self.assertIn("front matter `test`", bullets[0])
                self.assertTrue(
                    any(name in bullets[0] for name in APP_TEST),
                    "the no-test bullet does not name the app's `test`",
                )

    def test_SKILL_WORDING_AC03_failures_names_both_commands(self) -> None:
        # SKILL-WORDING-AC03: failures.md "No test command" names both commands.
        for label, path in copies("verify").items():
            with self.subTest(copy=label):
                text = normalize(section(parts_text(path), "No test command"))
                self.assertNotIn("Both are null", text)
                self.assertIn("front matter `test`", text)
                self.assertTrue(
                    any(name in text for name in APP_TEST),
                    "No test command does not name the app's `test`",
                )


class DoneOpenMajorsAC04Test(unittest.TestCase):
    """SKILL-WORDING-AC04: done step 0 stops on open majors."""

    def test_SKILL_WORDING_AC04_preflight_refuses_on_open_majors(self) -> None:
        # SKILL-WORDING-AC04: step 0 reads `findings list`, writes nothing, names
        # each open major's ID, points to the review step or `findings waive`
        # (amended by WAIVE-ONE: accept removed), and returns `refused`.
        for label, path in copies("done").items():
            with self.subTest(copy=label):
                step = numbered_step(normalize(section(read(path), "Steps")), 0)
                self.assertTrue(step, "no step 0")
                self.assertIn(FINDINGS_LIST, step)
                tail = step[step.find(FINDINGS_LIST) :]
                self.assertNotIn("findings accept", tail)
                for needle in (
                    "major",
                    "write nothing",
                    "ID",
                    "review step",
                    "findings waive`",
                    "`refused`",
                ):
                    self.assertIn(needle, tail, f"the open-majors check lacks {needle!r}")

    def test_SKILL_WORDING_AC04_accepted_waived_and_no_sarif_pass(self) -> None:
        # SKILL-WORDING-AC04: waived majors (old accepted ones read as waived,
        # WAIVE-ONE-AC04), and a spec with no `review.sarif`, do not stop done.
        for label, path in copies("done").items():
            with self.subTest(copy=label):
                step = numbered_step(normalize(section(read(path), "Steps")), 0)
                start = step.find(FINDINGS_LIST)
                self.assertGreaterEqual(start, 0, "step 0 never reads `findings list`")
                tail = step[start:]
                for needle in ("waived", "`review.sarif`"):
                    self.assertIn(needle, tail, f"the open-majors check lacks {needle!r}")

    def test_SKILL_WORDING_AC04_check_runs_before_any_write(self) -> None:
        # SKILL-WORDING-AC04: the check comes after `specone next` and before
        # step 1 sets `status: active`.
        for label, path in copies("done").items():
            with self.subTest(copy=label):
                text = normalize(section(read(path), "Steps"))
                self.assertIn(FINDINGS_LIST, text)
                self.assertLess(text.index("`specone next <ID> --json`"), text.index(FINDINGS_LIST))
                self.assertLess(text.index(FINDINGS_LIST), text.index("`status: active`"))


class RequirementsCoveredAC05Test(unittest.TestCase):
    """SKILL-WORDING-AC05: the spec reviewer checks every Requirement has an AC."""

    def check(self, path: Path) -> str:
        """Returns the numbered check that names Requirements.

        Args:
            path: The spec-reviewer file.

        Returns:
            The check text, whitespace collapsed.
        """
        checks = normalize(section(read(path), "What to check (the spec reviewlist)"))
        items = re.split(r" (?=\d+\. \*\*)", checks)
        found = [item for item in items if "Requirement" in item]
        self.assertTrue(found, "no check names Requirements")
        return found[0]

    def test_SKILL_WORDING_AC05_every_requirement_needs_an_ac(self) -> None:
        # SKILL-WORDING-AC05: one check says every Requirement is covered by at
        # least one AC, its trigger in the Given or When and its result in the Then.
        for label, path in REVIEWER_COPIES.items():
            with self.subTest(copy=label):
                item = self.check(path)
                for needle in ("every Requirement", "at least one AC", "Given", "When", "Then"):
                    self.assertIn(needle, item)

    def test_SKILL_WORDING_AC05_uncovered_requirement_is_scope_finding(self) -> None:
        # SKILL-WORDING-AC05: a Requirement with no AC is a finding with `ac: null`
        # and check `scope`, suggesting the missing AC or dropping the Requirement;
        # the return format keeps its check values.
        for label, path in REVIEWER_COPIES.items():
            with self.subTest(copy=label):
                item = self.check(path)
                for needle in ("`ac: null`", "`scope`", "drop"):
                    self.assertIn(needle, item)
                self.assertIn(
                    "testable|edge-case|contradiction|scope|readability",
                    normalize(section(read(path), "Return")),
                )


if __name__ == "__main__":
    unittest.main()
