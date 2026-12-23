"""UPDATE-NOTICE-AC03: help, status and spec show the notice before the Next line."""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
COPIES = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"
RULE = (
    "When `specone next` has `update`, show its `text` as the line directly"
    " before the `Next:` line."
)


def flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


class SkillsShowNoticeAC03Test(unittest.TestCase):
    def test_UPDATE_NOTICE_AC03_help_status_spec_show_the_notice(self) -> None:
        # help writes no `Next:` line and never runs `specone next` (WAIVE-ONE-AC06).
        for name in ("status",):
            for path in (SKILLS / name / "SKILL.md", COPIES / f"specone-{name}" / "SKILL.md"):
                with self.subTest(path=str(path.relative_to(REPO))):
                    self.assertIn(RULE, flat(path))

    def test_UPDATE_NOTICE_AC03_spec_finish_shows_the_notice(self) -> None:
        for path in (SKILLS / "spec" / "SKILL.md", COPIES / "specone-spec" / "SKILL.md"):
            with self.subTest(path=str(path.relative_to(REPO))):
                finish = flat(path).split("## Finish", 1)[1]
                self.assertIn("Show `update.text`, when set, right above `Next:`.", finish)

    def test_UPDATE_NOTICE_AC03_other_skills_do_not(self) -> None:
        names = ("fix", "implement", "review", "done", "plan", "verify", "init", "security", "help")
        for name in names:
            with self.subTest(skill=name):
                self.assertNotIn(RULE, flat(SKILLS / name / "SKILL.md"))


if __name__ == "__main__":
    unittest.main()
