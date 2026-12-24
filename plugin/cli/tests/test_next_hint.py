"""Tests for NEXT-HINT: the Next line is the exact text to type."""

from __future__ import annotations

import unittest

from tests.test_human_next_step import next_rule_texts, skill_texts

RULE_START = "end every reply with exactly one `Next:` line"


def closing_rule(text: str) -> str:
    """The closing Next rule paragraph, flattened to one line ('' when missing)."""
    for block in text.split("\n\n"):
        flat = " ".join(block.split())
        if RULE_START in flat:
            return flat
    return ""


CLOSING_START = "end every reply"


def closing_sentence(paragraph: str) -> str:
    """The closing rule starting at "end every reply" ('' when missing).

    The sentence ends at the first period outside a code span that is followed by
    a space or the end of the paragraph.
    """
    start = paragraph.find(CLOSING_START)
    if start < 0:
        return ""
    in_code = False
    for index in range(start, len(paragraph)):
        char = paragraph[index]
        if char == "`":
            in_code = not in_code
        elif char == "." and not in_code and paragraph[index + 1 : index + 2] in ("", " "):
            return paragraph[start : index + 1]
    return paragraph[start:]


class NextHintTest(unittest.TestCase):
    def rules(self) -> dict[str, str]:
        texts = next_rule_texts()
        # NEXT-HINT-AC01: every copy is checked, the user skills and their portable copies
        # (help writes no `Next:` line, WAIVE-ONE-AC06).
        self.assertEqual(len(texts), 10)
        out = {name: closing_rule(text) for name, text in texts.items()}
        for name, rule in out.items():
            self.assertTrue(rule, f"{name}: no closing `Next:` rule paragraph")
        return out

    def test_NEXT_HINT_AC01_active_build_is_not_a_handoff(self) -> None:
        # covers: NEXT-HINT-AC01
        for name, rule in self.rules().items():
            with self.subTest(skill=name):
                self.assertNotIn("Always end every reply", rule)
                self.assertIn("Only for a command handoff", rule)
                self.assertIn("no `Next:` line", rule)
                self.assertIn("one `$` prefix in Codex", rule)
                self.assertIn("only when a stopped run needs resuming", rule)

    def test_NEXT_HINT_AC01_approved_runs_continue_until_a_real_stop(self) -> None:
        texts = skill_texts()
        for tool in ("plugin", "portable"):
            for skill in ("spec", "fix"):
                name = f"{tool}/{skill}"
                with self.subTest(skill=name):
                    text = " ".join(texts[name].split())
                    self.assertIn("After recorded approval, continue automatically", text)
                    self.assertIn("changed criteria require fresh approval", text)
                    self.assertIn("ask the blocking question", text)
                    self.assertIn("same spec ID", text)
                    # Finish is shared with idle command handoffs (PLUGIN-BASE).
                    before_finish = text.split("## Finish")[0]
                    self.assertIn("do not enter **Finish**", before_finish)
                    self.assertIn("do not offer to run it", before_finish)
                    self.assertIn("through verification and completion", before_finish)

    def test_NEXT_HINT_AC01_last_line_is_next_text(self) -> None:
        # NEXT-HINT-AC01: the last line is `Next: <text>`.
        for name, rule in self.rules().items():
            self.assertIn("`Next: <text>`", rule, name)
            self.assertRegex(rule, r"(?i)\blast line\b", name)

    def test_NEXT_HINT_AC01_text_is_the_step_specone_next_gives(self) -> None:
        # NEXT-HINT-AC01: the Next line is the step `specone next` gives, for both
        # agent and human steps.
        for name, rule in self.rules().items():
            self.assertIn("the step `specone next` gives", rule, name)

    def test_NEXT_HINT_AC01_text_is_exactly_what_the_user_types(self) -> None:
        # NEXT-HINT-AC01: <text> is exactly what the user types, a /specone:... command
        # for an agent step and, for a human step, the `cli_command` from `specone next`
        # (`! <command>` in Claude Code, the bare command elsewhere).
        # Plugin copies name a `/specone:<name>` command; portable copies (other tools,
        # INSTALL-ANY-TOOL-AC06) name the rendered form `specone-<name>` and no plugin command.
        for name, rule in self.rules().items():
            self.assertRegex(rule, r"(?i)exactly what the user types", name)
            if name.startswith("plugin/"):
                self.assertRegex(rule, r"`/specone:(<name>|[a-z][a-z-]*)", name)
            else:
                self.assertRegex(rule, r"`specone-(<name>|[a-z][a-z-]*)", name)
                self.assertNotIn("/specone:", rule, name)
            # NEXT-HINT-AC01: the human command is the `cli_command` from `specone next`,
            # typed as `! <command>` in Claude Code and as the bare command elsewhere.
            self.assertIn("cli_command", rule, name)
            self.assertIn("in Claude Code", closing_sentence(rule), name)
            self.assertRegex(rule, r"(?i)\bbare\b", name)
            self.assertNotIn("else what you do next", rule, name)

    def test_NEXT_HINT_AC01_condition_words_are_forbidden(self) -> None:
        # NEXT-HINT-AC01: no condition word ("if", "first", "after") on the line.
        for name, rule in self.rules().items():
            self.assertRegex(rule, r"(?i)\bno condition word", name)
            for word in ("if", "first", "after"):
                self.assertRegex(rule, rf"[\"'`“]{word}[\"'`”]", f"{name}: {word}")

    def test_NEXT_HINT_AC01_nothing_else_on_the_line(self) -> None:
        # NEXT-HINT-AC01: nothing else on the Next line.
        for name, rule in self.rules().items():
            self.assertRegex(rule, r"(?i)nothing else on the line", name)

    def test_NEXT_HINT_AC01_earlier_step_goes_above_the_line(self) -> None:
        # NEXT-HINT-AC01: a step the user takes first (such as reading the ACs) is
        # written above the Next line.
        for name, rule in self.rules().items():
            self.assertRegex(rule, r"(?i)\babove (that|the|this) line\b", name)


if __name__ == "__main__":
    unittest.main()
