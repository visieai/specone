"""Tests for HUMAN-NEXT-STEP: a human step is shown as one copy-ready command."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from specone.context import next_text

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
USER_SKILLS = ("spec", "fix", "status", "help", "init", "security")
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills"


def skill_texts() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in USER_SKILLS:
        out[f"plugin/{name}"] = (REPO / "plugin" / "skills" / name / "SKILL.md").read_text("utf-8")
        out[f"portable/{name}"] = (PORTABLE / f"specone-{name}" / "SKILL.md").read_text("utf-8")
    return out


def payload(action: str) -> dict[str, object]:
    return {
        "action": action,
        "reason": "the reason",
        "command": "/specone:spec X",
        "cli_command": "specone approve X --by <name>",
    }


class HumanNextStepTest(unittest.TestCase):
    def test_HUMAN_NEXT_STEP_AC01_human_step_prints_only_you_run(self) -> None:
        for action in ("approve", "re-approve", "developer review"):
            text = next_text(payload(action))
            self.assertEqual(
                text.splitlines(),
                [f"{action}: the reason", "  you run: specone approve X --by <name>"],
            )
            self.assertNotIn("run: /", text)
            self.assertNotIn("  cli:", text)

    def test_HUMAN_NEXT_STEP_AC01_other_steps_unchanged(self) -> None:
        text = next_text(payload("build"))
        self.assertEqual(
            text.splitlines()[1:],
            [
                "  cli: specone approve X --by <name>",
                "  run: /specone:spec X (Claude Code; other tools: skill specone-spec)",
            ],
        )

    def test_HUMAN_NEXT_STEP_AC02_skills_show_the_human_the_cli_command(self) -> None:
        for name, text in skill_texts().items():
            flat = " ".join(text.split())
            self.assertRegex(flat, r"exact `cli_command` from `specone next`", name)
            self.assertIn("prefixed with `!`", flat, name)
            self.assertIn("never your own full CLI path", flat, name)
            self.assertIn("Write that path out in full", flat, name)

    def test_HUMAN_NEXT_STEP_AC03_skills_end_with_next_line(self) -> None:
        for name, text in skill_texts().items():
            flat = " ".join(text.split())
            self.assertTrue(re.search(r"end every reply with exactly one `Next:` line", flat), name)


if __name__ == "__main__":
    unittest.main()
