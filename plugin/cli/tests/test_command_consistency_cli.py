"""Tests for COMMAND-CONSISTENCY (CLI track): one command form per tool.

AC02: `specone init` and `specone --help` name the skill in each tool's form.
AC03: CLI messages name the step the user takes (skill form, or `specone init`
in a terminal). AC04: `specone --help` has the three groups.
"""

from __future__ import annotations

import contextlib
import json
import re
import tempfile
from pathlib import Path
from typing import Any

from specone.context import next_text
from tests.flow_support import read_state, spec_md, spec_rel, write_state
from tests.support import copy_fixture, make_project, run_cli
from tests.test_approve import ApproveCase, path_to
from tests.test_upgrade import OLD_STATE
from tests.test_upgrade import SPEC as OLD_SPEC

DEMO = "DEMO"
REPO = Path(__file__).resolve().parents[3]


def flat(text: str) -> str:
    """Normalizes whitespace, so tests check meaning, not layout."""
    return " ".join(text.split())


def help_text() -> str:
    code, out, _err = run_cli(["--help"])
    assert code == 0, out
    return out


class InitSkillFormAC02Test(ApproveCase):
    """COMMAND-CONSISTENCY-AC02: init's last step names each tool's skill form."""

    def init_steps(self, tools: str) -> str:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = copy_fixture("monorepo", tmp)
        code, out, err = run_cli(["--root", str(root), "init", "--tools", tools])
        self.assertEqual(code, 0, (out, err))
        return flat(out[out.index("next:") :])

    def test_COMMAND_CONSISTENCY_AC02_init_claude_names_slash_skill(self) -> None:
        steps = self.init_steps("claude")
        self.assertIn("/specone-spec", steps)
        self.assertNotIn("$specone-spec", steps)
        self.assertNotIn("the skill specone-spec", steps)

    def test_COMMAND_CONSISTENCY_AC02_init_codex_names_dollar_skill(self) -> None:
        steps = self.init_steps("codex")
        self.assertIn("$specone-spec", steps)
        self.assertNotIn("skill specone-spec in codex", steps)
        self.assertNotIn("/specone-spec", steps)

    def test_COMMAND_CONSISTENCY_AC02_init_cursor_names_the_skill(self) -> None:
        steps = self.init_steps("cursor")
        self.assertIn("the skill specone-spec", steps)
        self.assertNotIn("$specone-spec", steps)

    def test_COMMAND_CONSISTENCY_AC02_init_mixed_tools_one_form_each(self) -> None:
        steps = self.init_steps("claude,codex,cursor")
        self.assertIn("/specone-spec", steps)
        self.assertIn("$specone-spec", steps)
        self.assertIn("the skill specone-spec", steps)
        self.assertNotIn("skill specone-spec in codex", steps)

    def test_COMMAND_CONSISTENCY_AC02_help_epilog_lists_three_forms(self) -> None:
        out = flat(help_text())
        self.assertIn("`/specone:spec <idea>`", out)
        self.assertIn("`$specone-spec <idea>`", out)
        self.assertIn("the skill `specone-spec <idea>`", out)
        self.assertNotIn("skill specone-spec in codex", out)


class CliMessagesAC03Test(ApproveCase):
    """COMMAND-CONSISTENCY-AC03: CLI messages name the step the user takes."""

    def next_json(self, root: Path) -> dict[str, Any]:
        code, payload = self.cli(root, "next", DEMO)
        self.assertEqual(code, 0, payload)
        return payload

    def next_out(self, root: Path) -> str:
        code, out, err = run_cli(["next", DEMO, "--root", str(root)])
        self.assertEqual(code, 0, (out, err))
        return out

    def stale(self) -> Path:
        root = self.approved_project()
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        return root

    def test_COMMAND_CONSISTENCY_AC03_stale_active_spec_runs_spec_skill(self) -> None:
        root = self.stale()
        payload = self.next_json(root)
        self.assertEqual(payload["action"], "re-approve")
        self.assertEqual(payload["command"], f"/specone:spec {DEMO}")
        self.assertEqual(
            payload["cli_command"], f"specone state set {DEMO} spec_review --by <name>"
        )
        self.assertEqual(next_text(payload).splitlines()[1:], [f"  run: /specone:spec {DEMO}"])
        out = self.next_out(root)
        self.assertIn(f"run: /specone:spec {DEMO}", out)
        self.assertNotIn("you run:", out)

    def test_COMMAND_CONSISTENCY_AC03_stale_active_uses_skill_ref(self) -> None:
        root = self.stale()
        (root / ".agents" / "skills" / "specone-spec").mkdir(parents=True)
        payload = self.next_json(root)
        self.assertEqual(payload["command"], f"the skill specone-spec {DEMO}")

    def test_COMMAND_CONSISTENCY_AC03_stale_done_keeps_cli_line(self) -> None:
        root = self.stale()
        data = read_state(root, DEMO)
        write_state(root, DEMO, state="done", approval=data["approval"], history=path_to("done"))
        payload = self.next_json(root)
        self.assertEqual(payload["action"], "re-approve")
        self.assertEqual(payload["cli_command"], f"specone state set {DEMO} draft --by <name>")
        out = self.next_out(root)
        self.assertIn(f"you run: specone state set {DEMO} draft --by <name>", out)

    def test_COMMAND_CONSISTENCY_AC03_stale_done_cli_line_runs_as_typed(self) -> None:
        # A human-only cli_command holds no `<placeholder>` (a shell redirect); --by is optional.
        root = self.stale()
        data = read_state(root, DEMO)
        write_state(root, DEMO, state="done", approval=data["approval"], history=path_to("done"))
        payload = self.next_json(root)
        self.assertEqual(payload["cli_command"], f"specone state set {DEMO} draft")
        self.assertNotIn("<", self.next_out(root))

    def test_COMMAND_CONSISTENCY_AC03_next_cli_commands_have_no_by_placeholder(self) -> None:
        # Sweep: the stale active and approved steps run as typed too.
        payload = self.next_json(self.stale())
        self.assertEqual(payload["cli_command"], f"specone state set {DEMO} spec_review")
        payload = self.next_json(self.approved_project())
        self.assertNotIn("<", payload["cli_command"] or "")

    def test_COMMAND_CONSISTENCY_AC03_no_config_error_names_spec_skill(self) -> None:
        from specone.command import UsageError
        from specone.project import load_project

        for skills, form in ((None, "/specone:spec"), (".agents", "the skill specone-spec")):
            with self.subTest(skills=skills), tempfile.TemporaryDirectory() as raw:
                tmp = Path(raw).resolve()
                if skills:
                    (tmp / skills / "skills" / "specone-spec").mkdir(parents=True)
                with self.assertRaises(UsageError) as info:
                    load_project(None, cwd=tmp)
                text = flat(str(info.exception))
                self.assertIn(f"{form} <idea>", text)
                self.assertIn("`specone init` in a terminal", text)

    def test_COMMAND_CONSISTENCY_AC03_no_config_cli_error(self) -> None:
        with tempfile.TemporaryDirectory() as raw, contextlib.chdir(raw):
            code, _out, err = run_cli(["status"])
        self.assertEqual(code, 2)
        self.assertIn("/specone:spec <idea>", flat(err))
        self.assertIn("`specone init` in a terminal", flat(err))

    def test_COMMAND_CONSISTENCY_AC03_adopt_keeps_specone_adopt(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = make_project(
            tmp,
            {
                ".specone/config.toml": 'specs_dir = "specs/features"\n',
                ".specify/memory/constitution.md": "# c\n",
            },
        )
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "adopt")
        self.assertEqual(payload["command"], "specone adopt")


class UpgradeReasonAC03Test(ApproveCase):
    """COMMAND-CONSISTENCY-AC03: the upgrade reason names the init skill first."""

    def project(self, spec_text: str | None = None, *, tests: str | None = None) -> Path:
        # Overrides ApproveCase.project; this test needs no spec text or tests.
        del spec_text, tests
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(
            tmp,
            {
                ".specone/config.toml": 'specs_dir = "specs/features"\n',
                spec_rel(OLD_SPEC): spec_md(OLD_SPEC),
                spec_rel(OLD_SPEC, "state.json"): json.dumps(OLD_STATE),
            },
        )

    def test_COMMAND_CONSISTENCY_AC03_upgrade_reason_names_init_skill(self) -> None:
        root = self.project()
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        reason = flat(payload["reason"])
        self.assertIn("/specone:init", reason)
        self.assertIn("`specone init` in a terminal", reason)

    def test_COMMAND_CONSISTENCY_AC03_old_state_error_names_init_skill(self) -> None:
        root = self.project()
        code, _out, err = run_cli(["state", "get", OLD_SPEC, "--root", str(root)])
        self.assertNotEqual(code, 0)
        self.assertIn("/specone:init", flat(err))
        self.assertIn("`specone init` in a terminal", flat(err))


class HelpGroupsAC04Test(ApproveCase):
    """COMMAND-CONSISTENCY-AC04 (CLI): `specone --help` has three groups."""

    def test_COMMAND_CONSISTENCY_AC04_help_has_three_groups(self) -> None:
        from specone.cli import USER_COMMANDS, command_names

        out = help_text()
        _head, sep, rest = out.partition("\nyou use:\n")
        self.assertTrue(sep, out)
        mine, sep, rest = rest.partition("\nyou decide:\n")
        self.assertTrue(sep, out)
        decide, sep, skills = rest.partition("\nused by the skills:\n")
        self.assertTrue(sep, out)

        def rows(block: str) -> list[str]:
            block = block.split("\n\n", 1)[0]
            return [line.split()[0] for line in block.splitlines() if re.match(r"  \S", line)]

        self.assertEqual(rows(mine), list(USER_COMMANDS))
        self.assertEqual(rows(decide), ["approve"])
        others = [n for n in command_names() if n not in (*USER_COMMANDS, "approve")]
        self.assertEqual(sorted(rows(skills)), others)
        self.assertIn("findings", rows(skills))

    def test_COMMAND_CONSISTENCY_AC04_epilog_names_findings_owner_actions(self) -> None:
        out = flat(help_text())
        epilog = out[out.index("getting started") :]
        self.assertIn("findings waive", epilog)
        # WAIVE-ONE-AC03: waive is the only owner action on findings; accept is gone.
        self.assertNotIn("findings accept", epilog)


class DoneContextAC05Test(ApproveCase):
    """COMMAND-CONSISTENCY-AC05: done reads change type and forced moves from context."""

    def context(self, root: Path) -> dict[str, Any]:
        code, payload = self.cli(root, "context", DEMO)
        self.assertEqual(code, 0, payload)
        state: dict[str, Any] = payload["state"]
        return state

    def test_COMMAND_CONSISTENCY_AC05_context_gives_change_type_and_forced_moves(self) -> None:
        root = self.project()
        history = path_to("verifying")
        history[-1] = {**history[-1], "forced": True, "note": "skip review"}
        write_state(root, DEMO, state="verifying", history=history)
        state = self.context(root)
        self.assertEqual(state["change_type"], "feature")
        self.assertEqual([m["note"] for m in state["forced_moves"]], ["skip review"])

    def test_COMMAND_CONSISTENCY_AC05_fix_note_since_done_makes_a_fix(self) -> None:
        root = self.project()
        history = path_to("verifying")
        history[1] = {**history[1], "note": "fix: wrong total"}
        write_state(root, DEMO, state="verifying", history=history)
        state = self.context(root)
        self.assertEqual(state["change_type"], "fix")
        self.assertEqual(state["forced_moves"], [])

    def test_COMMAND_CONSISTENCY_AC05_done_uses_state_get_only_for_runs(self) -> None:
        for path in (
            REPO / "plugin" / "skills" / "done" / "change-note-rules.md",
            REPO / "plugin" / "skills" / "done" / "SKILL.md",
        ):
            with self.subTest(path=path.name):
                text = " ".join(path.read_text(encoding="utf-8").split())
                self.assertNotIn("from one `specone state get", text)
                self.assertNotIn("from the `state get` history", text)
