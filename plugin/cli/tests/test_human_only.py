"""Tests for HUMAN-ONLY: only the owner approves, waives, accepts or forces.

The plugin hook (`specone guard`) refuses the human-only commands and writes
to the proof files when an agent runs them; the CLI takes no shortened
options; `specone validate` warns on waived blockers; the skills ask the
owner to run the commands.
"""

from __future__ import annotations

import json
import re
import time
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import spec_rel, with_parts
from tests.test_findings_close import CloseCase, finding
from tests.test_guard import call, guard
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"

# TEST-HYGIENE-AC02: the speed tests compare each long command with the short one
# on the same machine; the only fixed limit is a 10 s floor.
MAX_SECONDS = 10
MAX_RATIO = 20
SHORT_RUNS = 20
SHORT_COMMAND = "specone approve A --by me"


def denied(payload: dict[str, Any]) -> tuple[bool, str]:
    """Runs the hook and says whether it denied the call, with the reason."""
    code, out, err = guard(payload)
    assert code == 0, err
    if not out.strip():
        return False, ""
    data = json.loads(out)["hookSpecificOutput"]
    return data["permissionDecision"] == "deny", data["permissionDecisionReason"]


def silent(payload: dict[str, Any]) -> bool:
    """Runs the hook and says whether it printed nothing (the call goes on)."""
    code, out, err = guard(payload)
    assert code == 0, err
    return out == ""


def bash(command: str) -> dict[str, Any]:
    return call("Bash", command=command)


def short_command_seconds() -> float:
    """Times the short command `specone approve A --by me` through the hook.

    TEST-HYGIENE-AC02: runs it SHORT_RUNS times with `time.perf_counter` and
    divides, so the time is not near zero; each run spawns the hook as the long
    commands do, so the ratio compares like with like.
    """
    denied(bash(SHORT_COMMAND))  # warm-up: file caches, imports
    started = time.perf_counter()
    for _ in range(SHORT_RUNS):
        assert denied(bash(SHORT_COMMAND))[0], SHORT_COMMAND
    return (time.perf_counter() - started) / SHORT_RUNS


class HookAC01Test(unittest.TestCase):
    """HUMAN-ONLY-AC01: the hook refuses human-only commands."""

    def test_HUMAN_ONLY_AC01_refuses_human_only_commands(self) -> None:
        # HUMAN-ONLY-AC01
        commands = [
            "specone approve DEMO --by me",
            "/home/u/.claude/plugins/specone/0.13.0/cli/bin/specone approve DEMO --by me",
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
                # OWNER-COMMANDS-AC04: the slash command (the command itself for
                # `--force`), never `! <command>`.
                self.assertTrue("/specone:" in reason or command in reason, reason)
                self.assertNotIn(f"! {command}", reason)
                self.assertIn("owner", reason)
                names = ("approve", "findings waive", "findings accept", "--force")
                self.assertTrue(any(f"`{name}`" in reason for name in names), reason)

    def test_APPROVE_BY_DEFAULT_AC01_short_form_approve_refused(self) -> None:
        # APPROVE-BY-DEFAULT-AC01 (review F2): the guard still refuses `specone approve`
        # without `--by`, the short form that takes the name from git.
        commands = [
            "specone approve DEMO",
            "/home/u/.claude/plugins/specone/0.13.0/cli/bin/specone approve DEMO",
        ]
        for command in commands:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                # OWNER-COMMANDS-AC04: the slash command, never `! <command>`.
                self.assertIn("/specone:approve", reason)
                self.assertNotIn(f"! {command}", reason)
                self.assertIn("owner", reason)
                self.assertIn("`approve`", reason)

    def test_HUMAN_ONLY_AC01_review_bypasses_refused(self) -> None:
        # HUMAN-ONLY-AC01 (task 1.2 review F8, F9, F10): help words the shell does not
        # pass, subshells and substitutions, a second CLI word, python flags before -m.
        commands = [
            "specone approve A --by me # -h",
            "specone approve A --by me > -h",
            "specone state set A reviewing --force --note x <<< -h",
            "(specone approve A --by me)",
            "echo $(specone approve A --by me)",
            "echo `specone findings waive A F --by me --reason x`",
            "env -u specone specone approve A --by me",
            "python3 -I -m specone approve A --by me",
            "python3 -mspecone approve A --by me",
            # verify review: line breaks, substitutions as redirect targets, value flags
            "specone \\\napprove A --by me",
            "specone state set A done \\\n--force --note x",
            "specone approve A --by me > $(echo -h)",
            "specone approve A --by me <<< `echo -h`",
            "python3 -X utf8 -m specone approve A --by me",
            "python3 -W ignore -m specone findings accept A F1 --by me",
            "python3 -W a -W b -W c -W d -m specone approve A --by me",
            "python3 " + "-I " * 20 + "-mspecone approve A --by me",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(denied(bash(command))[0], command)

    def test_HUMAN_ONLY_AC01_huge_command_checked_fast(self) -> None:
        # HUMAN-ONLY-AC01 (security review F23): a huge, repetitive command is
        # decided well inside the hook timeout and does not fail open.
        # TEST-HYGIENE-AC02: a 10 s floor and at most 20x the short command.
        short = short_command_seconds()
        command = "specone " * 40000 + "approve A --by me"
        started = time.perf_counter()
        refused = denied(bash(command))[0]
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, MAX_SECONDS)
        self.assertLessEqual(elapsed, MAX_RATIO * short, f"short command: {short:.3f} s")
        self.assertTrue(refused)
        command = "echo 'unbalanced " + "specone x " * 40000
        started = time.perf_counter()
        denied(bash(command))
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, MAX_SECONDS)
        self.assertLessEqual(elapsed, MAX_RATIO * short, f"short command: {short:.3f} s")

    def test_HUMAN_ONLY_AC01_near_cap_commands_checked_fast(self) -> None:
        # HUMAN-ONLY-AC01 (security re-review F23): crafted commands just under the
        # size cap (python-named flags, an unsplittable line full of `specone`) are
        # decided fast, and a human-only command after them is still refused.
        fillers = (
            "-/python " * 7000,
            "python -X " * 6000,
            "'specone x " * 5400,
            "'" + "specone " * 7990,  # an unclosed quote: the raw check runs
        )
        # TEST-HYGIENE-AC02: a 10 s floor and at most 20x the short command.
        short = short_command_seconds()
        for filler in fillers:
            command = filler + "\nspecone approve A --by me"
            with self.subTest(filler=filler[:12]):
                self.assertLess(len(command), 64_000)
                started = time.perf_counter()
                refused = denied(bash(command))[0]
                elapsed = time.perf_counter() - started
                self.assertLess(elapsed, MAX_SECONDS)
                self.assertLessEqual(elapsed, MAX_RATIO * short, f"short command: {short:.3f} s")
                self.assertTrue(refused)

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
                self.assertTrue(silent(bash(command)), command)

    def test_HUMAN_ONLY_AC02_heredoc_text_allowed(self) -> None:
        # HUMAN-ONLY-AC02 (task 1.2 review F13): only the part that cannot be split is
        # searched, so heredoc data after an allowed command is not refused.
        command = (
            "specone findings add X --lens task --input - <<'EOF'\n"
            '{"summary": "the skill doesn\'t wait after approve"}\nEOF'
        )
        self.assertTrue(silent(bash(command)))

    def test_HUMAN_ONLY_AC02_multiline_text_allowed(self) -> None:
        # HUMAN-ONLY-AC02 (verify review): heredoc bodies and quoted multi-line
        # messages are data, not commands.
        commands = [
            "git commit -m \"$(cat <<'EOF'\nfix: hook\n\n"
            '- hook refuses specone approve now\nEOF\n)"',
            "specone findings add X --lens task --input - <<'EOF'\n"
            '{"summary": "keeps -h in the CLI\'s words: specone approve A"}\nEOF',
            'git commit -m "first line\n\nspecone findings waive is refused; --force too"',
            "cat > /tmp/notes.md <<EOF\nrun specone approve X --by me yourself\nEOF",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(silent(bash(command)), command)

    def test_HUMAN_ONLY_AC02_command_after_heredoc_checked(self) -> None:
        # HUMAN-ONLY-AC02: a real command after the heredoc is still checked.
        command = "cat > /tmp/x <<'EOF'\nhello\nEOF\nspecone approve A --by me"
        self.assertTrue(denied(bash(command))[0])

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
        self.add(
            root,
            [
                finding(),
                finding(slug="other", severity="minor", file="src/b.py", evidence="y = 1"),
                finding(slug="second", file="src/b.py", evidence="y = 1"),
            ],
        )
        code_before, _ = self.warnings(root)
        for finding_id, reason in (("F1", "risk taken"), ("F2", "minor one"), ("F3", "later")):
            code, out = self.cli(
                root,
                "findings",
                "waive",
                SPEC,
                finding_id,
                "--type",
                "wont-fix",
                "--by",
                "Ann",
                "--reason",
                reason,
            )
            self.assertEqual(code, 0, out)
        code_after, warnings = self.warnings(root)
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("F3", warnings[1]["message"])
        item = warnings[0]
        self.assertEqual(item["severity"], "warning")
        for text in ("F1", "Ann", "risk taken"):
            self.assertIn(text, item["message"])
        self.assertRegex(item["message"], r"\d{4}-\d{2}-\d{2}")
        self.assertEqual(item["hint"], "A blocker was waived; check the reason before merging.")
        self.assertEqual(code_after, code_before)
        state_path = root / spec_rel(SPEC, "state.json")
        for state in ("implementing", "done", "cancelled"):
            with self.subTest(state=state):
                data = json.loads(state_path.read_text("utf-8"))
                data["state"] = state
                state_path.write_text(json.dumps(data), encoding="utf-8")
                self.assertEqual(len(self.warnings(root)[1]), 2)

    def test_HUMAN_ONLY_AC04_broken_state_still_warns(self) -> None:
        # HUMAN-ONLY-AC04 (task 1.2 review F14): a broken state.json does not hide it.
        root = self.repo()
        self.add(root, [finding()])
        code, out = self.cli(
            root,
            "findings",
            "waive",
            SPEC,
            "F1",
            "--type",
            "wont-fix",
            "--by",
            "Ann",
            "--reason",
            "r",
        )
        self.assertEqual(code, 0, out)
        (root / spec_rel(SPEC, "state.json")).write_text("{broken", encoding="utf-8")
        self.assertEqual(len(self.warnings(root)[1]), 1)

    def test_HUMAN_ONLY_AC05_findings_list_shows_the_waiver(self) -> None:
        # HUMAN-ONLY-AC05: `specone findings list` lets the skill check a waiver.
        root = self.repo()
        self.add(root, [finding()])
        code, payload = self.cli(root, "findings", "list", SPEC)
        self.assertEqual((code, payload["findings"][0]["status"]), (0, "open"), payload)
        self.cli(
            root,
            "findings",
            "waive",
            SPEC,
            "F1",
            "--type",
            "wont-fix",
            "--by",
            "Ann",
            "--reason",
            "r",
        )
        code, payload = self.cli(root, "findings", "list", SPEC)
        self.assertEqual(payload["schema"], "specone.findings/1")
        self.assertEqual(payload["findings"][0]["status"], "waived")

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

    def test_HUMAN_ONLY_AC06_review_bypasses_refused(self) -> None:
        # HUMAN-ONLY-AC06 (task 1.2 review F11, F12): a trailing redirect after cp or
        # mv, a path relative to a cwd inside specs/, and a `cd` into the spec folder.
        refused = [
            bash("cp /tmp/forged.json specs/features/x/state.json 2>/dev/null"),
            bash("mv /tmp/f specs/features/x/review.sarif >/dev/null"),
            bash("cd specs/features/x && echo '{}' > state.json"),
            {**bash("printf '{}' > state.json"), "cwd": "/repo/specs/features/x"},
            {**call("Write", file_path="/repo/specs/features/x/state.json"), "cwd": "/repo/specs"},
            {**call("Edit", file_path="state.json"), "cwd": "/repo/specs/features/x"},
            # verify review: folder targets, clobber and & redirects, $'..' quoting
            bash("cp /tmp/forged/state.json specs/features/x/"),
            bash("mv /tmp/review.sarif specs/features/x"),
            bash("cp -t specs/features/x /tmp/state.json"),
            bash("echo {} >| specs/features/x/state.json"),
            bash("echo {} >& specs/features/x/state.json"),
            bash("echo {} &> specs/features/x/state.json"),
            bash("echo $'it\\'s' > specs/features/x/state.json"),
        ]
        for payload in refused:
            with self.subTest(payload=payload["tool_input"]):
                self.assertTrue(denied(payload)[0])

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
            bash("perl -MList::Util=sum -ne 'print' specs/features/x/review.sarif"),
            bash("perl -Ilib -ne 'print' specs/features/x/state.json"),
            bash("cp specs/features/x/state.json /tmp/"),
            bash("make check 2>&1 | tail -5"),
            call("Write", file_path="specs/features/demo/spec.md"),
        ]
        for payload in allowed:
            with self.subTest(payload=payload["tool_input"]):
                self.assertFalse(denied(payload)[0])


def skill_files() -> list[Path]:
    """The spec, fix and review skills and their portable copies."""
    files: list[Path] = []
    sets = (
        (SKILLS, ("spec", "fix", "review")),
        (PORTABLE, ("specone-spec", "specone-fix", "specone-review")),
    )
    for base, names in sets:
        for name in names:
            files.extend(sorted((base / name).rglob("*.md")))
    return files


HUMAN_ONLY_SPAN = re.compile(
    r"`([^`]*(?:specone (?:approve|findings (?:waive|accept))|--force)[^`]*)`"
)
# A span may stand in a sentence that forbids it, or be shown for a person to run.
FORBIDS = re.compile(r"\b(never|in a terminal)\b", re.IGNORECASE)


def human_only_spans(text: str) -> list[str]:
    """Backtick spans (lines joined) that run a human-only command for the agent."""
    flat = " ".join(text.split())
    found = []
    for match in HUMAN_ONLY_SPAN.finditer(flat):
        span = match.group(1)
        # SPEC-PR-SYNC-AC03, APPROVE-PR-AC03: `approve --pr` takes no `--by`; it counts too.
        runs = "--by" in span or "--force" in span or "--pr" in span
        if span.startswith("! ") or not runs:
            continue
        before = flat[max(0, match.start() - 120) : match.start()]
        sentence = before.rsplit(". ", 1)[-1]
        if not FORBIDS.search(sentence + span):
            found.append(span)
    return found


class SkillsAC05Test(unittest.TestCase):
    """HUMAN-ONLY-AC05: the skills ask the owner."""

    def text(self, path: Path) -> str:
        return with_parts(path)

    def test_HUMAN_ONLY_AC05_approval_shown_to_owner(self) -> None:
        # HUMAN-ONLY-AC05
        for path in (
            SKILLS / "spec" / "review-and-approval.md",
            SKILLS / "fix" / "SKILL.md",
            PORTABLE / "specone-spec" / "review-and-approval.md",
            PORTABLE / "specone-fix" / "SKILL.md",
        ):
            with self.subTest(path=path.name, parent=path.parent.name):
                text = self.text(path)
                flat = " ".join(text.split())
                # OWNER-COMMANDS-AC04 amends AC05: the owner command, or the CLI elsewhere.
                self.assertIn("`owner_command`", text)
                self.assertIn("`cli_command`, `specone approve <ID>`, to run in a terminal", flat)
                self.assertIn("specone state get", text)

    def test_HUMAN_ONLY_AC05_waiver_shown_to_owner(self) -> None:
        # HUMAN-ONLY-AC05
        for path in (SKILLS / "review" / "SKILL.md", PORTABLE / "specone-review" / "SKILL.md"):
            with self.subTest(path=str(path)):
                text = self.text(path)
                # OWNER-COMMANDS-AC04 amends AC05: the owner command, or the CLI elsewhere.
                self.assertIn("`owner_command`", text)
                self.assertIn(
                    # HUMAN-COMMANDS-AC01 amends AC05: no `--by` (the name is from git);
                    # HUMAN-ONLY-AC05 (amended by WAIVE-ONE): with `--type <type>`.
                    '`specone findings waive <ID> <id> --type <type> --reason "<their reason>"`',
                    text,
                )
                self.assertIn("to run in a terminal", text)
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
        # HUMAN-ONLY-AC05: no text tells the agent to run them itself (wrapped lines too).
        for path in skill_files():
            with self.subTest(path=str(path)):
                self.assertEqual(human_only_spans(self.text(path)), [])

    def test_HUMAN_ONLY_AC05_span_check_catches_old_text(self) -> None:
        # HUMAN-ONLY-AC05: the check finds a wrapped agent instruction.
        old = (
            "A waiver needs a reason: run\n   `specone findings waive <ID> <id> --by "
            '"<git user.name>" --reason -\n   --json` (stdin: <the user\'s words>).'
        )
        self.assertEqual(len(human_only_spans(old)), 1)
        self.assertEqual(human_only_spans("Never pass `--force`."), [])

    def test_HUMAN_ONLY_AC05_owner_still_not_approved(self) -> None:
        # HUMAN-ONLY-AC05: a failed or declined owner step shows the command again.
        for path in (
            SKILLS / "spec" / "review-and-approval.md",
            SKILLS / "fix" / "SKILL.md",
            SKILLS / "review" / "SKILL.md",
            PORTABLE / "specone-spec" / "review-and-approval.md",
            PORTABLE / "specone-fix" / "SKILL.md",
            PORTABLE / "specone-review" / "SKILL.md",
        ):
            with self.subTest(path=str(path)):
                self.assertIn("show the command again", self.text(path))


AGENTS_TEMPLATES = (
    REPO / "plugin" / "templates" / "AGENTS.md",
    REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "AGENTS.md",
)
PR_SKILLS = (SKILLS / "spec" / "review-and-approval.md", SKILLS / "fix" / "SKILL.md")


class ApprovePrAC03Test(unittest.TestCase):
    """SPEC-PR-SYNC-AC03 as amended by APPROVE-PR-AC03: only a human runs `approve --pr`."""

    def test_SPEC_PR_SYNC_AC03_hook_refuses_approve_pr(self) -> None:
        # SPEC-PR-SYNC-AC03, APPROVE-PR-AC03: split forms, full CLI path, global flags,
        # chains, subshells.
        commands = [
            "specone approve X --pr 1",
            "specone approve X --pr 1 --json",
            "/home/u/.claude/plugins/specone/0.15.1/cli/bin/specone approve X --pr 1",
            ".specone/bin/specone approve X --pr 1",
            "specone --root /p approve X --pr 1",
            "specone --root . --json approve X --pr 1",
            "python3 -m specone approve X --pr 1",
            "cd x && specone approve X --pr 1",
            "true; specone approve X --pr 1",
            "(specone approve X --pr 1)",
            "echo $(specone approve X --pr 1)",
            "specone approve X --pr 1 # -h",
        ]
        for command in commands:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn("`approve`", reason)
                # OWNER-COMMANDS-AC04: the slash command, never `! <command>`.
                self.assertIn("/specone:approve", reason)
                self.assertNotIn(f"! {command}", reason)
                self.assertIn("owner", reason)

    def test_SPEC_PR_SYNC_AC03_raw_line_refused(self) -> None:
        # SPEC-PR-SYNC-AC03, APPROVE-PR-AC03: a line that cannot be split is still refused.
        commands = [
            'specone approve "X --pr 1',
            "specone --root /p approve X --pr 'one",
            "cd x && specone approve X --pr 1 'tail",
            "specone \"approve\" X --pr $'a\\'b'",
            "specone appr\"\"ove X --pr $'a\\'b'",
        ]
        for command in commands:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn("`approve`", reason)

    def test_SPEC_PR_SYNC_AC03_help_allowed(self) -> None:
        # SPEC-PR-SYNC-AC03: help is allowed, as for the other human-only commands.
        commands = [
            "specone approve -h",
            "specone approve X --pr 1 --help",
            "/home/u/.claude/plugins/specone/0.15.1/cli/bin/specone approve -h",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assertTrue(silent(bash(command)), command)

    def test_SPEC_PR_SYNC_AC03_agents_templates_name_it_human_only(self) -> None:
        # SPEC-PR-SYNC-AC03, APPROVE-PR-AC03: the AGENTS.md templates name `approve --pr`.
        for path in AGENTS_TEMPLATES:
            with self.subTest(path=str(path)):
                self.assertIn("--pr <n>", path.read_text(encoding="utf-8"))

    def test_SPEC_PR_SYNC_AC03_skills_forbid_it(self) -> None:
        # SPEC-PR-SYNC-AC03: the spec and fix skills tell the agent never to run it.
        for path in PR_SKILLS:
            with self.subTest(path=str(path)):
                text = " ".join(path.read_text(encoding="utf-8").split())
                self.assertIn("Never run `specone approve", text)

    def test_SPEC_PR_SYNC_AC03_span_check_catches_approve_pr(self) -> None:
        # SPEC-PR-SYNC-AC03, APPROVE-PR-AC03: a skill text telling the agent to run it is caught.
        text = "Then run `specone approve <ID> --pr 3`."
        self.assertEqual(len(human_only_spans(text)), 1)
        self.assertEqual(human_only_spans("Never run `specone approve <ID> --pr 3`."), [])


if __name__ == "__main__":
    unittest.main()
