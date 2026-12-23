"""Tests for OWNER-COMMANDS (CLI track): `specone owner`, `owner_command` and the guard.

`specone owner approve|waive` reads the owner's words on stdin, never
through a shell (AC01); `specone next --json` names the slash command for an
owner step (AC03); the guard refuses `specone owner` from an agent and names
the slash command (AC01, AC04).
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
from typing import Any
from unittest import mock

from specone import owner as owner_mod
from tests.flow_support import read_state, spec_md, spec_rel, write_state
from tests.git_support import git, git_env
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_approve import ApproveCase, path_to
from tests.test_findings_close import CloseCase, finding
from tests.test_human_only import bash, denied

REPO = Path(__file__).resolve().parents[3]
DEMO = "DEMO"
OWNER = "Owner Name"


def owner_env() -> dict[str, str]:
    """git_env with `user.name` set, so the owner's git name is read."""
    return git_env(
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "user.name",
            "GIT_CONFIG_VALUE_0": OWNER,
        }
    )


def owner(root: Path, action: str, words: str, *extra: str) -> tuple[int, str, str]:
    """Runs `specone owner <action>` with the words on stdin."""
    with mock.patch("sys.stdin", io.StringIO(words)):
        return run_cli(["owner", action, "--root", str(root), *extra])


def flat(text: str) -> str:
    return " ".join(text.split())


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(root).parts
    }


class OwnerApproveAC01Test(ApproveCase):
    """OWNER-COMMANDS-AC01: `specone owner approve` does what `specone approve` does."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, owner_env(), clear=True))

    def waiting(self) -> Path:
        root = self.project()
        write_state(root, DEMO, state="spec_review", history=path_to("spec_review"))
        git(root, "init", "-q", "-b", "main")
        return root

    def test_OWNER_COMMANDS_AC01_approve_several_ids(self) -> None:
        # OWNER-COMMANDS-AC01 (amended): `approve <ID>...` approves each spec in order,
        # as `specone approve A B` does (CLI-APPROVE-AC06).
        root = self.waiting()
        other = root / spec_rel("OTHER")
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text(spec_md("OTHER"), encoding="utf-8")
        write_state(root, "OTHER", state="spec_review", history=path_to("spec_review"))
        code, out, err = owner(root, "approve", f"{DEMO} OTHER\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(read_state(root, DEMO)["state"], "approved")
        self.assertEqual(read_state(root, "OTHER")["state"], "approved")

    def test_OWNER_COMMANDS_AC01_usage_names_several_ids(self) -> None:
        # OWNER-COMMANDS-AC01 (amended): the usage is written as the slash command.
        # LEGACY-BASELINE-AC07: the owner's words also take --baseline.
        self.assertEqual(
            owner_mod.USAGES["approve"], "/specone:approve [<ID>...] [--pr <N>] [--baseline]"
        )

    def test_OWNER_COMMANDS_AC01_approve_baseline_end_to_end(self) -> None:
        # OWNER-COMMANDS-AC01 (amended): `--baseline` as LEGACY-BASELINE-AC07:
        # a legacy spec gets a baseline approval by the owner's git name and
        # does not move.
        root = self.project()
        git(root, "init", "-q", "-b", "main")
        code, out, err = owner(root, "approve", f"{DEMO} --baseline\n", "--json")
        self.assertEqual(code, 0, (out, err))
        self.assertIs(json.loads(out)["baseline"], True)
        state = read_state(root, DEMO)
        self.assertEqual((state["state"], state["history"]), ("draft", []))
        self.assertEqual(state["approval"]["by"], OWNER)
        self.assertIs(state["approval"]["baseline"], True)

    def test_OWNER_COMMANDS_AC01_approve_with_id_then_next_step(self) -> None:
        root = self.waiting()
        code, out, err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(read_state(root, DEMO)["state"], "approved")
        self.assertEqual(read_state(root, DEMO)["approval"]["by"], OWNER)
        self.assertTrue(out.startswith(f"{DEMO}: approved by {OWNER}"), out)
        # OWNER-COMMANDS-AC04: the output ends with the next step in its Claude Code form.
        _c, next_out, _e = run_cli(["next", "--root", str(root), "--json"])
        step = json.loads(next_out)
        # An open blocker keeps the build command (OWNER-COMMANDS-AC04).
        owner_step = None if step["action"] == "fix blockers" else step["owner_command"]
        shown = owner_step or step["command"]
        self.assertTrue(out.rstrip().endswith(f"Next: {shown}"), (out, step))

    def test_OWNER_COMMANDS_AC01_approve_without_id(self) -> None:
        root = self.waiting()
        code, out, err = owner(root, "approve", "\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(read_state(root, DEMO)["state"], "approved")

    def test_OWNER_COMMANDS_AC01_approve_json_is_the_cli_payload(self) -> None:
        root = self.waiting()
        code, out, err = owner(root, "approve", DEMO, "--json")
        self.assertEqual(code, 0, (out, err))
        payload = json.loads(out)
        self.assertEqual(payload["schema"], "specone.approve/1")
        self.assertEqual(check(payload, load_schema("approve-1")), [])

    def test_OWNER_COMMANDS_AC01_approve_bad_words_exit_2_write_nothing(self) -> None:
        root = self.waiting()
        before = snapshot(root)
        for words in (
            f"{DEMO} --by Mallory",
            f"--force {DEMO}",
            f"{DEMO} --pr",
            f"{DEMO} --pr 0",
            f"{DEMO} --pr x",
            "<ID>",
            f"{DEMO} --note hi",
        ):
            with self.subTest(words=words):
                code, out, err = owner(root, "approve", words)
                self.assertEqual(code, 2, (out, err))
                self.assertIn("/specone:approve", err)
                self.assertEqual(snapshot(root), before)

    def test_OWNER_COMMANDS_AC01_words_never_reach_a_shell(self) -> None:
        root = self.waiting()
        marker = root / "pwned"
        for words in (f"$(touch {marker})", f"`touch {marker}`", f"{DEMO};touch {marker}"):
            with self.subTest(words=words):
                code, _out, _err = owner(root, "approve", words)
                self.assertNotEqual(code, 0)
                self.assertFalse(marker.exists())
        self.assertEqual(read_state(root, DEMO)["state"], "spec_review")

    def test_OWNER_COMMANDS_AC01_unknown_action_exits_2(self) -> None:
        root = self.waiting()
        code, _out, err = owner(root, "delete", DEMO)
        self.assertEqual(code, 2)
        for slash in ("/specone:approve", "/specone:waive"):
            self.assertIn(slash, err)
        # OWNER-COMMANDS-AC01 (amended by WAIVE-ONE): `owner accept` is removed.
        self.assertNotIn("/specone:accept", err)


class OwnerFindingsAC01Test(CloseCase):
    """OWNER-COMMANDS-AC01: `specone owner waive` does what `findings waive` does."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, owner_env(), clear=True))

    def with_findings(self) -> Path:
        root = self.repo()
        self.add(
            root,
            [
                finding(),
                finding(slug="minor-one", severity="minor", file="src/b.py", evidence="y = 1"),
                finding(slug="minor-two", severity="nit", file="src/b.py", evidence="y = 1"),
            ],
        )
        return root

    def stored(self, root: Path) -> dict[str, dict[str, Any]]:
        _code, payload = self.cli(root, "findings", "list", DEMO)
        return {f["id"]: f for f in payload["findings"]}

    def test_OWNER_COMMANDS_AC04_open_blocker_next_is_the_build_command(self) -> None:
        # OWNER-COMMANDS-AC04: with a blocker still open, Next is the build command.
        root = self.repo()
        self.add(root, [finding(), finding(slug="second-one", file="src/b.py", evidence="y = 1")])
        code, out, err = owner(root, "waive", f"{DEMO} F1 false-positive checked by hand\n")
        self.assertEqual(code, 0, (out, err))
        _c, next_out, _e = run_cli(["next", "--root", str(root), "--json"])
        step = json.loads(next_out)
        self.assertEqual(step["action"], "fix blockers")
        self.assertTrue(out.rstrip().endswith(f"Next: {step['command']}"), (out, step))
        self.assertNotIn("Next: /specone:waive", out)

    def test_OWNER_COMMANDS_AC01_waive_reason_kept_exactly(self) -> None:
        root = self.with_findings()
        reason = "it's \"fine\" $(rm -rf x) `id` 'q'  two  spaces"
        # OWNER-COMMANDS-AC01 (amended): `<ID> <finding>... <type> <reason...>`.
        code, out, err = owner(
            root, "waive", f"{DEMO} F1 accepted-risk {reason}\nnext line\r\n  third\n"
        )
        self.assertEqual(code, 0, (out, err))
        waived = self.stored(root)["F1"]
        self.assertEqual(waived["status"], "waived")
        self.assertEqual(waived["waiver"]["by"], OWNER)
        self.assertEqual(waived["waiver"]["reason"], f"{reason} next line third")
        self.assertEqual(waived["waiver"]["type"], "accepted-risk")
        self.assertIn(f"{DEMO}: F1 waived (accepted-risk) by {OWNER}", out)
        # OWNER-COMMANDS-AC04: the output ends with the next step in its Claude Code form.
        _c, next_out, _e = run_cli(["next", "--root", str(root), "--json"])
        step = json.loads(next_out)
        # An open blocker keeps the build command (OWNER-COMMANDS-AC04).
        owner_step = None if step["action"] == "fix blockers" else step["owner_command"]
        shown = owner_step or step["command"]
        self.assertTrue(out.rstrip().endswith(f"Next: {shown}"), (out, step))

    def test_OWNER_COMMANDS_AC01_waive_splits_on_any_whitespace(self) -> None:
        root = self.with_findings()
        code, out, err = owner(root, "waive", f"\n  {DEMO}\tF1\n wont-fix\trisk taken\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(self.stored(root)["F1"]["waiver"]["reason"], "risk taken")

    def test_OWNER_COMMANDS_AC01_waive_many(self) -> None:
        # OWNER-COMMANDS-AC01 (amended by WAIVE-ONE): several findings, one type and reason.
        root = self.with_findings()
        code, out, err = owner(root, "waive", f"{DEMO} F2\n F3 wont-fix old page\n")
        self.assertEqual(code, 0, (out, err))
        stored = self.stored(root)
        self.assertEqual((stored["F2"]["status"], stored["F3"]["status"]), ("waived",) * 2)
        self.assertEqual(stored["F3"]["waiver"]["type"], "wont-fix")

    def test_OWNER_COMMANDS_AC01_waive_accept_bad_words_exit_2(self) -> None:
        root = self.with_findings()
        before = snapshot(root)
        for action, words in (
            ("waive", f"{DEMO} F1"),
            ("waive", f"{DEMO} F1 wont-fix   \n  \n"),
            ("waive", f"{DEMO} F1 wont-fix <their reason>"),
            ("waive", f"{DEMO} F1 wont-fix because <reason> here"),
            ("waive", "<ID> <finding> wont-fix <reason>"),
            ("waive", f"{DEMO} --by Mallory F1 wont-fix ok"),
            ("waive", f"{DEMO} F1 wont-fix --reason ok"),
            ("waive", f"{DEMO} F1 ok"),  # WAIVE-ONE-AC01: no reason type
            ("waive", ""),
            # OWNER-COMMANDS-AC01 (amended by WAIVE-ONE): `owner accept` is removed.
            ("accept", DEMO),
            ("accept", f"{DEMO} --by Mallory F2"),
            ("accept", f"{DEMO} F2"),
        ):
            with self.subTest(action=action, words=words):
                code, out, err = owner(root, action, words)
                self.assertEqual(code, 2, (out, err))
                self.assertIn("/specone:waive", err)
                self.assertEqual(snapshot(root), before)


class LauncherAC02Test(ApproveCase):
    """OWNER-COMMANDS-AC02 (owner decision): the project launcher runs the owner step."""

    def test_OWNER_COMMANDS_AC02_project_launcher_runs_the_step(self) -> None:
        root = self.project()
        write_state(root, DEMO, state="spec_review", history=path_to("spec_review"))
        launcher = root / ".specone" / "bin" / "specone"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text('#!/bin/sh\necho "launcher $1 $2: $(cat)"\n', encoding="utf-8")
        launcher.chmod(0o755)
        if os.name == "nt":
            self.skipTest("the fake launcher is a POSIX shell script")
        code, out, err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(code, 0, (out, err))
        self.assertIn(f"launcher owner approve: {DEMO}", out)
        self.assertEqual(read_state(root, DEMO)["state"], "spec_review")

    def test_OWNER_COMMANDS_AC01_launcher_json_is_the_commands_payload(self) -> None:
        # OWNER-COMMANDS-AC01: through the launcher, --json prints the command's own payload.
        root = self.project()
        launcher = root / ".specone" / "bin" / "specone"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text(
            "#!/bin/sh\ncat >/dev/null\n"
            'echo \'{"schema": "specone.approve/1", "ok": true, "id": "X"}\'\n',
            encoding="utf-8",
        )
        launcher.chmod(0o755)
        if os.name == "nt":
            self.skipTest("the fake launcher is a POSIX shell script")
        code, out, err = owner(root, "approve", f"{DEMO}\n", "--json")
        self.assertEqual(code, 0, (out, err))
        payload = json.loads(out)
        self.assertEqual(payload["schema"], "specone.approve/1")
        self.assertEqual(payload["id"], "X")

    def test_OWNER_COMMANDS_AC01_launcher_without_json_is_an_error_payload(self) -> None:
        # OWNER-COMMANDS-AC01: no payload carries specone.owner/1; a launcher that prints
        # no JSON object gives specone.error/1 and a failing exit code.
        root = self.project()
        launcher = root / ".specone" / "bin" / "specone"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text("#!/bin/sh\ncat >/dev/null\necho broken\n", encoding="utf-8")
        launcher.chmod(0o755)
        if os.name == "nt":
            self.skipTest("the fake launcher is a POSIX shell script")
        code, out, err = owner(root, "approve", f"{DEMO}\n", "--json")
        self.assertNotEqual(code, 0, (out, err))
        payload = json.loads(out)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertFalse(payload["ok"])
        self.assertIn("broken", payload["error"])

    def test_OWNER_COMMANDS_AC02_older_launcher_falls_back_with_json(self) -> None:
        # OWNER-COMMANDS-AC02: a launcher too old for `owner` prints its invalid-choice
        # error as specone.error/1 JSON with --json; this CLI then runs the step itself.
        root = self.project()
        write_state(root, DEMO, state="spec_review", history=path_to("spec_review"))
        launcher = root / ".specone" / "bin" / "specone"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text(
            "#!/bin/sh\ncat >/dev/null\n"
            'echo \'{"schema": "specone.error/1", "ok": false, "error": '
            '"argument command: invalid choice: \\u0027owner\\u0027"}\'\nexit 2\n',
            encoding="utf-8",
        )
        launcher.chmod(0o755)
        if os.name == "nt":
            self.skipTest("the fake launcher is a POSIX shell script")
        git(root, "init", "-q", "-b", "main")
        with mock.patch.dict(os.environ, owner_env(), clear=True):
            code, out, err = owner(root, "approve", f"{DEMO}\n", "--json")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(read_state(root, DEMO)["state"], "approved")


class GuardAC01Test(ApproveCase):
    """OWNER-COMMANDS-AC01, AC04: the guard refuses `specone owner` and names the slash command."""

    def test_OWNER_COMMANDS_AC01_guard_refuses_owner_from_agents(self) -> None:
        for command in (
            "specone owner approve <<'E'\nDEMO\nE",
            ".specone/bin/specone owner waive <<'E'\nDEMO F1 ok\nE",
            "echo DEMO F2 | python3 -m specone owner accept",  # removed, still refused
            "specone --root /p owner approve",
        ):
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn("/specone:", reason)

    def test_OWNER_COMMANDS_AC04_refusal_names_the_slash_command(self) -> None:
        for command, slash in (
            ("specone approve DEMO", "/specone:approve"),
            ("specone findings waive DEMO F1 --reason x", "/specone:waive"),
            # WAIVE-ONE-AC07: the removed accept names the waive command.
            ("specone findings accept DEMO F2", "/specone:waive"),
        ):
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn(slash, reason)
                self.assertNotIn("! specone", reason)
                self.assertNotIn("! .specone/bin/specone", reason)
                self.assertNotIn(f"! {command}", reason)

    def test_OWNER_COMMANDS_AC04_owner_refusal_names_only_its_slash_command(self) -> None:
        for command, slash, others in (
            ("specone owner approve <<'E'\nDEMO\nE", "/specone:approve", ("waive", "accept")),
            ("specone owner waive <<'E'\nDEMO F1 ok\nE", "/specone:waive", ("approve", "accept")),
            # WAIVE-ONE-AC07: the removed accept names the waive command.
            ("echo DEMO F2 | specone owner accept", "/specone:waive", ("approve", "accept")),
        ):
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, command)
                self.assertIn(slash, reason)
                for other in others:
                    self.assertNotIn(f"/specone:{other}", reason)

    def test_OWNER_COMMANDS_AC01_guard_allows_owner_help(self) -> None:
        refused, _reason = denied(bash("specone owner --help"))
        self.assertFalse(refused)


class NextOwnerCommandAC03Test(ApproveCase):
    """OWNER-COMMANDS-AC03: `specone next --json` names the owner's slash command."""

    def next(self, root: Path, *spec: str) -> dict[str, Any]:
        code, payload = self.cli(root, "next", *spec)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("next-1")), [], payload)
        self.assertIn("owner_command", payload)
        return payload

    def waiting(self, request: bool = False, other: bool = False) -> Path:
        root = self.project()
        write_state(root, DEMO, state="spec_review", history=path_to("spec_review"))
        if request:
            (root / spec_rel(DEMO, "review-request.md")).write_text("Please.\n", encoding="utf-8")
        if other:
            path = root / spec_rel("OTHER")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(spec_md("OTHER"), encoding="utf-8")
            write_state(root, "OTHER", state="spec_review", history=path_to("spec_review"))
        return root

    def assert_no_cli_approve(self, payload: dict[str, Any]) -> None:
        self.assertNotIn("specone approve", payload["reason"])
        self.assertNotIn("bin/specone approve", payload["reason"])

    def test_OWNER_COMMANDS_AC03_copied_skills_have_no_owner_command(self) -> None:
        # OWNER-COMMANDS-AC03: the owner skills come only with the plugin; with
        # copied Claude Code skills the step shows the CLI command instead.
        root = self.waiting()
        (root / ".claude" / "skills" / "specone-spec").mkdir(parents=True)
        payload = self.next(root)
        self.assertIsNone(payload["owner_command"])
        self.assertEqual(payload["cli_command"], "specone approve")

    def test_OWNER_COMMANDS_AC03_other_tool_copies_keep_owner_command(self) -> None:
        # OWNER-COMMANDS-AC03: only Claude Code reads owner_command, so copies for
        # other tools (`.agents/skills`) leave the plugin's slash command in place.
        root = self.waiting()
        (root / ".agents" / "skills" / "specone-spec").mkdir(parents=True)
        self.assertEqual(self.next(root)["owner_command"], "/specone:approve")

    def test_OWNER_COMMANDS_AC03_approve_alone_has_no_id(self) -> None:
        payload = self.next(self.waiting())
        self.assertEqual(payload["action"], "approve")
        self.assertEqual(payload["owner_command"], "/specone:approve")
        self.assertEqual(payload["cli_command"], "specone approve")
        self.assertEqual(payload["command"], f"/specone:spec {DEMO}")
        self.assert_no_cli_approve(payload)

    def test_OWNER_COMMANDS_AC03_approve_among_others_has_id(self) -> None:
        payload = self.next(self.waiting(other=True), DEMO)
        self.assertEqual(payload["owner_command"], f"/specone:approve {DEMO}")
        self.assertEqual(payload["cli_command"], f"specone approve {DEMO}")
        self.assert_no_cli_approve(payload)

    def test_OWNER_COMMANDS_AC03_developer_review(self) -> None:
        payload = self.next(self.waiting(request=True))
        self.assertEqual(payload["action"], "developer review")
        self.assertEqual(payload["owner_command"], "/specone:approve")
        self.assertEqual(payload["command"], "specone approve")
        self.assert_no_cli_approve(payload)
        payload = self.next(self.waiting(request=True, other=True), DEMO)
        self.assertEqual(payload["owner_command"], f"/specone:approve {DEMO}")

    def test_OWNER_COMMANDS_AC03_stale_approval_is_null(self) -> None:
        root = self.approved_project()
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        payload = self.next(root, DEMO)
        self.assertEqual(payload["action"], "re-approve")
        self.assertIsNone(payload["owner_command"])
        self.assertEqual(
            payload["cli_command"], f"specone state set {DEMO} spec_review --by <name>"
        )
        self.assert_no_cli_approve(payload)
        data = read_state(root, DEMO)
        write_state(root, DEMO, state="done", approval=data["approval"], history=path_to("done"))
        payload = self.next(root, DEMO)
        self.assertEqual(payload["action"], "re-approve")
        self.assertIsNone(payload["owner_command"])
        self.assertEqual(payload["cli_command"], f"specone state set {DEMO} draft --by <name>")
        self.assert_no_cli_approve(payload)

    def test_OWNER_COMMANDS_AC03_other_steps_are_null(self) -> None:
        root = self.project()
        payload = self.next(root, DEMO)  # draft
        self.assertIsNone(payload["owner_command"])
        root = self.approved_project()
        payload = self.next(root)
        self.assertEqual(payload["action"], "start build")
        self.assertIsNone(payload["owner_command"])
        nothing = self.next(self.tmp_project())
        self.assertIsNone(nothing["owner_command"])

    def tmp_project(self) -> Path:
        root = self.project()
        (root / spec_rel(DEMO)).unlink()
        return root

    def test_OWNER_COMMANDS_AC03_docs_name_the_field(self) -> None:
        text = flat((REPO / "docs" / "cli-json.md").read_text("utf-8"))
        self.assertIn("owner_command", text)
        self.assertIn("/specone:waive <ID> <finding> <type> <reason>", text)
        self.assertIn("specone owner", text)


class NextBlockerAC03Test(CloseCase):
    """OWNER-COMMANDS-AC03: an open blocker names `/specone:waive <ID> <F> <type> <reason>`."""

    def test_OWNER_COMMANDS_AC03_open_blocker_names_waive(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.add(root, [finding()])
            code, payload = self.cli(root, "next", DEMO)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "fix blockers")
        self.assertIn("owner_command", payload)
        self.assertEqual(payload["owner_command"], f"/specone:waive {DEMO} F1 <type> <reason>")
        self.assertEqual(
            payload["cli_command"],
            f"specone findings waive {DEMO} F1 --type <type> --reason <text>",
        )
        self.assertEqual(payload["command"], f"/specone:spec {DEMO}")
