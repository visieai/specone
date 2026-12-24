"""Tests for COMMAND-CONSISTENCY AC01, AC02 (skills), AC04 (docs) and AC05.

Text checks read files with whitespace normalized, so line breaks may differ.
Each check is made on the plugin skill and on its portable copy.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests.test_human_next_step import next_rule_texts, skill_texts

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills"


def flat(text: str) -> str:
    return " ".join(text.split())


def copies(name: str, part: str = "SKILL.md") -> dict[str, str]:
    """Reads one skill file from the plugin and from its portable copy."""
    return {
        f"plugin/{name}": flat((SKILLS / name / part).read_text("utf-8")),
        f"portable/{name}": flat((PORTABLE / f"specone-{name}" / part).read_text("utf-8")),
    }


def doc(rel: str) -> str:
    return flat((REPO / rel).read_text("utf-8"))


class HelpNextLineAC01Test(unittest.TestCase):
    def test_COMMAND_CONSISTENCY_AC01_help_runs_no_next_and_has_no_next_line(self) -> None:
        # COMMAND-CONSISTENCY-AC01 (amended by WAIVE-ONE-AC06): help does not run
        # `specone next` and its reply has no `Next:` line.
        for name, text in copies("help").items():
            with self.subTest(copy=name):
                self.assertNotIn("Next: <reason>. Run: <command>", text)
                self.assertIn("Never run `specone next` here, and write no `Next:` line.", text)
                self.assertNotIn("Run `specone next", text)

    def test_COMMAND_CONSISTENCY_AC01_next_step_is_shown_by_status(self) -> None:
        # COMMAND-CONSISTENCY-AC01 (amended by WAIVE-ONE-AC06): the next step is
        # shown by `/specone:status`, named on the last line.
        texts = copies("help")
        self.assertIn("See what to do next: `/specone:status`", texts["plugin/help"])
        self.assertIn("See what to do next: `specone-status`", texts["portable/help"])

    def test_COMMAND_CONSISTENCY_AC01_not_set_up_names_spec_without_next(self) -> None:
        texts = copies("help")
        self.assertIn("`/specone:spec <idea>` sets specone up on first use.", texts["plugin/help"])
        self.assertIn("`specone-spec <idea>` sets specone up on first use.", texts["portable/help"])

    def test_COMMAND_CONSISTENCY_AC01_adopt_and_validate_have_no_launcher_path(self) -> None:
        for name, text in copies("help").items():
            with self.subTest(copy=name):
                self.assertNotIn(".specone/bin/specone adopt", text)
                self.assertNotIn(".specone/bin/specone validate", text)
                self.assertIn("`specone adopt`, then `specone validate --require-tests`", text)

    def test_COMMAND_CONSISTENCY_AC01_help_all_in_claude_code_lists_init(self) -> None:
        text = copies("help")["plugin/help"]
        self.assertNotIn("**Other tools only.**", text)
        all_step = text.split("**All commands.**", 1)[1].split("**Less common operation.**")[0]
        self.assertIn("**Not in Codex.** Only when the argument is `all`", all_step)
        self.assertIn("`/specone:init` (advanced)", all_step)


class ToolFormAC02Test(unittest.TestCase):
    """COMMAND-CONSISTENCY-AC02: one rule in each copy turns every form into its tool's form."""

    RULE = (
        "The CLI may name a command as `/specone:<name>` (the Claude Code plugin form),"
        " `/specone-<name>` or the skill `specone-<name>`; in this tool always write it as"
        " `specone-<name>` with this tool's prefix: Claude Code: `/specone-<name>`."
        " Codex chat (including Next): `$specone-<name>`. Other tools: the skill `specone-<name>`."
    )

    def test_COMMAND_CONSISTENCY_AC02_every_copy_rewrites_all_three_forms(self) -> None:
        texts = skill_texts()
        self.assertEqual(len(texts), 12)
        for name, text in texts.items():
            if name.startswith("plugin/"):
                continue
            with self.subTest(copy=name):
                self.assertIn(self.RULE, flat(text))
                # No second, conflicting rule about the Claude Code form.
                self.assertNotIn("a copy writes each form", flat(text))

    def test_COMMAND_CONSISTENCY_AC02_plugin_keeps_its_own_form(self) -> None:
        for name, text in next_rule_texts().items():  # help: no Next rule (WAIVE-ONE-AC06)
            with self.subTest(copy=name):
                want = "`/specone:<name>`," if name.startswith("plugin/") else "`specone-<name>`,"
                self.assertIn(f"show its `command` (the skill {want}", flat(text))


class DocsAC04Test(unittest.TestCase):
    UPGRADE = "update with `/specone:init`, or `specone init` in a terminal"
    SUGGEST = "setup turns on prompt suggestions in Claude Code"

    def test_COMMAND_CONSISTENCY_AC04_help_lists_three_cli_groups(self) -> None:
        for name, text in copies("help").items():
            with self.subTest(copy=name):
                self.assertIn(
                    "three CLI groups (`you use`, `you decide` and `used by the skills`)", text
                )

    def test_COMMAND_CONSISTENCY_AC04_readme_lists_the_same_groups(self) -> None:
        text = doc("README.md")
        for group in ("you use", "you decide", "used by the skills"):
            with self.subTest(group=group):
                self.assertIn(f"**{group}**", text)
        self.assertIn("**you decide** (`approve`)", text)

    def test_COMMAND_CONSISTENCY_AC04_readme_and_install_say_the_same_sentences(self) -> None:
        for rel in ("README.md", "docs/install.md"):
            text = doc(rel).lower()
            with self.subTest(doc=rel):
                self.assertIn(self.UPGRADE, text)
                self.assertIn(self.SUGGEST.lower(), text)


class NoRepeatedCallsAC05Test(unittest.TestCase):
    def test_COMMAND_CONSISTENCY_AC05_done_reads_one_context(self) -> None:
        for name, text in copies("done").items():
            with self.subTest(copy=name):
                self.assertEqual(text.count("`specone context <ID> --json`"), 1)
                self.assertIn(
                    "Run `specone context <ID> --json` once and keep it (state, lane and"
                    " `trace` come from it)",
                    text,
                )
                self.assertEqual(text.count("specone state get"), 1)
                self.assertIn("`runs` in `specone state get <ID> --json`", text)
                self.assertNotIn("specone trace", text)

    def test_COMMAND_CONSISTENCY_AC05_verify_reuses_its_first_context(self) -> None:
        for name, text in copies("verify").items():
            with self.subTest(copy=name):
                self.assertEqual(text.count("Run `specone context"), 1)
                self.assertIn("`spec.acs` from step 1's `specone context <ID> --json`", text)

    def test_COMMAND_CONSISTENCY_AC05_spec_reads_rounds_from_its_context(self) -> None:
        for name, text in copies("spec").items():
            with self.subTest(copy=name):
                self.assertNotIn("specone state get", text)
                self.assertIn("`verify_rounds` from the brief `specone context` call above", text)

    def test_COMMAND_CONSISTENCY_AC05_status_runs_trace_once(self) -> None:
        for name, text in copies("status").items():
            with self.subTest(copy=name):
                self.assertEqual(len(re.findall(r"specone trace", text)), 1)
                self.assertIn("`specone trace --json` once", text)
                self.assertNotIn("specone trace <spec_id>", text)


if __name__ == "__main__":
    unittest.main()
