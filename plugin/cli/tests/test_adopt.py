"""Tests for `specone adopt` (spec: ADOPT, AC01 to AC05).

`specone.adopt` is imported inside the tests (through `adopt_module`), so a
missing module fails only the tests that need it. Adopted AC IDs are built
from parts (`adopt_support.ac_id`) and never written literally here, so that
tracing this repository does not count them as mentions (ADOPT design, Risks).
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from specone.spec import SPEC_ID_MAX_LEN, SPEC_ID_RE
from tests.adopt_support import (
    AUTH_SPEC,
    EMPTY_PLAN,
    EXPORT_SPEC,
    LOGIN_PLAN,
    SK_AUTH,
    SK_EXPORT,
    SP_EMPTY,
    SP_LOGIN,
    ac_id,
    plan,
    scenario,
    speckit_spec,
    story,
    task,
)
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SK = "SK003-USER-AUTH"
SK_TS = "SK20260319143022-EXPORT"
SP = "SP-LOGIN"
MAPPING = ".specone/adopted.json"
SPECS = "specs/features"
TODAY = "2026-12-01"
SPECIFY = ".specify/memory/constitution.md"


def adopt_module() -> ModuleType:
    """Imports `specone.adopt` (a missing module fails only the calling test).

    Returns:
        The module.
    """
    return importlib.import_module("specone.adopt")


def generated(spec_id: str) -> str:
    """Returns the root-relative path of a generated spec.

    Args:
        spec_id: The adopted spec ID.

    Returns:
        `specs/features/<id lower>/spec.md`.
    """
    return f"{SPECS}/{spec_id.lower()}/spec.md"


def tree(root: Path) -> dict[str, tuple[bytes, int, int]]:
    """Snapshots every file below a folder: bytes, mode and mtime.

    Args:
        root: The folder.

    Returns:
        Root-relative POSIX paths mapped to (bytes, mode, mtime_ns).
    """
    found: dict[str, tuple[bytes, int, int]] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            info = path.stat()
            rel = path.relative_to(root).as_posix()
            found[rel] = (path.read_bytes(), info.st_mode, info.st_mtime_ns)
    return found


class AdoptCase(unittest.TestCase):
    """Base class with project and CLI helpers."""

    def project(self, files: Mapping[str, str | bytes], config: str = "") -> Path:
        """Writes a temporary project.

        Args:
            files: Root-relative POSIX paths mapped to their content.
            config: The `.specone/config.toml` text.

        Returns:
            The resolved project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = tmp / "proj"
        root.mkdir()
        return make_project(root, {".specone/config.toml": config, **files})

    def adopt(self, root: Path, *args: str, cwd: Path | None = None) -> tuple[int, dict[str, Any]]:
        """Runs `specone adopt --json` with a fixed date.

        Args:
            root: The project root (the current folder unless `cwd` is set).
            *args: Extra arguments.
            cwd: The current folder for the run.

        Returns:
            The exit code and the decoded payload.
        """
        mod = adopt_module()
        with mock.patch.object(mod, "today", return_value=TODAY), contextlib.chdir(cwd or root):
            code, out, err = run_cli(["adopt", "--json", *args])
        try:
            payload: dict[str, Any] = json.loads(out)
        except ValueError:
            self.fail(f"stdout is not JSON: {out!r}; stderr: {err!r}")
        return code, payload

    def adopt_ok(self, root: Path, *args: str) -> dict[str, Any]:
        """Runs `specone adopt --json`, expects exit 0 and a valid payload.

        Args:
            root: The project root.
            *args: Extra arguments.

        Returns:
            The payload.
        """
        code, payload = self.adopt(root, *args)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("adopt-1")), [])
        return payload

    def validate(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone validate --json` in a project.

        Args:
            root: The project root.
            *args: Extra arguments.

        Returns:
            The exit code and the payload.
        """
        with contextlib.chdir(root):
            code, out, _ = run_cli(["validate", "--json", *args])
        data: dict[str, Any] = json.loads(out)
        return code, data

    def spec_row(self, payload: Mapping[str, Any], spec_id: str) -> dict[str, Any]:
        """Finds one adopted spec in a payload.

        Args:
            payload: The `specone.adopt/1` payload.
            spec_id: The spec ID.

        Returns:
            The spec row.
        """
        for row in payload["specs"]:
            if row["id"] == spec_id:
                found: dict[str, Any] = row
                return found
        self.fail(f"{spec_id} not in {[r['id'] for r in payload['specs']]}")

    def statuses(self, payload: Mapping[str, Any], spec_id: str) -> dict[str, str]:
        """Maps AC IDs of one adopted spec to their status.

        Args:
            payload: The payload.
            spec_id: The spec ID.

        Returns:
            AC ID to status.
        """
        return {ac["id"]: ac["status"] for ac in self.spec_row(payload, spec_id)["acs"]}

    def codes(self, warnings: Sequence[Any]) -> list[str]:
        """Returns the warning codes of a list of warnings or warning dicts.

        Args:
            warnings: Warning objects or dicts.

        Returns:
            The codes, in order.
        """
        return [w["code"] if isinstance(w, dict) else w.code for w in warnings]


# --- ADOPT-AC01: Spec Kit ----------------------------------------------------------


class SpecKitParseTests(AdoptCase):
    """ADOPT-AC01: Spec Kit acceptance scenarios, parsed line by line."""

    def test_ADOPT_AC01_scenarios_in_file_order_per_story(self) -> None:
        mod = adopt_module()
        self.assertEqual(mod.detect_format(AUTH_SPEC), "spec-kit")
        source, warnings = mod.parse_speckit(AUTH_SPEC, SK_AUTH)
        self.assertEqual(warnings, [])
        self.assertEqual(source.title, "User Auth")
        self.assertEqual([i.position for i in source.items], [(1, 1), (1, 2), (2, 1)])
        first = source.items[0]
        self.assertEqual(first.clauses["given"], "a registered user")
        self.assertEqual(first.clauses["when"], "they enter the right password")
        self.assertEqual(first.clauses["then"], "they see the dashboard")
        self.assertEqual(first.record["story"], 1)
        self.assertEqual(first.record["story_title"], "Sign in with email")
        self.assertEqual(first.record["priority"], "P1")
        self.assertEqual(first.record["scenario"], 1)
        self.assertIn("**Given** a registered user", first.record["text"])
        self.assertEqual(AUTH_SPEC.splitlines()[first.line - 1][:2], "1.")
        self.assertEqual(source.items[2].record["priority"], "P2")

    def test_ADOPT_AC01_edge_cases_fr_sc_give_no_ac(self) -> None:
        mod = adopt_module()
        source, _ = mod.parse_speckit(AUTH_SPEC, SK_AUTH)
        texts = " ".join(i.record["text"] for i in source.items)
        self.assertNotIn("network is down", texts)
        self.assertNotIn("FR-001", texts)
        self.assertNotIn("SC-001", texts)
        self.assertEqual(len(source.items), 3)

    def test_ADOPT_AC01_fences_comments_continuations(self) -> None:
        mod = adopt_module()
        fenced = (
            "```markdown\n"
            "### User Story 9 - Fenced (Priority: P1)\n"
            "**Acceptance Scenarios**:\n"
            "1. **Given** fenced, **When** read, **Then** ignored\n"
            "```\n\n"
        )
        wrapped = (
            "1. **Given** a user with a very long\n"
            "   description, **When** they act,\n"
            "   **Then** it works\n"
        )
        text = speckit_spec("Wrap", [story(1, "Long", [wrapped])], extra=fenced)
        source, warnings = mod.parse_speckit(text, "specs/004-wrap/spec.md")
        self.assertEqual(warnings, [])
        self.assertEqual(len(source.items), 1)  # commented and fenced scenarios ignored
        item = source.items[0]
        self.assertEqual(item.clauses["given"], "a user with a very long description")
        self.assertEqual(item.clauses["when"], "they act")
        self.assertEqual(item.clauses["then"], "it works")

    def test_ADOPT_AC01_incomplete_and_non_gwt_scenarios_warn(self) -> None:
        mod = adopt_module()
        lines = [
            "1. **Given** a user, **When** they act\n",
            "2. The user can do it.\n",
            "3. **Given** a, **When** b, **Then** c, **And** d\n",
        ]
        source, warnings = mod.parse_speckit(
            speckit_spec("Odd", [story(1, "Odd", lines)]), "specs/005-odd/spec.md"
        )
        self.assertEqual(self.codes(warnings), ["scenario_incomplete", "scenario_not_gwt"])
        self.assertEqual(len(source.items), 2)
        self.assertEqual(source.items[1].clauses["then"], "c and d")
        empty, warnings = mod.parse_speckit(speckit_spec("None", []), "specs/006-none/spec.md")
        self.assertIsNone(empty)
        self.assertEqual(self.codes(warnings), ["spec_without_scenarios"])

    def test_ADOPT_AC01_story_heading_dash_forms(self) -> None:
        mod = adopt_module()
        text = speckit_spec("Dash", [story(1, "Plain", [scenario("a", "b", "c")])])
        heading = "### User Story 1 - Plain (Priority: P1)"
        text = text.replace(heading, "### User Story 1 \u2013 Plain")
        source, _ = mod.parse_speckit(text, "specs/009-dash/spec.md")
        self.assertEqual(source.items[0].record["story_title"], "Plain")
        self.assertIsNone(source.items[0].record["priority"])

    def test_ADOPT_AC01_id_rule_sequential_and_timestamp(self) -> None:
        mod = adopt_module()
        self.assertEqual(mod.spec_id_for("spec-kit", "003-user-auth", set()), SK)
        self.assertEqual(mod.spec_id_for("spec-kit", "20260319-143022-export", set()), SK_TS)
        self.assertEqual(mod.spec_id_for("spec-kit", "user-auth", set()), "SK-USER-AUTH")

    def test_ADOPT_AC01_id_rule_edge_names_match_spec_id_re(self) -> None:
        mod = adopt_module()
        cases = {
            ("superpowers", "2026-12-01-oauth-2-login"): "SP-OAUTH2-LOGIN",
            ("superpowers", "2026-12-01-2fa"): "SP2FA",
            ("superpowers", "2026-12-01-"): "SP-PLAN",
            ("spec-kit", ""): "SK-FEATURE",
            ("spec-kit", "007-café_crème"): "SK007-CAFE-CREME",
        }
        for (tool, name), want in cases.items():
            self.assertEqual(mod.spec_id_for(tool, name, set()), want, name)
        long = mod.spec_id_for("spec-kit", "001-" + "-".join(["word"] * 20), set())
        self.assertLessEqual(len(long), 38)
        self.assertFalse(long.endswith("-"))
        huge = mod.spec_id_for("spec-kit", "001-" + "x" * 60, set())
        self.assertLessEqual(len(huge), 38)
        taken: set[str] = set()
        for _ in range(30):
            got = mod.spec_id_for("superpowers", "2026-12-01-" + "y" * 60, taken)
            self.assertNotIn(got, taken)
            taken.add(got)
        for spec_id in [long, huge, *taken, *cases.values()]:
            self.assertRegex(spec_id, SPEC_ID_RE)
            self.assertLessEqual(len(spec_id), SPEC_ID_MAX_LEN)

    def test_ADOPT_AC01_detect_format(self) -> None:
        mod = adopt_module()
        self.assertEqual(mod.detect_format("### User Story 1 - X\n"), "spec-kit")
        self.assertEqual(mod.detect_format("**Goal:** x\n"), "superpowers")
        self.assertEqual(mod.detect_format(LOGIN_PLAN), "superpowers")
        self.assertIsNone(mod.detect_format("# Notes\n\nnothing here\n"))
        self.assertIsNone(mod.detect_format("```\n**Goal:** fenced\n```\n"))


class SpecKitCliTests(AdoptCase):
    """ADOPT-AC01: `specone adopt` on Spec Kit features."""

    def test_ADOPT_AC01_cli_no_path_folder_and_file_schema(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SK_EXPORT: EXPORT_SPEC, SPECIFY: "# rules\n"})
        payload = self.adopt_ok(root)
        self.assertEqual([r["id"] for r in payload["specs"]], [SK, SK_TS])
        row = self.spec_row(payload, SK)
        self.assertEqual(row["source"], SK_AUTH)
        self.assertEqual(row["tool"], "spec-kit")
        self.assertEqual(row["generated"], generated(SK))
        self.assertEqual([a["id"] for a in row["acs"]], [ac_id(SK, n) for n in (1, 2, 3)])
        self.assertEqual({a["status"] for a in row["acs"]}, {"added"})
        self.assertIn("they see the dashboard", row["acs"][0]["text"])
        self.assertTrue((root / MAPPING).is_file())
        self.assertTrue((root / generated(SK)).is_file())
        self.assertEqual(
            payload["counts"], {"specs": 2, "acs": 4, "added": 4, "changed": 0, "gone": 0}
        )
        # One folder, one file: only that source is reported; IDs stay.
        for arg in ("specs/003-user-auth", SK_AUTH):
            again = self.adopt_ok(root, arg)
            self.assertEqual([r["id"] for r in again["specs"]], [SK])
            self.assertEqual(set(self.statuses(again, SK).values()), {"unchanged"})

    def test_ADOPT_AC01_path_from_subfolder_and_text_output(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC})
        mod = adopt_module()
        with mock.patch.object(mod, "today", return_value=TODAY), contextlib.chdir(root / "specs"):
            code, out, _ = run_cli(["adopt", "003-user-auth"])
        self.assertEqual(code, 0, out)
        self.assertIn(f"{SK}  3 ACs: 3 added, 0 changed, 0 gone  {SK_AUTH}", out)
        self.assertIn(f"created  {MAPPING}", out)

    def test_ADOPT_AC01_mapping_records_story_scenario_text(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC})
        self.adopt_ok(root)
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        self.assertEqual(mapping["schema_version"], 1)
        entry = mapping["specs"][0]
        self.assertEqual((entry["id"], entry["source"], entry["tool"]), (SK, SK_AUTH, "spec-kit"))
        item = entry["items"][1]
        self.assertEqual(item["id"], ac_id(SK, 2))
        self.assertEqual((item["story"], item["scenario"]), (1, 2))
        self.assertEqual(item["story_title"], "Sign in with email")
        self.assertIn("they enter a wrong password", item["text"])
        self.assertEqual(item["adopted_on"], TODAY)
        self.assertEqual(entry["next_ac"], 4)

    def test_ADOPT_AC01_mapping_not_gitignored(self) -> None:
        git = shutil.which("git")
        if git is None:
            self.skipTest("git is not installed")
        from specone.init import GITIGNORE_TEXT

        root = self.project({SK_AUTH: AUTH_SPEC, ".specone/.gitignore": GITIGNORE_TEXT})
        subprocess.run([git, "init", "-q"], cwd=root, check=True)
        self.adopt_ok(root)
        proc = subprocess.run(
            [git, "check-ignore", "-q", MAPPING], cwd=root, check=False, capture_output=True
        )
        self.assertEqual(proc.returncode, 1)  # 1 = not ignored

    def test_ADOPT_AC01_discovery_skips_and_warns(self) -> None:
        root = self.project(
            {
                SK_AUTH: AUTH_SPEC,
                "specs/notes/spec.md": AUTH_SPEC,  # no number: not a feature folder
                "specs/010-blank/spec.md": "# Just notes\n",
                "specs/011-big/spec.md": "x" * 1_000_100,
                "specs/012-empty/spec.md": speckit_spec("Empty", []),
                f"{SPECS}/.keep": "",
            }
        )
        os.symlink(root / "specs" / "003-user-auth", root / "specs" / "013-link")
        payload = self.adopt_ok(root)
        self.assertEqual([r["id"] for r in payload["specs"]], [SK])
        warned = {(w["code"], w["file"]) for w in payload["warnings"]}
        self.assertIn(("source_unrecognised", "specs/010-blank/spec.md"), warned)
        self.assertIn(("source_unreadable", "specs/011-big/spec.md"), warned)
        self.assertIn(("spec_without_scenarios", "specs/012-empty/spec.md"), warned)
        self.assertIn(("source_unreadable", "specs/013-link/spec.md"), warned)

    def test_ADOPT_AC01_nothing_to_adopt_writes_nothing(self) -> None:
        root = self.project({})
        payload = self.adopt_ok(root)
        self.assertEqual((payload["specs"], payload["files"]), ([], []))
        self.assertFalse((root / MAPPING).exists())


# --- ADOPT-AC02: Superpowers -----------------------------------------------------


class SuperpowersTests(AdoptCase):
    """ADOPT-AC02: Superpowers plan tasks."""

    def test_ADOPT_AC02_tasks_in_order_with_files_and_test_steps(self) -> None:
        mod = adopt_module()
        source, warnings = mod.parse_superpowers(LOGIN_PLAN, SP_LOGIN)
        self.assertEqual(source.title, "Login")
        self.assertEqual([i.record["task"] for i in source.items], [1, 2, 3, 4])
        self.assertEqual(source.items[0].anchor, "Session store")
        self.assertEqual(
            source.items[1].record["files"],
            ["- Modify: `src/app.py:123-145`", "- Test: `tests/test_login.py`"],
        )
        self.assertEqual(
            source.items[0].record["test_steps"],
            [
                "Step 1: Write the failing test",
                "Step 2: Run test to verify it fails",
                "Run: `pytest tests/test_1.py -v`",
                'Expected: FAIL with "not defined"',
            ],
        )
        self.assertEqual(source.goal, "Users sign in.")
        self.assertEqual(self.codes(warnings), ["task_without_test_step"])
        self.assertEqual(warnings[0].line, source.items[3].line)

    def test_ADOPT_AC02_spec_path_recorded_as_source_spec(self) -> None:
        mod = adopt_module()
        source, _ = mod.parse_superpowers(LOGIN_PLAN, SP_LOGIN)
        self.assertEqual(source.source_spec, "docs/superpowers/specs/2026-12-01-login-design.md")
        wrapped = LOGIN_PLAN.replace(
            "**Spec:** `docs/superpowers/specs/2026-12-01-login-design.md`",
            "**Spec:** docs/superpowers/specs/\n2026-12-01-login-design.md",
        )
        source, _ = mod.parse_superpowers(wrapped, SP_LOGIN)
        self.assertEqual(source.source_spec, "docs/superpowers/specs/2026-12-01-login-design.md")
        source, _ = mod.parse_superpowers(plan("X", [task(1, "A")]), SP_LOGIN)
        self.assertIsNone(source.source_spec)

    def test_ADOPT_AC02_task_heading_in_code_fence_ignored(self) -> None:
        mod = adopt_module()
        text = (
            plan("X", [task(1, "Real")])
            + "~~~~\n### Task 2: Fenced\n~~~\n### Task 3: Still\n~~~~\n"
        )
        source, _ = mod.parse_superpowers(text, SP_LOGIN)
        self.assertEqual([i.anchor for i in source.items], ["Real"])

    def test_ADOPT_AC02_plan_without_tasks_warns_no_ac(self) -> None:
        root = self.project({SP_LOGIN: LOGIN_PLAN, SP_EMPTY: EMPTY_PLAN})
        payload = self.adopt_ok(root)
        self.assertEqual([r["id"] for r in payload["specs"]], [SP])
        row = self.spec_row(payload, SP)
        self.assertEqual(row["source_spec"], "docs/superpowers/specs/2026-12-01-login-design.md")
        self.assertEqual([a["id"] for a in row["acs"]], [ac_id(SP, n) for n in (1, 2, 3, 4)])
        self.assertEqual(row["acs"][1]["title"], "Task 2: Login form")
        warned = {(w["code"], w["file"]) for w in payload["warnings"]}
        self.assertIn(("plan_without_tasks", SP_EMPTY), warned)
        self.assertIn(("task_without_test_step", SP_LOGIN), warned)
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        item = mapping["specs"][0]["items"][0]
        self.assertEqual((item["task"], item["title"]), (1, "Session store"))
        code, payload = self.adopt(root, SP_EMPTY)
        self.assertEqual(code, 0)
        self.assertEqual(self.codes(payload["warnings"]), ["plan_without_tasks"])

    def test_ADOPT_AC02_id_rule_and_clash_suffix(self) -> None:
        mod = adopt_module()
        self.assertEqual(mod.spec_id_for("superpowers", "2026-12-01-login", set()), SP)
        self.assertEqual(mod.spec_id_for("superpowers", "2026-12-01-login", {SP}), "SP-LOGIN-B")
        self.assertEqual(
            mod.spec_id_for("superpowers", "2026-12-01-login", {SP, "SP-LOGIN-B"}), "SP-LOGIN-C"
        )
        # A hand-written spec with the same ID in specs_dir gets the suffix too.
        hand = (
            f"---\nid: {SP}\ntitle: Hand\nstatus: draft\nowner: me\n---\n\n"
            "# Hand\n\n## Purpose\n\nx\n\n"
            "## Acceptance criteria\n\n## Constraints and non-goals\n\n- none\n"
        )
        root = self.project({SP_LOGIN: LOGIN_PLAN, generated(SP): hand})
        payload = self.adopt_ok(root)
        self.assertEqual([r["id"] for r in payload["specs"]], ["SP-LOGIN-B"])
        self.assertEqual((root / generated(SP)).read_text(encoding="utf-8"), hand)


# --- ADOPT-AC03: stable IDs ------------------------------------------------------------


def _items(mod: ModuleType, text: str) -> list[Any]:
    """Parses a Spec Kit text into its items."""
    source, _ = mod.parse_speckit(text, SK_AUTH)
    return list(source.items)


class MatchTests(AdoptCase):
    """ADOPT-AC03: matching old and new items."""

    def test_ADOPT_AC03_gone_number_never_reused(self) -> None:
        mod = adopt_module()
        three = _items(mod, AUTH_SPEC)
        first, next_ac, _ = mod.match_items([], three, 1, SK, TODAY)
        self.assertEqual(next_ac, 4)
        # Story 2 is removed and story 3 added: AC03 is gone; the new one gets AC04.
        text = speckit_spec(
            "User Auth",
            [
                story(
                    1,
                    "Sign in with email",
                    [
                        scenario(
                            "a registered user",
                            "they enter the right password",
                            "they see the dashboard",
                        ),
                        scenario(
                            "a registered user",
                            "they enter a wrong password",
                            "they see an error",
                            2,
                        ),
                    ],
                ),
                story(3, "Halt", [scenario("an admin", "they press stop", "nothing happens")]),
            ],
        )
        items, next_ac, status = mod.match_items(
            first, _items(mod, text), next_ac, SK, "2026-12-02"
        )
        self.assertEqual(status[ac_id(SK, 3)], "gone")
        self.assertEqual(status[ac_id(SK, 4)], "added")
        self.assertEqual(next_ac, 5)
        gone = next(i for i in items if i["id"] == ac_id(SK, 3))
        self.assertEqual((gone["status"], gone["gone_on"]), ("gone", "2026-12-02"))
        # The gone one stays gone and keeps its date; its number is never reused.
        again, next_ac, status = mod.match_items(items, _items(mod, AUTH_SPEC), 5, SK, "2026-12-03")
        self.assertEqual(status[ac_id(SK, 3)], "gone")
        self.assertEqual(status[ac_id(SK, 5)], "added")
        self.assertEqual(next(i for i in again if i["id"] == ac_id(SK, 3))["gone_on"], "2026-12-02")

    def test_ADOPT_AC03_changed_by_anchor_and_by_position(self) -> None:
        mod = adopt_module()
        first, next_ac, _ = mod.match_items([], _items(mod, AUTH_SPEC), 1, SK, TODAY)
        # Same anchor (story title + Given), other Then: changed.
        text = AUTH_SPEC.replace("they see the dashboard", "they see their home page")
        # Same position, new anchor: changed.
        text = text.replace("a signed-in user", "a logged-in user")
        _, _, status = mod.match_items(first, _items(mod, text), next_ac, SK, TODAY)
        self.assertEqual(
            status,
            {ac_id(SK, 1): "changed", ac_id(SK, 2): "unchanged", ac_id(SK, 3): "changed"},
        )
        # A new scenario inserted first does not shift the later IDs.
        inserted = AUTH_SPEC.replace(
            "1. **Given** a registered user",
            scenario("a guest", "they open the app", "they see sign in")
            + "2. **Given** a registered user",
        )
        items, _, status = mod.match_items(first, _items(mod, inserted), next_ac, SK, TODAY)
        self.assertEqual(status[ac_id(SK, 4)], "added")
        self.assertEqual(status[ac_id(SK, 1)], "unchanged")
        self.assertEqual([i["id"] for i in items][:2], [ac_id(SK, 1), ac_id(SK, 2)])


class RerunTests(AdoptCase):
    """ADOPT-AC03: re-runs over a real project."""

    def test_ADOPT_AC03_edit_remove_add_delete_in_one_run(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SK_EXPORT: EXPORT_SPEC, SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        # Edit task 1, remove task 3, add task 5; edit and add scenarios; delete Export.
        new_plan = plan(
            "Login",
            [
                task(1, "Session store", files=("- Create: `src/sessions.py`",)),
                task(
                    2,
                    "Login form",
                    files=("- Modify: `src/app.py:123-145`", "- Test: `tests/test_login.py`"),
                ),
                task(4, "Docs", files=("- Modify: `README.md`",), test_step=False),
                task(5, "Audit log"),
            ],
            spec="`docs/superpowers/specs/2026-12-01-login-design.md`",
        )
        (root / SP_LOGIN).write_text(new_plan, encoding="utf-8")
        (root / SK_EXPORT).unlink()
        payload = self.adopt_ok(root)
        self.assertEqual(
            self.statuses(payload, SP),
            {
                ac_id(SP, 1): "changed",
                ac_id(SP, 2): "unchanged",
                ac_id(SP, 3): "gone",
                ac_id(SP, 4): "unchanged",
                ac_id(SP, 5): "added",
            },
        )
        row = self.spec_row(payload, SK_TS)
        self.assertEqual(row["status"], "gone")
        self.assertEqual(set(self.statuses(payload, SK_TS).values()), {"gone"})
        self.assertEqual(set(self.statuses(payload, SK).values()), {"unchanged"})
        counts = payload["counts"]
        self.assertEqual((counts["added"], counts["changed"], counts["gone"]), (1, 1, 2))
        text = (root / generated(SK_TS)).read_text(encoding="utf-8")
        self.assertIn("status: deprecated", text)
        # The deleted source comes back: new numbers, old ones stay retired.
        (root / SK_EXPORT).write_text(EXPORT_SPEC, encoding="utf-8")
        payload = self.adopt_ok(root)
        self.assertEqual(self.spec_row(payload, SK_TS)["status"], "active")
        self.assertEqual(self.statuses(payload, SK_TS)[ac_id(SK_TS, 2)], "added")

    def test_ADOPT_AC03_path_argument_for_deleted_source_marks_gone(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        (root / SP_LOGIN).unlink()
        payload = self.adopt_ok(root, SP_LOGIN)
        self.assertEqual([r["id"] for r in payload["specs"]], [SP])
        self.assertEqual(self.spec_row(payload, SP)["status"], "gone")
        code, payload = self.adopt(root, "docs/superpowers/plans/2026-12-09-never.md")
        self.assertEqual(code, 1)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn("no such file: docs/superpowers/plans/2026-12-09-never.md", payload["error"])

    def test_ADOPT_AC03_hand_edited_ids_kept(self) -> None:
        root = self.project({SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        path = root / MAPPING
        mapping = json.loads(path.read_text(encoding="utf-8"))
        entry = mapping["specs"][0]
        entry["id"] = "SP-SIGNIN"
        for n, item in enumerate(entry["items"], start=1):
            item["id"] = ac_id("SP-SIGNIN", 10 + n)
        path.write_text(json.dumps(mapping), encoding="utf-8")
        payload = self.adopt_ok(root)
        self.assertEqual([r["id"] for r in payload["specs"]], ["SP-SIGNIN"])
        self.assertEqual(
            set(self.statuses(payload, "SP-SIGNIN")),
            {ac_id("SP-SIGNIN", n) for n in (11, 12, 13, 14)},
        )
        # The generated spec moved: the old owned file is removed.
        self.assertFalse((root / generated(SP)).exists())
        self.assertTrue((root / generated("SP-SIGNIN")).is_file())
        actions = {f["path"]: f["action"] for f in payload["files"]}
        self.assertEqual(actions[generated(SP)], "removed")
        self.assertEqual(actions[generated("SP-SIGNIN")], "created")
        # A new task gets the number after the highest ever used.
        (root / SP_LOGIN).write_text(LOGIN_PLAN + task(5, "More"), encoding="utf-8")
        payload = self.adopt_ok(root)
        self.assertEqual(self.statuses(payload, "SP-SIGNIN")[ac_id("SP-SIGNIN", 15)], "added")

    def test_ADOPT_AC03_invalid_mapping_refused_nothing_written(self) -> None:
        good = self.project({SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(good)
        mapping = json.loads((good / MAPPING).read_text(encoding="utf-8"))

        def bad(fn: Any) -> str:
            data = json.loads(json.dumps(mapping))
            fn(data)
            return json.dumps(data)

        cases = {
            "not json": "{",
            "other version": bad(lambda d: d.update(schema_version=2)),
            "spec id": bad(lambda d: d["specs"][0].update(id="sp-login")),
            "ac id": bad(lambda d: d["specs"][0]["items"][0].update(id=ac_id("OTHER", 1))),
            "duplicate": bad(lambda d: d["specs"][0]["items"][1].update(id=ac_id(SP, 1))),
            "duplicate spec": bad(lambda d: d["specs"].append(d["specs"][0])),
            "not a list": bad(lambda d: d.update(specs={})),
            "item not object": bad(lambda d: d["specs"][0]["items"].append(3)),
            "no tool": bad(lambda d: d["specs"][0].update(tool="bmad")),
            "array": "[]",
        }
        for name, text in cases.items():
            with self.subTest(name):
                root = self.project({SP_LOGIN: LOGIN_PLAN, MAPPING: text})
                before = tree(root)
                code, payload = self.adopt(root)
                self.assertEqual(code, 1, payload)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertIn("mapping_invalid", payload["error"])
                self.assertEqual(tree(root), before)

    def test_ADOPT_AC03_second_run_byte_identical(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SK_EXPORT: EXPORT_SPEC, SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        first = tree(root)
        payload = self.adopt_ok(root)
        self.assertEqual(tree(root), first)  # bytes, mode and mtime: nothing touched
        self.assertEqual({f["action"] for f in payload["files"]}, {"unchanged"})
        mod = adopt_module()
        mapping = mod.load_mapping(root / MAPPING)
        self.assertEqual(mod.render_mapping(mapping), (root / MAPPING).read_text(encoding="utf-8"))


# --- ADOPT-AC04: validate and trace ------------------------------------------------------


class GeneratedSpecTests(AdoptCase):
    """ADOPT-AC04: generated specs work with validate and trace."""

    def test_ADOPT_AC04_generated_spec_passes_validate(self) -> None:
        odd = speckit_spec('Odd [beta] "x"', [story(1, "Odd", ["1. **Given** a, **When** b\n"])])
        root = self.project(
            {SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN, "specs/007-odd/spec.md": odd}
        )
        self.adopt_ok(root)
        code, data = self.validate(root)
        self.assertEqual([i for i in data["issues"] if i["severity"] == "error"], [], data)
        self.assertEqual(code, 0)
        text = (root / generated(SK)).read_text(encoding="utf-8")
        self.assertIn("generated: specone adopt", text)
        self.assertIn(f"source: {SK_AUTH}", text)
        self.assertIn(f"### {ac_id(SK, 1)}: Sign in with email (story 1, scenario 1)", text)
        self.assertIn(
            "- **Given** a registered user\n- **When** they enter the right password\n", text
        )
        sp_text = (root / generated(SP)).read_text(encoding="utf-8")
        self.assertIn("source_spec: docs/superpowers/specs/2026-12-01-login-design.md", sp_text)
        self.assertIn("code: [README.md, src/app.py, src/session.py]", sp_text)
        self.assertIn("tests: [tests/test_login.py, tests/test_session.py]", sp_text)
        self.assertIn("  - Run: `pytest tests/test_1.py -v`", sp_text)
        self.assertIn(
            "title: Odd beta x", (root / generated("SK007-ODD")).read_text(encoding="utf-8")
        )

    def test_ADOPT_AC04_plan_paths_only_safe_ones(self) -> None:
        mod = adopt_module()
        odd = plan(
            "Odd",
            [
                task(
                    1,
                    "A",
                    files=(
                        "- Create: `src/my file.py`",
                        "- Test: `../out/test_x.py`",
                        "- Test: `t/ok_test.py`",
                    ),
                )
            ],
        )
        root = self.project({SP_LOGIN: odd})
        self.adopt_ok(root)
        text = (root / generated(SP)).read_text(encoding="utf-8")
        self.assertIn("tests: [t/ok_test.py]", text)
        self.assertNotIn("code:", text)
        self.assertIn("src/my file.py", text)  # kept in the AC text
        self.assertTrue(callable(mod.render_spec))

    def test_ADOPT_AC04_require_tests_and_trace_report_adopted_acs(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC})
        self.adopt_ok(root)
        body = f"# {ac_id(SK, 1)}\ndef test_one():\n    pass  # {ac_id(SK, 2)}\n"
        (root / "tests").mkdir()
        (root / "tests" / "test_auth.py").write_text(body, encoding="utf-8")
        code, data = self.validate(root, "--require-tests", SK)
        self.assertEqual(code, 1)
        errors = [(i["code"], i["message"]) for i in data["issues"] if i["severity"] == "error"]
        self.assertEqual(errors, [("untested_ac", f"{ac_id(SK, 3)} has no test that mentions it")])
        with contextlib.chdir(root):
            code, out, _ = run_cli(["trace", "--json", SK])
        trace = json.loads(out)
        acs = {a["id"]: a for s in trace["specs"] for a in s["acs"]}
        self.assertEqual(acs[ac_id(SK, 1)]["tests"], [{"file": "tests/test_auth.py", "line": 1}])
        self.assertEqual(acs[ac_id(SK, 2)]["tests"], [{"file": "tests/test_auth.py", "line": 3}])
        self.assertEqual(acs[ac_id(SK, 3)]["tests"], [])

    def test_ADOPT_AC04_unknown_adopted_ac_is_error(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC})
        self.adopt_ok(root)
        (root / "tests").mkdir()
        (root / "tests" / "test_auth.py").write_text(f"# {ac_id(SK, 9)}\n", encoding="utf-8")
        code, data = self.validate(root, SK)
        self.assertEqual(code, 1)
        self.assertIn("unknown_ac", [i["code"] for i in data["issues"] if i["severity"] == "error"])

    def test_ADOPT_AC04_only_owned_generated_specs_rewritten(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        target = root / generated(SK)
        # Missing generated spec: recreated.
        target.unlink()
        payload = self.adopt_ok(root)
        self.assertEqual(
            {f["path"]: f["action"] for f in payload["files"]}[generated(SK)], "created"
        )
        # Edited by hand: refused, nothing written (the plan change is not applied either).
        target.write_text(target.read_text(encoding="utf-8") + "\nhand edit\n", encoding="utf-8")
        (root / SP_LOGIN).write_text(LOGIN_PLAN + task(5, "More"), encoding="utf-8")
        before = tree(root)
        code, payload = self.adopt(root)
        self.assertEqual(code, 1)
        self.assertIn(f"generated spec was edited by hand: {generated(SK)}", payload["error"])
        self.assertIn(SK_AUTH, payload["error"])
        self.assertEqual(tree(root), before)
        # Hand-written spec in the target folder of a new adopted spec: refused.
        target.unlink()
        (root / "specs/008-new/spec.md").parent.mkdir(parents=True)
        (root / "specs/008-new/spec.md").write_text(EXPORT_SPEC, encoding="utf-8")
        (root / generated("SK008-NEW")).parent.mkdir(parents=True)
        (root / generated("SK008-NEW")).write_text("mine\n", encoding="utf-8")
        before = tree(root)
        code, payload = self.adopt(root, "specs/008-new")
        self.assertEqual(code, 1)  # the file has no spec ID, so the ID does not clash
        self.assertIn(f"not written by specone adopt: {generated('SK008-NEW')}", payload["error"])
        self.assertEqual(tree(root), before)

    def test_ADOPT_AC04_not_written_by_adopt_refused(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC})
        (root / generated(SK)).parent.mkdir(parents=True)
        (root / generated(SK)).write_text("not a spec\n", encoding="utf-8")
        before = tree(root)
        code, payload = self.adopt(root)
        self.assertEqual(code, 1)
        self.assertIn(f"not written by specone adopt: {generated(SK)}", payload["error"])
        self.assertEqual(tree(root), before)

    def test_ADOPT_AC04_gone_source_deprecated_retired_acs(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SK_EXPORT: EXPORT_SPEC})
        self.adopt_ok(root)
        (root / SK_AUTH).write_text(
            AUTH_SPEC.replace(
                scenario(
                    "a registered user", "they enter a wrong password", "they see an error", 2
                ),
                "",
            ),
            encoding="utf-8",
        )
        (root / SK_EXPORT).unlink()
        self.adopt_ok(root)
        auth = (root / generated(SK)).read_text(encoding="utf-8")
        self.assertNotIn(f"### {ac_id(SK, 2)}", auth)
        self.assertIn(f"## Retired ACs\n\n- {ac_id(SK, 2)} (gone since {TODAY}):", auth)
        export = (root / generated(SK_TS)).read_text(encoding="utf-8")
        self.assertIn("status: deprecated", export)
        self.assertNotIn(f"### {ac_id(SK_TS, 1)}", export)
        self.assertIn(f"- {ac_id(SK_TS, 1)} (gone since {TODAY})", export)
        code, data = self.validate(root)
        self.assertEqual([i for i in data["issues"] if i["severity"] == "error"], [])
        self.assertEqual(code, 0)


# --- ADOPT-AC05: source files never written ----------------------------------------------


class SafetyTests(AdoptCase):
    """ADOPT-AC05: sources untouched, paths outside the root refused."""

    def sources(self) -> dict[str, str]:
        """Spec Kit and Superpowers files for a project."""
        return {
            SK_AUTH: AUTH_SPEC,
            SK_EXPORT: EXPORT_SPEC,
            SP_LOGIN: LOGIN_PLAN,
            SPECIFY: "# rules\n",
        }

    def source_tree(self, root: Path) -> dict[str, tuple[bytes, int, int]]:
        """Snapshots the files of the source tools only."""
        return {
            k: v
            for k, v in tree(root).items()
            if k.startswith(("specs/0", "specs/2", ".specify/", "docs/superpowers/"))
        }

    def test_ADOPT_AC05_source_files_untouched_with_and_without_dry_run(self) -> None:
        root = self.project(self.sources())
        before = self.source_tree(root)
        dirs_before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir())
        self.adopt_ok(root, "--dry-run")
        self.adopt_ok(root)
        self.adopt_ok(root, SP_LOGIN, "specs/003-user-auth")
        self.assertEqual(self.source_tree(root), before)
        written = sorted(set(tree(root)) - set(before) - {".specone/config.toml"})
        self.assertEqual(
            written,
            sorted([MAPPING, MAPPING + ".lock", generated(SK), generated(SK_TS), generated(SP)]),
        )
        dirs_after = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir())
        new_dirs = set(dirs_after) - set(dirs_before)
        self.assertTrue(all(d.startswith(SPECS) for d in new_dirs), new_dirs)

    def test_ADOPT_AC05_dry_run_writes_nothing_lists_changes(self) -> None:
        root = self.project(self.sources())
        before = tree(root)
        payload = self.adopt_ok(root, "--dry-run")
        self.assertTrue(payload["dry_run"])
        self.assertEqual(tree(root), before)
        self.assertFalse((root / SPECS).exists())
        actions = {f["path"]: f["action"] for f in payload["files"]}
        self.assertEqual(actions[MAPPING], "created")
        self.assertEqual(actions[generated(SK)], "created")
        mod = adopt_module()
        with mock.patch.object(mod, "today", return_value=TODAY), contextlib.chdir(root):
            code, out, _ = run_cli(["adopt", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("Dry run: nothing written."))
        with mock.patch.object(mod, "today", return_value=TODAY), contextlib.chdir(root):
            code, out, _ = run_cli(["adopt"])
        self.assertEqual(code, 0)
        self.assertIn(
            f"next: .specone/bin/specone validate --require-tests {SK}",
            out.strip().splitlines()[-1],
        )
        with mock.patch.object(mod, "today", return_value=TODAY), contextlib.chdir(root):
            code, out, _ = run_cli(["adopt", "--dry-run"])
        self.adopt_ok(root)
        (root / SP_LOGIN).write_text(LOGIN_PLAN + task(5, "More"), encoding="utf-8")
        before = tree(root)
        payload = self.adopt_ok(root, "--dry-run")
        self.assertEqual(tree(root), before)
        actions = {f["path"]: f["action"] for f in payload["files"]}
        self.assertEqual((actions[MAPPING], actions[generated(SP)]), ("updated", "updated"))
        self.assertEqual(actions[generated(SK)], "unchanged")

    def test_ADOPT_AC05_outside_root_and_escaping_symlink_exit_1(self) -> None:
        root = self.project(self.sources())
        outside = root.parent / "outside.md"
        outside.write_text(LOGIN_PLAN, encoding="utf-8")
        os.symlink(outside, root / "docs" / "superpowers" / "plans" / "2026-12-05-escape.md")
        before = tree(root)
        for arg in (str(outside), "../outside.md", "docs/superpowers/plans/2026-12-05-escape.md"):
            with self.subTest(arg):
                code, payload = self.adopt(root, arg)
                self.assertEqual(code, 1)
                self.assertEqual(check(payload, load_schema("error-1")), [])
                self.assertEqual(payload["error"], f"path outside the project root: {arg}")
                self.assertEqual(tree(root), before)
        # In discovery the escaping link is skipped with a warning, never read.
        payload = self.adopt_ok(root, "--dry-run")
        self.assertIn(
            ("source_unreadable", "docs/superpowers/plans/2026-12-05-escape.md"),
            {(w["code"], w["file"]) for w in payload["warnings"]},
        )

    def test_ADOPT_AC05_unrecognised_format_names_file_and_formats(self) -> None:
        root = self.project(
            {"notes/todo.md": "# Notes\n\njust text\n", "notes/bin.md": b"\xff\xfe"}
        )
        code, payload = self.adopt(root, "notes/todo.md")
        self.assertEqual(code, 1)
        self.assertIn("notes/todo.md: no recognised format; supported: Spec Kit", payload["error"])
        self.assertIn("Superpowers plan", payload["error"])
        code, payload = self.adopt(root, "notes/bin.md")
        self.assertEqual(code, 1)
        self.assertIn("cannot read notes/bin.md", payload["error"])
        code, payload = self.adopt(root, "notes")
        self.assertEqual(code, 1)
        self.assertIn("no such file: notes/spec.md", payload["error"])
        self.assertFalse((root / MAPPING).exists())

    def test_ADOPT_AC05_specify_path_and_specs_dir_clash_refused(self) -> None:
        root = self.project(self.sources())
        code, payload = self.adopt(root, SPECIFY)
        self.assertEqual(code, 1)
        self.assertIn("Spec Kit's own templates are not features", payload["error"])
        for specs_dir, tool in (
            ("specs", "Spec Kit"),
            (".", "Spec Kit"),
            (".specify/x", "Spec Kit"),
            ("docs/superpowers/out", "Superpowers"),
            ("specs/003-user-auth/gen", "Spec Kit"),
        ):
            with self.subTest(specs_dir):
                root = self.project(self.sources(), config=f'specs_dir = "{specs_dir}"\n')
                before = tree(root)
                code, payload = self.adopt(root)
                self.assertEqual(code, 1)
                self.assertIn(
                    f"specs_dir `{specs_dir}` mixes generated specs with {tool} files",
                    payload["error"],
                )
                self.assertIn("set specs_dir to `specs/features`", payload["error"])
                self.assertEqual(tree(root), before)

    def test_ADOPT_AC05_write_guard_never_opens_source_paths(self) -> None:
        mod = adopt_module()
        for rel in ("specs/003-user-auth/spec.md", ".specify/x", "docs/superpowers/plans/a.md"):
            with self.assertRaises(AssertionError):
                mod.check_write_target(rel, SPECS)
        mod.check_write_target(MAPPING, SPECS)
        mod.check_write_target(generated(SK), SPECS)
        with self.assertRaises(AssertionError):
            mod.check_write_target("src/app.py", SPECS)

    def test_ADOPT_AC05_crafted_generated_path_never_deletes(self) -> None:
        # ADOPT-AC05: a committed mapping whose `generated` leaves specs_dir
        # (`..`, absolute) is refused as mapping_invalid; nothing is deleted.
        root = self.project(self.sources())
        self.adopt_ok(root)
        outside = root.parent / "outside" / "x"
        outside.mkdir(parents=True)
        (outside / "spec.md").write_text("victim\n", encoding="utf-8")
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        victims = {
            "specs/features/../003-user-auth/spec.md": (root / SK_AUTH).read_bytes(),
            "specs/features/../../outside/x/spec.md": b"victim\n",
            str(outside / "spec.md"): b"victim\n",
            "specs/features/sk003-user-auth/../other/spec.md": b"victim\n",
        }
        for rel, body in victims.items():
            with self.subTest(rel):
                data = json.loads(json.dumps(mapping))
                entry = next(e for e in data["specs"] if e["id"] == SK)
                entry["generated"] = rel
                entry["generated_sha256"] = hashlib.sha256(body).hexdigest()
                (root / MAPPING).write_text(json.dumps(data), encoding="utf-8")
                before = tree(root)
                code, payload = self.adopt(root)
                self.assertEqual(code, 1, payload)
                self.assertIn("mapping_invalid", payload["error"])
                self.assertEqual(tree(root), before)
                self.assertTrue((root / SK_AUTH).is_file())
                self.assertTrue((outside / "spec.md").is_file())
        mod = adopt_module()
        for rel in (
            "specs/features/../003-user-auth/spec.md",
            "/etc/spec.md",
            "specs/features/./x/spec.md",
        ):
            with self.subTest(guard=rel), self.assertRaises(AssertionError):
                mod.check_write_target(rel, SPECS)

    def test_ADOPT_AC05_removal_only_inside_specs_dir(self) -> None:
        # ADOPT-AC05: an old generated path outside specs_dir is never removed.
        root = self.project({SP_LOGIN: LOGIN_PLAN, "docs/sp-login/spec.md": "keep\n"})
        self.adopt_ok(root)
        data = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        data["specs"][0]["generated"] = "docs/sp-login/spec.md"
        data["specs"][0]["generated_sha256"] = hashlib.sha256(b"keep\n").hexdigest()
        (root / MAPPING).write_text(json.dumps(data), encoding="utf-8")
        (root / generated(SP)).unlink()
        payload = self.adopt_ok(root)
        self.assertEqual((root / "docs/sp-login/spec.md").read_text(encoding="utf-8"), "keep\n")
        self.assertNotIn("removed", {f["action"] for f in payload["files"]})

    def test_ADOPT_AC05_crafted_source_outside_root_refused(self) -> None:
        # ADOPT-AC05: a mapping `source` that is absolute or climbs out of the
        # root is mapping_invalid; its content never lands in a generated spec.
        root = self.project({SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        outside = root.parent / "secret-plan.md"
        outside.write_text(LOGIN_PLAN.replace("Login", "Secret"), encoding="utf-8")
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        for source in (str(outside), "../secret-plan.md", "docs/../../secret-plan.md"):
            with self.subTest(source):
                data = json.loads(json.dumps(mapping))
                data["specs"][0]["source"] = source
                (root / MAPPING).write_text(json.dumps(data), encoding="utf-8")
                before = tree(root)
                code, payload = self.adopt(root)
                self.assertEqual(code, 1, payload)
                self.assertIn("mapping_invalid", payload["error"])
                self.assertEqual(tree(root), before)
        # A source that is a link escaping the root is never read either.
        mod = adopt_module()
        os.symlink(outside, root / "docs" / "superpowers" / "plans" / "linked.md")
        with self.assertRaises(OSError):
            mod._read_source(root, "docs/superpowers/plans/linked.md")

    def test_ADOPT_AC05_usage_error_exit_2(self) -> None:
        root = self.project({})
        with contextlib.chdir(root):
            code, _, err = run_cli(["adopt", "--bogus"])
        self.assertEqual(code, 2, err)


class ApiTests(AdoptCase):
    """ADOPT-AC01, ADOPT-AC03: the function the host integrations call."""

    def test_ADOPT_AC01_adopt_function_returns_payload_data(self) -> None:
        mod = adopt_module()
        root = self.project({SP_LOGIN: LOGIN_PLAN})
        from specone.project import load_project

        project = load_project(str(root))
        data = mod.adopt(project, [SP_LOGIN], cwd=root, day=TODAY)
        self.assertEqual(data["specs"][0]["id"], SP)
        payload = {"schema": "specone.adopt/1", "ok": True, **data}
        self.assertEqual(check(payload, load_schema("adopt-1")), [])
        digest = hashlib.sha256((root / generated(SP)).read_bytes()).hexdigest()
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        self.assertEqual(mapping["specs"][0]["generated_sha256"], digest)


# --- ADOPT-AC06: app of an adopted spec, ADOPT-AC07: --check ---------------------------

ONE_APP = '[[apps]]\nname = "api"\npath = "."\ntest = "python3 -m unittest"\n'
TWO_APPS = ONE_APP + '\n[[apps]]\nname = "web"\npath = "."\ntest = "npm test"\n'


class AppTests(AdoptCase):
    """ADOPT-AC06: the app of an adopted spec (Phase 1 checkpoint Q2, bug 1)."""

    def front(self, root: Path, spec_id: str) -> str:
        """Returns the front matter block of a generated spec."""
        text = (root / generated(spec_id)).read_text(encoding="utf-8")
        return text.split("---\n")[1]

    def mapped_app(self, root: Path, spec_id: str) -> object:
        """Returns the app recorded in the mapping entry of a spec."""
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        return next(e for e in mapping["specs"] if e["id"] == spec_id).get("app")

    def test_ADOPT_AC06_one_app_set_without_asking(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC}, ONE_APP)
        payload = self.adopt_ok(root)
        self.assertIn("app: api\n", self.front(root, SK))
        self.assertEqual(self.mapped_app(root, SK), "api")
        self.assertEqual(self.spec_row(payload, SK)["app"], "api")

    def test_ADOPT_AC06_no_app_configured_no_app_field(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC})
        payload = self.adopt_ok(root)
        self.assertNotIn("app:", self.front(root, SK))
        self.assertIsNone(self.spec_row(payload, SK)["app"])

    def test_ADOPT_AC06_two_apps_without_app_refused_nothing_written(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC}, TWO_APPS)
        before = tree(root)
        code, payload = self.adopt(root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        for needle in ("api", "web", "--app", SK):
            with self.subTest(needle=needle):
                self.assertIn(needle, payload["error"])
        self.assertEqual(tree(root), before)

    def test_ADOPT_AC06_two_apps_with_app_recorded_and_kept(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN}, TWO_APPS)
        self.adopt_ok(root, SK_AUTH, "--app", "web")
        self.assertIn("app: web\n", self.front(root, SK))
        self.assertEqual(self.mapped_app(root, SK), "web")
        # A later run without --app keeps the recorded app; a new source still needs one.
        code, payload = self.adopt(root)
        self.assertEqual(code, 1, payload)
        self.assertIn(SP, payload["error"])
        self.adopt_ok(root, SP_LOGIN, "--app", "api")
        again = self.adopt_ok(root)
        self.assertEqual(self.spec_row(again, SK)["app"], "web")
        self.assertEqual(self.spec_row(again, SP)["app"], "api")
        self.assertIn("app: web\n", self.front(root, SK))

    def test_ADOPT_AC06_app_without_paths_keeps_recorded_apps(self) -> None:
        # Review 1.7 finding 3: `--app api` with no paths must not move SK003 to api.
        root = self.project({SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN}, TWO_APPS)
        self.adopt_ok(root, SK_AUTH, "--app", "web")
        self.adopt_ok(root, SP_LOGIN, "--app", "api")
        payload = self.adopt_ok(root, "--app", "api")
        self.assertEqual(self.mapped_app(root, SK), "web")
        self.assertEqual(self.spec_row(payload, SK)["app"], "web")
        self.assertIn("app: web\n", self.front(root, SK))
        # Naming the source changes its app.
        self.adopt_ok(root, SK_AUTH, "--app", "api")
        self.assertEqual(self.mapped_app(root, SK), "api")

    def test_ADOPT_AC06_example_names_each_source_quoted(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN}, TWO_APPS)
        code, payload = self.adopt(root)
        self.assertEqual(code, 1, payload)
        error = payload["error"]
        self.assertIn(f"specone adopt {shlex.quote(SK_AUTH)} --app <name>", error)
        self.assertIn(f"specone adopt {shlex.quote(SP_LOGIN)} --app <name>", error)
        self.assertNotIn("specone adopt --app", error)

    def test_ADOPT_AC06_unknown_app_lists_known_apps(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC}, TWO_APPS)
        before = tree(root)
        code, payload = self.adopt(root, "--app", "mobile")
        self.assertEqual(code, 1, payload)
        self.assertIn("mobile", payload["error"])
        self.assertIn("api, web", payload["error"])
        self.assertEqual(tree(root), before)

    def test_ADOPT_AC06_testrun_finds_the_app_test_command(self) -> None:
        # Bug 1 repro: an adopted spec in a two-app project gets the app's test command.
        config = (
            '[[apps]]\nname = "api"\npath = "."\ntest = "python3 -c \'raise SystemExit(1)\'"\n'
            '\n[[apps]]\nname = "web"\npath = "."\ntest = "npm test"\n'
        )
        root = self.project({SK_AUTH: AUTH_SPEC}, config)
        self.adopt_ok(root, "--app", "api")
        with contextlib.chdir(root):
            code, out, err = run_cli(["testrun", SK, "--phase", "red", "--json"])
        self.assertEqual(code, 0, err)
        self.assertIn("raise SystemExit(1)", json.loads(out)["run"]["command"])

    def test_ADOPT_AC06_invalid_app_in_mapping_refused(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC}, ONE_APP)
        self.adopt_ok(root)
        mapping = json.loads((root / MAPPING).read_text(encoding="utf-8"))
        mapping["specs"][0]["app"] = "bad\napp: x"
        (root / MAPPING).write_text(json.dumps(mapping), encoding="utf-8")
        code, payload = self.adopt(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("mapping_invalid", payload["error"])


class CheckTests(AdoptCase):
    """ADOPT-AC07: `specone adopt --check` fails when adopt would change something."""

    def test_ADOPT_AC07_check_clean_exit_0(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        before = tree(root)
        payload = self.adopt_ok(root, "--check")
        self.assertTrue(payload["check"])
        self.assertTrue(all(f["action"] == "unchanged" for f in payload["files"]))
        self.assertEqual(tree(root), before)

    def test_ADOPT_AC07_stale_adoption_exit_1_lists_changes(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC, SP_LOGIN: LOGIN_PLAN})
        self.adopt_ok(root)
        (root / SP_LOGIN).write_text(LOGIN_PLAN + task(5, "More"), encoding="utf-8")
        before = tree(root)
        code, payload = self.adopt(root, "--check")
        self.assertEqual(code, 1, payload)
        self.assertFalse(payload["ok"])
        self.assertEqual(check(payload, load_schema("adopt-1")), [])
        self.assertEqual(tree(root), before)
        actions = {f["path"]: f["action"] for f in payload["files"]}
        self.assertEqual(actions[generated(SP)], "updated")
        mod = adopt_module()
        with mock.patch.object(mod, "today", return_value=TODAY), contextlib.chdir(root):
            code, out, _ = run_cli(["adopt", "--check"])
        self.assertEqual(code, 1)
        self.assertIn("Check: adopt would change", out)
        self.assertIn(f"updated  {generated(SP)}", out)
        # --dry-run still exits 0 (AC05).
        payload = self.adopt_ok(root, "--dry-run")
        self.assertTrue(payload["dry_run"])

    def test_ADOPT_AC07_never_adopted_source_fails_check(self) -> None:
        root = self.project({SK_AUTH: AUTH_SPEC})
        code, payload = self.adopt(root, "--check")
        self.assertEqual(code, 1, payload)
        self.assertFalse((root / MAPPING).exists())


class RunStepTests(AdoptCase):
    """ADOPT-AC02: a plan step with a `Run:` line counts as a test step."""

    def test_ADOPT_AC02_step_with_run_line_is_a_test_step(self) -> None:
        mod = adopt_module()
        text = plan(
            "Login",
            [
                "### Task 1: Build\n\n**Files:**\n- Create: `src/a.py`\n\n"
                "- [ ] **Step 1: Check the build**\n\nRun: `make build`\n"
                "Expected: exit 0\n\n- [ ] **Step 2: Commit**\n\n"
            ],
        )
        source, warnings = mod.parse_superpowers(text, SP_LOGIN)
        self.assertEqual(
            source.items[0].record["test_steps"],
            ["Step 1: Check the build", "Run: `make build`", "Expected: exit 0"],
        )
        self.assertEqual(self.codes(warnings), [])


if __name__ == "__main__":
    unittest.main()
