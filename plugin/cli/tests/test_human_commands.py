"""Tests for HUMAN-COMMANDS: short commands the owner runs by hand.

`findings waive` takes the name from git like
`specone approve`; skills show the `cli_command` from `specone next` (or a
launcher command), never a full CLI path; a cancelled spec names starting a
new spec as its next step.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import spec_rel, write_state
from tests.git_support import git, git_env
from tests.support import run_cli
from tests.test_workflow import AC1, SPEC, GuardHelpers

CONFIG = '[[apps]]\nname = "app"\npath = "."\ntest = "true"\n'
CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills"
LAUNCHER = ".specone/bin/specone"
CANCELLED_CLI = 'specone new <NEW-ID> --title "<title>"'


def finding(severity: str = "blocker", slug: str = "bad-check") -> dict[str, Any]:
    """One reviewer finding in src/a.py, line 1."""
    return {
        "severity": severity,
        "slug": slug,
        "file": "src/a.py",
        "line": 1,
        "summary": "The check is wrong.",
        "evidence": "x = 1",
        "verified": False,
    }


class Case(GuardHelpers):
    """DEMO in a new git repository, run with a git config of its own only."""

    longMessage = False

    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, git_env(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def repo(self, name: str | None = None) -> Path:
        root = self.project(
            config=CONFIG,
            extra={"src/a.py": "x = 1\n", "tests/t.py": f"# {AC1}\n"},
        )
        git(root, "init", "-q", "-b", "main")
        if name is not None:
            git(root, "config", "user.name", name)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        return root

    def add(self, root: Path, items: list[dict[str, Any]]) -> None:
        source = self.tmp() / "input.json"
        source.write_text(json.dumps(items), encoding="utf-8")
        code, payload = self.cli(
            root, "findings", "add", SPEC, "--lens", "security", "--input", str(source)
        )
        self.assertEqual(code, 0, payload)

    def sarif(self, root: Path) -> Path:
        return root / spec_rel(SPEC, "review.sarif")

    def stored(self, root: Path, key: str) -> dict[str, Any]:
        sarif = json.loads(self.sarif(root).read_text("utf-8"))
        value: dict[str, Any] = sarif["runs"][0]["results"][0]["properties"][key]
        return value


class GitNameAC01Test(Case):
    """HUMAN-COMMANDS-AC01: waive takes the name from git (accept removed, WAIVE-ONE)."""

    def test_HUMAN_COMMANDS_AC01_waive_uses_trimmed_git_name(self) -> None:
        root = self.repo("  Ann Lee  ")
        self.add(root, [finding()])
        code, payload = self.cli(
            root, "findings", "waive", SPEC, "F1", "--type", "wont-fix", "--reason", "known risk"
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["findings"][0]["waiver"]["by"], "Ann Lee")
        self.assertEqual(self.stored(root, "waiver")["by"], "Ann Lee")

    def test_HUMAN_COMMANDS_AC01_several_findings_use_trimmed_git_name(self) -> None:
        # HUMAN-COMMANDS-AC01 (amended by WAIVE-ONE): each named finding is waived.
        root = self.repo(" Ann Lee ")
        self.add(root, [finding("minor"), finding("minor", slug="other")])
        code, payload = self.cli(
            root, "findings", "waive", SPEC, "F1", "F2", "--type", "accepted-risk",
            "--reason", "known risk",
        )  # fmt: skip
        self.assertEqual(code, 0, payload)
        self.assertEqual([f["waiver"]["by"] for f in payload["findings"]], ["Ann Lee"] * 2)

    def test_HUMAN_COMMANDS_AC01_blank_by_falls_back_to_git_name(self) -> None:
        root = self.repo("Ann Lee")
        self.add(root, [finding("minor")])
        code, payload = self.cli(
            root, "findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", "  ",
            "--reason", "known risk",
        )  # fmt: skip
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["findings"][0]["waiver"]["by"], "Ann Lee")

    def test_HUMAN_COMMANDS_AC01_non_blank_by_wins(self) -> None:
        root = self.repo("Ann Lee")
        self.add(root, [finding()])
        code, payload = self.cli(
            root, "findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", "Bo",
            "--reason", "known risk",
        )  # fmt: skip
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.stored(root, "waiver")["by"], "Bo")

    def assert_no_name(self, root: Path) -> None:
        before = self.sarif(root).read_bytes()
        for argv in (
            ["findings", "waive", SPEC, "F1", "--type", "wont-fix", "--reason", "known risk"],
            ["findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", " ", "--reason", "r"],
        ):
            with self.subTest(argv=argv):
                code, _out, err = run_cli([*argv, "--root", str(root)])
                self.assertEqual(code, 2, msg="exit code")
                self.assertIn("--by", err, msg="names --by")
                self.assertIn('--by "', err, msg="gives an example")
                self.assertEqual(self.sarif(root).read_bytes(), before, msg="sarif changed")

    def test_HUMAN_COMMANDS_AC01_no_git_name_exits_2(self) -> None:
        root = self.repo()
        self.add(root, [finding("minor")])
        self.assert_no_name(root)

    def test_HUMAN_COMMANDS_AC01_blank_git_name_exits_2(self) -> None:
        root = self.repo("   ")
        self.add(root, [finding("minor")])
        self.assert_no_name(root)

    def test_HUMAN_COMMANDS_AC01_no_repository_exits_2(self) -> None:
        root = self.repo("Ann Lee")
        self.add(root, [finding("minor")])
        (root / ".git").rename(root.parent / f"{root.name}-git")  # read-only objects on Windows
        self.assert_no_name(root)

    def test_HUMAN_COMMANDS_AC01_git_not_found_exits_2(self) -> None:
        root = self.repo("Ann Lee")
        self.add(root, [finding("minor")])
        empty = self.tmp() / "empty-bin"
        empty.mkdir()
        with mock.patch.dict(os.environ, {"PATH": str(empty)}):
            self.assert_no_name(root)

    def test_HUMAN_COMMANDS_AC01_next_waive_command_has_no_by(self) -> None:
        root = self.repo("Ann Lee")
        self.add(root, [finding()])
        write_state(root, SPEC, state="reviewing")
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual((code, payload["action"]), (0, "fix blockers"), payload)
        self.assertEqual(
            payload["cli_command"],
            f"specone findings waive {SPEC} F1 --type <type> --reason <text>",
        )

    def test_HUMAN_COMMANDS_AC01_refusal_hints_have_no_by(self) -> None:
        root = self.repo("Ann Lee")
        self.add(root, [finding()])
        write_state(root, SPEC, state="reviewing")
        code, payload = self.cli(root, "state", "set", SPEC, "verifying", "--by", "specone")
        self.assertEqual(code, 1, payload)
        message = self.refusal(payload, "open_blockers")["message"]
        # HUMAN-COMMANDS-AC01 (amended by WAIVE-ONE): the waive command has --type.
        self.assertIn(f"specone findings waive {SPEC} F1 --type <type> --reason <text>", message)
        self.assertNotIn("--by", message)

    def test_HUMAN_COMMANDS_AC01_major_hint_has_no_by(self) -> None:
        root = self.repo("Ann Lee")
        self.add(root, [finding("major")])
        write_state(root, SPEC, state="verifying")
        code, payload = self.cli(root, "state", "set", SPEC, "done", "--by", "specone")
        self.assertEqual(code, 1, payload)
        message = self.refusal(payload, "open_majors")["message"]
        self.assertNotIn("accept", message)  # WAIVE-ONE-AC03: only the waive command
        self.assertIn(f"specone findings waive {SPEC} F1 --type <type> --reason <text>", message)
        self.assertNotIn("--by", message)


OWNER = ("approve", "waive")  # OWNER-COMMANDS-AC02 skill folders
SHOWN = re.compile(r"`(?P<cmd>[^`\n]*(?:approve|findings waive|findings accept) [^`\n]*<[^`\n]*)`")


def skill_files() -> list[Path]:
    """Every Markdown file of the plugin skills and their portable copies."""
    return sorted([*SKILLS.rglob("*.md"), *PORTABLE.rglob("*.md")])


def flat(path: Path) -> str:
    """The file text with wrapped lines joined by one space."""
    return " ".join(path.read_text(encoding="utf-8").split())


class SkillCommandsAC02Test(GuardHelpers):
    """HUMAN-COMMANDS-AC02: skills never show a full CLI path to the human."""

    longMessage = False

    def test_HUMAN_COMMANDS_AC02_no_write_the_cli_path_in_full(self) -> None:
        for path in skill_files():
            with self.subTest(path=str(path.relative_to(REPO))):
                self.assertNotIn("write the CLI path in full", flat(path))

    def test_HUMAN_COMMANDS_AC02_shown_commands_are_short(self) -> None:
        seen = 0
        for path in skill_files():
            for match in SHOWN.finditer(flat(path)):
                command = match.group("cmd").strip()
                if command.startswith(("/specone:", "specone-")) or path.parent.name in OWNER:
                    continue  # OWNER-COMMANDS-AC02/AC04: the owner's slash commands
                bare = command.removeprefix("! ")
                with self.subTest(path=str(path.relative_to(REPO)), command=command):
                    seen += 1
                    self.assertTrue(
                        bare.startswith(f"{LAUNCHER} ") or bare.startswith("specone "),
                        command,
                    )
                    if "findings waive" in bare or "findings accept" in bare:
                        self.assertNotIn("--by", bare)
        self.assertGreater(seen, 0)

    def test_HUMAN_COMMANDS_AC02_skills_show_cli_command_or_launcher(self) -> None:
        names = (
            ("spec", "review-and-approval.md"),
            ("fix", "SKILL.md"),
            ("review", "findings.md"),
        )
        for skill, name in names:
            for path in (SKILLS / skill / name, PORTABLE / f"specone-{skill}" / name):
                with self.subTest(path=str(path.relative_to(REPO))):
                    text = flat(path)
                    self.assertIn("`cli_command`", text)
                    self.assertIn("`specone next", text)
                    self.assertIn(f"`{LAUNCHER}`", text)
                    self.assertIn("to run in a terminal", text)  # OWNER-COMMANDS-AC04

    def test_HUMAN_COMMANDS_AC02_waive_shown_without_by(self) -> None:
        for path in (
            SKILLS / "review" / "findings.md",
            PORTABLE / "specone-review" / "findings.md",
        ):
            with self.subTest(path=str(path.relative_to(REPO))):
                text = flat(path)
                self.assertIn(  # OWNER-COMMANDS-AC04: the CLI form, for a terminal
                    '`specone findings waive <ID> <id> --type <type> --reason "<their reason>"`',
                    text,
                )


class CancelledAC03Test(GuardHelpers):
    """HUMAN-COMMANDS-AC03: a cancelled spec names the next step."""

    longMessage = False

    def cancelled(self, launcher: bool = False) -> Path:
        extra = {LAUNCHER: "#!/bin/sh\n"} if launcher else {}
        root = self.project(extra=extra)
        write_state(root, SPEC, state="cancelled")
        return root

    def test_HUMAN_COMMANDS_AC03_next_names_a_new_spec(self) -> None:
        root = self.cancelled()
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        self.assertEqual(payload["action"], "cancelled")
        self.assertIn("start a new spec", payload["reason"])
        self.assertEqual(payload["command"], "/specone:spec <idea>")
        self.assertEqual(payload["cli_command"], CANCELLED_CLI)
        self.assertNotIn(SPEC, payload["cli_command"])

    def test_HUMAN_COMMANDS_AC03_next_uses_the_launcher(self) -> None:
        root = self.cancelled(launcher=True)
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["cli_command"], f'{LAUNCHER} new <NEW-ID> --title "<title>"')

    def test_HUMAN_COMMANDS_AC03_next_text_has_one_run_line(self) -> None:
        root = self.cancelled()
        code, out, _err = run_cli(["next", SPEC, "--root", str(root)])
        self.assertEqual(code, 0)
        runs = [line for line in out.splitlines() if line.strip().startswith("run:")]
        self.assertEqual(len(runs), 1, msg="run lines")
        self.assertIn("/specone:spec <idea>", runs[0])

    def assert_refused(self, root: Path, *extra: str) -> None:
        state = root / spec_rel(SPEC, "state.json")
        before = state.read_bytes()
        code, payload = self.cli(root, "state", "set", SPEC, "draft", "--by", "me", *extra)
        self.assertEqual(code, 1, payload)
        self.assertIn("not_allowed", self.codes(payload["refusals"]))
        self.assertEqual(state.read_bytes(), before, msg="state file changed")
        code, out, _err = run_cli(
            ["state", "set", SPEC, "draft", "--by", "me", *extra, "--root", str(root)]
        )
        self.assertEqual(code, 1)
        nexts = [line for line in out.splitlines() if line.startswith("next: ")]
        self.assertEqual(len(nexts), 1, msg="next lines")
        launcher = LAUNCHER if (root / LAUNCHER).is_file() else "specone"
        self.assertEqual(nexts[0], f'next: {launcher} new <NEW-ID> --title "<title>"')
        self.assertEqual(state.read_bytes(), before, msg="state file changed")

    def test_HUMAN_COMMANDS_AC03_state_set_refusal_names_next(self) -> None:
        self.assert_refused(self.cancelled())

    def test_HUMAN_COMMANDS_AC03_state_set_refusal_uses_the_launcher(self) -> None:
        self.assert_refused(self.cancelled(launcher=True))

    def test_HUMAN_COMMANDS_AC03_forced_move_still_refused(self) -> None:
        self.assert_refused(self.cancelled(), "--force", "--note", "try")
