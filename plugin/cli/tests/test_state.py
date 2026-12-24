"""Tests for the pipeline state machine and `specone state` (spec: CLI-STATE).

`specone.state` is imported inside the tests, so a missing module fails only the
tests that need it. Tests run through `specone.cli.main`, which imports every
command module, so fixtures satisfy the guards of other modules: a
`design.md` covering every AC (plan guard), `green_runs` (red/green guard)
and no `approval` (stale-approval guard).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from specone.command import SpeconeError
from specone.project import load_project
from tests.flow_support import (
    ac_ids,
    design_md,
    green_runs,
    json_out,
    read_state,
    spec_md,
    spec_rel,
    state_file,
    write_state,
)
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SPEC = "DEMO"
OTHER = "OTHERSPEC"
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SRC = Path(__file__).resolve().parents[1] / "src"
ACTIVE = ("draft", "spec_review", "approved", "planned", "implementing", "reviewing", "verifying")


class StateCase(unittest.TestCase):
    """Base class: a temporary project with one or two specs."""

    def project(self, *, design: bool = True, two: bool = False) -> Path:
        """Writes a temporary project.

        Args:
            design: Whether `DEMO` gets a `design.md` covering every AC.
            two: Whether a second spec `OTHERSPEC` is added.

        Returns:
            The resolved project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        files: dict[str, str | bytes] = {spec_rel(SPEC): spec_md(SPEC)}
        if design:
            files[spec_rel(SPEC, "design.md")] = design_md(SPEC, ac_ids(SPEC, 2))
        if two:
            files[spec_rel(OTHER)] = spec_md(OTHER)
        return make_project(tmp, files)

    def move(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone state set` with JSON output.

        Args:
            root: The project root.
            *args: Arguments after `state set`.

        Returns:
            The exit code and the payload.
        """
        return json_out(["state", "set", *args, "--root", str(root)])

    def assert_schema(self, payload: Mapping[str, Any], name: str) -> None:
        """Checks a payload against a schema in docs/schemas.

        Args:
            payload: The JSON payload.
            name: The schema name, for example `move-1`.
        """
        self.assertEqual(check(dict(payload), load_schema(name)), [], payload)


class AllowedAndRefusedMoves(StateCase):
    """CLI-STATE-AC01: allowed and refused moves."""

    def test_CLI_STATE_AC01_allowed_move_adds_history(self) -> None:
        root = self.project()
        write_state(root, SPEC)
        code, payload = self.move(root, SPEC, "spec_review", "--by", "anna", "--note", "ready")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "move-1")
        self.assertEqual(payload["schema"], "specone.move/1")
        self.assertTrue(payload["moved"])
        self.assertEqual((payload["from"], payload["to"]), ("draft", "spec_review"))
        self.assertFalse(payload["rework"])
        self.assertFalse(payload["forced"])
        saved = read_state(root, SPEC)
        self.assertEqual(saved["schema_version"], 1)
        self.assertEqual(saved["state"], "spec_review")
        entry = saved["history"][-1]
        self.assertEqual(entry["from"], "draft")
        self.assertEqual(entry["to"], "spec_review")
        self.assertEqual(entry["by"], "anna")
        self.assertEqual(entry["note"], "ready")
        self.assertFalse(entry["rework"])
        self.assertFalse(entry["forced"])
        self.assertRegex(entry["at"], ISO_Z)

    def test_CLI_STATE_AC01_moved_lists_allowed_from_new_state(self) -> None:
        # CLI-STATE-AC01: after a move, `allowed` lists the next states from the new state.
        root = self.project()
        write_state(root, SPEC)
        code, payload = self.move(root, SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["allowed"], ["draft", "approved", "blocked", "cancelled"])

    def test_CLI_STATE_AC01_move_without_state_file_starts_from_draft(self) -> None:
        root = self.project()
        code, payload = self.move(root, SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        saved = read_state(root, SPEC)
        self.assertEqual(saved["state"], "spec_review")
        self.assertEqual(saved["history"][-1]["by"], "specone")
        self.assertEqual(saved["history"][-1]["note"], "")

    def test_CLI_STATE_AC01_backward_move_is_rework(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="reviewing")
        code, payload = self.move(root, SPEC, "implementing", "--note", "fix review")
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["rework"])
        entry = read_state(root, SPEC)["history"][-1]
        self.assertEqual((entry["from"], entry["to"]), ("reviewing", "implementing"))
        self.assertTrue(entry["rework"])

    def test_CLI_STATE_AC01_backward_table_marks_rework(self) -> None:
        from specone.state import is_rework

        for frm, to in [
            ("spec_review", "draft"),
            ("approved", "spec_review"),
            ("planned", "spec_review"),
            ("implementing", "spec_review"),
            ("reviewing", "spec_review"),
            ("verifying", "spec_review"),
            ("reviewing", "implementing"),
            ("verifying", "implementing"),
            ("implementing", "planned"),
            ("done", "draft"),
        ]:
            with self.subTest(frm=frm, to=to):
                self.assertTrue(is_rework(frm, to))
        forward = [
            ("draft", "spec_review"),
            ("planned", "implementing"),
            ("reviewing", "verifying"),
        ]
        for frm, to in forward:
            with self.subTest(frm=frm, to=to):
                self.assertFalse(is_rework(frm, to))

    def test_CLI_STATE_AC01_refused_move_lists_allowed_and_keeps_file(self) -> None:
        root = self.project()
        path = write_state(root, SPEC)
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "implementing", "--note", "skip")
        self.assertEqual(code, 1, payload)
        self.assert_schema(payload, "move-1")
        self.assertFalse(payload["moved"])
        self.assertEqual(payload["allowed"], ["spec_review", "blocked", "cancelled"])
        self.assertEqual([r["code"] for r in payload["refusals"]], ["not_allowed"])
        self.assertFalse(payload["refusals"][0]["forceable"])
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_STATE_AC01_refused_move_text_lists_allowed(self) -> None:
        root = self.project()
        write_state(root, SPEC)
        code, out, _err = run_cli(["state", "set", SPEC, "done", "--root", str(root)])
        self.assertEqual(code, 1)
        self.assertIn("allowed", out)
        self.assertIn("spec_review", out)
        self.assertIn(f"specone state set {SPEC} spec_review", out)
        # CLI-STATE-AC01: the refused target is not allowed, so no "allowed moves" line
        # repeats the next step, and the old "transition table" wording is gone.
        self.assertNotIn("transition table", out)

    def test_CLI_STATE_AC01_move_to_same_state_is_refused(self) -> None:
        root = self.project()
        path = write_state(root, SPEC, state="planned")
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "planned")
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["refusals"][0]["code"], "not_allowed")
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_STATE_AC01_unknown_state_name_is_usage_error(self) -> None:
        root = self.project()
        code, payload = self.move(root, SPEC, "shipped")
        self.assertEqual(code, 2, payload)
        self.assertIn("shipped", payload["error"])

    def test_CLI_STATE_AC01_force_without_note_is_usage_error(self) -> None:
        root = self.project()
        path = write_state(root, SPEC)
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "spec_review", "--force")
        self.assertEqual(code, 2, payload)
        self.assertIn("--note", payload["error"])
        self.assertEqual(path.read_bytes(), before)


class BlockedCancelledDone(StateCase):
    """CLI-STATE-AC02: blocked, cancelled and done."""

    def test_CLI_STATE_AC02_blocked_stores_origin_and_question(self) -> None:
        for active in ACTIVE:
            with self.subTest(state=active):
                root = self.project()
                write_state(root, SPEC, state=active)
                code, payload = self.move(root, SPEC, "blocked", "--question", "Which DB?")
                self.assertEqual(code, 0, payload)
                saved = read_state(root, SPEC)
                self.assertEqual(saved["state"], "blocked")
                self.assertEqual(saved["blocked_from"], active)
                self.assertEqual(saved["question"], "Which DB?")

    def test_CLI_STATE_AC02_secret_values_masked_in_note_and_question(self) -> None:
        # CLI-STATE-AC02 (security recheck round 3): the state file is committed,
        # so a secret value in a note or question is masked before it is written.
        root = self.project()
        write_state(root, SPEC, state="implementing")
        token = "ghp_" + "Q7w6" * 9
        code, payload = self.move(root, SPEC, "blocked", "--question", f"Is {token} ok?")
        self.assertEqual(code, 0, payload)
        code, payload = self.move(
            root, SPEC, "implementing", "--note", "password=hunter2hunter2 used"
        )
        self.assertEqual(code, 0, payload)
        saved = json.dumps(read_state(root, SPEC))
        self.assertNotIn(token, saved)
        self.assertNotIn("hunter2hunter2", saved)

    def test_CLI_STATE_AC02_blocked_without_question_is_usage_error(self) -> None:
        root = self.project()
        path = write_state(root, SPEC, state="implementing")
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "blocked")
        self.assertEqual(code, 2, payload)
        self.assertIn("--question", payload["error"])
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_STATE_AC02_question_with_other_state_is_usage_error(self) -> None:
        root = self.project()
        write_state(root, SPEC)
        code, payload = self.move(root, SPEC, "spec_review", "--question", "Why?")
        self.assertEqual(code, 2, payload)
        self.assertIn("--question", payload["error"])

    def test_CLI_STATE_AC02_from_blocked_only_origin_or_cancelled(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="implementing", runs=green_runs(0))
        code, payload = self.move(root, SPEC, "blocked", "--question", "Which DB?")
        self.assertEqual(code, 0, payload)
        path = state_file(root, SPEC)
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "reviewing", "--note", "answered")
        self.assertEqual(code, 1, payload)
        # CLI-STATE-AC02 (step-1-5 item 17b): spec_review is a rework move from blocked.
        self.assertEqual(payload["allowed"], ["spec_review", "implementing", "cancelled"])
        self.assertEqual(path.read_bytes(), before)
        code, payload = self.move(root, SPEC, "implementing", "--note", "answered")
        self.assertEqual(code, 0, payload)
        saved = read_state(root, SPEC)
        self.assertEqual(saved["state"], "implementing")
        self.assertIsNone(saved["blocked_from"])
        self.assertIsNone(saved["question"])

    def test_CLI_STATE_AC02_blocked_can_be_cancelled(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="blocked", blocked_from="planned", question="Q?")
        code, payload = self.move(root, SPEC, "cancelled", "--note", "dropped")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "cancelled")

    def test_CLI_STATE_AC02_leaving_blocked_needs_note(self) -> None:
        # CLI-STATE-AC02 (step-1-4 item 20): leaving blocked without --note exits 2.
        root = self.project()
        path = write_state(root, SPEC, state="blocked", blocked_from="planned", question="Q?")
        before = path.read_bytes()
        for target, extra in (("planned", []), ("cancelled", []), ("planned", ["--note", " "])):
            with self.subTest(target=target, extra=extra):
                code, payload = self.move(root, SPEC, target, *extra)
                self.assertEqual(code, 2, payload)
                self.assertIn("--note", payload["error"])
                self.assertEqual(path.read_bytes(), before)
        code, payload = self.move(root, SPEC, "planned", "--note", "use Postgres")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["history"][-1]["note"], "use Postgres")

    def test_CLI_STATE_AC02_blocked_to_spec_review_is_rework(self) -> None:
        # CLI-STATE-AC02 (step-1-5 item 17b): blocked -> spec_review is allowed, as rework.
        from specone.state import allowed_moves, default_state, is_rework

        data = default_state(SPEC)
        data.update(state="blocked", blocked_from="planned")
        self.assertEqual(allowed_moves(data), ["spec_review", "planned", "cancelled"])
        data.update(blocked_from="spec_review")
        self.assertEqual(allowed_moves(data), ["spec_review", "cancelled"])
        self.assertTrue(is_rework("blocked", "spec_review", "planned"))
        self.assertFalse(is_rework("blocked", "spec_review", "draft"))
        self.assertFalse(is_rework("blocked", "planned", "planned"))

    def test_CLI_STATE_AC02_cancelled_allows_no_move(self) -> None:
        for target in ("draft", "spec_review", "implementing", "blocked", "done"):
            with self.subTest(target=target):
                root = self.project()
                path = write_state(root, SPEC, state="cancelled")
                before = path.read_bytes()
                extra = ["--question", "Q?"] if target == "blocked" else []
                code, payload = self.move(root, SPEC, target, *extra)
                self.assertEqual(code, 1, payload)
                self.assertEqual(payload["allowed"], [])
                self.assertEqual(path.read_bytes(), before)

    def test_CLI_STATE_AC02_done_allows_only_draft(self) -> None:
        root = self.project()
        path = write_state(root, SPEC, state="done")
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "spec_review")
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["allowed"], ["draft"])
        self.assertEqual(path.read_bytes(), before)
        code, payload = self.move(root, SPEC, "draft", "--note", "reopen")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "draft")

    def test_CLI_STATE_AC02_blocked_cancelled_done_exits(self) -> None:
        from specone.state import allowed_moves, default_state

        def state(name: str, **extra: Any) -> dict[str, Any]:
            data: dict[str, Any] = default_state(SPEC)
            data.update(state=name, **extra)
            return data

        self.assertEqual(allowed_moves(state("cancelled")), [])
        self.assertEqual(allowed_moves(state("done")), ["draft"])
        self.assertEqual(
            allowed_moves(state("blocked", blocked_from="reviewing", question="Q?")),
            ["spec_review", "reviewing", "cancelled"],
        )
        for active in ACTIVE:
            with self.subTest(state=active):
                moves = allowed_moves(state(active))
                self.assertIn("blocked", moves)
                self.assertIn("cancelled", moves)


class QuickLaneShortcuts(StateCase):
    """CLI-STATE-AC03: quick-lane shortcuts."""

    def test_CLI_STATE_AC03_quick_lane_shortcuts(self) -> None:
        root = self.project(design=False)
        write_state(root, SPEC, state="approved", lane="quick")
        code, payload = self.move(root, SPEC, "implementing", "--note", "quick start")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "implementing")

        root = self.project(design=False)
        write_state(root, SPEC, state="implementing", lane="quick", runs=green_runs(0))
        code, payload = self.move(root, SPEC, "verifying", "--note", "tests pass")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "verifying")

    def test_CLI_STATE_AC03_full_lane_refuses_shortcuts(self) -> None:
        root = self.project(design=False)
        path = write_state(root, SPEC, state="approved")
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "implementing")
        self.assertEqual(code, 1, payload)
        self.assertIn("planned", payload["allowed"])
        self.assertNotIn("implementing", payload["allowed"])
        self.assertEqual(path.read_bytes(), before)

        root = self.project(design=False)
        path = write_state(root, SPEC, state="implementing", runs=green_runs(0))
        before = path.read_bytes()
        code, payload = self.move(root, SPEC, "verifying")
        self.assertEqual(code, 1, payload)
        self.assertIn("reviewing", payload["allowed"])
        self.assertNotIn("verifying", payload["allowed"])
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_STATE_AC03_quick_back_to_approved_is_rework(self) -> None:
        from specone.state import allowed_moves, default_state, is_rework

        data = default_state(SPEC)
        data.update(state="implementing", lane="quick")
        self.assertIn("approved", allowed_moves(data))
        self.assertIn("verifying", allowed_moves(data))
        data.update(lane="full")
        self.assertNotIn("approved", allowed_moves(data))
        self.assertTrue(is_rework("verifying", "approved"))


class ReadState(StateCase):
    """CLI-STATE-AC04: read the state."""

    def test_CLI_STATE_AC04_get_and_list_match_schema(self) -> None:
        root = self.project(two=True)
        write_state(root, SPEC, state="planned", lane="quick")
        code, payload = json_out(["state", "get", SPEC, "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "state-1")
        self.assertEqual(payload["schema"], "specone.state/1")
        self.assertEqual(payload["id"], SPEC)
        self.assertEqual((payload["state"], payload["lane"]), ("planned", "quick"))
        for key in ("approval", "blocked_from", "question", "runs", "history"):
            self.assertIn(key, payload)

        code, payload = json_out(["state", "get", OTHER, "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "state-1")
        self.assertEqual((payload["state"], payload["lane"]), ("draft", "full"))
        self.assertIsNone(payload["approval"])
        self.assertEqual((payload["runs"], payload["history"]), ([], []))
        self.assertFalse(state_file(root, OTHER).exists())

        code, payload = json_out(["state", "list", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "state-list-1")
        self.assertEqual(payload["schema"], "specone.state-list/1")
        by_id = {entry["id"]: entry for entry in payload["specs"]}
        self.assertEqual(sorted(by_id), sorted([SPEC, OTHER]))
        self.assertEqual(len(payload["specs"]), 2)
        self.assertEqual(by_id[SPEC]["state"], "planned")
        self.assertEqual((by_id[OTHER]["state"], by_id[OTHER]["lane"]), ("draft", "full"))

    def test_CLI_STATE_AC04_get_by_folder_name(self) -> None:
        root = self.project()
        code, payload = json_out(["state", "get", SPEC.lower(), "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["id"], SPEC)

    def test_CLI_STATE_AC04_bad_file_or_unknown_id_exit_1(self) -> None:
        root = self.project(two=True)
        for command in (["state", "get", "NOPE"], ["state", "set", "NOPE", "spec_review"]):
            with self.subTest(command=command):
                code, payload = json_out([*command, "--root", str(root)])
                self.assertEqual(code, 1, payload)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertIn("NOPE", payload["error"])
                self.assertIn(SPEC, payload["error"])

        bad_files: dict[str, str] = {
            "not json": "{not json",
            "schema_version 2": json.dumps({**_default(), "schema_version": 2}),
            "json list": "[]",
            "unknown state": json.dumps({**_default(), "state": "bogus"}),
        }
        for label, content in bad_files.items():
            for command in (["state", "get", SPEC], ["state", "set", SPEC, "spec_review"]):
                with self.subTest(file=label, command=command[1]):
                    path = state_file(root, SPEC)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content, encoding="utf-8")
                    code, payload = json_out([*command, "--root", str(root)])
                    self.assertEqual(code, 1, payload)
                    self.assertEqual(payload["schema"], "specone.error/1")
                    self.assertIn(spec_rel(SPEC, "state.json"), payload["error"])
                    self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_CLI_STATE_AC04_load_state_never_overwrites(self) -> None:
        from specone.state import load_state

        root = self.project()
        path = state_file(root, SPEC)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(SpeconeError) as ctx:
            load_state(load_project(str(root)), SPEC)
        self.assertEqual(ctx.exception.exit_code, 1)
        self.assertIn(spec_rel(SPEC, "state.json"), str(ctx.exception))
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")


class VerifyRounds(StateCase):
    """CLI-STATE-AC06: the verify round count."""

    def test_CLI_STATE_AC06_verify_rounds_after_approval_and_question(self) -> None:
        def move(
            frm: str | None, to: str, note: str = "", at: str = "2026-12-01T10:00:00Z"
        ) -> dict[str, Any]:
            return {
                "from": frm,
                "to": to,
                "at": at,
                "by": "t",
                "note": note,
                "rework": False,
                "forced": False,
            }

        failed = "verify failed: lint"
        history = [
            move(None, "draft"),
            move("verifying", "implementing", failed, "2026-12-01T09:00:00Z"),
            move("spec_review", "approved", "", "2026-12-01T09:30:00Z"),
            move("verifying", "implementing", failed, "2026-12-01T10:00:00Z"),
            move("verifying", "implementing", "review fixes F1", "2026-12-01T10:30:00Z"),
            move("verifying", "implementing", failed, "2026-12-01T12:00:00Z"),
        ]
        root = self.project()
        write_state(root, SPEC, state="implementing", history=history)
        metrics = root / spec_rel(SPEC, "metrics.json")
        metrics.parent.mkdir(parents=True, exist_ok=True)
        entries = [
            {"kind": "question", "value": "go on?", "step": "verify", "at": "2026-12-01T11:00:00Z"},
            {"kind": "question", "value": "later", "step": "review", "at": "2026-12-01T13:00:00Z"},
        ]
        metrics.write_text(
            json.dumps({"schema_version": 1, "id": SPEC, "entries": entries}), encoding="utf-8"
        )
        code, payload = json_out(["state", "get", SPEC, "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "state-1")
        self.assertEqual(payload["verify_rounds"], 1)
        metrics.unlink()
        code, payload = json_out(["state", "get", SPEC, "--root", str(root)])
        self.assertEqual(payload["verify_rounds"], 2)
        write_state(root, SPEC, state="draft")
        code, payload = json_out(["state", "get", SPEC, "--root", str(root)])
        self.assertEqual(payload["verify_rounds"], 0)


def _default() -> dict[str, Any]:
    """Returns a valid default state file object for `DEMO`.

    Returns:
        The state dict.
    """
    return {
        "schema_version": 1,
        "id": SPEC,
        "state": "draft",
        "lane": "full",
        "approval": None,
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": [],
    }


class SafeWrites(StateCase):
    """CLI-STATE-AC05: safe writes."""

    def test_CLI_STATE_AC05_second_writer_waits_for_lock(self) -> None:
        from specone.state import locked, write_json_atomic

        root = self.project()
        path = write_state(root, SPEC)
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        argv = [
            sys.executable,
            "-m",
            "specone",
            "state",
            "set",
            SPEC,
            "draft",
            "--by",
            "second",
            "--note",
            "back",
            "--json",
        ]
        # The lock lives in the local `.specone/state/` folder (D0045).
        with locked(root / ".specone" / "state" / f"{SPEC}.json"):
            proc = subprocess.Popen(
                argv, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
            self.addCleanup(proc.kill)
            time.sleep(0.5)
            self.assertIsNone(proc.poll(), "second writer did not wait for the lock")
            # The first writer: draft -> spec_review, written while holding the lock.
            first = _default()
            first["state"] = "spec_review"
            first["history"] = [
                {
                    "from": "draft",
                    "to": "spec_review",
                    "at": "2026-12-01T10:00:00Z",
                    "by": "first",
                    "note": "",
                    "rework": False,
                    "forced": False,
                }
            ]
            write_json_atomic(path, first)
        out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, (out, err))
        saved = read_state(root, SPEC)
        self.assertEqual(saved["schema_version"], 1)
        self.assertEqual(saved["state"], "draft")
        self.assertEqual([e["by"] for e in saved["history"]], ["first", "second"])
        self.assertTrue(saved["history"][-1]["rework"])

    def test_CLI_STATE_AC05_state_in_spec_folder_lock_stays_local(self) -> None:
        # D0045: the state file sits next to spec.md; no lock is left there.
        root = self.project()
        code, out, _err = run_cli(
            ["--root", str(root), "state", "set", SPEC, "spec_review", "--by", "a", "--json"]
        )
        self.assertEqual(code, 0, out)
        folder = root / spec_rel(SPEC, "")
        self.assertIn("state.json", [p.name for p in folder.iterdir()])
        self.assertEqual([p.name for p in folder.iterdir() if p.suffix == ".lock"], [])
        self.assertTrue((root / ".specone" / "state" / f"{SPEC}.json.lock").exists())

    def test_CLI_STATE_AC05_write_is_temp_then_rename(self) -> None:
        from specone.state import write_json_atomic

        root = self.project()
        path = write_state(root, SPEC)
        before = path.read_bytes()
        with (
            mock.patch("os.replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            write_json_atomic(path, {**_default(), "state": "spec_review"})
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in path.parent.iterdir() if p.suffix == ".tmp"), [])

        with mock.patch("os.replace", wraps=os.replace) as replace:
            write_json_atomic(path, {**_default(), "state": "spec_review"})
        self.assertEqual(replace.call_count, 1)
        src, dst = (Path(str(arg)) for arg in replace.call_args.args)
        self.assertEqual(src.parent.resolve(), path.parent.resolve())
        self.assertNotEqual(src.name, path.name)
        self.assertEqual(dst.resolve(), path.resolve())
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((saved["schema_version"], saved["state"]), (1, "spec_review"))

    def test_CLI_STATE_AC05_every_move_leaves_valid_json(self) -> None:
        root = self.project()
        write_state(root, SPEC)
        for target in ("spec_review", "draft", "spec_review", "draft"):
            code, payload = self.move(root, SPEC, target)
            self.assertEqual(code, 0, payload)
            saved = read_state(root, SPEC)
            self.assertEqual(saved["schema_version"], 1)
        self.assertEqual(len(read_state(root, SPEC)["history"]), 4)
        leftovers = [
            p.name for p in state_file(root, SPEC).parent.iterdir() if p.name.endswith(".tmp")
        ]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
