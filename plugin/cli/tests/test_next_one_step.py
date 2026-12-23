"""Tests for NEXT-ONE-STEP: the next step is always one clear step."""

from __future__ import annotations

import unittest

from tests.support import make_project
from tests.test_context import ContextCase
from tests.test_human_next_step import next_rule_texts as skill_texts

UNCONFIRMED = {".specone/knowledge/apps/web/stack.md": "status: unconfirmed\n"}
CONFIRMED = {".specone/knowledge/apps/web/stack.md": "status: confirmed\n"}


class NextOneStepTest(ContextCase):
    def test_NEXT_ONE_STEP_AC01_unconfirmed_stack_is_one_step(self) -> None:
        root = make_project(self.tmp(), UNCONFIRMED)
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "init")
        self.assertIn("web", payload["reason"])
        self.assertIn("review", payload["reason"])
        self.assertIn("stack.md", payload["reason"])
        self.assertNotIn("specone new", payload["reason"])
        self.assertNotIn("feature", payload["reason"])
        self.assertEqual(
            payload["cli_command"], "specone stack detect --app web --write --confirmed"
        )
        self.assertTrue(payload["command"].endswith("init"), payload)

    def test_NEXT_ONE_STEP_AC01_confirmed_stack_starts_a_feature(self) -> None:
        root = make_project(self.tmp(), CONFIRMED)
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "spec")
        self.assertNotIn("stack", payload["reason"])

    def test_NEXT_ONE_STEP_AC02_skills_show_command_for_agent_steps(self) -> None:
        for name, text in skill_texts().items():
            flat = " ".join(text.split())
            self.assertIn("show its `command` (the skill", flat, name)
            self.assertIn("only for a human-only step", flat, name)

    def test_NEXT_ONE_STEP_AC03_skills_show_whole_command_one_line(self) -> None:
        for name, text in skill_texts().items():
            flat = " ".join(text.split())
            self.assertIn("whole, on one line, in a code span", flat, name)
            self.assertIn("its `owner_command` in Claude Code", flat, name)  # OWNER-COMMANDS-AC04
            self.assertIn("exactly one `Next:` line", flat, name)


if __name__ == "__main__":
    unittest.main()
