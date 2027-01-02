"""Tests for `specone new`, `lane`, `testrun`, the workflow guards and `status`.

Spec: CLI-WORKFLOW.

`specone.workflow` and `specone.status` are imported inside the tests, so a
missing module fails only the tests that need it. Tests run through
`specone.cli.main`, which imports every command module, so fixtures satisfy the
guards of other modules: a `design.md` covering every AC (plan guard),
`green_runs` (red/green guard) and no `approval` unless it is under test.

AC IDs of fixture specs are built from parts (`flow_support.ac_ids`) so that
tracing this repository does not count them as mentions of real ACs.
"""

from __future__ import annotations

import base64
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from specone.secrets import mask_local_paths
from specone.spec import parse_spec
from tests.flow_support import (
    ac_ids,
    design_md,
    green_runs,
    json_out,
    read_state,
    spec_md,
    spec_rel,
    state_file,
    status_rows,
    write_state,
)
from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, PY, make_project, run_cli

SPEC = "DEMO"
AC1, AC2, AC3 = ac_ids(SPEC, 3)
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
REPO = Path(__file__).resolve().parents[3]
ORDER = (
    "draft",
    "spec_review",
    "approved",
    "planned",
    "implementing",
    "reviewing",
    "verifying",
    "done",
)


def entry(frm: str | None, to: str, *, at: str = "2026-12-01T09:00:00Z") -> dict[str, Any]:
    """Builds one history entry.

    Args:
        frm: The state before (None for the entry `specone new` writes).
        to: The state after.
        at: The time of the move.

    Returns:
        A history entry as in the state file contract.
    """
    return {
        "from": frm,
        "to": to,
        "at": at,
        "by": "specone",
        "note": "",
        "rework": False,
        "forced": False,
    }


def path_to(state: str) -> list[dict[str, Any]]:
    """Builds a full-lane history from creation up to a state.

    Args:
        state: The last state of the forward path.

    Returns:
        The history entries.
    """
    entries = [entry(None, "draft")]
    for frm, to in itertools.pairwise(ORDER):
        if frm == state:
            break
        entries.append(entry(frm, to))
    return entries


def run(phase: str, *, matched: bool, move_index: int) -> dict[str, Any]:
    """Builds one test run record.

    Args:
        phase: `red`, `green` or `verify`.
        matched: Whether the result matched the phase.
        move_index: `len(history)` when the run started.

    Returns:
        A run dict as in the state file contract.
    """
    failing = (phase == "red") == matched
    return {
        "phase": phase,
        "command": "python -m unittest",
        "cwd": ".",
        "exit_code": 1 if failing else 0,
        "timed_out": False,
        "matched": matched,
        "commit": None,
        "dirty": None,
        "duration_s": 0.5,
        "started_at": "2026-12-01T10:00:00Z",
        "output_tail": "",
        "move_index": move_index,
    }


def py_cmd(code: str) -> str:
    """Builds a shell command that runs Python code with this interpreter.

    Args:
        code: Python source without double quotes.

    Returns:
        The command line.
    """
    return f'{PY} -c "{code}"'


class WorkflowCase(unittest.TestCase):
    """Base class: temporary projects and CLI helpers."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def project(
        self,
        *,
        spec: str | None = None,
        design: bool = True,
        config: str = "",
        extra: Mapping[str, str] | None = None,
    ) -> Path:
        """Writes a temporary project with the spec `DEMO`.

        Args:
            spec: The `spec.md` text; a valid two-AC spec by default.
            design: Whether a `design.md` covering every AC of a two-AC spec is added.
            config: The `.specone/config.toml` text.
            extra: More files to write.

        Returns:
            The project root.
        """
        files: dict[str, str | bytes] = {
            spec_rel(SPEC): spec if spec is not None else spec_md(SPEC),
            ".specone/config.toml": config,
        }
        if design:
            files[spec_rel(SPEC, "design.md")] = design_md(SPEC, [AC1, AC2])
        files.update(extra or {})
        return make_project(self.tmp(), files)

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--root` and JSON output.

        Args:
            root: The project root.
            *args: The command and its arguments.

        Returns:
            The exit code and the payload.
        """
        return json_out([*args, "--root", str(root)])

    def assert_schema(self, payload: Mapping[str, Any], name: str) -> None:
        """Checks a payload against a schema in docs/schemas.

        Args:
            payload: The JSON payload.
            name: The schema name, for example `lane-1`.
        """
        self.assertEqual(check(dict(payload), load_schema(name)), [], payload)

    def codes(self, refusals: Iterable[dict[str, Any]]) -> list[str]:
        """Returns the refusal codes of a payload.

        Args:
            refusals: The `refusals` list of a payload.

        Returns:
            The codes, in order.
        """
        return [r["code"] for r in refusals]

    def files_under(self, root: Path) -> set[str]:
        """Lists every file under a folder.

        Args:
            root: The folder.

        Returns:
            POSIX paths relative to `root`.
        """
        return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


# --- CLI-WORKFLOW-AC01: create a spec ---------------------------------------


class NewAC01Test(WorkflowCase):
    """CLI-WORKFLOW-AC01: `specone new` creates a spec and its state."""

    def test_CLI_WORKFLOW_AC01_new_writes_spec_and_state(self) -> None:
        # CLI-WORKFLOW-AC01: spec.md from the template, state draft / full.
        root = make_project(self.tmp(), {})
        code, payload = self.cli(root, "new", "LOGIN", "--title", "Sign in", "--owner", "anna")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "new-1")
        self.assertEqual(payload["schema"], "specone.new/1")
        self.assertEqual(payload["id"], "LOGIN")
        self.assertEqual(payload["file"], "specs/features/login/spec.md")
        self.assertEqual(payload["state_file"], "specs/features/login/state.json")
        self.assertEqual((payload["state"], payload["lane"]), ("draft", "full"))
        path = root / "specs/features/login/spec.md"
        self.assertTrue(path.is_file())
        text = path.read_text(encoding="utf-8")
        self.assertNotIn("{{", text)
        spec = parse_spec(text, path, root)
        self.assertEqual(spec.id, "LOGIN")
        self.assertIn("title: Sign in", text)
        self.assertIn("owner: anna", text)
        self.assertIn("# Sign in", text)
        new_id = "LOGIN"  # built at runtime so trace does not read an unknown AC here
        self.assertIn(f"### {new_id}-AC01:", text)
        saved = read_state(root, "LOGIN")
        self.assertEqual(saved["schema_version"], 1)
        self.assertEqual(saved["id"], "LOGIN")
        self.assertEqual((saved["state"], saved["lane"]), ("draft", "full"))
        self.assertEqual(len(saved["history"]), 1)
        self.assertIsNone(saved["history"][0]["from"])
        self.assertEqual(saved["history"][0]["to"], "draft")
        self.assertRegex(saved["history"][0]["at"], ISO_Z)

    def test_CLI_WORKFLOW_AC01_new_at_the_same_time_is_refused(self) -> None:
        # CLI-WORKFLOW-AC01: a folder another `specone new` made after the check
        # gives the usual refusal, and its files stay.
        root = make_project(self.tmp(), {})
        folder = root / "specs" / "features" / "login"

        def other_new(_root: Path) -> str:
            folder.mkdir(parents=True)
            (folder / "spec.md").write_text("other\n", encoding="utf-8")
            return "anna"

        with mock.patch("specone.workflow._user", side_effect=other_new):
            code, payload = self.cli(root, "new", "LOGIN", "--title", "Sign in")
        self.assertEqual(code, 1, payload)
        self.assertIn("spec LOGIN already exists", payload["error"])
        self.assertEqual((folder / "spec.md").read_text(encoding="utf-8"), "other\n")

    def test_CLI_WORKFLOW_AC01_dotted_id_uses_root_in_ac_heading(self) -> None:
        # CLI-WORKFLOW-AC01 (consistency recheck round 3, D0010): an AC ID uses the
        # spec ID without its `.<n>` suffix, so the template AC validates.
        root = self.project()
        code, payload = self.cli(root, "new", "LOGIN.2", "--title", "Sign in")
        self.assertEqual(code, 0, payload)
        text = (root / "specs" / "features" / "login.2" / "spec.md").read_text(encoding="utf-8")
        root_id = "LOGIN"
        self.assertIn(f"### {root_id}-AC01:", text)
        self.assertNotIn("LOGIN.2-AC01", text)
        code, payload = self.cli(root, "validate", "LOGIN.2")
        self.assertNotIn("ac_heading", [i["code"] for i in payload["issues"]], payload)

    def test_CLI_WORKFLOW_AC01_new_spec_has_only_placeholder_errors(self) -> None:
        # CLI-WORKFLOW-AC01: the created spec is well formed; only its template
        # text (`<short title>`, `...` lines) is reported, so it cannot be approved
        # unfilled (E2E 2026-12-01).
        root = make_project(self.tmp(), {})
        code, payload = self.cli(root, "new", "LOGIN", "--title", "Sign in")
        self.assertEqual(code, 0, payload)
        code, report = self.cli(root, "validate", "LOGIN")
        errors = {i["code"] for i in report["issues"] if i["severity"] == "error"}
        self.assertEqual(errors, {"placeholder_text"}, report)
        self.assertEqual(code, 1, report)
        spec = root / "specs/features/login/spec.md"
        text = spec.read_text(encoding="utf-8")
        text = text.replace("<short title>", "Sign in works")
        text = text.replace(
            "- When ..., the system shall ...", "- When asked, the system shall sign in."
        )
        for word in ("Given", "When", "Then"):
            text = text.replace(f"- **{word}** ...", f"- **{word}** a real step")
        spec.write_text(text, encoding="utf-8")
        code, report = self.cli(root, "validate", "LOGIN")
        self.assertEqual(report["counts"]["errors"], 0, report)
        self.assertEqual(code, 0, report)

    def test_CLI_WORKFLOW_AC01_app_option_fills_app_field(self) -> None:
        # CLI-WORKFLOW-AC01: --app goes into the template's app field.
        # E2E-FIXES-AC07: --app must be a configured app.
        config = '[[apps]]\nname = "web"\npath = "."\n'
        root = make_project(self.tmp(), {".specone/config.toml": config})
        code, payload = self.cli(root, "new", "LOGIN", "--title", "Sign in", "--app", "web")
        self.assertEqual(code, 0, payload)
        text = (root / "specs/features/login/spec.md").read_text(encoding="utf-8")
        self.assertIn("app: web", text)

    def test_CLI_WORKFLOW_AC01_bad_or_existing_id_writes_nothing(self) -> None:
        # CLI-WORKFLOW-AC01: IDs that break D0010 are refused and nothing is written.
        for bad in ("login", "A", "1ABC", "LOG IN", "X" * 41):
            with self.subTest(spec_id=bad):
                root = make_project(self.tmp(), {})
                before = self.files_under(root)
                code, payload = self.cli(root, "new", bad, "--title", "Sign in")
                self.assertEqual(code, 1, payload)
                self.assertFalse(payload["ok"])
                self.assertEqual(self.files_under(root), before)

    def test_CLI_WORKFLOW_AC01_existing_spec_id_is_refused(self) -> None:
        # CLI-WORKFLOW-AC01: an ID that already exists is refused; files unchanged.
        root = self.project()
        spec_file = root / spec_rel(SPEC)
        before = spec_file.read_bytes()
        files = self.files_under(root)
        code, payload = self.cli(root, "new", SPEC, "--title", "Again")
        self.assertEqual(code, 1, payload)
        self.assertIn(f"specone next {SPEC}", payload["error"])
        self.assertIn("choose another ID", payload["error"])
        self.assertEqual(spec_file.read_bytes(), before)
        self.assertEqual(self.files_under(root), files)
        self.assertFalse(state_file(root, SPEC).exists())

    def test_CLI_WORKFLOW_AC01_id_used_in_other_folder_is_refused(self) -> None:
        # CLI-WORKFLOW-AC01: a loaded spec with that ID in another folder counts as existing.
        root = make_project(self.tmp(), {"specs/features/elsewhere/spec.md": spec_md(SPEC)})
        files = self.files_under(root)
        code, payload = self.cli(root, "new", SPEC, "--title", "Again")
        self.assertEqual(code, 1, payload)
        self.assertEqual(self.files_under(root), files)

    def test_CLI_WORKFLOW_AC01_existing_state_file_is_refused(self) -> None:
        # CLI-WORKFLOW-AC01: a leftover state file for the ID counts as existing
        # (D0045: it sits in the spec's folder, so no spec.md is written there).
        root = make_project(self.tmp(), {})
        write_state(root, "GHOST")
        files = self.files_under(root)
        code, payload = self.cli(root, "new", "GHOST", "--title", "Ghost")
        self.assertEqual(code, 1, payload)
        self.assertEqual(self.files_under(root), files)
        self.assertFalse((root / "specs/features/ghost/spec.md").exists())

    def test_CLI_WORKFLOW_AC01_template_is_the_one_source(self) -> None:
        # CLI-WORKFLOW-AC01: the embedded template is the one spec template (D0060).
        from specone.workflow import SPEC_TEMPLATE

        for heading in ("## Acceptance criteria", "## Open questions", "## History"):
            self.assertIn(heading, SPEC_TEMPLATE)
        self.assertFalse((REPO / "plugin" / "templates" / "feature-spec.md").exists())


# --- CLI-WORKFLOW-AC02: choose the lane --------------------------------------


class LaneAC02Test(WorkflowCase):
    """CLI-WORKFLOW-AC02: `specone lane quick|full`."""

    def approval_with_changed(self, root: Path, changed: Iterable[str]) -> dict[str, Any]:
        """Builds an approval whose per-AC hashes differ for some ACs.

        Args:
            root: The project root (DEMO's spec.md is read from it).
            changed: AC IDs whose stored hash is made wrong.

        Returns:
            The approval object.
        """
        from specone.approve import ac_hashes, spec_hash

        path = root / spec_rel(SPEC)
        spec = parse_spec(path.read_text(encoding="utf-8"), path, root)
        hashes = ac_hashes(spec)
        for ac in changed:
            hashes[ac] = "0" * 64
        return {
            "by": "anna",
            "at": "2026-12-01T09:00:00Z",
            "hash": spec_hash(spec),
            "ac_hashes": hashes,
        }

    def test_CLI_WORKFLOW_AC02_quick_limits_named(self) -> None:
        # CLI-WORKFLOW-AC02: 3 changed ACs (never approved) and 2 apps exceed both limits.
        root = self.project(spec=spec_md(SPEC, acs=3, app="[api, web]"), design=False)
        path = write_state(root, SPEC, state="draft", history=path_to("draft"))
        before = path.read_bytes()
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 1, payload)
        self.assert_schema(payload, "lane-1")
        self.assertEqual(payload["schema"], "specone.lane/1")
        exceeded = {e["limit"]: e for e in payload["exceeded"]}
        self.assertEqual(set(exceeded), {"quick.max_acs", "quick.max_apps"})
        self.assertEqual(
            (exceeded["quick.max_acs"]["max"], exceeded["quick.max_acs"]["actual"]), (2, 3)
        )
        self.assertEqual(
            (exceeded["quick.max_apps"]["max"], exceeded["quick.max_apps"]["actual"]), (1, 2)
        )
        self.assertEqual(sorted(payload["changed_acs"]), [AC1, AC2, AC3])
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_WORKFLOW_AC02_quick_only_acs_limit_named(self) -> None:
        # CLI-WORKFLOW-AC02: only the exceeded limit is named.
        root = self.project(spec=spec_md(SPEC, acs=3, app="api"), design=False)
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 1, payload)
        self.assertEqual([e["limit"] for e in payload["exceeded"]], ["quick.max_acs"])
        self.assertFalse(state_file(root, SPEC).exists())

    def test_CLI_WORKFLOW_AC02_estimated_files_checked_against_max_files(self) -> None:
        # CLI-WORKFLOW-AC02 (step-1-7 item 11): --estimated-files above
        # quick.max_files exits 1 and names max_files; the lane is not set.
        root = self.project(spec=spec_md(SPEC, acs=1, app="api"), design=False)
        write_state(root, SPEC, history=path_to("draft"))
        code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "4")
        self.assertEqual(code, 1, payload)
        self.assert_schema(payload, "lane-1")
        self.assertEqual(payload["exceeded"], [{"limit": "quick.max_files", "max": 3, "actual": 4}])
        self.assertNotEqual(read_state(root, SPEC)["lane"], "quick")
        code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "3")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["lane"], "quick")

    def test_CLI_WORKFLOW_AC02_quick_limits_come_from_config(self) -> None:
        # CLI-WORKFLOW-AC02: [quick] max_acs from the config raises the limit.
        root = self.project(
            spec=spec_md(SPEC, acs=3), design=False, config="[quick]\nmax_acs = 3\n"
        )
        write_state(root, SPEC, history=path_to("draft"))
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["exceeded"], [])
        self.assertEqual(read_state(root, SPEC)["lane"], "quick")

    def test_CLI_WORKFLOW_AC02_quick_counts_changed_acs_only(self) -> None:
        # CLI-WORKFLOW-AC02: only ACs changed since the approval (per-AC hashes) count.
        root = self.project(spec=spec_md(SPEC, acs=3), design=False)
        approval = self.approval_with_changed(root, [AC2])
        write_state(root, SPEC, state="approved", history=path_to("approved"), approval=approval)
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "lane-1")
        self.assertEqual(payload["changed_acs"], [AC2])
        self.assertEqual(payload["exceeded"], [])
        self.assertEqual((payload["lane"], payload["previous_lane"]), ("quick", "full"))
        self.assertIsNone(payload["moved_to"])
        saved = read_state(root, SPEC)
        self.assertEqual(saved["lane"], "quick")
        self.assertEqual(saved["state"], "approved")
        self.assertEqual(saved["approval"], approval)
        # CLI-WORKFLOW-AC02 (D0051 A9): the lane change is recorded in the history.
        self.assertEqual(len(saved["history"]), len(path_to("approved")) + 1)
        last = saved["history"][-1]
        self.assertEqual(
            (last["from"], last["to"], last["note"]), ("approved", "approved", "lane quick")
        )

    def test_CLI_WORKFLOW_AC02_quick_refused_from_implementing(self) -> None:
        # CLI-WORKFLOW-AC02: quick is only for a spec before implementing.
        for state in ("implementing", "reviewing", "verifying", "done"):
            with self.subTest(state=state):
                root = self.project(spec=spec_md(SPEC, acs=1), design=False)
                path = write_state(root, SPEC, state=state, history=path_to(state))
                before = path.read_bytes()
                code, payload = self.cli(root, "lane", SPEC, "quick")
                self.assertEqual(code, 1, payload)
                self.assertIn("lane_too_late", self.codes(payload["refusals"]))
                self.assertEqual(path.read_bytes(), before)

    def test_CLI_WORKFLOW_AC02_quick_refused_when_the_state_moves_meanwhile(self) -> None:
        # CLI-WORKFLOW-AC02: the state is checked again under the state lock.
        from specone import state

        root = self.project(spec=spec_md(SPEC, acs=1), design=False)
        write_state(root, SPEC, state="approved", history=path_to("approved"))
        real = state.update_state

        def racing(*args: Any) -> Any:
            write_state(root, SPEC, state="implementing", history=path_to("implementing"))
            return real(*args)

        with mock.patch("specone.workflow.update_state", racing):
            code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 1, payload)
        self.assert_schema(payload, "lane-1")
        self.assertEqual([r["code"] for r in payload["refusals"]], ["lane_too_late"])
        self.assertEqual((payload["lane"], payload["state"]), ("full", "implementing"))
        self.assertEqual(read_state(root, SPEC)["lane"], "full")

    def test_CLI_WORKFLOW_AC02_full_reports_a_refused_move(self) -> None:
        # CLI-WORKFLOW-AC02: a state that moved on meanwhile is not reported as moved back.
        from specone import state

        root = self.project(spec=spec_md(SPEC, acs=1), design=False)
        write_state(root, SPEC, state="implementing", lane="quick", history=path_to("implementing"))
        real = state.apply_move

        def racing(*args: Any, **kwargs: Any) -> Any:
            write_state(root, SPEC, state="cancelled", lane="quick", history=path_to("approved"))
            return real(*args, **kwargs)

        with mock.patch("specone.workflow.apply_move", racing):
            code, payload = self.cli(root, "lane", SPEC, "full")
        self.assertEqual(code, 1, payload)
        self.assert_schema(payload, "lane-1")
        self.assertEqual([r["code"] for r in payload["refusals"]], ["not_allowed"])
        self.assertEqual((payload["lane"], payload["moved_to"]), ("quick", None))
        self.assertEqual(payload["state"], "cancelled")

    def test_CLI_WORKFLOW_AC02_full_switch_moves_back_to_approved(self) -> None:
        # CLI-WORKFLOW-AC02: full from quick implementing/verifying -> approved, rework.
        for state in ("implementing", "verifying"):
            with self.subTest(state=state):
                root = self.project(design=False)
                approval = self.approval_with_changed(root, [])
                history = [*path_to("approved"), entry("approved", "implementing")]
                if state == "verifying":
                    history.append(entry("implementing", "verifying"))
                write_state(
                    root,
                    SPEC,
                    state=state,
                    lane="quick",
                    history=history,
                    approval=approval,
                    runs=green_runs(len(history) - 1),
                )
                code, payload = self.cli(root, "lane", SPEC, "full")
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "lane-1")
                self.assertEqual(payload["lane"], "full")
                self.assertEqual(payload["previous_lane"], "quick")
                self.assertEqual(payload["moved_to"], "approved")
                self.assertEqual(payload["state"], "approved")
                saved = read_state(root, SPEC)
                self.assertEqual((saved["state"], saved["lane"]), ("approved", "full"))
                self.assertEqual(saved["approval"], approval)
                last = saved["history"][-1]
                self.assertEqual((last["from"], last["to"]), (state, "approved"))
                self.assertTrue(last["rework"])
                self.assertEqual(last["note"], "lane switch")
                self.assertEqual(len(saved["history"]), len(history) + 1)

    def test_CLI_WORKFLOW_AC02_full_always_succeeds(self) -> None:
        # CLI-WORKFLOW-AC02: full succeeds before done; no move when nothing was skipped.
        cases = [
            ("draft", "quick"),
            ("approved", "quick"),
            ("implementing", "full"),
            ("reviewing", "full"),
        ]
        for state, lane in cases:
            with self.subTest(state=state, lane=lane):
                root = self.project(spec=spec_md(SPEC, acs=3, app="[api, web]"))
                history = path_to(state)
                write_state(root, SPEC, state=state, lane=lane, history=history)
                code, payload = self.cli(root, "lane", SPEC, "full")
                self.assertEqual(code, 0, payload)
                self.assertIsNone(payload["moved_to"])
                self.assertEqual(payload["state"], state)
                saved = read_state(root, SPEC)
                self.assertEqual((saved["state"], saved["lane"]), (state, "full"))
                # CLI-WORKFLOW-AC02 (D0051 A9): a real lane change adds one history
                # entry; full on a full spec adds none.
                added = 1 if lane == "quick" else 0
                self.assertEqual(len(saved["history"]), len(history) + added)
                if added:
                    last = saved["history"][-1]
                    self.assertEqual(
                        (last["from"], last["to"], last["note"]), (state, state, "lane full")
                    )

    def branch_project(self, changed: int, branch: str = "feat/demo") -> Path:
        """Builds a git project on `branch` with source files changed since `main`.

        Call it inside `mock.patch.dict(os.environ, git_env(), clear=True)`.

        Args:
            changed: How many source files to add on the branch.
            branch: The branch to work on; on `main` the files stay
                uncommitted (untracked), since committed ones would not differ.

        Returns:
            The project root; DEMO is a one-AC, one-app draft in the full lane.
        """
        from tests.git_support import git

        root = self.project(spec=spec_md(SPEC, acs=1, app="api"), design=False)
        write_state(root, SPEC, history=path_to("draft"))
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        if branch != "main":
            git(root, "checkout", "-q", "-b", branch)
        for num in range(changed):
            (root / f"src{num}.py").write_text("x = 1\n", encoding="utf-8")
        if branch != "main":
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "work")
        return root

    def test_CLI_WORKFLOW_AC02_quick_counts_branch_files(self) -> None:
        # CLI-WORKFLOW-AC02 (D0051 A9): quick checks the larger of --estimated-files
        # and the files the branch already changed (counted as in AC08) against
        # quick.max_files; without an estimate or with a smaller one it exits 1.
        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.branch_project(4)
            for extra in ([], ["--estimated-files", "1"]):
                with self.subTest(extra=extra):
                    code, payload = self.cli(root, "lane", SPEC, "quick", *extra)
                    self.assertEqual(code, 1, payload)
                    self.assert_schema(payload, "lane-1")
                    self.assertEqual(
                        payload["exceeded"],
                        [{"limit": "quick.max_files", "max": 3, "actual": 4}],
                    )
                    self.assertEqual(read_state(root, SPEC)["lane"], "full")
            code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "5")
            self.assertEqual(code, 1, payload)
            self.assertEqual(
                payload["exceeded"], [{"limit": "quick.max_files", "max": 3, "actual": 5}]
            )
            root = self.branch_project(2)
            code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "1")
            self.assertEqual(code, 0, payload)
            self.assertEqual(read_state(root, SPEC)["lane"], "quick")

    def test_CLI_WORKFLOW_AC02_quick_counts_own_branch_names(self) -> None:
        # CLI-WORKFLOW-AC02 (spec-sync): the spec's own branch is `feat/<id>`,
        # `fix/<id>` or the older `specone/<id>` (as CLI-WORKFLOW-AC09 names it);
        # on each, the files the branch changed count against quick.max_files.
        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            for branch in ("feat/demo", "fix/demo", "specone/demo"):
                with self.subTest(branch=branch):
                    root = self.branch_project(4, branch)
                    code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "1")
                    self.assertEqual(code, 1, payload)
                    self.assertEqual(
                        payload["exceeded"],
                        [{"limit": "quick.max_files", "max": 3, "actual": 4}],
                    )
                    self.assertEqual(read_state(root, SPEC)["lane"], "full")

    def test_CLI_WORKFLOW_AC02_quick_on_other_branch_only_estimate_counts(self) -> None:
        # CLI-WORKFLOW-AC02 (spec-sync): only "the spec's branch" counts. On
        # `main` or another spec's branch, its changed files are not this
        # spec's, so only --estimated-files is checked; with no estimate the
        # file limit is not checked.
        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            for branch in ("main", "feat/other", "fix/other", "specone/other"):
                for extra in ([], ["--estimated-files", "2"]):
                    with self.subTest(branch=branch, extra=extra):
                        root = self.branch_project(5, branch)
                        code, payload = self.cli(root, "lane", SPEC, "quick", *extra)
                        self.assertEqual(code, 0, payload)
                        self.assertEqual(payload["exceeded"], [])
                        self.assertEqual(read_state(root, SPEC)["lane"], "quick")
                with self.subTest(branch=branch, extra="--estimated-files 4"):
                    root = self.branch_project(5, branch)
                    code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "4")
                    self.assertEqual(code, 1, payload)
                    self.assertEqual(
                        payload["exceeded"],
                        [{"limit": "quick.max_files", "max": 3, "actual": 4}],
                    )

    def test_CLI_WORKFLOW_AC02_outside_git_only_estimate_counts(self) -> None:
        # CLI-WORKFLOW-AC02 (D0051 A9): outside git the branch count is unknown,
        # so only --estimated-files is checked against quick.max_files.
        from tests.git_support import git_env

        root = self.project(spec=spec_md(SPEC, acs=1, app="api"), design=False)
        for num in range(5):
            (root / f"src{num}.py").write_text("x = 1\n", encoding="utf-8")
        write_state(root, SPEC, history=path_to("draft"))
        env = git_env({"GIT_CEILING_DIRECTORIES": str(root.parent)})
        with mock.patch.dict(os.environ, env, clear=True):
            code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "4")
            self.assertEqual(code, 1, payload)
            self.assertEqual(
                payload["exceeded"], [{"limit": "quick.max_files", "max": 3, "actual": 4}]
            )
            code, payload = self.cli(root, "lane", SPEC, "quick")
            self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["lane"], "quick")

    def test_CLI_WORKFLOW_AC02_lane_changes_recorded_in_history(self) -> None:
        # CLI-WORKFLOW-AC02 (D0051 A9): `lane quick` then `lane full` before
        # implementing each add one history entry with from == to, noted
        # `lane quick` / `lane full`; a lane that does not change adds none.
        root = self.project(spec=spec_md(SPEC, acs=1, app="api"), design=False)
        history = path_to("approved")
        write_state(root, SPEC, state="approved", history=history)
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 0, payload)
        saved = read_state(root, SPEC)
        self.assertEqual(len(saved["history"]), len(history) + 1)
        last = saved["history"][-1]
        self.assertEqual(
            {k: last[k] for k in ("from", "to", "note", "rework", "forced")},
            {
                "from": "approved",
                "to": "approved",
                "note": "lane quick",
                "rework": False,
                "forced": False,
            },
        )
        self.assertRegex(last["at"], ISO_Z)
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 0, payload)
        self.assertEqual(len(read_state(root, SPEC)["history"]), len(history) + 1)
        code, payload = self.cli(root, "lane", SPEC, "full")
        self.assertEqual(code, 0, payload)
        saved = read_state(root, SPEC)
        self.assertEqual(len(saved["history"]), len(history) + 2)
        last = saved["history"][-1]
        self.assertEqual(
            (last["from"], last["to"], last["note"], last["rework"], last["forced"]),
            ("approved", "approved", "lane full", False, False),
        )
        self.assertEqual(saved["state"], "approved")
        code, payload = self.cli(root, "lane", SPEC, "full")
        self.assertEqual(code, 0, payload)
        self.assertEqual(len(read_state(root, SPEC)["history"]), len(history) + 2)


# --- CLI-WORKFLOW-AC03: plan and done guards ---------------------------------


# CLI-WORKFLOW-AC03 (D0051 A6): done needs a configured test command; the
# fixture verify run of `run()` uses this one.
APP_TEST_CONFIG = '[[apps]]\nname = "app"\npath = "."\ntest = "python -m unittest"\n'


class GuardHelpers(WorkflowCase):
    """Helpers for the done and plan guard tests; holds no tests itself."""

    def move(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone state set` with JSON output.

        Args:
            root: The project root.
            *args: Arguments after `state set`.

        Returns:
            The exit code and the payload.
        """
        return self.cli(root, "state", "set", *args)

    def refusal(self, payload: Mapping[str, Any], code: str) -> dict[str, Any]:
        """Returns the refusal with a code.

        Args:
            payload: A `specone.move/1` payload.
            code: The refusal code.

        Returns:
            The refusal.
        """
        found = [r for r in payload["refusals"] if r["code"] == code]
        self.assertEqual(len(found), 1, payload)
        return dict(found[0])

    def ready_for_done(
        self, root: Path, lenses: tuple[str, ...] = ("spec-compliance", "security"), **fields: Any
    ) -> None:
        """Writes DEMO in verifying with a passing verify run and a recorded review.

        Args:
            root: The project root.
            lenses: The review lenses recorded at HEAD.
            **fields: More state fields.
        """
        history = path_to("verifying")
        runs = [run("verify", matched=True, move_index=len(history))]
        # CLI-KNOWLEDGE-AC03: the knowledge step is recorded too.
        knowledge = {
            "at": "2026-12-01T11:00:00Z",
            "by": "specone",
            "summary": None,
            "nothing_new": True,
            "reason": "test",
            "move_index": len(history),
        }
        fields.setdefault("knowledge", knowledge)
        write_state(root, SPEC, state="verifying", history=history, runs=runs, **fields)
        # Outside the project: an untracked input file would be an uncommitted
        # feature file (CLI-WORKFLOW-AC03, D0051 A2).
        source = self.tmp() / "review-input.json"
        source.write_text("[]", encoding="utf-8")
        for lens in lenses:
            code, payload = self.cli(
                root, "findings", "add", SPEC, "--lens", lens, "--input", str(source)
            )
            self.assertEqual(code, 0, payload)

    def git_ready(self, config: str = APP_TEST_CONFIG) -> Path:
        """Writes DEMO with every AC tested and commits it all in a new repository.

        Call it inside `mock.patch.dict(os.environ, git_env(), clear=True)`.

        Args:
            config: The `.specone/config.toml` text.

        Returns:
            The project root.
        """
        from tests.git_support import git

        root = self.project(
            config=config,
            extra={
                "tests/test_demo.py": f"# covers {AC1} and {AC2}\n",
                "src.py": "x = 1\n",
            },
        )
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        return root


class GuardsAC03Test(GuardHelpers):
    """CLI-WORKFLOW-AC03: the plan guard and the done guard."""

    def test_CLI_WORKFLOW_AC03_plan_guard_without_design(self) -> None:
        # CLI-WORKFLOW-AC03: full lane approved -> planned needs design.md.
        root = self.project(design=False)
        path = write_state(root, SPEC, state="approved", history=path_to("approved"))
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "planned")
        self.assertEqual(code, 1, payload)
        refusal = self.refusal(payload, "plan_missing")
        self.assertTrue(refusal["forceable"])
        self.assertIn("design.md", refusal["message"])
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_WORKFLOW_AC03_plan_guard_lists_missing_acs(self) -> None:
        # CLI-WORKFLOW-AC03: a Tasks section that misses an AC lists the missing IDs.
        for frm, to in (("approved", "planned"), ("planned", "implementing")):
            with self.subTest(to=to):
                root = self.project(
                    design=False,
                    extra={spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1])},
                )
                write_state(root, SPEC, state=frm, history=path_to(frm))
                code, payload = self.move(root, SPEC, to)
                self.assertEqual(code, 1, payload)
                message = self.refusal(payload, "plan_missing")["message"]
                self.assertIn(AC2, message)
                self.assertNotIn(AC1, message)
                self.assertEqual(read_state(root, SPEC)["state"], frm)

    def test_CLI_WORKFLOW_AC03_plan_guard_ignores_files_table(self) -> None:
        # CLI-WORKFLOW-AC03: only the Tasks section counts, not the Files to change table.
        design = design_md(SPEC, [AC1]).replace(
            f"| `src/app.py` | New | {AC1} |", f"| `src/app.py` | New | {AC1}, {AC2} |"
        )
        root = self.project(design=False, extra={spec_rel(SPEC, "design.md"): design})
        write_state(root, SPEC, state="approved", history=path_to("approved"))
        code, payload = self.move(root, SPEC, "planned")
        self.assertEqual(code, 1, payload)
        self.assertIn(AC2, self.refusal(payload, "plan_missing")["message"])

    def test_CLI_WORKFLOW_AC03_plan_guard_passes_with_full_tasks(self) -> None:
        # CLI-WORKFLOW-AC03: design.md Tasks mentioning every AC allows the move.
        root = self.project()
        write_state(root, SPEC, state="approved", history=path_to("approved"))
        code, payload = self.move(root, SPEC, "planned")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "planned")

    def test_CLI_WORKFLOW_AC03_plan_guard_skips_quick_lane(self) -> None:
        # CLI-WORKFLOW-AC03: the plan guard is for full-lane specs only.
        root = self.project(design=False)
        write_state(root, SPEC, state="approved", lane="quick", history=path_to("approved"))
        code, payload = self.move(root, SPEC, "implementing")
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_plan_guard_can_be_forced(self) -> None:
        # CLI-WORKFLOW-AC03 (with CLI-APPROVE-AC04): the plan refusal is forceable.
        root = self.project(design=False)
        write_state(root, SPEC, state="approved", history=path_to("approved"))
        code, payload = self.move(root, SPEC, "planned", "--force", "--note", "plan later")
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["forced"])
        self.assertTrue(read_state(root, SPEC)["history"][-1]["forced"])

    def test_CLI_WORKFLOW_AC03_done_guard_requires_tests(self) -> None:
        # CLI-WORKFLOW-AC03: verifying -> done is refused while an AC has no test.
        root = self.project(extra={"tests/test_demo.py": f"# covers {AC1}\n"})
        path = write_state(root, SPEC, state="verifying", history=path_to("verifying"))
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        refusal = self.refusal(payload, "done_validate")
        self.assertTrue(refusal["forceable"])
        self.assertIn("untested_ac", refusal["message"])
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_WORKFLOW_AC03_done_guard_passes_when_all_tested(self) -> None:
        # CLI-WORKFLOW-AC03: every AC tested, a passing verify run since entering
        # verifying and a recorded review: done is allowed.
        root = self.project(
            config=APP_TEST_CONFIG,
            extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"},
        )
        self.ready_for_done(root)
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "done")

    def test_CLI_WORKFLOW_AC03_done_guard_needs_verify_run_and_review(self) -> None:
        # CLI-WORKFLOW-AC03 (item 29): no verify run and no review: two refusals,
        # each naming the missing item; a verify run from before verifying, a
        # failed one, or one of another command than the configured test does not count.
        config = '[[apps]]\nname = "app"\npath = "."\ntest = "python -m unittest"\n'
        root = self.project(
            config=config, extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"}
        )
        history = path_to("verifying")
        n = len(history)
        write_state(root, SPEC, state="verifying", history=history)
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        self.assertIn("passing verify run", self.refusal(payload, "done_verify_missing")["message"])
        # Review 1.7 finding 11: the message names the configured command.
        self.assertIn(
            "configured test command `python -m unittest`",
            self.refusal(payload, "done_verify_missing")["message"],
        )
        self.assertIn("review", self.refusal(payload, "done_review_missing")["message"])
        old = run("verify", matched=True, move_index=n - 1)
        failed = run("verify", matched=False, move_index=n)
        other = {**run("verify", matched=True, move_index=n), "command": "true"}
        for runs in ([old], [failed], [other], [run("green", matched=True, move_index=n)]):
            with self.subTest(runs=runs):
                write_state(root, SPEC, state="verifying", history=history, runs=runs)
                code, payload = self.move(root, SPEC, "done")
                self.refusal(payload, "done_verify_missing")
        self.ready_for_done(root)
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_done_guard_review_at_head(self) -> None:
        # CLI-WORKFLOW-AC03: in git, the recorded review must be at the current HEAD.
        from tests.git_support import git, git_env

        root = self.project(
            config=APP_TEST_CONFIG,
            extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"},
        )
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "one")
            self.ready_for_done(root)
            (root / "src.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", "src.py")
            git(root, "commit", "-q", "-m", "two")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            self.assertIn("HEAD", self.refusal(payload, "done_review_missing")["message"])
            self.ready_for_done(root)
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_done_guard_needs_both_lenses_at_head(self) -> None:
        # CLI-WORKFLOW-AC03 (owner plan C.6, recheck round 2): the end review is
        # two lenses; one lens at HEAD is not a review.
        from tests.git_support import git, git_env

        root = self.project(
            config=APP_TEST_CONFIG,
            extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"},
        )
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "one")
            self.ready_for_done(root, lenses=("security",))
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            refusal = self.refusal(payload, "done_review_missing")
            self.assertIn("spec-compliance", refusal["message"])
            self.assertTrue(refusal["forceable"])
            self.ready_for_done(root, lenses=("spec-compliance",))
            (root / "src.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", "src.py")
            git(root, "commit", "-q", "-m", "two")
            self.ready_for_done(root, lenses=("security",))
            code, payload = self.move(root, SPEC, "done")
            self.assertIn(
                "spec-compliance", self.refusal(payload, "done_review_missing")["message"]
            )
            self.ready_for_done(root, lenses=("spec-compliance",))
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_runtime_only_commit_keeps_review(self) -> None:
        # CLI-WORKFLOW-AC03 (recheck round 3): committing only runtime files (the
        # state file, review.sarif) after the review keeps it current, as
        # `findings scope` reuses it; a feature file commit does not.
        from tests.git_support import git, git_env

        root = self.project(
            config=APP_TEST_CONFIG,
            extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"},
        )
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "one")
            self.ready_for_done(root)
            git(root, "add", ".specone", "specs")
            git(root, "commit", "-q", "-m", "docs: state and review.sarif")
            code, payload = self.cli(root, "findings", "scope", SPEC)
            self.assertTrue(payload["reuse"], payload)
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_outside_git_needs_both_lenses(self) -> None:
        # CLI-WORKFLOW-AC03 (recheck round 3): outside git, both lenses recorded.
        root = self.project(extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"})
        self.ready_for_done(root, lenses=("security",))
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        self.assertIn("spec-compliance", self.refusal(payload, "done_review_missing")["message"])

    def test_CLI_WORKFLOW_AC03_every_verify_check_must_pass(self) -> None:
        # CLI-WORKFLOW-AC03 (recheck round 3): the configured lint and typecheck
        # need a passing verify run too, and the last run of any command must pass.
        config = (
            '[[apps]]\nname = "app"\npath = "."\ntest = "python -m unittest"\n'
            'lint = "ruff check ."\ntypecheck = "mypy ."\n'
        )
        root = self.project(
            config=config, extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"}
        )
        self.ready_for_done(root)
        code, payload = self.move(root, SPEC, "done")
        message = self.refusal(payload, "done_verify_missing")["message"]
        self.assertIn("`ruff check .`", message)
        self.assertIn("`mypy .`", message)
        n = len(path_to("verifying"))
        lint_ok = {**run("verify", matched=True, move_index=n), "command": "ruff check ."}
        lint_bad = {**lint_ok, "matched": False, "exit_code": 1}
        types_ok = {**lint_ok, "command": "mypy ."}
        state = read_state(root, SPEC)
        state["runs"] = [*state["runs"], lint_ok, types_ok, lint_bad]
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
        code, payload = self.move(root, SPEC, "done")
        message = self.refusal(payload, "done_verify_missing")["message"]
        self.assertIn("the last verify run of `ruff check .` failed", message)
        state["runs"].append(lint_ok)
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_verify_run_at_head(self) -> None:
        # CLI-WORKFLOW-AC03 (recheck round 3): a verify run before a later code
        # commit does not count.
        from tests.git_support import git, git_env

        root = self.project(
            config=APP_TEST_CONFIG,
            extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"},
        )
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "one")
            first = git(root, "rev-parse", "HEAD").strip()
            (root / "src.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", "src.py")
            git(root, "commit", "-q", "-m", "two")
            self.ready_for_done(root)
            state = read_state(root, SPEC)
            state["runs"][0]["commit"] = first
            state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
            _code, payload = self.move(root, SPEC, "done")
            self.assertIn(
                "not at the current HEAD", self.refusal(payload, "done_verify_missing")["message"]
            )

    def test_CLI_WORKFLOW_AC03_done_guard_applies_to_quick_lane(self) -> None:
        # CLI-WORKFLOW-AC03: any spec in verifying, quick lane too.
        root = self.project(design=False)
        write_state(root, SPEC, state="verifying", lane="quick", history=path_to("verifying"))
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        self.refusal(payload, "done_validate")


class DoneFixAC03Test(GuardHelpers):
    """CLI-WORKFLOW-AC03 (D0051 A2, A6): a test command, and no uncommitted feature files."""

    def test_CLI_WORKFLOW_AC03_done_refused_without_a_test_command(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A6): with no spec `test`, app `test` or app
        # `check`, done is refused with the forceable `done_test_missing`, and
        # `done_verify_missing` is not added on top of it.
        root = self.project(extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"})
        self.ready_for_done(root)
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        refusal = self.refusal(payload, "done_test_missing")
        self.assertTrue(refusal["forceable"])
        self.assertIn("test", refusal["message"])
        self.assertNotIn("done_verify_missing", self.codes(payload["refusals"]))
        self.assertEqual(read_state(root, SPEC)["state"], "verifying")
        code, payload = self.move(root, SPEC, "done", "--force", "--note", "no tests here")
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_dirty_verify_run_does_not_count(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2): a verify run recorded while a feature file
        # has uncommitted changes has `dirty` true and does not count for done.
        from tests.git_support import git_env

        config = '[[apps]]\nname = "app"\npath = "."\ntest = "true"\n'
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_ready(config)
            self.ready_for_done(root)
            state = read_state(root, SPEC)
            state["runs"] = []
            state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
            (root / "src.py").write_text("x = 2\n", encoding="utf-8")
            code, payload = self.cli(root, "testrun", SPEC, "--phase", "verify")
            self.assertEqual(code, 0, payload)
            self.assertIs(payload["run"]["dirty"], True)
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            self.refusal(payload, "done_verify_missing")

    def test_CLI_WORKFLOW_AC03_runtime_files_leave_dirty_false(self) -> None:
        # CLI-WORKFLOW-AC03 with AC08 (D0051 A2): untracked `.specone/**`,
        # caches and the spec's own state.json, metrics.json and review.sarif
        # are not feature files, so a run stays clean.
        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_ready()
            write_state(root, SPEC, state="verifying", history=path_to("verifying"))
            for rel in (
                ".specone/cache/x.json",
                "pkg/__pycache__/a.cpython-312.pyc",
                spec_rel(SPEC, "review.sarif"),
                spec_rel(SPEC, "metrics.json"),
            ):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("{}\n", encoding="utf-8")
            code, payload = self.cli(
                root, "testrun", SPEC, "--phase", "verify", "--cmd", py_cmd("print(1)")
            )
            self.assertEqual(code, 0, payload)
            self.assertIs(payload["run"]["dirty"], False)

    def test_CLI_WORKFLOW_AC03_done_refused_while_feature_files_uncommitted(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2): done is refused (forceable)
        # `done_uncommitted`, naming the file, while a feature file has
        # uncommitted changes; at most 5 files are named, then "and N more".
        from tests.git_support import git, git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_ready()
            self.ready_for_done(root)
            (root / "src.py").write_text("x = 2\n", encoding="utf-8")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            refusal = self.refusal(payload, "done_uncommitted")
            self.assertTrue(refusal["forceable"])
            self.assertIn("src.py", refusal["message"])
            for num in range(6):
                (root / f"new{num}.py").write_text("y = 1\n", encoding="utf-8")
            code, payload = self.move(root, SPEC, "done")
            self.assertIn("and 2 more", self.refusal(payload, "done_uncommitted")["message"])
            for num in range(6):
                (root / f"new{num}.py").unlink()
            git(root, "checkout", "-q", "--", "src.py")
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)


class DirtyDetectionAC03Test(GuardHelpers):
    """CLI-WORKFLOW-AC03 (D0051 A2): hidden, unknown and env-redirected dirty state."""

    def dirty_of(self, root: Path) -> list[str] | None:
        """Calls `workflow.dirty_feature_files` for DEMO.

        Args:
            root: The project root.

        Returns:
            What `dirty_feature_files` returns.
        """
        from specone.project import load_project
        from specone.spec import load_specs
        from specone.workflow import dirty_feature_files

        project = load_project(str(root))
        specs, _ = load_specs(project)
        spec = next(s for s in specs if s.id == SPEC)
        return dirty_feature_files(project, spec)

    def test_CLI_WORKFLOW_AC03_hidden_index_flags_still_dirty(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F10a): a tracked feature file whose
        # change is hidden by `--skip-worktree` or `--assume-unchanged` is still
        # uncommitted: the verify run is dirty and done is refused.
        from tests.git_support import git, git_env

        config = '[[apps]]\nname = "app"\npath = "."\ntest = "true"\n'
        for flag in ("--skip-worktree", "--assume-unchanged"):
            with (
                self.subTest(flag=flag),
                mock.patch.dict(os.environ, git_env(), clear=True),
            ):
                root = self.git_ready(config)
                self.ready_for_done(root)
                (root / "src.py").write_text("x = 2\n", encoding="utf-8")
                git(root, "update-index", flag, "src.py")
                self.assertIn("src.py", self.dirty_of(root) or [])
                code, payload = self.move(root, SPEC, "done")
                self.assertEqual(code, 1, payload)
                self.assertIn("src.py", self.refusal(payload, "done_uncommitted")["message"])
                state = read_state(root, SPEC)
                state["runs"] = []
                state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")
                code, payload = self.cli(root, "testrun", SPEC, "--phase", "verify")
                self.assertEqual(code, 0, payload)
                self.assertIs(payload["run"]["dirty"], True)

    def test_CLI_WORKFLOW_AC03_failed_git_status_is_unknown_and_refused(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F11): inside a repository, when
        # `git status` fails the dirty state is unknown, never clean: done is
        # refused (forceable `done_uncommitted`, or a refusal naming the unknown
        # dirty state).
        from specone import secrets
        from tests.git_support import git_env

        real_git = secrets.git

        def failing_status(root: Path, *args: str) -> bytes | None:
            if args and args[0] == "status":
                return None
            return real_git(root, *args)

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_ready()
            self.ready_for_done(root)
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)  # clean with a working git status
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_ready()
            self.ready_for_done(root)
            with mock.patch("specone.context.git", side_effect=failing_status):
                self.assertNotEqual(self.dirty_of(root), [], "unknown dirty state reported clean")
                code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            refusals = payload["refusals"]
            named = [
                r
                for r in refusals
                if r["code"] == "done_uncommitted" or "unknown" in r["message"].lower()
            ]
            self.assertTrue(named, payload)
            self.assertEqual(read_state(root, SPEC)["state"], "verifying")

    def test_CLI_WORKFLOW_AC03_git_env_redirect_is_unknown_not_other_repo(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F15/F18): when GIT_DIR and
        # GIT_WORK_TREE point at another repository, the dirty check does not
        # read that repository: the dirty state is unknown (dirty), so a clean
        # other repository can never make this tree look clean and done is
        # refused.
        from tests.git_support import git, git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            other = self.tmp()
            (other / "a.txt").write_text("a\n", encoding="utf-8")
            git(other, "init", "-q", "-b", "main")
            git(other, "add", "-A")
            git(other, "commit", "-q", "-m", "other")
            redirect = {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}
            for changed in (False, True):
                with self.subTest(changed=changed):
                    root = self.git_ready()
                    self.ready_for_done(root)
                    if changed:
                        (root / "src.py").write_text("x = 2\n", encoding="utf-8")
                    with mock.patch.dict(os.environ, redirect):
                        dirty = self.dirty_of(root)
                        code, payload = self.move(root, SPEC, "done")
                    self.assertIsNotNone(dirty, "redirected git reported as outside git")
                    self.assertNotEqual(dirty, [], "redirected git reported clean")
                    self.assertEqual(code, 1, payload)
                    self.assertEqual(read_state(root, SPEC)["state"], "verifying")

    def test_CLI_WORKFLOW_AC03_hidden_index_flags_unchanged_not_dirty(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F13): a tracked feature file
        # flagged `--skip-worktree` or `--assume-unchanged` whose content equals
        # HEAD is not uncommitted: done is allowed when all else is ready.
        from tests.git_support import git, git_env

        for flag in ("--skip-worktree", "--assume-unchanged"):
            with (
                self.subTest(flag=flag),
                mock.patch.dict(os.environ, git_env(), clear=True),
            ):
                root = self.git_ready()
                self.ready_for_done(root)
                git(root, "update-index", flag, "src.py")
                self.assertEqual(self.dirty_of(root), [])
                code, payload = self.move(root, SPEC, "done")
                self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_skip_worktree_missing_file_not_dirty(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F13/F21): a skip-worktree file that
        # is missing from the working tree while sparse checkout is on is not
        # uncommitted.
        from tests.git_support import git, git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_ready()
            self.ready_for_done(root)
            git(root, "config", "core.sparseCheckout", "true")
            git(root, "update-index", "--skip-worktree", "src.py")
            (root / "src.py").unlink()
            self.assertEqual(self.dirty_of(root), [])
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC03_skip_worktree_missing_without_sparse_is_dirty(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F21): a skip-worktree file that is
        # missing while sparse checkout is off was deleted: it is uncommitted
        # and done is refused naming it.
        from tests.git_support import git, git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_ready()
            self.ready_for_done(root)
            git(root, "config", "core.sparseCheckout", "false")
            git(root, "update-index", "--skip-worktree", "src.py")
            (root / "src.py").unlink()
            self.assertIn("src.py", self.dirty_of(root) or [])
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            self.assertIn("src.py", self.refusal(payload, "done_uncommitted")["message"])

    def test_CLI_WORKFLOW_AC03_assume_unchanged_deleted_file_is_dirty(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F21): a tracked feature file flagged
        # `--assume-unchanged` and then deleted is uncommitted: done is refused
        # (`done_uncommitted` naming it), even with sparse checkout on.
        from tests.git_support import git, git_env

        for sparse in ("false", "true"):
            with (
                self.subTest(sparse=sparse),
                mock.patch.dict(os.environ, git_env(), clear=True),
            ):
                root = self.git_ready()
                self.ready_for_done(root)
                git(root, "config", "core.sparseCheckout", sparse)
                git(root, "update-index", "--assume-unchanged", "src.py")
                (root / "src.py").unlink()
                self.assertIn("src.py", self.dirty_of(root) or [])
                code, payload = self.move(root, SPEC, "done")
                self.assertEqual(code, 1, payload)
                self.assertIn("src.py", self.refusal(payload, "done_uncommitted")["message"])

    def test_CLI_WORKFLOW_AC03_git_env_redirect_refusal_names_other_work_tree(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F20): when GIT_DIR/GIT_WORK_TREE
        # point git at another work tree, the done refusal says so (names
        # GIT_DIR, GIT_WORK_TREE or another work tree), not "`git status` failed".
        from tests.git_support import git, git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            other = self.tmp()
            (other / "a.txt").write_text("a\n", encoding="utf-8")
            git(other, "init", "-q", "-b", "main")
            git(other, "add", "-A")
            git(other, "commit", "-q", "-m", "other")
            root = self.git_ready()
            self.ready_for_done(root)
            redirect = {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}
            with mock.patch.dict(os.environ, redirect):
                code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            messages = " ".join(r["message"] for r in payload["refusals"])
            self.assertNotIn("`git status` failed", messages)
            self.assertTrue(
                any(word in messages for word in ("GIT_DIR", "GIT_WORK_TREE", "another work tree")),
                messages,
            )

    def failing_git(self, argv: tuple[str, ...]) -> Any:
        """Returns a git stand-in that fails one argv and runs the rest.

        Args:
            argv: The git arguments that fail (return None).

        Returns:
            A function with the signature of `secrets.git`.
        """
        from specone import secrets

        real_git = secrets.git

        def fake(root: Path, *args: str) -> bytes | None:
            if tuple(args) == argv:
                return None
            return real_git(root, *args)

        return fake

    def test_CLI_WORKFLOW_AC03_failed_git_probe_in_repo_is_unknown(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F11): inside a repository, a failed
        # `git rev-parse --show-prefix` or `git ls-files -v` makes the dirty
        # state unknown (dirty), never "outside git" and never clean.
        from tests.git_support import git_env

        for argv in (("rev-parse", "--show-prefix"), ("ls-files", "-v", "-z")):
            with (
                self.subTest(argv=argv),
                mock.patch.dict(os.environ, git_env(), clear=True),
            ):
                root = self.git_ready()
                self.ready_for_done(root)
                fake = self.failing_git(argv)
                with (
                    mock.patch("specone.context.git", side_effect=fake),
                    mock.patch("specone.secrets.git", side_effect=fake),
                ):
                    dirty = self.dirty_of(root)
                self.assertIsNotNone(dirty, f"failed {argv} reported as outside git")
                self.assertNotEqual(dirty, [], f"failed {argv} reported clean")

    def test_CLI_WORKFLOW_AC03_real_non_repository_is_outside_git(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2, review F11): a folder outside any git
        # repository still reports None (outside git), not unknown.
        from tests.git_support import git_env

        root = self.project()
        for folder in (root, *root.parents):
            if (folder / ".git").exists():
                self.skipTest(f"{folder} is inside a git repository")
        with mock.patch.dict(os.environ, git_env(), clear=True):
            self.assertIsNone(self.dirty_of(root))


# --- VERIFY-CHECK-AC03: done needs the check at the current commit -----------

CHECK_CONFIG = (
    '[[apps]]\nname = "app"\npath = "."\ntest = "python -m unittest"\n'
    'lint = "ruff check ."\ntypecheck = "mypy ."\ncheck = "make check"\n'
)


def verify_run(command: str, *, passed: bool = True) -> dict[str, Any]:
    """Builds one verify run of a command since entering `verifying`.

    Args:
        command: The recorded command.
        passed: Whether it exited 0.

    Returns:
        A run dict as in the state file contract.
    """
    return {
        **run("verify", matched=passed, move_index=len(path_to("verifying"))),
        "command": command,
    }


class VerifyCheckDoneAC03Test(GuardHelpers):
    """VERIFY-CHECK-AC03: with `check` set, done needs a passing check run at HEAD."""

    def check_project(self, *, spec: str | None = None, config: str = CHECK_CONFIG) -> Path:
        """Writes DEMO with every AC tested, in an app that sets `check`.

        Args:
            spec: The `spec.md` text; the default two-AC spec when None.
            config: The `.specone/config.toml` text.

        Returns:
            The project root.
        """
        return self.project(
            spec=spec, config=config, extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"}
        )

    def set_runs(self, root: Path, runs: list[dict[str, Any]]) -> None:
        """Replaces DEMO's recorded runs.

        Args:
            root: The project root.
            runs: The new runs.
        """
        state = read_state(root, SPEC)
        state["runs"] = runs
        state_file(root, SPEC).write_text(json.dumps(state), encoding="utf-8")

    def test_VERIFY_CHECK_AC03_done_needs_a_passing_check_run(self) -> None:
        # VERIFY-CHECK-AC03: without a verify run of `check`, done is refused with
        # the forceable `done_verify_missing`, naming `check`; a passing app test
        # run does not stand in for it.
        root = self.check_project()
        self.ready_for_done(root)  # one passing verify run of the app test only
        for runs in ([], [verify_run("python -m unittest")]):
            with self.subTest(runs=runs):
                self.set_runs(root, runs)
                code, payload = self.move(root, SPEC, "done")
                self.assertEqual(code, 1, payload)
                refusal = self.refusal(payload, "done_verify_missing")
                self.assertIn("`check`", refusal["message"])
                self.assertIn("`make check`", refusal["message"])
                self.assertTrue(refusal["forceable"])

    def test_VERIFY_CHECK_AC03_app_test_lint_typecheck_runs_not_needed(self) -> None:
        # VERIFY-CHECK-AC03: one passing verify run of `check` is enough; no app
        # test, lint or typecheck verify run is needed.
        root = self.check_project()
        self.ready_for_done(root)
        self.set_runs(root, [verify_run("make check")])
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "done")

    def test_VERIFY_CHECK_AC03_last_check_run_must_pass(self) -> None:
        # VERIFY-CHECK-AC03: the last verify run of `check` must have passed.
        root = self.check_project()
        self.ready_for_done(root)
        self.set_runs(root, [verify_run("make check"), verify_run("make check", passed=False)])
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        message = self.refusal(payload, "done_verify_missing")["message"]
        self.assertIn("`make check`", message)
        self.assertIn("failed", message)
        self.set_runs(root, [verify_run("make check", passed=False), verify_run("make check")])
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)

    def test_VERIFY_CHECK_AC03_last_spec_test_run_must_pass(self) -> None:
        # VERIFY-CHECK-AC03: when the spec sets its own `test`, its last verify
        # run must have passed too.
        root = self.check_project(spec=with_test(spec_md(SPEC), "pytest -q"))
        self.ready_for_done(root)
        check_ok = verify_run("make check")
        self.set_runs(root, [check_ok, verify_run("pytest -q", passed=False)])
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        message = self.refusal(payload, "done_verify_missing")["message"]
        self.assertIn("`pytest -q`", message)
        self.assertIn("failed", message)
        self.set_runs(
            root, [check_ok, verify_run("pytest -q", passed=False), verify_run("pytest -q")]
        )
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)

    def test_VERIFY_CHECK_AC03_spec_test_run_must_exist(self) -> None:
        # VERIFY-CHECK-AC03: when the spec sets its own `test`, a passing check
        # run alone is not enough; with no verify run of the spec's test, done is
        # refused with `done_verify_missing` naming that test.
        root = self.check_project(spec=with_test(spec_md(SPEC), "pytest -q"))
        self.ready_for_done(root)
        self.set_runs(root, [verify_run("make check")])
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        refusal = self.refusal(payload, "done_verify_missing")
        self.assertIn("`pytest -q`", refusal["message"])
        self.assertTrue(refusal["forceable"])
        self.assertNotEqual(read_state(root, SPEC)["state"], "done")

    def test_VERIFY_CHECK_AC03_other_verify_runs_are_ignored(self) -> None:
        # VERIFY-CHECK-AC03: failed verify runs of the app test, lint, typecheck or
        # any other command since entering verifying do not block done.
        root = self.check_project()
        self.ready_for_done(root)
        self.set_runs(
            root,
            [
                verify_run("make check"),
                verify_run("python -m unittest", passed=False),
                verify_run("ruff check .", passed=False),
                verify_run("mypy .", passed=False),
                verify_run("true", passed=False),
            ],
        )
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)

    def test_VERIFY_CHECK_AC03_check_run_must_be_at_head(self) -> None:
        # VERIFY-CHECK-AC03: the at-HEAD rule of CLI-WORKFLOW-AC03 applies to the
        # check run: one before a later code commit does not count.
        from tests.git_support import git, git_env

        root = self.check_project()
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "one")
            first = git(root, "rev-parse", "HEAD").strip()
            (root / "src.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", "src.py")
            git(root, "commit", "-q", "-m", "two")
            head = git(root, "rev-parse", "HEAD").strip()
            self.ready_for_done(root)
            self.set_runs(root, [{**verify_run("make check"), "commit": first, "dirty": False}])
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 1, payload)
            message = self.refusal(payload, "done_verify_missing")["message"]
            self.assertIn("`make check`", message)
            self.assertIn("HEAD", message)
            self.set_runs(root, [{**verify_run("make check"), "commit": head, "dirty": False}])
            code, payload = self.move(root, SPEC, "done")
            self.assertEqual(code, 0, payload)

    def test_VERIFY_CHECK_AC03_blank_check_keeps_the_old_rule(self) -> None:
        # VERIFY-CHECK-AC03 (with AC01): a blank `check` counts as not set; the
        # configured test run is what done needs, as before.
        config = '[[apps]]\nname = "app"\npath = "."\ntest = "python -m unittest"\ncheck = "  "\n'
        root = self.check_project(config=config)
        self.ready_for_done(root)  # one passing verify run of the app test
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 0, payload)


# --- CLI-WORKFLOW-AC04: record a test run ------------------------------------


class TestrunAC04Test(WorkflowCase):
    """CLI-WORKFLOW-AC04: `specone testrun`."""

    def run_testrun(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone testrun DEMO` with JSON output.

        Args:
            root: The project root.
            *args: Arguments after the spec ID.

        Returns:
            The exit code and the payload.
        """
        return self.cli(root, "testrun", SPEC, *args)

    def test_CLI_WORKFLOW_AC04_run_recorded_with_all_fields(self) -> None:
        # CLI-WORKFLOW-AC04: a failing red run exits 0 and stores every field.
        root = self.project()
        history = path_to("implementing")
        write_state(root, SPEC, state="implementing", history=history)
        command = py_cmd("import sys; print('boom'); sys.exit(3)")
        code, payload = self.run_testrun(root, "--phase", "red", "--cmd", command)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "testrun-1")
        self.assertEqual(payload["schema"], "specone.testrun/1")
        self.assertEqual(payload["id"], SPEC)
        got = payload["run"]
        self.assertEqual(got["phase"], "red")
        # CLI-HARDENING-AC08: the stored command has local paths masked.
        self.assertEqual(got["command"], mask_local_paths(command, root))
        self.assertEqual(got["exit_code"], 3)
        self.assertFalse(got["timed_out"])
        self.assertTrue(got["matched"])
        self.assertIsNone(got["commit"])  # the temp folder is not in git
        self.assertIsNone(got["dirty"])
        self.assertGreaterEqual(got["duration_s"], 0)
        self.assertRegex(got["started_at"], ISO_Z)
        self.assertIn("boom", got["output_tail"])
        self.assertEqual(got["move_index"], len(history))
        saved = read_state(root, SPEC)
        self.assertEqual(saved["runs"], [got])
        self.assertEqual(saved["history"], history)

    @POSIX_ONLY
    def test_CLI_WORKFLOW_AC04_secret_values_masked(self) -> None:
        # CLI-WORKFLOW-AC04 (security recheck round 3): the state file is
        # committed, so secret values in the command and output tail are masked.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        token = "ghp_" + "Z9y8" * 9
        command = "API_KEY=supersecretvalue123 " + py_cmd(
            f"import sys; print('Bearer {token}'); sys.exit(1)"
        )
        code, payload = self.run_testrun(root, "--phase", "red", "--cmd", command)
        self.assertEqual(code, 0, payload)
        saved = json.dumps(read_state(root, SPEC))
        self.assertNotIn(token, saved)
        self.assertNotIn("supersecretvalue123", saved)
        self.assertIn("***", read_state(root, SPEC)["runs"][-1]["output_tail"])

    def test_CLI_WORKFLOW_AC04_exit_code_matches_phase(self) -> None:
        # CLI-WORKFLOW-AC04: red fails, green and verify pass -> exit 0; otherwise 1.
        passing = py_cmd("import sys; sys.exit(0)")
        failing = py_cmd("import sys; sys.exit(1)")
        cases = [
            ("red", failing, 0, True),
            ("red", passing, 1, False),
            ("green", passing, 0, True),
            ("green", failing, 1, False),
            ("verify", passing, 0, True),
            ("verify", failing, 1, False),
        ]
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        for number, (phase, command, want_code, want_matched) in enumerate(cases, start=1):
            with self.subTest(phase=phase, command=command):
                code, payload = self.run_testrun(root, "--phase", phase, "--cmd", command)
                self.assertEqual(code, want_code, payload)
                self.assertEqual(payload["run"]["matched"], want_matched)
                self.assertEqual(payload["run"]["phase"], phase)
                self.assertEqual(len(read_state(root, SPEC)["runs"]), number)

    def test_CLI_WORKFLOW_AC04_output_keeps_last_4000_chars(self) -> None:
        # CLI-WORKFLOW-AC04: only the last 4,000 characters of output are kept.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd("print('a' * 5000 + 'END')")
        code, payload = self.run_testrun(root, "--phase", "green", "--cmd", command)
        self.assertEqual(code, 0, payload)
        tail = payload["run"]["output_tail"]
        self.assertEqual(len(tail), 4000)
        self.assertIn("END", tail)
        self.assertTrue(tail.rstrip().endswith("END"))

    def test_CLI_WORKFLOW_AC04_stderr_is_captured(self) -> None:
        # CLI-WORKFLOW-AC04: the output tail includes what the command wrote to stderr.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd("import sys; sys.stderr.write('on-stderr'); sys.exit(1)")
        code, payload = self.run_testrun(root, "--phase", "red", "--cmd", command)
        self.assertEqual(code, 0, payload)
        self.assertIn("on-stderr", payload["run"]["output_tail"])

    def test_CLI_WORKFLOW_AC04_config_test_runs_in_app_path(self) -> None:
        # CLI-WORKFLOW-AC04: [[apps]].test runs in the app's path.
        command = py_cmd("import os; print('cwd=' + os.getcwd())")
        config = f'[[apps]]\nname = "api"\npath = "apps/api"\ntest = {json.dumps(command)}\n'
        root = self.project(
            spec=spec_md(SPEC, app="api"), config=config, extra={"apps/api/README.md": "api\n"}
        )
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        code, payload = self.run_testrun(root, "--phase", "green")
        self.assertEqual(code, 0, payload)
        got = payload["run"]
        # CLI-HARDENING-AC08: the stored command has local paths masked.
        self.assertEqual(got["command"], mask_local_paths(command, root))
        self.assertEqual(got["cwd"], "apps/api")
        printed = got["output_tail"].strip().removeprefix("cwd=")
        # CLI-HARDENING-AC08: the stored output tail has the project root masked.
        app_dir = str((root / "apps" / "api").resolve())
        self.assertEqual(printed, mask_local_paths(app_dir, root))
        self.assertTrue(printed.startswith("<project>"), printed)

    def test_CLI_WORKFLOW_AC04_cmd_overrides_config(self) -> None:
        # CLI-WORKFLOW-AC04: --cmd is used instead of [[apps]].test.
        config = '[[apps]]\nname = "api"\npath = "apps/api"\ntest = "false-command"\n'
        root = self.project(
            spec=spec_md(SPEC, app="api"), config=config, extra={"apps/api/README.md": "api\n"}
        )
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd("print('given')")
        code, payload = self.run_testrun(root, "--phase", "green", "--cmd", command)
        self.assertEqual(code, 0, payload)
        # CLI-HARDENING-AC08: the stored command has local paths masked.
        self.assertEqual(payload["run"]["command"], mask_local_paths(command, root))
        self.assertIn("given", payload["run"]["output_tail"])

    def test_CLI_WORKFLOW_AC04_no_command_is_usage_error(self) -> None:
        # CLI-WORKFLOW-AC04: no [[apps]].test and no --cmd -> exit 2 naming [[apps]].test.
        configs = ["", '[[apps]]\nname = "api"\npath = "apps/api"\n']
        for config in configs:
            with self.subTest(config=config):
                root = self.project(
                    spec=spec_md(SPEC, app="api" if config else None), config=config
                )
                write_state(root, SPEC, state="implementing", history=path_to("implementing"))
                code, out, err = run_cli(["testrun", SPEC, "--phase", "green", "--root", str(root)])
                self.assertEqual(code, 2, out + err)
                self.assertIn("[[apps]].test", out + err)
                self.assertEqual(read_state(root, SPEC)["runs"], [])

    def test_CLI_WORKFLOW_AC04_timeout_recorded(self) -> None:
        # CLI-WORKFLOW-AC04: a run longer than --timeout is stopped, timed_out, exit 1.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd("import time; time.sleep(30)")
        started = time.monotonic()
        code, payload = self.run_testrun(root, "--phase", "red", "--cmd", command, "--timeout", "1")
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual(code, 1, payload)
        got = payload["run"]
        self.assertTrue(got["timed_out"])
        self.assertFalse(got["matched"])  # a timed-out red run is not a failing test
        self.assertIsNone(got["exit_code"])
        self.assertTrue(read_state(root, SPEC)["runs"][-1]["timed_out"])

    def test_CLI_WORKFLOW_AC04_default_timeout_is_900(self) -> None:
        # CLI-WORKFLOW-AC04: the default timeout is 900 seconds.
        from specone.workflow import DEFAULT_TIMEOUT_S, OUTPUT_TAIL_CHARS

        self.assertEqual(DEFAULT_TIMEOUT_S, 900)
        self.assertEqual(OUTPUT_TAIL_CHARS, 4000)

    def test_CLI_WORKFLOW_AC04_bad_timeout_or_phase_is_usage_error(self) -> None:
        # CLI-WORKFLOW-AC04: --timeout must be a positive whole number; phase is fixed.
        root = self.project()
        command = py_cmd("print(1)")
        bad = [
            ["--phase", "green", "--timeout", "0"],
            ["--phase", "green", "--timeout", "x"],
            ["--phase", "green", "--timeout", "-5"],
            ["--phase", "blue"],
            [],
        ]
        for args in bad:
            with self.subTest(args=args):
                code, out, err = run_cli(
                    ["testrun", SPEC, *args, "--cmd", command, "--root", str(root)]
                )
                self.assertEqual(code, 2, out + err)
                self.assertNotIn("invalid choice: 'testrun'", out + err)
        self.assertFalse(state_file(root, SPEC).exists())

    def test_CLI_WORKFLOW_AC04_git_commit_and_dirty(self) -> None:
        # CLI-WORKFLOW-AC04: inside git, commit is HEAD and dirty tells about changes.
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        git = [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "-c",
            "commit.gpgsign=false",
        ]
        subprocess.run([*git, "init", "-q"], cwd=root, check=True)
        subprocess.run([*git, "add", "-A"], cwd=root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "init"], cwd=root, check=True)
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
        ).stdout.strip()
        command = py_cmd("print(1)")
        code, payload = self.run_testrun(root, "--phase", "green", "--cmd", command)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["run"]["commit"], head)
        self.assertIsInstance(payload["run"]["dirty"], bool)
        (root / "new_file.txt").write_text("x\n", encoding="utf-8")
        code, payload = self.run_testrun(root, "--phase", "green", "--cmd", command)
        self.assertEqual(code, 0, payload)
        self.assertIs(payload["run"]["dirty"], True)

    def test_CLI_WORKFLOW_AC04_command_not_found_is_not_a_red_run(self) -> None:
        # CLI-WORKFLOW-AC04: exit 126/127 means the tests never ran, so red does not match.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd("import sys; sys.exit(127)")
        code, payload = self.run_testrun(root, "--phase", "red", "--cmd", command)
        self.assertEqual(code, 1, payload)
        self.assertFalse(payload["run"]["matched"])
        code, out, _err = run_cli(
            ["testrun", SPEC, "--phase", "red", "--cmd", command, "--root", str(root)]
        )
        self.assertEqual(code, 1, out)
        self.assertIn("could not run", out)

    def test_CLI_WORKFLOW_AC04_green_outside_implementing_refused(self) -> None:
        # CLI-WORKFLOW-AC04 as amended by E2E-FIXES-AC07: a red or green run outside
        # implementing is refused before it runs and nothing is recorded.
        root = self.project()
        write_state(root, SPEC, state="approved", history=path_to("approved"))
        command = py_cmd("import sys; sys.exit(0)")
        code, out, err = run_cli(
            ["testrun", SPEC, "--phase", "green", "--cmd", command, "--root", str(root)]
        )
        self.assertEqual(code, 1, out + err)
        self.assertIn("count only in implementing", " ".join((out + err).split()))
        self.assertEqual(read_state(root, SPEC)["runs"], [])

    def test_CLI_WORKFLOW_AC04_dirty_ignores_specone_runtime_files(self) -> None:
        # CLI-WORKFLOW-AC04: `dirty` is about the code, not specone's own state files.
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
        git += ["-c", "commit.gpgsign=false"]
        subprocess.run([*git, "init", "-q"], cwd=root, check=True)
        subprocess.run([*git, "add", "-A"], cwd=root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "init"], cwd=root, check=True)
        command = py_cmd("print(1)")
        for _ in range(2):  # the first run writes .specone/state/DEMO.json
            code, payload = self.run_testrun(root, "--phase", "green", "--cmd", command)
            self.assertEqual(code, 0, payload)
            self.assertIs(payload["run"]["dirty"], False)

    def test_CLI_WORKFLOW_AC04_unknown_spec_exits_1(self) -> None:
        # CLI-WORKFLOW-AC04: an unknown spec ID exits 1 and nothing runs.
        root = self.project()
        marker = root / "ran.txt"
        command = py_cmd(f"open(r'{marker}', 'w').close()")
        code, out, err = run_cli(
            ["testrun", "NOPE", "--phase", "green", "--cmd", command, "--root", str(root)]
        )
        self.assertEqual(code, 1, out + err)
        self.assertFalse(marker.exists())


class NotStartedAC04Test(WorkflowCase):
    """CLI-WORKFLOW-AC04 (D0051 A10): a command that could not start never matches."""

    # The shell's own words differ (bash: `command not found`, `cd: x: No such
    # file or directory`; dash: `not found`, `can't cd`), so these commands print
    # the bash text themselves to stay the same on every runner.
    NOT_STARTED = (
        ("exit 127", "sh -c 'exit 127'"),
        ("exit 126", "sh -c 'exit 126'"),
        (
            # FIX-BATCH-FOUR-AC04 amends this AC: the phrase counts only with a
            # non-zero exit and no runner summary line.
            "command not found, exit 1",
            py_cmd(
                "import sys; sys.stderr.write('sh: nosuchcmd-xyz: command not found' + chr(10));"
                " sys.exit(1)"
            ),
        ),
        (
            "cd failed",
            py_cmd(
                "import sys; sys.stderr.write('sh: line 1: cd: missing-dir: No such file or "
                "directory' + chr(10)); sys.exit(1)"
            ),
        ),
    )

    def test_CLI_WORKFLOW_AC04_not_started_never_matches(self) -> None:
        # CLI-WORKFLOW-AC04 (D0051 A10): red, green and verify runs of a command
        # that could not start are recorded with `matched` false and exit 1.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        for label, command in self.NOT_STARTED:
            for phase in ("red", "green", "verify"):
                with self.subTest(command=label, phase=phase):
                    code, payload = self.cli(
                        root, "testrun", SPEC, "--phase", phase, "--cmd", command
                    )
                    self.assertEqual(code, 1, payload)
                    self.assertIs(payload["run"]["matched"], False)

    def test_CLI_WORKFLOW_AC04_real_shell_not_started_never_matches(self) -> None:
        # CLI-WORKFLOW-AC04 (D0051 A10): the commands named in task 4.2, run by
        # the real shell. Checked where the shell prints the AC's words (bash,
        # the macOS `sh`); dash prints other text that the AC does not name.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        words = ("command not found", "No such file or directory")
        checked = 0
        for command in ("nosuchcmd-xyz; false", "cd missing-dir && true"):
            for phase in ("red", "green", "verify"):
                _code, payload = self.cli(root, "testrun", SPEC, "--phase", phase, "--cmd", command)
                if not any(w in payload["run"]["output_tail"] for w in words):
                    continue
                checked += 1
                with self.subTest(command=command, phase=phase):
                    self.assertIs(payload["run"]["matched"], False, payload)
        if not checked:
            self.skipTest("this shell does not print bash's not-started messages")

    def test_CLI_WORKFLOW_AC04_normal_runs_still_match(self) -> None:
        # CLI-WORKFLOW-AC04 (D0051 A10): an ordinary failing red run and a
        # passing green run still match.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        code, payload = self.cli(
            root, "testrun", SPEC, "--phase", "red", "--cmd", py_cmd("import sys; sys.exit(1)")
        )
        self.assertEqual(code, 0, payload)
        self.assertIs(payload["run"]["matched"], True)
        code, payload = self.cli(
            root, "testrun", SPEC, "--phase", "green", "--cmd", py_cmd("print('3 passed')")
        )
        self.assertEqual(code, 0, payload)
        self.assertIs(payload["run"]["matched"], True)

    def test_CLI_WORKFLOW_AC04_not_started_helper(self) -> None:
        # CLI-WORKFLOW-AC04 (D0051 A10): `not_started(exit_code, output)`.
        from specone import workflow

        not_started = getattr(workflow, "not_started", None)
        if not_started is None:
            self.fail("specone.workflow.not_started is missing")
        self.assertTrue(not_started(127, ""))
        self.assertTrue(not_started(126, ""))
        self.assertTrue(not_started(1, "bash: nosuchcmd-xyz: command not found\n"))
        # FIX-BATCH-FOUR-AC04: with exit 0 the phrase alone is not a run that never started.
        self.assertFalse(not_started(0, "bash: nosuchcmd-xyz: command not found\n"))
        self.assertTrue(not_started(1, "sh: line 1: cd: missing-dir: No such file or directory\n"))
        self.assertFalse(not_started(1, "FAILED (failures=1)\n"))
        self.assertFalse(not_started(0, "OK\n"))

    def test_CLI_WORKFLOW_AC04_not_started_dash_and_cmd_wording(self) -> None:
        # CLI-WORKFLOW-AC04 (D0051 A10, review F1/F12): dash and Windows cmd
        # print other words for a command that could not start; cmd exits 9009.
        from specone import workflow

        not_started = getattr(workflow, "not_started", None)
        if not_started is None:
            self.fail("specone.workflow.not_started is missing")
        cases = (
            (2, "sh: 1: nosuchcmd: not found\n"),
            (2, "sh: 1: cd: can't cd to missing\n"),
            (
                1,
                "'x' is not recognized as an internal or external command,\n"
                "operable program or batch file.\n",
            ),
            (9009, ""),
            # CLI-WORKFLOW-AC04 (review F12): cmd's words for a missing folder.
            (1, "The system cannot find the path specified.\n"),
        )
        for exit_code, output in cases:
            with self.subTest(exit_code=exit_code, output=output):
                self.assertTrue(not_started(exit_code, output))
        self.assertFalse(not_started(1, "FAILED (failures=1)\nAssertionError: 2 != 3\n"))
        self.assertFalse(not_started(1, "E   AssertionError: value not found in list\n"))

    def test_CLI_WORKFLOW_AC04_make_missing_target_not_started(self) -> None:
        # CLI-WORKFLOW-AC04 (owner 2026-12-23): make's missing-target error
        # (GNU make, gmake, BSD make, nmake) is a run that could not run.
        from specone.workflow import not_started

        cases = (
            "make: *** No rule to make target `check'.  Stop.\n",
            "make: *** No rule to make target 'check'.  Stop.\n",
            "gmake: *** No rule to make target 'test'.  Stop.\n",
            "make[1]: *** No rule to make target 'x', needed by 'test'.  Stop.\n",
            "make: don't know how to make check. Stop\n",
            "NMAKE : fatal error U1073: don't know how to make 'check'\n",
        )
        for output in cases:
            with self.subTest(output=output):
                self.assertTrue(not_started(2, output))
        self.assertFalse(not_started(0, cases[0]))

    def test_CLI_WORKFLOW_AC04_make_missing_target_never_matches(self) -> None:
        # CLI-WORKFLOW-AC04 (owner 2026-12-23): a red run of `make <missing>`
        # is recorded with `matched` false, like exit 127.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd(
            "import sys; q = chr(39); sys.stderr.write('make: *** No rule to make target '"
            " + q + 'check' + q + '.  Stop.' + chr(10)); sys.exit(2)"
        )
        for phase in ("red", "green"):
            with self.subTest(phase=phase):
                code, payload = self.cli(root, "testrun", SPEC, "--phase", phase, "--cmd", command)
                self.assertEqual(code, 1, payload)
                self.assertIs(payload["run"]["matched"], False)


# --- CLI-WORKFLOW-AC05: red before green -------------------------------------


class RedGreenAC05Test(WorkflowCase):
    """CLI-WORKFLOW-AC05: leaving implementing needs red then green."""

    def leave(
        self,
        runs: list[dict[str, Any]],
        *,
        history: list[dict[str, Any]] | None = None,
        to: str = "reviewing",
        lane: str = "full",
    ) -> tuple[int, dict[str, Any], Path]:
        """Writes a spec in implementing with runs and asks to leave it.

        Args:
            runs: The recorded runs.
            history: The history; the forward path to implementing by default.
            to: The target state.
            lane: The lane.

        Returns:
            The exit code, the payload and the project root.
        """
        root = self.project()
        write_state(
            root,
            SPEC,
            state="implementing",
            lane=lane,
            history=history if history is not None else path_to("implementing"),
            runs=runs,
        )
        code, payload = self.cli(root, "state", "set", SPEC, to)
        return code, payload, root

    def assert_refused(self, code: int, payload: Mapping[str, Any]) -> None:
        """Checks a red_green_missing refusal.

        Args:
            code: The exit code.
            payload: The `specone.move/1` payload.
        """
        self.assertEqual(code, 1, payload)
        self.assertFalse(payload["moved"])
        self.assertIn("red_green_missing", self.codes(payload["refusals"]))
        found = [r for r in payload["refusals"] if r["code"] == "red_green_missing"]
        self.assertTrue(found[0]["forceable"])

    def test_CLI_WORKFLOW_AC05_refusal_text_says_how_to_override(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        code, out, _err = run_cli(["state", "set", SPEC, "reviewing", "--root", str(root)])
        self.assertEqual(code, 1, out)
        self.assertIn("--force --note", out)

    def test_CLI_WORKFLOW_AC05_red_then_green_required(self) -> None:
        # CLI-WORKFLOW-AC05: no runs, only green, green before red, unmatched runs: refused.
        n = len(path_to("implementing"))
        cases = {
            "no runs": [],
            "only green": [run("green", matched=True, move_index=n)],
            "only red": [run("red", matched=True, move_index=n)],
            "green before red": [
                run("green", matched=True, move_index=n),
                run("red", matched=True, move_index=n),
            ],
            "red passed": [
                run("red", matched=False, move_index=n),
                run("green", matched=True, move_index=n),
            ],
            "green failed": [
                run("red", matched=True, move_index=n),
                run("green", matched=False, move_index=n),
            ],
        }
        for name, runs in cases.items():
            with self.subTest(case=name):
                code, payload, root = self.leave(runs)
                self.assert_refused(code, payload)
                self.assertEqual(read_state(root, SPEC)["state"], "implementing")

    def test_CLI_WORKFLOW_AC05_allowed_after_red_then_green(self) -> None:
        # CLI-WORKFLOW-AC05: a failing red run then a passing green run allows the move.
        n = len(path_to("implementing"))
        runs = [
            run("green", matched=False, move_index=n),
            run("red", matched=True, move_index=n),
            run("verify", matched=True, move_index=n),
            run("green", matched=True, move_index=n),
        ]
        code, payload, root = self.leave(runs)
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "reviewing")

    def test_CLI_WORKFLOW_AC05_applies_to_verifying_in_quick_lane(self) -> None:
        # CLI-WORKFLOW-AC05: quick lane implementing -> verifying needs red then green too.
        history = [*path_to("approved"), entry("approved", "implementing")]
        code, payload, _ = self.leave([], history=history, to="verifying", lane="quick")
        self.assert_refused(code, payload)
        code, payload, _ = self.leave(
            green_runs(len(history)), history=history, to="verifying", lane="quick"
        )
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC05_verify_runs_do_not_count(self) -> None:
        # CLI-WORKFLOW-AC05: verify runs count as neither red nor green.
        n = len(path_to("implementing"))
        failing_verify = run("verify", matched=False, move_index=n)
        passing_verify = run("verify", matched=True, move_index=n)
        for runs in (
            [failing_verify, passing_verify],
            [failing_verify, run("green", matched=True, move_index=n)],
            [run("red", matched=True, move_index=n), passing_verify],
        ):
            with self.subTest(runs=[r["phase"] for r in runs]):
                code, payload, _ = self.leave(runs)
                self.assert_refused(code, payload)

    def test_CLI_WORKFLOW_AC05_runs_before_reentering_do_not_count(self) -> None:
        # CLI-WORKFLOW-AC05: only runs since the spec last entered implementing count.
        history = [*path_to("reviewing"), entry("reviewing", "implementing")]
        old = green_runs(len(path_to("implementing")))
        code, payload, _ = self.leave(old, history=history)
        self.assert_refused(code, payload)
        code, payload, _ = self.leave([*old, *green_runs(len(history))], history=history)
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC05_return_from_blocked_keeps_runs(self) -> None:
        # CLI-WORKFLOW-AC05: coming back from blocked is not a new entry into implementing.
        base = path_to("implementing")
        history = [*base, entry("implementing", "blocked"), entry("blocked", "implementing")]
        code, payload, _ = self.leave(green_runs(len(base)), history=history)
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC05_red_green_can_be_forced(self) -> None:
        # CLI-WORKFLOW-AC05 (with CLI-APPROVE-AC04): forced with a note naming the finding.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        code, payload = self.cli(
            root, "state", "set", SPEC, "reviewing", "--force", "--note", "F3 is a refactor"
        )
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["forced"])

    def test_CLI_WORKFLOW_AC05_testrun_red_then_green_end_to_end(self) -> None:
        # CLI-WORKFLOW-AC05 with CLI-WORKFLOW-AC04: recorded runs satisfy the guard.
        # The green run uses the red run's command (step-1-4 item 15): the code changed.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd("import pathlib, sys; sys.exit(0 if pathlib.Path('ok').exists() else 1)")
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "red", "--cmd", command)
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 1, payload)
        (root / "ok").write_text("", encoding="utf-8")
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green", "--cmd", command)
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC05_bad_move_index_is_no_counted_red_run(self) -> None:
        # CLI-WORKFLOW-AC05: a red run whose `move_index` is no number does not
        # count, and does not end the green run with an internal error.
        root = self.project()
        history = path_to("implementing")
        command = py_cmd("pass")
        for bad in ("3", None, [1]):
            run = {"phase": "red", "command": command, "matched": True, "move_index": bad}
            write_state(root, SPEC, state="implementing", history=history, runs=[run])
            with self.subTest(move_index=bad):
                code, out, err = run_cli(
                    ["testrun", SPEC, "--phase", "green", "--cmd", command, "--root", str(root)]
                )
                self.assertEqual(code, 0, err)
                self.assertIn("no failing red run yet", out)


# --- CLI-WORKFLOW-AC06: status -----------------------------------------------


def blocker_sarif(spec_id: str) -> str:
    """Builds a `review.sarif` with one open blocker finding.

    Args:
        spec_id: The spec the finding belongs to.

    Returns:
        The SARIF text.
    """
    from specone.findings import sarif_log

    finding = {
        "id": "F1",
        "lens": "security",
        "severity": "blocker",
        "slug": "sql-injection",
        "file": "src/app.py",
        "line": 3,
        "ac": ac_ids(spec_id, 1)[0],
        "summary": "Query built from input",
        "evidence": "line 3",
        "verified": False,
        "cwe": None,
        "fix": None,
        "status": "open",
        "first_seen": "2026-12-01T09:00:00Z",
        "fixed_at": None,
        "waiver": None,
    }
    return json.dumps(sarif_log([finding], run_properties={"spec": spec_id}), indent=2)


class StatusAC06Test(WorkflowCase):
    """CLI-WORKFLOW-AC06: `specone status --json`."""

    def status_project(self) -> Path:
        """Writes a project with one spec per `waiting_for` value.

        Returns:
            The project root.
        """
        files: dict[str, str | bytes] = {}
        for spec_id in ("ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT"):
            files[spec_rel(spec_id)] = spec_md(spec_id)
        files[spec_rel("ECHO")] = spec_md("ECHO", open_questions=["Who?", "When?"], status="active")
        files[spec_rel("ECHO", "design.md")] = design_md("ECHO", ac_ids("ECHO", 2), done=1, total=3)
        files[spec_rel("BRAVO", "review-request.md")] = "Please review.\n"
        for spec_id in ("ALPHA", "CHARLIE", "DELTA"):
            files[spec_rel(spec_id, "review.sarif")] = blocker_sarif(spec_id)
        files["tests/test_echo.py"] = f"# covers {ac_ids('ECHO', 1)[0]}\n"
        root = make_project(self.tmp(), files)
        write_state(
            root,
            "ALPHA",
            state="blocked",
            blocked_from="implementing",
            question="Which DB?",
            history=path_to("implementing"),
        )
        write_state(root, "BRAVO", state="spec_review", history=path_to("spec_review"))
        write_state(root, "CHARLIE", state="spec_review", history=path_to("spec_review"))
        write_state(root, "DELTA", state="reviewing", lane="quick", history=path_to("reviewing"))
        write_state(root, "FOXTROT", state="approved", history=path_to("approved"))
        # LEGACY-SPECS-AC02: a spec with no state.json is legacy; ECHO is a pipeline draft.
        write_state(root, "ECHO", state="draft")
        return root

    def rows(self, root: Path) -> dict[str, dict[str, Any]]:
        """Runs `specone status --json` and indexes the rows by ID.

        Args:
            root: The project root.

        Returns:
            Spec ID to its row.
        """
        return status_rows(self, root)

    def test_CLI_WORKFLOW_AC06_status_fields_and_schema(self) -> None:
        # CLI-WORKFLOW-AC06: every row has the listed fields with the right values.
        rows = self.rows(self.status_project())
        self.assertEqual(set(rows), {"ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT"})
        echo = rows["ECHO"]
        self.assertEqual(echo["title"], "A test spec")
        self.assertEqual(echo["status"], "active")
        self.assertEqual((echo["state"], echo["lane"]), ("draft", "full"))
        self.assertEqual(echo["acs"], 2)
        self.assertEqual(echo["tested_acs"], 1)
        self.assertEqual(echo["open_questions"], 2)
        self.assertEqual((echo["tasks_done"], echo["tasks_total"]), (1, 3))
        self.assertEqual(echo["waiting_for"], "none")
        self.assertEqual(rows["FOXTROT"]["waiting_for"], "build")
        self.assertEqual(rows["FOXTROT"]["state"], "approved")
        delta = rows["DELTA"]
        self.assertEqual((delta["state"], delta["lane"]), ("reviewing", "quick"))
        self.assertEqual(delta["status"], "draft")
        self.assertEqual(delta["tested_acs"], 0)
        self.assertEqual(delta["open_questions"], 0)

    def test_CLI_WORKFLOW_AC06_tasks_null_without_design(self) -> None:
        # CLI-WORKFLOW-AC06: tasks_done and tasks_total are null without design.md.
        rows = self.rows(self.status_project())
        for spec_id in ("ALPHA", "BRAVO", "CHARLIE", "DELTA"):
            self.assertIsNone(rows[spec_id]["tasks_done"], spec_id)
            self.assertIsNone(rows[spec_id]["tasks_total"], spec_id)

    def test_CLI_WORKFLOW_AC06_waiting_for_order(self) -> None:
        # CLI-WORKFLOW-AC06: the first that applies: blocked_question, developer_review,
        # approval, open_blockers, build, none (ALPHA and CHARLIE also have open blockers).
        rows = self.rows(self.status_project())
        got = {spec_id: row["waiting_for"] for spec_id, row in rows.items()}
        self.assertEqual(
            got,
            {
                "ALPHA": "blocked_question",
                "BRAVO": "developer_review",
                "CHARLIE": "approval",
                "DELTA": "open_blockers",
                "ECHO": "none",
                "FOXTROT": "build",
            },
        )

    def test_CLI_WORKFLOW_AC06_waiting_for_function(self) -> None:
        # CLI-WORKFLOW-AC06: the WAITING order is public and fixed.
        from specone.status import WAITING

        self.assertEqual(
            WAITING,
            ("blocked_question", "developer_review", "approval", "open_blockers", "build", "none"),
        )

    def test_CLI_WORKFLOW_AC06_no_specs_empty_list(self) -> None:
        # CLI-WORKFLOW-AC06: with no specs, specs is empty and the exit code is 0.
        root = make_project(self.tmp(), {})
        code, payload = self.cli(root, "status")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "status-1")
        self.assertEqual(payload["specs"], [])
        code, out, err = run_cli(["status", "--root", str(root)])
        self.assertEqual(code, 0, out + err)
        self.assertIn("no specs", out)

    def test_CLI_WORKFLOW_AC06_text_lists_each_spec(self) -> None:
        # CLI-WORKFLOW-AC06: text mode prints one line per spec with waiting_for.
        root = self.status_project()
        code, out, err = run_cli(["status", "--root", str(root)])
        self.assertEqual(code, 0, out + err)
        for spec_id, waiting in (
            ("ALPHA", "blocked_question"),
            ("ECHO", "none"),
            ("FOXTROT", "build"),
        ):
            line = next(ln for ln in out.splitlines() if ln.startswith(spec_id))
            self.assertIn(waiting, line)

    def test_CLI_WORKFLOW_AC06_text_shows_state_next_to_status(self) -> None:
        # CLI-WORKFLOW-AC06 (step-1-7 item 14), amended by E2E-FIXES-AC08: the
        # text table drops the SPEC STATUS column (ID, STATE, LANE, TESTED,
        # WAITING FOR); --json keeps each spec's front-matter `status`.
        root = make_project(self.tmp(), {spec_rel(SPEC): spec_md(SPEC)})
        write_state(root, SPEC, state="approved", history=path_to("approved"))
        code, out, err = run_cli(["status", "--root", str(root)])
        self.assertEqual(code, 0, out + err)
        header, line = (
            out.splitlines()[0],
            next(ln for ln in out.splitlines() if ln.startswith(SPEC)),
        )
        self.assertEqual(header.split()[:3], ["ID", "STATE", "LANE"])
        self.assertNotIn("SPEC STATUS", header)
        self.assertEqual(line.split()[:2], [SPEC, "approved"])
        self.assertNotIn("draft", line)
        code, out, _err = run_cli(["status", "--root", str(root), "--json"])
        self.assertNotIn("STATUS", out)
        self.assertEqual([row["status"] for row in json.loads(out)["specs"]], ["draft"])

    def test_CLI_WORKFLOW_AC06_adopted_spec_marked_with_host_tool(self) -> None:
        # CLI-WORKFLOW-AC06: a generated spec has adopted true and waiting_for none;
        # the text marks it adopted with its host tool, not a pipeline step.
        (ac,) = ac_ids("SK001-LOGIN", 1)
        generated = (
            "---\nid: SK001-LOGIN\ntitle: Login\nstatus: active\nowner: spec-kit\n"
            "generated: specone adopt\nsource: specs/001-login/spec.md\n---\n\n# Login\n\n"
            f"## Purpose\n\nx\n\n## Acceptance criteria\n\n### {ac}: One\n\n"
            "- **Given** a\n- **When** b\n- **Then** c\n\n## History\n\n- x\n"
        )
        files: dict[str, str | bytes] = {
            spec_rel("SK001-LOGIN"): generated,
            spec_rel(SPEC): spec_md(SPEC),
        }
        root = make_project(self.tmp(), files)
        rows = self.rows(root)
        self.assertTrue(rows["SK001-LOGIN"]["adopted"])
        self.assertEqual(rows["SK001-LOGIN"]["waiting_for"], "none")
        self.assertFalse(rows[SPEC]["adopted"])
        code, out, err = run_cli(["status", "--root", str(root)])
        self.assertEqual(code, 0, out + err)
        line = next(ln for ln in out.splitlines() if ln.startswith("SK001-LOGIN"))
        self.assertIn("adopted (Spec Kit)", line)
        self.assertNotIn("draft", line)


class StatusOrderPluginBaseAC04Test(WorkflowCase):
    """PLUGIN-BASE-AC04: `/specone:status` rows come in the CLI's order."""

    def test_PLUGIN_BASE_AC04_status_rows_waiting_first_then_by_id(self) -> None:
        # PLUGIN-BASE-AC04: rows with something waiting come first, then the rest,
        # each group by ID (the skill keeps this order; it does not sort itself).
        files: dict[str, str | bytes] = {
            spec_rel(spec_id): spec_md(spec_id) for spec_id in ("ALPHA", "BRAVO", "MIKE", "ZULU")
        }
        root = make_project(self.tmp(), files)
        write_state(
            root,
            "ZULU",
            state="blocked",
            blocked_from="implementing",
            question="Which DB?",
            history=path_to("implementing"),
        )
        write_state(root, "MIKE", state="spec_review", history=path_to("spec_review"))
        code, payload = self.cli(root, "status")
        self.assertEqual(code, 0, payload)
        got = [(row["id"], row["waiting_for"]) for row in payload["specs"]]
        self.assertEqual(
            got,
            [
                ("MIKE", "approval"),
                ("ZULU", "blocked_question"),
                ("ALPHA", "none"),
                ("BRAVO", "none"),
            ],
        )
        code, out, err = run_cli(["status", "--root", str(root)])
        self.assertEqual(code, 0, out + err)
        firsts = [ln.split()[0] for ln in out.splitlines()[1:]]
        self.assertEqual(firsts, ["MIKE", "ZULU", "ALPHA", "BRAVO"])

    def test_PLUGIN_BASE_AC04_status_all_or_none_waiting_sorted_by_id(self) -> None:
        # PLUGIN-BASE-AC04: with nobody waiting (or everyone), the order is by ID.
        files: dict[str, str | bytes] = {
            spec_rel(spec_id): spec_md(spec_id) for spec_id in ("CHARLIE", "ALPHA", "BRAVO")
        }
        root = make_project(self.tmp(), files)
        code, payload = self.cli(root, "status")
        self.assertEqual([r["id"] for r in payload["specs"]], ["ALPHA", "BRAVO", "CHARLIE"])
        for spec_id in ("ALPHA", "BRAVO", "CHARLIE"):
            write_state(root, spec_id, state="spec_review", history=path_to("spec_review"))
        code, payload = self.cli(root, "status")
        self.assertEqual(code, 0, payload)
        self.assertEqual([r["id"] for r in payload["specs"]], ["ALPHA", "BRAVO", "CHARLIE"])
        self.assertEqual({r["waiting_for"] for r in payload["specs"]}, {"approval"})

    def test_PLUGIN_BASE_AC04_no_specs_gives_empty_list(self) -> None:
        # PLUGIN-BASE-AC04: with no specs the skill says "No specs yet"; the CLI gives [].
        root = make_project(self.tmp(), {})
        code, payload = self.cli(root, "status")
        self.assertEqual((code, payload["specs"]), (0, []))


class AcceptedWorkflowTest(WorkflowCase):
    """Owner-accepted recommendations of 2026-12-01 (CLI-WORKFLOW AC01, AC02, AC05, AC07)."""

    def test_CLI_WORKFLOW_AC01_owner_from_git_config(self) -> None:
        # CLI-WORKFLOW-AC01 (step-1-4 item 28): owner = git config user.name when set.
        from tests.git_support import git, git_env

        root = self.project()
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "config", "user.name", "Git Person")
            code, payload = self.cli(root, "new", "LOGIN", "--title", "Sign in")
        self.assertEqual(code, 0, payload)
        text = (root / spec_rel("LOGIN")).read_text(encoding="utf-8")
        self.assertIn("owner: Git Person", text)

    def test_CLI_WORKFLOW_AC01_owner_falls_back_to_os_user(self) -> None:
        # CLI-WORKFLOW-AC01: outside git (or no user.name) the OS user name is used.
        from tests.git_support import git_env

        root = self.project()
        env = git_env({"GIT_CEILING_DIRECTORIES": str(root.parent)})
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch("getpass.getuser", return_value="osuser"),
        ):
            code, payload = self.cli(root, "new", "LOGIN", "--title", "Sign in")
        self.assertEqual(code, 0, payload)
        text = (root / spec_rel("LOGIN")).read_text(encoding="utf-8")
        self.assertIn("owner: osuser", text)

    def test_CLI_WORKFLOW_AC02_quick_after_reopen_uses_previous_hashes(self) -> None:
        # CLI-WORKFLOW-AC02 (step-1-4 item 13): after spec_review, compare previous_ac_hashes.
        from specone.approve import ac_hashes

        root = self.project(spec=spec_md(SPEC, acs=3), design=False)
        path = root / spec_rel(SPEC)
        hashes = ac_hashes(parse_spec(path.read_text(encoding="utf-8"), path, root))
        first = sorted(hashes)[0]
        hashes[first] = "0" * 64
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 1, payload)
        self.assertEqual(len(payload["changed_acs"]), 3)
        write_state(
            root,
            SPEC,
            state="spec_review",
            history=path_to("spec_review"),
            previous_ac_hashes=hashes,
        )
        code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["changed_acs"], [first])

    def test_CLI_WORKFLOW_AC05_green_needs_the_red_command(self) -> None:
        # CLI-WORKFLOW-AC05 (step-1-4 item 15): `--cmd false` then `--cmd true` is refused.
        n = len(path_to("implementing"))
        red = {**run("red", matched=True, move_index=n), "command": "false"}
        green = {**run("green", matched=True, move_index=n), "command": "true"}
        root = self.project(config='[[apps]]\nname = "app"\npath = "."\ntest = "make test"\n')
        write_state(
            root, SPEC, state="implementing", history=path_to("implementing"), runs=[red, green]
        )
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 1, payload)
        found = [r for r in payload["refusals"] if r["code"] == "red_green_missing"]
        self.assertIn("the red run must use the configured test command", found[0]["message"])
        # CLI-WORKFLOW-AC05 (item 31): with a configured test, a red run counts only
        # with that command, so `--cmd false` red then any green is refused.
        for command in ("false", "make test"):
            with self.subTest(command=command):
                runs = [red, {**green, "command": command}]
                write_state(
                    root, SPEC, state="implementing", history=path_to("implementing"), runs=runs
                )
                code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
                self.assertEqual(code, 1, payload)
        configured_red = {**red, "command": "make test"}
        runs = [configured_red, {**green, "command": "make test"}]
        write_state(root, SPEC, state="implementing", history=path_to("implementing"), runs=runs)
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 0, payload)
        # Without a configured test, green with the red run's own command counts.
        root = self.project()
        runs = [red, {**green, "command": "false"}]
        write_state(root, SPEC, state="implementing", history=path_to("implementing"), runs=runs)
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC05_red_with_other_command_explained(self) -> None:
        # CLI-WORKFLOW-AC05: the refusal says the red run must use the configured test.
        n = len(path_to("implementing"))
        red = {**run("red", matched=True, move_index=n), "command": "pytest -k one"}
        green = {**run("green", matched=True, move_index=n), "command": "make test"}
        root = self.project(config='[[apps]]\nname = "app"\npath = "."\ntest = "make test"\n')
        write_state(
            root, SPEC, state="implementing", history=path_to("implementing"), runs=[red, green]
        )
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 1, payload)
        found = [r for r in payload["refusals"] if r["code"] == "red_green_missing"]
        self.assertIn("configured test command `make test`", found[0]["message"])

    def test_CLI_WORKFLOW_AC07_lane_reports_exceeded_size(self) -> None:
        # CLI-WORKFLOW-AC07 (step-1-5 item 1): exceeded_size never refuses.
        config = "[size]\nmax_acs = 2\nmax_estimated_files = 5\nmax_apps = 1\n"
        root = self.project(spec=spec_md(SPEC, acs=3, app="[api, web]"), config=config)
        write_state(root, SPEC, state="draft", history=path_to("draft"))
        code, payload = self.cli(root, "lane", SPEC, "full", "--estimated-files", "9")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "lane-1")
        self.assertEqual(
            payload["exceeded_size"],
            [
                {"limit": "size.max_acs", "max": 2, "actual": 3},
                {"limit": "size.max_apps", "max": 1, "actual": 2},
                {"limit": "size.max_estimated_files", "max": 5, "actual": 9},
            ],
        )
        code, payload = self.cli(root, "lane", SPEC, "full")
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            [e["limit"] for e in payload["exceeded_size"]], ["size.max_acs", "size.max_apps"]
        )
        code, payload = self.cli(root, "lane", SPEC, "quick", "--estimated-files", "1")
        self.assertEqual(code, 1, payload)
        self.assert_schema(payload, "lane-1")
        self.assertEqual(len(payload["exceeded_size"]), 2)

    def test_CLI_WORKFLOW_AC07_nothing_exceeded_and_defaults(self) -> None:
        # CLI-WORKFLOW-AC07: empty when no limit is exceeded; defaults 7 / 15 / 1.
        root = self.project()
        write_state(root, SPEC, state="draft", history=path_to("draft"))
        # The full lane: quick would now also check quick.max_files (AC02).
        code, payload = self.cli(root, "lane", SPEC, "full", "--estimated-files", "15")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["exceeded_size"], [])
        code, payload = self.cli(root, "lane", SPEC, "full", "--estimated-files", "16")
        self.assertEqual(payload["exceeded_size"][0]["limit"], "size.max_estimated_files")
        code, _out, _err = run_cli(
            ["lane", SPEC, "full", "--estimated-files", "-1", "--root", str(root)]
        )
        self.assertEqual(code, 2)


class QuickCheckAC08Test(WorkflowCase):
    """CLI-WORKFLOW-AC08: `specone lane <id> quick --check` counts changed files."""

    def git_project(self, changed: int) -> Path:
        """Builds a git project on `specone/demo` with files changed since `main`.

        Args:
            changed: How many source files to change on the branch.

        Returns:
            The project root.
        """
        from tests.git_support import git

        root = self.project(design=False)
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        git(root, "checkout", "-q", "-b", "specone/demo")
        for num in range(changed):
            (root / f"src{num}.py").write_text("x = 1\n", encoding="utf-8")
        (root / spec_rel(SPEC, "notes.md")).write_text("x\n", encoding="utf-8")
        write_state(root, SPEC, state="implementing", lane="quick", history=path_to("implementing"))
        return root

    def test_CLI_WORKFLOW_AC08_check_counts_files_without_changing_lane(self) -> None:
        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_project(2)
            before = read_state(root, SPEC)
            code, payload = self.cli(root, "lane", SPEC, "quick", "--check")
            self.assertEqual(code, 0, payload)
            self.assert_schema(payload, "lane-1")
            self.assertTrue(payload["check"])
            self.assertEqual(
                payload["limits"],
                [
                    {"limit": "quick.max_acs", "max": 2, "actual": 2},
                    {"limit": "quick.max_apps", "max": 1, "actual": 0},
                    {"limit": "quick.max_files", "max": 3, "actual": 2},
                ],
            )
            self.assertEqual(read_state(root, SPEC), before)
            root = self.git_project(4)
            code, payload = self.cli(root, "lane", SPEC, "quick", "--check")
            self.assertEqual(code, 1, payload)
            self.assertEqual(
                payload["exceeded"], [{"limit": "quick.max_files", "max": 3, "actual": 4}]
            )
            self.assertEqual(read_state(root, SPEC)["lane"], "quick")

    def test_CLI_WORKFLOW_AC08_init_files_never_count(self) -> None:
        # CLI-WORKFLOW-AC08 (owner plan D1): files `specone init` wrote on the
        # branch (AGENTS.md, placed specone skills, .specone/**) are not counted.
        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_project(1)
            for rel in (
                "AGENTS.md",
                ".claude/skills/specone-spec/SKILL.md",
                ".agents/skills/specone-help/SKILL.md",
                ".specone/knowledge/common/patterns.md",
            ):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x\n", encoding="utf-8")
            (root / ".claude/skills/team-skill").mkdir(parents=True)
            (root / ".claude/skills/team-skill/SKILL.md").write_text("x\n", encoding="utf-8")
            _code, payload = self.cli(root, "lane", SPEC, "quick", "--check")
            files = [x for x in payload["limits"] if x["limit"] == "quick.max_files"]
            self.assertEqual(files[0]["actual"], 2, payload)  # src0.py and the team skill

    def test_CLI_WORKFLOW_AC08_tool_output_never_counts(self) -> None:
        # CLI-WORKFLOW-AC08 (recheck round 2 B3): caches and installed packages
        # a test run leaves behind are not feature files, even with no .gitignore.
        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.git_project(1)
            for rel in (
                "pkg/__pycache__/a.cpython-312.pyc",
                "tests/__pycache__/test_a.cpython-312.pyc",
                ".pytest_cache/v/cache/nodeids",
                "node_modules/left-pad/index.js",
                "pkg/stray.pyc",
                ".DS_Store",
            ):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x\n", encoding="utf-8")
            _code, payload = self.cli(root, "lane", SPEC, "quick", "--check")
            files = [x for x in payload["limits"] if x["limit"] == "quick.max_files"]
            self.assertEqual(files[0]["actual"], 1, payload)  # src0.py only

    def test_CLI_WORKFLOW_AC08_outside_git_files_null(self) -> None:
        from tests.git_support import git_env

        root = self.project(design=False)
        write_state(root, SPEC, state="implementing", lane="quick", history=path_to("implementing"))
        env = git_env({"GIT_CEILING_DIRECTORIES": str(root.parent)})
        with mock.patch.dict(os.environ, env, clear=True):
            code, payload = self.cli(root, "lane", SPEC, "quick", "--check")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "lane-1")
        files = [x for x in payload["limits"] if x["limit"] == "quick.max_files"]
        self.assertEqual(files, [{"limit": "quick.max_files", "max": 3, "actual": None}])
        code, _out, _err = run_cli(["lane", SPEC, "full", "--check", "--root", str(root)])
        self.assertEqual(code, 2)


# --- D1 (owner plan 2026-12-02): per-spec test command, collection errors ----


def with_test(spec_text: str, command: str) -> str:
    """Adds a `test:` field to a spec's front matter.

    Args:
        spec_text: The spec text.
        command: The test command.

    Returns:
        The spec text with `test: "<command>"` after the owner line.
    """
    head, sep, rest = spec_text.partition("\nowner: ")
    line, nl, tail = rest.partition("\n")
    return f"{head}{sep}{line}{nl}test: '{command}'\n{tail}"


class SpecTestCommandTest(WorkflowCase):
    """CLI-WORKFLOW-AC04, AC05, AC03: a spec's own `test` command."""

    def test_CLI_WORKFLOW_AC04_spec_test_runs_before_app_test(self) -> None:
        # CLI-WORKFLOW-AC04: no --cmd: the spec's `test` runs, not [[apps]].test.
        spec_cmd = py_cmd("print(42)")
        app_cmd = py_cmd("import sys; sys.exit(9)")
        config = f'[[apps]]\nname = "app"\npath = "."\ntest = \'{app_cmd}\'\n'
        root = self.project(spec=with_test(spec_md(SPEC), spec_cmd), config=config)
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green")
        self.assertEqual(code, 0, payload)
        # CLI-HARDENING-AC08: the stored command has local paths masked.
        self.assertEqual(payload["run"]["command"], mask_local_paths(spec_cmd, root))
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green", "--cmd", app_cmd)
        # --cmd still wins
        self.assertEqual(payload["run"]["command"], mask_local_paths(app_cmd, root))

    def test_CLI_WORKFLOW_AC05_spec_test_counts_for_red_and_green(self) -> None:
        # CLI-WORKFLOW-AC05: with an app test that cannot run locally, red and
        # green runs of the spec's `test` count.
        config = '[[apps]]\nname = "app"\npath = "."\ntest = "make test"\n'
        root = self.project(
            spec=with_test(spec_md(SPEC), "pytest tests/test_demo.py"), config=config
        )
        n = len(path_to("implementing"))
        red = {**run("red", matched=True, move_index=n), "command": "pytest tests/test_demo.py"}
        green = {**run("green", matched=True, move_index=n), "command": "pytest tests/test_demo.py"}
        write_state(
            root, SPEC, state="implementing", history=path_to("implementing"), runs=[red, green]
        )
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 0, payload)
        # Another command for red still does not count.
        other = {**red, "command": "false"}
        write_state(
            root, SPEC, state="implementing", history=path_to("implementing"), runs=[other, green]
        )
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 1, payload)
        found = [r for r in payload["refusals"] if r["code"] == "red_green_missing"]
        self.assertIn("`pytest tests/test_demo.py`", found[0]["message"])

    def test_CLI_WORKFLOW_AC03_verify_run_of_spec_test_counts(self) -> None:
        # CLI-WORKFLOW-AC03: the done guard accepts a verify run of the spec's `test`.
        config = '[[apps]]\nname = "app"\npath = "."\ntest = "make test"\n'
        root = self.project(
            spec=with_test(spec_md(SPEC), "pytest -q"),
            config=config,
            extra={"tests/test_demo.py": f"# covers {AC1} and {AC2}\n"},
        )
        history = path_to("verifying")
        verify = {**run("verify", matched=True, move_index=len(history)), "command": "pytest -q"}
        write_state(root, SPEC, state="verifying", history=history, runs=[verify])
        _code, payload = self.cli(root, "state", "set", SPEC, "done")
        self.assertNotIn("done_verify_missing", self.codes(payload["refusals"]))

    def test_CLI_WORKFLOW_AC04_test_field_must_be_text(self) -> None:
        # CLI-WORKFLOW-AC04: `test` as a list is a validation error `test_invalid`.
        text = spec_md(SPEC).replace("\nowner: ", "\ntest: [a, b]\nowner: ", 1)
        root = self.project(spec=text)
        code, payload = self.cli(root, "validate", SPEC)
        self.assertEqual(code, 1, payload)
        self.assertIn("test_invalid", [i["code"] for i in payload["issues"]])


class CollectionErrorTest(WorkflowCase):
    """CLI-WORKFLOW-AC04: a red run that failed at collection never counts."""

    def red(self, command: str) -> tuple[int, dict[str, Any]]:
        """Records a red run in implementing.

        Args:
            command: The test command.

        Returns:
            The exit code and the payload.
        """
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        return self.cli(root, "testrun", SPEC, "--phase", "red", "--cmd", command)

    def test_CLI_WORKFLOW_AC04_collection_errors_are_not_red(self) -> None:
        # CLI-WORKFLOW-AC04: pytest exit 2-5, node and unittest import errors.
        cases = {
            "pytest exit 2": py_cmd("import sys; sys.exit(2)") + " pytest",
            "pytest exit 3": py_cmd("import sys; sys.exit(3)") + " pytest",
            "pytest exit 4": py_cmd("import sys; sys.exit(4)") + " pytest",
            "pytest exit 5": py_cmd("import sys; sys.exit(5)") + " pytest",
            "errors during collection": py_cmd(
                "import sys; print('1 error during collection'); "
                "print('!! Interrupted: 1 errors during collection !!'); sys.exit(1)"
            ),
            "jest": py_cmd("import sys; print('Test suite failed to run'); sys.exit(1)"),
            "node": py_cmd("import sys; print('Error: Cannot find module ./todo'); sys.exit(1)"),
            "unittest": py_cmd(
                "import sys; print('ImportError: Failed to import test module: t'); sys.exit(1)"
            ),
            "collecting": py_cmd("import sys; print('ERROR collecting tests/t.py'); sys.exit(1)"),
        }
        for name, command in cases.items():
            with self.subTest(name=name):
                code, payload = self.red(command)
                self.assertEqual(code, 1, payload)
                self.assert_schema(payload, "testrun-1")
                self.assertFalse(payload["run"]["matched"])
                self.assertTrue(payload["run"]["collection_error"])

    def printing(self, output: str) -> str:
        """Builds a command that prints a text and exits 1.

        Args:
            output: The text to print (any characters).

        Returns:
            The command line.
        """
        encoded = base64.b64encode(output.encode()).decode()
        return py_cmd(
            f"import base64, sys; print(base64.b64decode('{encoded}').decode()); sys.exit(1)"
        )

    def test_CLI_WORKFLOW_AC04_syntax_error_at_load_is_not_red(self) -> None:
        # CLI-WORKFLOW-AC04 (recheck round 2 B2): a test file that does not compile.
        outputs = {
            "unittest": (
                "Traceback (most recent call last):\n"
                '  File "/usr/lib/python3/unittest/loader.py", line 141, in loadTestsFromName\n'
                "    module = __import__(module_name)\n"
                '  File "/p/tests/test_x.py", line 1\n'
                "SyntaxError: invalid syntax\n"
            ),
            "node cjs": (
                "SyntaxError: Unexpected token ';'\n"
                "    at wrapSafe (node:internal/modules/cjs/loader:1900:18)\n"
            ),
            "node esm": (
                "SyntaxError: Identifier 'x' has already been declared\n"
                "    at compileSourceTextModule (node:internal/modules/esm/utils:356:16)\n"
            ),
        }
        for name, output in outputs.items():
            with self.subTest(name=name):
                code, payload = self.red(self.printing(output))
                self.assertEqual(code, 1, payload)
                self.assertFalse(payload["run"]["matched"])
                self.assertTrue(payload["run"]["collection_error"])

    def test_CLI_WORKFLOW_AC04_syntax_error_inside_a_test_is_red(self) -> None:
        # CLI-WORKFLOW-AC04: JSON.parse in a test throws SyntaxError; that is a real failure.
        output = "SyntaxError [Error]: Expected property name\n      at JSON.parse (<anonymous>)\n"
        code, payload = self.red(self.printing(output))
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["run"]["matched"])
        self.assertFalse(payload["run"]["collection_error"])

    def test_CLI_WORKFLOW_AC04_assertion_failures_are_red(self) -> None:
        # CLI-WORKFLOW-AC04: assertion failures (pytest exit 1 too) count as red.
        for command in (
            py_cmd("import sys; print('AssertionError: 1 != 2'); sys.exit(1)") + " pytest",
            py_cmd("import sys; print('not ok 1 ERR_ASSERTION'); sys.exit(1)"),
        ):
            with self.subTest(command=command):
                code, payload = self.red(command)
                self.assertEqual(code, 0, payload)
                self.assertTrue(payload["run"]["matched"])
                self.assertFalse(payload["run"]["collection_error"])

    def test_CLI_WORKFLOW_AC04_collection_error_note(self) -> None:
        # CLI-WORKFLOW-AC04: the text output says why the run does not count.
        root = self.project()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"))
        command = py_cmd("import sys; print('ERR_MODULE_NOT_FOUND'); sys.exit(1)")
        code, out, _err = run_cli(
            ["testrun", SPEC, "--phase", "red", "--cmd", command, "--root", str(root)]
        )
        self.assertEqual(code, 1, out)
        self.assertIn("collection or import error", out)


if __name__ == "__main__":
    unittest.main()
