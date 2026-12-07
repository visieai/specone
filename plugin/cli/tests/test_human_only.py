"""Tests for HUMAN-ONLY: only the owner approves, waives, accepts or forces.

The plugin hook (`specone guard`) refuses the human-only commands and writes
to the proof files when an agent runs them; the CLI takes no shortened
options; `specone validate` warns on waived blockers; the skills ask the
owner to run the commands.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import spec_rel
from tests.test_findings_close import CloseCase, finding
from tests.test_guard import call, guard
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"


def denied(payload: dict[str, Any]) -> tuple[bool, str]:
    """Runs the hook and says whether it denied the call, with the reason."""
    code, out, err = guard(payload)
    assert code == 0, err
    if not out.strip():
        return False, ""
    data = json.loads(out)["hookSpecificOutput"]
    return data["permissionDecision"] == "deny", data["permissionDecisionReason"]


def bash(command: str) -> dict[str, Any]:
    return call("Bash", command=command)


class HookAC01Test(unittest.TestCase):
    """HUMAN-ONLY-AC01: the hook refuses human-only commands."""

    def test_HUMAN_ONLY_AC01_refuses_human_only_commands(self) -> None:
        # HUMAN-ONLY-AC01
        commands = [
            "specone approve DEMO --by me",
            "/home/u/.claude/plugins/cache/specone/specone/0.13.0/cli/bin/specone approve DEMO --by me",
            ".specone/bin/specone findings waive DEMO F1 --by me --reason x",
            "specone findings accept DEMO F2 --by specone --json",
            "specone state set DEMO done --force --note x",
            "specone state set DEMO done --force=1 --note x",
            "specone approve DEMO --by me --force",
            "python -m specone approve DEMO --by me",
            "python3.12 -m specone findings waive DEMO F1 --by me --reason x",
            "/usr/bin/python3 -m specone state set DEMO done --force --note x",
            "specone --root . approve A --by me",
            "specone --json --root /p findings waive A F1 --by me --reason r",
            "cd x && specone approve A --by me",
            "true; specone findings accept A F1 --by me",
            "echo ok | specone findings waive A F1 --by me --reason -",
            'specone approve "A --by me',
            "specone state set A done --note 'x --force",
        ]
        for command in commands:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn("! ", reason)
                self.assertIn("owner", reason)

    def test_HUMAN_ONLY_AC01_subagent_payload_refused(self) -> None:
        # HUMAN-ONLY-AC01: a subagent's call carries agent_id; it is refused the same way.
        payload = {**bash("specone approve DEMO --by me"), "agent_id": "a1", "agent_type": "x"}
        self.assertTrue(denied(payload)[0])

    def test_HUMAN_ONLY_AC01_reason_names_the_command(self) -> None:
        # HUMAN-ONLY-AC01
        _refused, reason = denied(bash("specone findings waive DEMO F1 --by me --reason x"))
        self.assertIn("findings waive", reason)


class HookAC02Test(unittest.TestCase):
    """HUMAN-ONLY-AC02: other commands are still allowed."""

    def test_HUMAN_ONLY_AC02_other_commands_allowed(self) -> None:
        # HUMAN-ONLY-AC02
        commands = [
            "specone findings add DEMO --lens security --input f.json --json",
            "specone state set X reviewing --no-behavior-change --note - --json",
            "specone state get DEMO --json",
            "specone findings list DEMO --json",
            "specone validate --json",
            "specone approve --help",
            "specone findings waive -h",
            "specone findings accept DEMO --help",
            "git push --force",
            "git push --force-with-lease origin x",
            'grep -rn "findings waive" plugin',
            "ls -la",
            "make check",
            "cat specs/features/demo/state.json",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertFalse(denied(bash(command))[0], command)

    def test_HUMAN_ONLY_AC02_secret_guard_unchanged(self) -> None:
        # HUMAN-ONLY-AC02: SECRET-GUARD refusals still apply.
        refused, reason = denied(bash("cat .env"))
        self.assertTrue(refused)
        self.assertIn("secret", reason)


def snapshot(root: Path) -> dict[Path, bytes]:
    """Every file under the project's specs folder, with its bytes."""
    return {p: p.read_bytes() for p in sorted((root / "specs").rglob("*")) if p.is_file()}


class ShortOptionsAC03Test(CloseCase):
    """HUMAN-ONLY-AC03: the CLI takes no shortened options."""

    def test_HUMAN_ONLY_AC03_shortened_options_refused(self) -> None:
        # HUMAN-ONLY-AC03
        root = self.repo()
        before = snapshot(root)
        for args in (
            ("state", "set", SPEC, "blocked", "--question", "q", "--forc", "--note", "x"),
            ("state", "set", SPEC, "blocked", "--question", "q", "--fo", "--note", "x"),
            ("state", "set", SPEC, "implementing", "--no-beh", "--note", "x"),
            ("validate", SPEC, "--require-t"),
        ):
            with self.subTest(args=args):
                code, payload = self.cli(root, *args)
                self.assertEqual(code, 2, payload)
                self.assertIn("unrecognized arguments", json.dumps(payload))
                self.assertEqual(snapshot(root), before)

    def test_HUMAN_ONLY_AC03_full_names_work(self) -> None:
        # HUMAN-ONLY-AC03
        root = self.repo()
        code, payload = self.cli(root, "validate", SPEC, "--require-tests")
        self.assertIn(code, (0, 1), payload)
        self.assertEqual(payload["schema"], "specone.validate/1")


class WaivedBlockerAC04Test(CloseCase):
    """HUMAN-ONLY-AC04: validate warns on waived blockers."""

    def warnings(self, root: Path) -> tuple[int, list[dict[str, Any]]]:
        code, payload = self.cli(root, "validate", SPEC)
        return code, [i for i in payload["issues"] if i["code"] == "waived_blocker"]

    def test_HUMAN_ONLY_AC04_waived_blocker_warns(self) -> None:
        # HUMAN-ONLY-AC04
        root = self.repo()
        self.add(root, [finding(), finding(slug="other", severity="minor", file="src/b.py", evidence="y = 1")])
        code_before, _ = self.warnings(root)
        code, out = self.cli(
            root, "findings", "waive", SPEC, "F1", "--by", "Ann", "--reason", "risk taken"
        )
        self.assertEqual(code, 0, out)
        self.cli(root, "findings", "waive", SPEC, "F2", "--by", "Ann", "--reason", "minor one")
        code_after, warnings = self.warnings(root)
        self.assertEqual(len(warnings), 1, warnings)
        item = warnings[0]
        self.assertEqual(item["severity"], "warning")
        for text in ("F1", "Ann", "risk taken"):
            self.assertIn(text, item["message"])
        self.assertRegex(item["message"], r"\d{4}-\d{2}-\d{2}")
        self.assertEqual(item["hint"], "A blocker was waived; check the reason before merging.")
        self.assertEqual(code_after, code_before)

    def test_HUMAN_ONLY_AC04_no_waiver_no_warning(self) -> None:
        # HUMAN-ONLY-AC04
        root = self.repo()
        self.assertEqual(self.warnings(root)[1], [])
        self.add(root, [finding()])
        self.assertEqual(self.warnings(root)[1], [])

    def test_HUMAN_ONLY_AC04_broken_sarif_no_crash(self) -> None:
        # HUMAN-ONLY-AC04
        root = self.repo()
        (root / spec_rel(SPEC, "review.sarif")).write_text("{not json", encoding="utf-8")
        code, payload = self.cli(root, "validate", SPEC)
        self.assertIn(code, (0, 1), payload)
        self.assertNotIn("waived_blocker", [i["code"] for i in payload["issues"]])


class ProofFilesAC06Test(unittest.TestCase):
    """HUMAN-ONLY-AC06: agents cannot write the proof files."""

    def test_HUMAN_ONLY_AC06_file_tools_refused(self) -> None:
        # HUMAN-ONLY-AC06
        for tool, key in (
            ("Edit", "file_path"),
            ("Write", "file_path"),
            ("MultiEdit", "file_path"),
            ("NotebookEdit", "notebook_path"),
        ):
            for path in ("specs/features/demo/state.json", "/p/specs/x/review.sarif"):
                with self.subTest(tool=tool, path=path):
                    refused, reason = denied(call(tool, **{key: path}))
                    self.assertTrue(refused)
                    self.assertIn("specone CLI", reason)

    def test_HUMAN_ONLY_AC06_bash_writes_refused(self) -> None:
        # HUMAN-ONLY-AC06
        commands = [
            "echo {} > specs/features/demo/state.json",
            "echo x >> specs/features/demo/review.sarif",
            "jq . a.json | tee specs/features/demo/state.json",
            "cp /tmp/s.json specs/features/demo/state.json",
            "mv x specs/features/demo/review.sarif",
            "install -m 644 a specs/features/demo/state.json",
            "sed -i 's/a/b/' specs/features/demo/state.json",
            "perl -pi -e 's/a/b/' specs/features/demo/review.sarif",
            "rm specs/features/demo/review.sarif",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(denied(bash(command))[0], command)

    def test_HUMAN_ONLY_AC06_reads_and_git_allowed(self) -> None:
        # HUMAN-ONLY-AC06
        allowed = [
            call("Read", file_path="specs/features/demo/state.json"),
            call("Grep", pattern="approval", path="specs/features/demo/state.json"),
            bash("cat specs/features/demo/state.json"),
            bash("jq .approval specs/features/demo/state.json"),
            bash("git add specs/features/demo/state.json specs/features/demo/review.sarif"),
            bash("git diff specs/features/demo/review.sarif"),
            bash("git commit -m x"),
            bash("cp specs/features/demo/state.json /tmp/copy.json"),
            call("Edit", file_path="src/state.json"),
            call("Write", file_path="specs/features/demo/spec.md"),
        ]
        for payload in allowed:
            with self.subTest(payload=payload["tool_input"]):
                self.assertFalse(denied(payload)[0])


def skill_files() -> list[Path]:
    """The spec, fix and review skills and their portable copies."""
    files: list[Path] = []
    for base, names in ((SKILLS, ("spec", "fix", "review")), (PORTABLE, ("specone-spec", "specone-fix", "specone-review"))):
        for name in names:
            files.extend(sorted((base / name).rglob("*.md")))
    return files


RUNS_HUMAN_ONLY = re.compile(
    r"`(?!! )[^`]*specone (approve|findings (waive|accept))\b[^`]*--by[^`]*`"
)
ALLOWED_LINE = re.compile(r"\b(never|not|in a terminal|developer)\b", re.IGNORECASE)


class SkillsAC05Test(unittest.TestCase):
    """HUMAN-ONLY-AC05: the skills ask the owner."""

    def text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")

    def test_HUMAN_ONLY_AC05_approval_shown_with_bang(self) -> None:
        # HUMAN-ONLY-AC05
        for path in (
            SKILLS / "spec" / "review-and-approval.md",
            SKILLS / "fix" / "SKILL.md",
            PORTABLE / "specone-spec" / "review-and-approval.md",
            PORTABLE / "specone-fix" / "SKILL.md",
        ):
            with self.subTest(path=path.name, parent=path.parent.name):
                text = self.text(path)
                self.assertIn('`! specone approve <ID> --by "<name>"`', text)
                self.assertIn("without `! `", text)
                self.assertIn("specone state get", text)

    def test_HUMAN_ONLY_AC05_waiver_shown_with_bang(self) -> None:
        # HUMAN-ONLY-AC05
        for path in (SKILLS / "review" / "SKILL.md", PORTABLE / "specone-review" / "SKILL.md"):
            with self.subTest(path=str(path)):
                text = self.text(path)
                self.assertIn("`! specone findings waive <ID> <id> --by", text)
                self.assertIn("without `! `", text)
                self.assertIn("specone findings list", text)

    def test_HUMAN_ONLY_AC05_review_accepts_nothing(self) -> None:
        # HUMAN-ONLY-AC05: unfixed minor and nit findings stay open.
        for path in (SKILLS / "review" / "SKILL.md", PORTABLE / "specone-review" / "SKILL.md"):
            with self.subTest(path=str(path)):
                text = self.text(path)
                self.assertNotIn("accept every other finding", text)
                self.assertNotIn("findings accept <ID>", text)
                self.assertIn("stay open", text)

    def test_HUMAN_ONLY_AC05_no_skill_runs_human_only_commands(self) -> None:
        # HUMAN-ONLY-AC05: no line tells the agent to run them itself.
        for path in skill_files():
            for number, line in enumerate(self.text(path).splitlines(), 1):
                if RUNS_HUMAN_ONLY.search(line) and not ALLOWED_LINE.search(line):
                    self.fail(f"{path}:{number}: {line}")
                for match in re.finditer(r"`[^`]*--force[^`]*`", line):
                    if not match.group(0).startswith("`! ") and not ALLOWED_LINE.search(line):
                        self.fail(f"{path}:{number}: {line}")

    def test_HUMAN_ONLY_AC05_owner_still_not_approved(self) -> None:
        # HUMAN-ONLY-AC05: a failed or declined owner step shows the command again.
        for path in (
            SKILLS / "spec" / "review-and-approval.md",
            SKILLS / "fix" / "SKILL.md",
            SKILLS / "review" / "SKILL.md",
        ):
            with self.subTest(path=str(path)):
                self.assertIn("show the command again", self.text(path))


if __name__ == "__main__":
    unittest.main()
