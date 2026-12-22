"""Tests for OWNER-NEXT: an owner step names the next step of the spec it acted on.

`specone owner approve|waive|accept` ends with the reason and the `Next:` line
of `specone next <ID>` for the first acted-on spec whose step shows a command
(AC01), written in the plugin form `/specone:<name>` (AC02).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest import mock

from specone import owner as owner_mod
from tests.flow_support import spec_md, spec_rel, write_state
from tests.git_support import git
from tests.support import run_cli
from tests.test_approve import ApproveCase, path_to
from tests.test_findings_close import CloseCase, finding
from tests.test_owner_commands_cli import owner, owner_env

DEMO = "DEMO"
BETA = "BETA"
GAMMA = "GAMMA"


def add_spec(root: Path, spec_id: str, state: str) -> None:
    """Writes one more spec in the given state with a full-lane history."""
    path = root / spec_rel(spec_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(spec_md(spec_id), encoding="utf-8")
    write_state(root, spec_id, state=state, history=path_to(state))


def next_json(root: Path, *spec: str) -> dict[str, Any]:
    """`specone next [<ID>] --json` as a dict."""
    code, out, err = run_cli(["next", *spec, "--root", str(root), "--json"])
    assert code == 0, (out, err)
    payload: dict[str, Any] = json.loads(out)
    return payload


def next_lines(text: str) -> list[str]:
    """The `Next:` lines of a text."""
    return [line for line in text.splitlines() if line.startswith("Next:")]


def last_line(text: str) -> str:
    return text.rstrip().splitlines()[-1]


class OwnerNextApproveAC01Test(ApproveCase):
    """OWNER-NEXT-AC01: approve shows the next step of the spec it approved."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, owner_env(), clear=True))

    def two_specs(self) -> Path:
        """DEMO (A) waits for approval; BETA (B) is in `reviewing`."""
        root = self.project()
        write_state(root, DEMO, state="spec_review", history=path_to("spec_review"))
        add_spec(root, BETA, "reviewing")
        git(root, "init", "-q", "-b", "main")
        return root

    def assert_names_beta(self, root: Path) -> None:
        # The scenario: `specone next` with no ID names the other spec, B.
        self.assertEqual(next_json(root)["spec_id"], BETA)

    def test_OWNER_NEXT_AC01_approve_names_the_approved_spec(self) -> None:
        root = self.two_specs()
        code, out, err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(code, 0, (out, err))
        self.assert_names_beta(root)
        step = next_json(root, DEMO)
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)
        lines = out.rstrip().splitlines()
        self.assertEqual(lines[-2], step["reason"], out)
        self.assertEqual(len(next_lines(out)), 1, out)

    def test_OWNER_NEXT_AC01_folder_name_counts_as_its_id(self) -> None:
        root = self.two_specs()
        folder = spec_rel(DEMO).split("/")[-2]
        self.assertNotEqual(folder, DEMO)
        code, out, err = owner(root, "approve", f"{folder}\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)

    def test_OWNER_NEXT_AC01_several_ids_first_with_a_command(self) -> None:
        root = self.two_specs()
        add_spec(root, GAMMA, "spec_review")
        code, out, err = owner(root, "approve", f"{DEMO} {GAMMA}\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)

    def test_OWNER_NEXT_AC01_first_without_command_is_skipped(self) -> None:
        # A done spec shows no command; the next typed ID's step is shown.
        root = self.two_specs()
        add_spec(root, GAMMA, "done")
        self.assertIsNone(next_json(root, GAMMA)["command"])
        code, out, err = owner(root, "approve", f"{GAMMA} {DEMO}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertIn("refused (exit 1)", out)
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)

    def test_OWNER_NEXT_AC01_none_with_command_shows_project_step(self) -> None:
        root = self.two_specs()
        add_spec(root, GAMMA, "done")
        code, out, err = owner(root, "approve", f"{GAMMA}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        project = next_json(root)
        self.assertEqual(project["spec_id"], DEMO)  # DEMO still waits, so it leads
        self.assertEqual(last_line(out), f"Next: {project['owner_command']}", out)

    def test_OWNER_NEXT_AC01_unknown_id_is_skipped(self) -> None:
        root = self.two_specs()
        code, out, err = owner(root, "approve", f"NOPE {DEMO}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertIn("unknown_spec", out)
        self.assert_names_beta(root)
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)

    def test_OWNER_NEXT_AC01_refused_spec_still_counts(self) -> None:
        # DEMO is already approved, so `approve DEMO GAMMA` refuses DEMO; its step is shown.
        root = self.two_specs()
        code, _out, _err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(code, 0)
        add_spec(root, GAMMA, "spec_review")
        code, out, err = owner(root, "approve", f"{DEMO} {GAMMA}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertIn("refused (exit 1)", out)
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)

    def test_OWNER_NEXT_AC01_refused_single_id_with_exit_zero(self) -> None:
        root = self.two_specs()
        code, _out, _err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(code, 0)
        self.assert_names_beta(root)
        code, out, err = owner(root, "approve", f"{DEMO}\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertIn("refused (exit 1)", out)
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)
        self.assertEqual(len(next_lines(out)), 1, out)

    def test_OWNER_NEXT_AC01_no_id_uses_the_picked_spec(self) -> None:
        root = self.two_specs()
        code, out, err = owner(root, "approve", "\n")
        self.assertEqual(code, 0, (out, err))
        self.assert_names_beta(root)
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)

    def test_OWNER_NEXT_AC01_no_spec_picked_shows_project_step(self) -> None:
        root = self.two_specs()
        code, _out, _err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(code, 0)
        code, out, err = owner(root, "approve", "\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertIn("no_spec_waiting", out)
        self.assertEqual(last_line(out), f"Next: /specone:spec {BETA}", out)

    def test_OWNER_NEXT_AC01_usage_error_shows_project_step(self) -> None:
        root = self.two_specs()
        code, out, err = owner(root, "approve", f"{DEMO} --by Mallory", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        project = next_json(root)
        self.assertEqual(project["spec_id"], DEMO)
        self.assertEqual(last_line(out + err), f"Next: {project['owner_command']}", out + err)


class OwnerNextFindingsAC01Test(CloseCase):
    """OWNER-NEXT-AC01: waive and accept show the next step of that `<ID>`."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, owner_env(), clear=True))

    def with_other(self, items: list[dict[str, Any]]) -> Path:
        """DEMO with the findings; ZETA waits for approval, so the project names ZETA."""
        root = self.repo()
        self.add(root, items)
        add_spec(root, "ZETA", "spec_review")
        return root

    def test_OWNER_NEXT_AC01_waive_one_of_two_blockers(self) -> None:
        root = self.with_other(
            [finding(), finding(slug="second-one", file="src/b.py", evidence="y = 1")]
        )
        code, out, err = owner(root, "waive", f"{DEMO} F1 checked by hand\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)
        self.assertNotIn("Next: /specone:waive", out)

    def test_OWNER_NEXT_AC01_waive_last_blocker_names_that_spec(self) -> None:
        root = self.with_other([finding()])
        code, out, err = owner(root, "waive", f"{DEMO} F1 checked by hand\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(next_json(root)["spec_id"], "ZETA")
        step = next_json(root, DEMO)
        self.assertEqual(last_line(out), f"Next: {owner_mod._shown(step)}", out)
        self.assertNotIn("ZETA", last_line(out))

    def test_OWNER_NEXT_AC01_accept_names_that_spec(self) -> None:
        root = self.with_other(
            [finding(slug="minor-one", severity="minor", file="src/b.py", evidence="y = 1")]
        )
        code, out, err = owner(root, "accept", f"{DEMO} F1\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(next_json(root)["spec_id"], "ZETA")
        step = next_json(root, DEMO)
        self.assertEqual(last_line(out), f"Next: {owner_mod._shown(step)}", out)
        self.assertNotIn("ZETA", last_line(out))

    def test_OWNER_NEXT_AC01_refused_waive_with_exit_zero(self) -> None:
        root = self.with_other([finding()])
        code, out, err = owner(root, "waive", f"{DEMO} F9 no such finding\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertIn("refused (exit", out + err)
        self.assertEqual(last_line(out + err), f"Next: /specone:spec {DEMO}", out + err)


class OwnerNextFormAC02Test(ApproveCase):
    """OWNER-NEXT-AC02: one command form for the owner."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, owner_env(), clear=True))

    def test_OWNER_NEXT_AC02_other_tool_skills_get_the_plugin_form(self) -> None:
        root = self.project()
        write_state(root, DEMO, state="spec_review", history=path_to("spec_review"))
        add_spec(root, BETA, "reviewing")
        (root / ".agents" / "skills" / "specone-spec").mkdir(parents=True)
        git(root, "init", "-q", "-b", "main")
        code, out, err = owner(root, "approve", f"{DEMO}\n")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(next_json(root, DEMO)["command"], f"the skill specone-spec {DEMO}")
        self.assertEqual(last_line(out), f"Next: /specone:spec {DEMO}", out)
        self.assertNotIn("the skill", out)
        self.assertEqual(len(next_lines(out)), 1, out)

    def test_OWNER_NEXT_AC02_project_step_gets_the_plugin_form(self) -> None:
        root = self.project()
        add_spec(root, BETA, "reviewing")
        (root / ".agents" / "skills" / "specone-spec").mkdir(parents=True)
        git(root, "init", "-q", "-b", "main")
        code, out, err = owner(root, "approve", "\n", "--exit-zero")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(last_line(out), f"Next: /specone:spec {BETA}", out)

    def test_OWNER_NEXT_AC02_only_the_skill_form_is_rewritten(self) -> None:
        cases: list[tuple[dict[str, object], str]] = [
            ({"command": "the skill specone-verify X-1"}, "/specone:verify X-1"),
            ({"command": "the skill specone-spec <idea>"}, "/specone:spec <idea>"),
            ({"command": "/specone-spec X"}, "/specone-spec X"),
            ({"command": "/speckit.specone.verify"}, "/speckit.specone.verify"),
            ({"command": ".specone/bin/specone verify X"}, ".specone/bin/specone verify X"),
            (
                {"owner_command": "/specone:approve X", "command": "the skill specone-spec X"},
                "/specone:approve X",
            ),
            ({"command": None, "cli_command": "specone approve X"}, "specone approve X"),
        ]
        for step, shown in cases:
            with self.subTest(step=step):
                self.assertEqual(owner_mod._shown(step), shown)
