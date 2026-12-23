"""Tests for OWNER-COMMANDS AC02 and AC04: owner skills and the one Claude Code form.

Text checks read files with whitespace normalized, so line breaks may differ.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import POSIX_ONLY
from tests.test_dist import dist_module
from tests.test_human_next_step import next_rule_texts as skill_texts
from tests.test_plugin_files import skill_fields

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills"
OWNER = ("approve", "waive")  # OWNER-COMMANDS-AC02 (amended): accept is removed
END = "SPECONE_OWNER_WORDS_END"
USER_DOCS = ("README.md", "docs/guide.md", "docs/install.md", "docs/troubleshooting.md")
# `! specone ...` or `! .specone/bin/specone ...`, the old Claude Code form.
BANG_RE = re.compile(r"!\s*(\.specone/bin/)?specone\s")
BLOCK_RE = re.compile(r"^```!\n(.*?)^```", re.MULTILINE | re.DOTALL)


def flat(text: str) -> str:
    return " ".join(text.split())


def owner_text(action: str) -> str:
    path = SKILLS / action / "SKILL.md"
    if not path.is_file():
        raise AssertionError(f"no owner skill {action}")
    return path.read_text("utf-8")


def injected(action: str) -> str:
    blocks = BLOCK_RE.findall(owner_text(action))
    if len(blocks) != 1:
        raise AssertionError(f"{action}: expected one ```! block, got {len(blocks)}")
    return str(blocks[0])


class OwnerSkillsAC02Test(unittest.TestCase):
    def test_OWNER_COMMANDS_AC02_two_skills_only_a_person_starts(self) -> None:
        self.assertFalse((SKILLS / "accept").exists())
        for action in OWNER:
            with self.subTest(skill=action):
                fields, _ = skill_fields(owner_text(action))
                self.assertEqual(fields.get("name"), action)
                self.assertEqual(str(fields.get("disable-model-invocation")), "true")
                description = fields.get("description")
                self.assertIsInstance(description, str)
                assert isinstance(description, str)
                self.assertTrue(1 <= len(description) <= 1024)

    def test_OWNER_COMMANDS_AC02_injection_runs_launcher_with_quoted_heredoc(self) -> None:
        # OWNER-COMMANDS: one plain plugin command; the CLI picks the project launcher.
        for action in OWNER:
            with self.subTest(skill=action):
                lines = injected(action).strip().split("\n")
                self.assertEqual(
                    lines,
                    [
                        # FLOW-TRIM-AC01: the owner skills pass --exit-zero.
                        f'"${{CLAUDE_PLUGIN_ROOT}}/cli/bin/specone" owner {action} '
                        f"--exit-zero <<'{END}'",
                        "$ARGUMENTS",
                        END,
                    ],
                )

    def test_OWNER_COMMANDS_AC02_allowed_tools_only_the_owner_command(self) -> None:
        for action in OWNER:
            with self.subTest(skill=action):
                fields, _ = skill_fields(owner_text(action))
                tools = str(fields.get("allowed-tools", ""))
                rules = re.findall(r"Bash\(([^)]*)\)", tools)
                # OWNER-COMMANDS: only the plugin command is allowed
                # (FLOW-TRIM-AC01: with --exit-zero).
                self.assertEqual(
                    rules,
                    [f'"${{CLAUDE_PLUGIN_ROOT}}/cli/bin/specone" owner {action} --exit-zero *'],
                )
                self.assertEqual(re.sub(r"Bash\([^)]*\)", "", tools).strip(" ,"), "")

    def test_OWNER_COMMANDS_AC02_agent_shows_output_and_runs_nothing_else(self) -> None:
        for action in OWNER:
            with self.subTest(skill=action):
                text = flat(owner_text(action).split("```", 2)[-1]).lower()
                self.assertIn("output and exit status as they are", text)
                self.assertIn("run nothing else", text)
                self.assertIn("`next:` line the output names", text)
                # OWNER-COMMANDS: new failure sentence.
                self.assertIn("if it failed, show the error and no other command", text)

    @POSIX_ONLY
    def test_OWNER_COMMANDS_AC02_words_reach_stdin_as_text(self) -> None:
        # The block as Claude Code runs it: `${CLAUDE_PLUGIN_ROOT}` and `$ARGUMENTS`
        # are filled in, then the shell runs it; the words are never executed.
        words = 'X F1 it\'s "fine" $(touch pwned) `touch pwned2` $HOME'
        # OWNER-COMMANDS: the launcher choice is inside the CLI (LauncherAC02Test);
        # here only the plugin command runs.
        for launcher in ("plugin",):
            with self.subTest(launcher=launcher), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                plugin = root / "plugin"
                script = plugin / "cli" / "bin" / "specone"
                script.parent.mkdir(parents=True)
                script.write_text(
                    '#!/bin/sh\nprintf "%s|" "$@"; printf "\\n"; cat\n', encoding="utf-8"
                )
                script.chmod(0o755)
                block = (
                    injected("waive")
                    .replace("${CLAUDE_PLUGIN_ROOT}", str(plugin))
                    .replace("$ARGUMENTS", words)
                )
                result = subprocess.run(
                    ["/bin/sh", "-c", block],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=False,
                    env={"PATH": os.environ.get("PATH", ""), "HOME": "/nohome"},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                # FLOW-TRIM-AC01: the skill passes --exit-zero before the words.
                self.assertEqual(result.stdout, f"owner|waive|--exit-zero|\n{words}\n")
                self.assertFalse((root / "pwned").exists())
                self.assertFalse((root / "pwned2").exists())

    def test_OWNER_COMMANDS_AC02_portable_copies_have_no_owner_skills(self) -> None:
        for action in OWNER:
            with self.subTest(skill=action):
                self.assertFalse((PORTABLE / f"specone-{action}").exists())
        dist = dist_module()
        rendered = dist.portable_render(dist.worktree_files(REPO, dist.RENDER_DIRS))
        names = {p.split("/")[len(dist.PORTABLE_DIR.split("/"))] for p in rendered}
        self.assertTrue(names)
        self.assertEqual({f"specone-{a}" for a in OWNER} & names, set())


class OneFormAC04Test(unittest.TestCase):
    def test_OWNER_COMMANDS_AC04_next_rule_owner_command_in_claude_code(self) -> None:
        texts = skill_texts()  # help writes no `Next:` line (WAIVE-ONE-AC06)
        self.assertEqual(len(texts), 10)
        for name, text in texts.items():
            with self.subTest(skill=name):
                body = flat(text)
                self.assertIn("its `owner_command` in Claude Code", body)
                self.assertIn("the exact `cli_command` from `specone next`, bare", body)
                self.assertIn("open blocker", body)
                self.assertNotIn("prefixed with `!`", body)
                self.assertNotIn("a space after `!`", body)

    def test_OWNER_COMMANDS_AC04_approval_and_waiver_show_slash_command(self) -> None:
        for path, needles in (
            # OWNER-COMMANDS: they show the `owner_command` (or `cli_command` when null).
            (SKILLS / "spec" / "review-and-approval.md", ("`cli_command`",)),
            (SKILLS / "fix" / "SKILL.md", ("`cli_command`",)),
            (SKILLS / "review" / "findings.md", ("`cli_command`", "chooses to waive")),
        ):
            with self.subTest(path=str(path.relative_to(REPO))):
                body = flat(path.read_text("utf-8"))
                self.assertIn("`owner_command`", body)
                for needle in needles:
                    self.assertIn(needle, body)

    def test_OWNER_COMMANDS_AC04_no_bang_command_in_skills_or_docs(self) -> None:
        paths = [*SKILLS.rglob("*.md"), *PORTABLE.rglob("*.md")]
        paths += [REPO / doc for doc in USER_DOCS]
        self.assertGreater(len(paths), 20)
        for path in paths:
            with self.subTest(path=str(path.relative_to(REPO))):
                body = flat(path.read_text("utf-8"))
                self.assertIsNone(BANG_RE.search(body), BANG_RE.search(body))
                self.assertNotIn("with `!` in front", body)

    def test_OWNER_COMMANDS_AC04_docs_name_owner_slash_commands(self) -> None:
        for doc in ("README.md", "docs/guide.md", "docs/troubleshooting.md"):
            with self.subTest(doc=doc):
                self.assertIn("/specone:approve", (REPO / doc).read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
