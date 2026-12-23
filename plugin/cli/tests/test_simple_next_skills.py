"""Tests for SIMPLE-NEXT-AC02: skills ask for one command per reply."""

from __future__ import annotations

import unittest

from tests.test_human_next_step import next_rule_texts as skill_texts

ONE_COMMAND = (
    "Ask for at most one command per reply, in that `Next:` line; ask for the next"
    " one in a later reply. Batched questions (D0023) stay allowed."
)


class SimpleNextSkillsTest(unittest.TestCase):
    def test_SIMPLE_NEXT_AC02_skills_ask_for_one_command_per_reply(self) -> None:
        texts = skill_texts()
        self.assertEqual(len(texts), 10, "five skills and their copies; help has no Next rule")
        for name, text in texts.items():
            flat = " ".join(text.split())
            self.assertIn(ONE_COMMAND, flat, f"{name}: missing one-command sentence")


if __name__ == "__main__":
    unittest.main()
