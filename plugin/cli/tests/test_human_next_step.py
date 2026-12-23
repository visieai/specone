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
PLUGIN_SKILLS = REPO / "plugin" / "skills"
# OWNER-COMMANDS-AC02: the owner's skills run one command and have no portable copy.
OWNER_SKILLS = ("approve", "waive", "accept")
# HUMAN-NEXT-STEP-AC04: the "Find the CLI" sentence, read with spaces normalized.
OWN_PATH_ONLY = (
    "Write that path out in full in commands you run, never in a variable; show"
    " the user the `cli_command` from `specone next`, not this path."
)
# HUMAN-NEXT-STEP-AC04, WAIVE-ONE-AC06: help never runs `specone next`, so its sentence
# names `specone` for a command shown to the user.
HELP_OWN_PATH_ONLY = (
    "Write that path out in full in commands you run, never in a variable; in a"
    " command you show the user, write `specone`, not this path."
)


def skill_texts() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in USER_SKILLS:
        out[f"plugin/{name}"] = (REPO / "plugin" / "skills" / name / "SKILL.md").read_text("utf-8")
        out[f"portable/{name}"] = (PORTABLE / f"specone-{name}" / "SKILL.md").read_text("utf-8")
    return out


def next_rule_texts() -> dict[str, str]:
    """The copies that end replies with a `Next:` line: all but help (WAIVE-ONE-AC06)."""
    return {k: v for k, v in skill_texts().items() if not k.endswith("/help")}


def payload(action: str) -> dict[str, object]:
    return {
        "action": action,
        "reason": "the reason",
        "command": "/specone:spec X",
        "cli_command": "specone approve X --by <name>",
    }


class HumanNextStepTest(unittest.TestCase):
    def test_HUMAN_NEXT_STEP_AC01_human_step_prints_only_you_run(self) -> None:
        # COMMAND-CONSISTENCY-AC03: `re-approve` is human-only only for a done spec,
        # whose command is the CLI line; an active spec's re-approve runs the spec skill.
        done = payload("re-approve") | {"command": "specone approve X --by <name>"}
        self.assertEqual(
            next_text(done).splitlines(),
            ["re-approve: the reason", "  you run: specone approve X --by <name>"],
        )
        self.assertEqual(
            next_text(payload("re-approve")).splitlines()[1:], ["  run: /specone:spec X"]
        )
        for action in ("approve", "developer review"):
            text = next_text(payload(action))
            self.assertEqual(
                text.splitlines(),
                [f"{action}: the reason", "  you run: specone approve X --by <name>"],
            )
            self.assertNotIn("run: /", text)
            self.assertNotIn("  cli:", text)

    def test_HUMAN_NEXT_STEP_AC01_other_steps_print_one_run_line(self) -> None:
        # SIMPLE-NEXT-AC01 amends "other steps print as before": one `run:` line.
        text = next_text(payload("build"))
        self.assertEqual(text.splitlines()[1:], ["  run: /specone:spec X"])

    def test_HUMAN_NEXT_STEP_AC02_skills_show_the_human_the_cli_command(self) -> None:
        for name, text in next_rule_texts().items():
            flat = " ".join(text.split())
            self.assertRegex(flat, r"exact `cli_command` from `specone next`", name)
            self.assertIn("its `owner_command` in Claude Code", flat, name)  # OWNER-COMMANDS-AC04
            self.assertIn("never your own full CLI path", flat, name)
            self.assertIn("Write that path out in full", flat, name)

    def test_HUMAN_NEXT_STEP_AC03_skills_end_with_next_line(self) -> None:
        for name, text in next_rule_texts().items():
            flat = " ".join(text.split())
            self.assertTrue(re.search(r"end every reply with exactly one `Next:` line", flat), name)

    def test_HUMAN_NEXT_STEP_AC04_full_path_only_for_own_commands(self) -> None:
        names = sorted(
            path.name
            for path in PLUGIN_SKILLS.iterdir()
            if (path / "SKILL.md").is_file() and path.name not in OWNER_SKILLS
        )
        self.assertEqual(len(names), 11, "expected the eleven plugin skills")
        for name in names:
            for label, path in (
                (f"plugin/{name}", PLUGIN_SKILLS / name / "SKILL.md"),
                (f"portable/{name}", PORTABLE / f"specone-{name}" / "SKILL.md"),
            ):
                flat = " ".join(path.read_text("utf-8").split())
                if name == "help":
                    self.assertIn(HELP_OWN_PATH_ONLY, flat, label)
                    self.assertNotIn("from `specone next`", flat, label)
                    continue
                self.assertTrue(OWN_PATH_ONLY in flat, f"{label}: no own-path-only sentence")
                self.assertFalse("in full in every command;" in flat, f"{label}: old sentence")


if __name__ == "__main__":
    unittest.main()
