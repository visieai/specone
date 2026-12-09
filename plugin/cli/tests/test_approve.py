"""Tests for approval and state-aware guards (spec: CLI-APPROVE).

`specone.approve` is imported inside the tests, so a missing module fails only
the tests that need it. Tests run through `specone.cli.main`, which imports
every command module, so fixtures satisfy the guards of other modules: a
`design.md` covering every AC (plan guard), `green_runs` (red/green guard) and
no `approval` unless the approval is under test.

AC IDs of fixture specs are built from parts (`flow_support.ac_ids`) so that
tracing this repository does not count them as mentions of real ACs.
"""

from __future__ import annotations

import itertools
import os
import re
import tempfile
import unittest
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from unittest import mock

from specone.spec import parse_spec
from tests.flow_support import (
    GWT,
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
AC1, AC2 = ac_ids(SPEC, 2)
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def history_entry(frm: str | None, to: str) -> dict[str, Any]:
    """Builds one history entry.

    Args:
        frm: The state before (None for the entry `specone new` writes).
        to: The state after.

    Returns:
        A history entry as in the state file contract.
    """
    return {
        "from": frm,
        "to": to,
        "at": "2026-12-01T09:00:00Z",
        "by": "specone",
        "note": "",
        "rework": False,
        "forced": False,
    }


def path_to(state: str) -> list[dict[str, Any]]:
    """Builds a full-lane history that ends in a state.

    Args:
        state: The last state of the forward path.

    Returns:
        The history entries from creation up to `state`.
    """
    order = [
        "draft",
        "spec_review",
        "approved",
        "planned",
        "implementing",
        "reviewing",
        "verifying",
        "done",
    ]
    entries = [history_entry(None, "draft")]
    for frm, to in itertools.pairwise(order):
        entries.append(history_entry(frm, to))
        if to == state:
            break
    return entries


class ApproveCase(unittest.TestCase):
    """Base class: a temporary project with one spec `DEMO` (two ACs)."""

    def project(self, spec_text: str | None = None, *, tests: str | None = None) -> Path:
        """Writes a temporary project.

        Args:
            spec_text: The `spec.md` text; a valid two-AC spec by default.
            tests: Content of `tests/test_demo.py`, or None for no test file.

        Returns:
            The resolved project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        files: dict[str, str | bytes] = {
            spec_rel(SPEC): spec_text if spec_text is not None else spec_md(SPEC),
            spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
        }
        if tests is not None:
            files["tests/test_demo.py"] = tests
        return make_project(tmp, files)

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--root` and JSON output.

        Args:
            root: The project root.
            *args: The command and its arguments.

        Returns:
            The exit code and the payload.
        """
        return json_out([*args, "--root", str(root)])

    def codes(self, refusals: Iterable[dict[str, Any]]) -> list[str]:
        """Returns the refusal codes of a payload.

        Args:
            refusals: The `refusals` list of a payload.

        Returns:
            The codes, in order.
        """
        return [r["code"] for r in refusals]

    def approve(self, root: Path, by: str = "anna") -> tuple[int, dict[str, Any]]:
        """Runs `specone approve DEMO --by <by>`.

        Args:
            root: The project root.
            by: The approver.

        Returns:
            The exit code and the payload.
        """
        return self.cli(root, "approve", SPEC, "--by", by)

    def approved_project(self) -> Path:
        """Writes a project and approves `DEMO` through the CLI.

        Returns:
            The project root, with `DEMO` in `approved`.
        """
        root = self.project()
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.approve(root)
        self.assertEqual(code, 0, payload)
        return root

    def edit_spec(self, root: Path, old: str, new: str) -> None:
        """Replaces the first occurrence of a text in `DEMO`'s spec.md.

        Args:
            root: The project root.
            old: The text to replace.
            new: Its replacement.
        """
        path = root / spec_rel(SPEC)
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")


class HashAC01Test(unittest.TestCase):
    """CLI-APPROVE-AC01 / AC02: the AC hash (design task 1.1)."""

    def parse(self, text: str) -> Any:
        """Parses a spec text.

        Args:
            text: The spec text.

        Returns:
            The parsed spec.
        """
        return parse_spec(text, Path("/p/specs/features/demo/spec.md"), Path("/p"))

    def test_CLI_APPROVE_AC01_hash_normalizes_whitespace(self) -> None:
        # CLI-APPROVE-AC01: blank lines, comments and extra spaces do not change the hash.
        from specone.approve import ac_hash, ac_hashes, spec_hash

        base = spec_md(SPEC)
        noisy = base.replace(
            "- **When** it runs\n", "\n<!-- a comment -->\n-   **When**   it    runs  \n\n"
        )
        self.assertNotEqual(base, noisy)
        one, two = self.parse(base), self.parse(noisy)
        self.assertEqual(spec_hash(one), spec_hash(two))
        self.assertEqual(ac_hashes(one), ac_hashes(two))
        self.assertEqual(ac_hash(one.acs[0]), ac_hash(two.acs[0]))
        self.assertRegex(spec_hash(one), HEX64)
        self.assertEqual(set(ac_hashes(one)), {AC1, AC2})
        for value in ac_hashes(one).values():
            self.assertRegex(value, HEX64)

    def test_CLI_APPROVE_AC01_hash_is_sha256_of_kept_lines(self) -> None:
        # CLI-APPROVE-AC01: hash = sha256 of "<ID>: <title>" plus G/W/T lines, joined by \n.
        import hashlib

        from specone.approve import ac_hash, hash_lines

        spec = self.parse(spec_md(SPEC))
        lines = [
            f"{AC1}: Behaviour 1",
            "- **Given** a thing",
            "- **When** it runs",
            "- **Then** it works",
        ]
        self.assertEqual(hash_lines(spec.acs[0]), lines)
        expected = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
        self.assertEqual(ac_hash(spec.acs[0]), expected)

    def test_CLI_APPROVE_AC02_hash_changes_with_then_line_per_ac(self) -> None:
        # CLI-APPROVE-AC02: a changed Then line changes the spec hash and only that AC's hash.
        from specone.approve import ac_hashes, spec_hash

        base = spec_md(SPEC)
        marker = f"### {AC2}: Behaviour 2\n\n{GWT}"
        self.assertIn(marker, base)
        changed = base.replace(marker, marker.replace("**Then** it works", "**Then** it fails"), 1)
        one, two = self.parse(base), self.parse(changed)
        self.assertNotEqual(spec_hash(one), spec_hash(two))
        self.assertEqual(ac_hashes(one)[AC1], ac_hashes(two)[AC1])
        self.assertNotEqual(ac_hashes(one)[AC2], ac_hashes(two)[AC2])

    def test_CLI_APPROVE_AC02_hash_changes_with_heading(self) -> None:
        # CLI-APPROVE-AC02: a changed AC heading title changes that AC's hash.
        from specone.approve import ac_hashes

        base = spec_md(SPEC)
        changed = base.replace(f"### {AC1}: Behaviour 1", f"### {AC1}: Renamed", 1)
        one, two = self.parse(base), self.parse(changed)
        self.assertNotEqual(ac_hashes(one)[AC1], ac_hashes(two)[AC1])
        self.assertEqual(ac_hashes(one)[AC2], ac_hashes(two)[AC2])

    def test_CLI_APPROVE_AC01_open_questions_lists_unchecked_boxes(self) -> None:
        # CLI-APPROVE-AC01: `- [ ]` lines under Open questions are open questions.
        from specone.approve import open_questions

        spec = self.parse(spec_md(SPEC, open_questions=["Which email?"]))
        found = open_questions(spec)
        self.assertEqual(len(found), 1, found)
        self.assertIn("Which email?", found[0])
        self.assertEqual(open_questions(self.parse(spec_md(SPEC))), [])


class ApproveAC01Test(ApproveCase):
    """CLI-APPROVE-AC01: `specone approve` (design task 1.3)."""

    def test_CLI_APPROVE_AC01_approve_records_approval(self) -> None:
        from specone.approve import ac_hashes, spec_hash

        root = self.project()
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.approve(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertEqual(payload["schema"], "specone.approve/1")
        self.assertTrue(payload["approved"], payload)
        self.assertEqual(payload["refusals"], [])
        self.assertEqual(payload["state"], "approved")
        data = read_state(root, SPEC)
        self.assertEqual(data["state"], "approved")
        approval = data["approval"]
        self.assertEqual(approval["by"], "anna")
        self.assertRegex(approval["at"], ISO_Z)
        spec = parse_spec(
            (root / spec_rel(SPEC)).read_text(encoding="utf-8"), root / spec_rel(SPEC), root
        )
        self.assertEqual(approval["hash"], spec_hash(spec))
        self.assertEqual(approval["ac_hashes"], ac_hashes(spec))
        self.assertEqual(set(approval["ac_hashes"]), {AC1, AC2})
        self.assertEqual(payload["approval"], approval)
        last = data["history"][-1]
        self.assertEqual(
            (last["from"], last["to"], last["by"]), ("spec_review", "approved", "anna")
        )

    def test_CLI_APPROVE_AC01_refusals_named_file_unchanged(self) -> None:
        # CLI-APPROVE-AC01: not in spec_review -> not_in_spec_review; exit 1; file bytes unchanged.
        root = self.project()
        path = write_state(root, SPEC, state="draft", history=path_to("draft"))
        before = path.read_bytes()
        code, payload = self.approve(root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertFalse(payload["approved"], payload)
        self.assertIn("not_in_spec_review", self.codes(payload["refusals"]))
        self.assertIn("draft", " ".join(r["message"] for r in payload["refusals"]))
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_APPROVE_AC01_refused_with_validation_error(self) -> None:
        # CLI-APPROVE-AC01: a validation error (AC without Then) -> validation_errors.
        text = spec_md(SPEC).replace("- **Then** it works\n", "", 1)
        root = self.project(text)
        path = write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        before = path.read_bytes()
        code, payload = self.approve(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("validation_errors", self.codes(payload["refusals"]))
        messages = " ".join(r["message"] for r in payload["refusals"])
        self.assertIn("gwt_missing", messages)
        self.assertNotIn("not_in_spec_review", self.codes(payload["refusals"]))
        self.assertTrue(all(r["forceable"] is False for r in payload["refusals"]))
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_APPROVE_AC01_refused_with_no_acs(self) -> None:
        # Recheck round 2 B1: a spec with zero ACs is never approved.
        text = spec_md(SPEC, acs=0).replace(
            "## Acceptance criteria\n\n", "## Acceptance criteria\n\nNone yet.\n\n"
        )
        root = self.project(text)
        path = write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        before = path.read_bytes()
        code, payload = self.approve(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("validation_errors", self.codes(payload["refusals"]))
        self.assertIn("acs_missing", " ".join(r["message"] for r in payload["refusals"]))
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_APPROVE_AC01_refused_with_template_placeholders(self) -> None:
        text = spec_md(SPEC).replace("- **Given** a thing", "- **Given** ...", 1)
        root = self.project(text)
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.approve(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("validation_errors", self.codes(payload["refusals"]))
        self.assertIn("placeholder_text", payload["refusals"][-1]["message"])

    def test_CLI_APPROVE_AC01_refused_with_open_question(self) -> None:
        # CLI-APPROVE-AC01: an unchecked open question -> open_questions refusal naming it.
        root = self.project(spec_md(SPEC, open_questions=["Which email provider?"]))
        path = write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        before = path.read_bytes()
        code, payload = self.approve(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("open_questions", self.codes(payload["refusals"]))
        messages = " ".join(r["message"] for r in payload["refusals"])
        self.assertIn("Which email provider?", messages)
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_APPROVE_AC01_names_every_reason(self) -> None:
        # CLI-APPROVE-AC01: every reason is named (wrong state, validation error, open question).
        text = spec_md(SPEC, open_questions=["Open?"]).replace("- **Then** it works\n", "", 1)
        root = self.project(text)
        path = write_state(root, SPEC, state="draft", history=path_to("draft"))
        before = path.read_bytes()
        code, payload = self.approve(root)
        self.assertEqual(code, 1, payload)
        codes = set(self.codes(payload["refusals"]))
        self.assertTrue(
            {"not_in_spec_review", "validation_errors", "open_questions"} <= codes, payload
        )
        self.assertEqual(path.read_bytes(), before)

    def test_CLI_APPROVE_AC01_by_is_required(self) -> None:
        # CLI-APPROVE-AC01 as changed by APPROVE-BY-DEFAULT-AC01: a missing or
        # empty `--by` exits 2 only when no usable git name exists (here:
        # outside a git repository, global and system git config isolated).
        from tests.git_support import git_env

        root = self.project()
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        env = git_env({"GIT_CEILING_DIRECTORIES": str(root.parent)})
        with mock.patch.dict(os.environ, env, clear=True):
            code, out, err = run_cli(["approve", SPEC, "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn('--by "Your Name"', out + err)
            code, out, err = run_cli(["approve", SPEC, "--by", "", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertIn('--by "Your Name"', out + err)
        self.assertEqual(read_state(root, SPEC)["state"], "spec_review")

    def test_CLI_APPROVE_AC01_unknown_id_lists_known(self) -> None:
        # CLI-APPROVE-AC01 edge case: an unknown ID exits 1 and lists known IDs.
        root = self.project()
        code, out, err = run_cli(["approve", "NOPE", "--by", "anna", "--root", str(root)])
        self.assertEqual(code, 1)
        self.assertIn("NOPE", out + err)
        self.assertIn(SPEC, out + err)

    def test_CLI_APPROVE_AC01_state_set_approved_refused_even_forced(self) -> None:
        # CLI-APPROVE-AC01: `state set <id> approved`, with or without --force -> use_approve.
        root = self.project()
        path = write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        before = path.read_bytes()
        for extra in ([], ["--force", "--note", "x"]):
            code, payload = self.cli(root, "state", "set", SPEC, "approved", *extra)
            self.assertEqual(code, 1, payload)
            self.assertFalse(payload["moved"], payload)
            refusal = [r for r in payload["refusals"] if r["code"] == "use_approve"]
            self.assertEqual(len(refusal), 1, payload)
            self.assertFalse(refusal[0]["forceable"])
            self.assertIn("specone approve", refusal[0]["message"])
            self.assertEqual(path.read_bytes(), before)


class StaleAC02Test(ApproveCase):
    """CLI-APPROVE-AC02: stale approval (design task 2.1)."""

    def test_CLI_APPROVE_AC02_validate_reports_stale(self) -> None:
        root = self.approved_project()
        code, payload = self.cli(root, "validate")
        self.assertEqual(code, 0, payload)
        self.assertEqual([i for i in payload["issues"] if i["code"] == "approval_stale"], [])
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        code, payload = self.cli(root, "validate")
        self.assertEqual(code, 1, payload)
        stale = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        self.assertEqual(len(stale), 1, payload)
        self.assertEqual(stale[0]["severity"], "error")
        self.assertEqual(stale[0]["file"], spec_rel(SPEC))

    def test_CLI_APPROVE_AC02_stale_names_changed_acs_and_commands(self) -> None:
        root = self.approved_project()
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        _code, payload = self.cli(root, "validate")
        stale = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        self.assertIn(AC1, stale[0]["message"])
        self.assertIn(f"specone state set {SPEC} spec_review", stale[0]["hint"])
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "re-approve")
        self.assertEqual(
            payload["cli_command"], f"specone state set {SPEC} spec_review --by <name>"
        )

    def test_CLI_APPROVE_AC01_refusal_messages_say_what_to_do(self) -> None:
        root = self.approved_project()
        code, out, _err = run_cli(["approve", SPEC, "--by", "bob", "--root", str(root)])
        self.assertEqual(code, 1, out)
        self.assertIn("already approved by anna", out)
        draft = self.project()
        code, out, _err = run_cli(["approve", SPEC, "--by", "bob", "--root", str(draft)])
        self.assertEqual(code, 1, out)
        self.assertIn(f"specone state set {SPEC} spec_review", out)

    def done_stale_project(self) -> Path:
        """Writes a project whose `DEMO` is done with an approval made stale.

        Returns:
            The project root.
        """
        root = self.approved_project()
        data = read_state(root, SPEC)
        write_state(root, SPEC, state="done", approval=data["approval"], history=path_to("done"))
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        return root

    def test_CLI_APPROVE_AC02_done_stale_hint_names_a_working_path(self) -> None:
        # CLI-APPROVE-AC02 with CLI-STATE-AC02 (done allows only draft): the hint
        # never names `state set <id> spec_review` first, which a done spec cannot do;
        # since 2026-12-01 (step-1-4 item 11) draft is allowed while stale.
        root = self.done_stale_project()
        _code, payload = self.cli(root, "validate")
        stale = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        self.assertFalse(
            stale[0]["hint"].startswith(f"Run `specone state set {SPEC} spec_review"), stale
        )
        self.assertIn(f"specone state set {SPEC} draft", stale[0]["hint"])
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "re-approve")
        self.assertNotEqual(
            payload["cli_command"], f"specone state set {SPEC} spec_review --by <name>"
        )
        code, out, _err = run_cli(["approve", SPEC, "--by", "bob", "--root", str(root)])
        self.assertEqual(code, 1, out)
        self.assertNotIn(f"run `specone state set {SPEC} spec_review --by <name>`, then", out)
        self.assertIn(f"specone state set {SPEC} draft", out)

    def test_CLI_APPROVE_AC02_done_stale_reopen_path_works(self) -> None:
        # CLI-APPROVE-AC02: the path the hint names (undo, draft, edit, spec_review,
        # approve) reaches a fresh approval.
        root = self.done_stale_project()
        self.edit_spec(root, "- **Given** another thing", "- **Given** a thing")
        code, payload = self.cli(root, "state", "set", SPEC, "draft")
        self.assertEqual(code, 0, payload)
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        _code, payload = self.cli(root, "validate")
        stale = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        self.assertIn(f"specone state set {SPEC} spec_review", stale[0]["hint"])
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        code, payload = self.approve(root, by="bob")
        self.assertEqual(code, 0, payload)

    def test_CLI_APPROVE_AC02_blocked_stale_hint_names_the_return(self) -> None:
        # CLI-APPROVE-AC02: from blocked only the origin or cancelled is allowed.
        root = self.approved_project()
        data = read_state(root, SPEC)
        write_state(
            root,
            SPEC,
            state="blocked",
            blocked_from="planned",
            question="why?",
            approval=data["approval"],
            history=path_to("planned"),
        )
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        _code, payload = self.cli(root, "validate")
        stale = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        # Since 2026-12-01 (step-1-5 item 17b) blocked may go straight to spec_review.
        self.assertIn(f"specone state set {SPEC} spec_review", stale[0]["hint"])
        self.assertIn("--note <answer>", stale[0]["hint"])

    def test_CLI_APPROVE_AC02_whitespace_edit_is_not_stale(self) -> None:
        # CLI-APPROVE-AC02: spacing-only edits keep the approval valid.
        root = self.approved_project()
        self.edit_spec(root, "- **Given** a thing", "-  **Given**   a  thing  ")
        _code, payload = self.cli(root, "validate")
        self.assertEqual(
            [i for i in payload["issues"] if i["code"] == "approval_stale"], [], payload
        )

    def test_CLI_APPROVE_AC02_stale_refuses_forward_moves(self) -> None:
        # CLI-APPROVE-AC02: approved -> planned refused (approval_stale, not forceable).
        root = self.approved_project()
        self.edit_spec(root, "- **Then** it works", "- **Then** it works differently")
        before = state_file(root, SPEC).read_bytes()
        for extra in ([], ["--force", "--note", "try anyway"]):
            code, payload = self.cli(root, "state", "set", SPEC, "planned", *extra)
            self.assertEqual(code, 1, payload)
            self.assertFalse(payload["moved"], payload)
            stale = [r for r in payload["refusals"] if r["code"] == "approval_stale"]
            self.assertEqual(len(stale), 1, payload)
            self.assertFalse(stale[0]["forceable"])
            self.assertEqual(state_file(root, SPEC).read_bytes(), before)

    def test_CLI_APPROVE_AC02_stale_refuses_late_forward_move(self) -> None:
        # CLI-APPROVE-AC02: a stale spec in implementing cannot move to reviewing.
        root = self.approved_project()
        data = read_state(root, SPEC)
        history = path_to("implementing")
        write_state(
            root,
            SPEC,
            state="implementing",
            approval=data["approval"],
            history=history,
            runs=green_runs(len(history)),
        )
        self.edit_spec(root, f"### {AC2}: Behaviour 2", f"### {AC2}: Changed")
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 1, payload)
        self.assertIn("approval_stale", self.codes(payload["refusals"]))

    def test_CLI_APPROVE_AC02_stale_allows_blocked_and_cancelled(self) -> None:
        # CLI-APPROVE-AC02: moves to blocked or cancelled are allowed while stale.
        root = self.approved_project()
        self.edit_spec(root, "- **When** it runs", "- **When** it runs twice")
        code, payload = self.cli(root, "state", "set", SPEC, "blocked", "--question", "why?")
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["moved"], payload)
        code, payload = self.cli(root, "state", "set", SPEC, "cancelled", "--note", "dropped")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "cancelled")

    def test_CLI_APPROVE_AC02_spec_review_clears_approval(self) -> None:
        # CLI-APPROVE-AC02: a move to spec_review clears the approval; re-approval works.
        root = self.approved_project()
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        data = read_state(root, SPEC)
        self.assertEqual(data["state"], "spec_review")
        self.assertIsNone(data["approval"])
        code, payload = self.cli(root, "validate")
        self.assertEqual(
            [i for i in payload["issues"] if i["code"] == "approval_stale"], [], payload
        )
        code, payload = self.approve(root, by="bob")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["approval"]["by"], "bob")
        code, payload = self.cli(root, "state", "set", SPEC, "planned")
        self.assertEqual(code, 0, payload)

    def test_CLI_APPROVE_AC02_spec_review_clears_fresh_approval_too(self) -> None:
        # CLI-APPROVE-AC02: any move to spec_review clears the approval, stale or not.
        root = self.approved_project()
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        self.assertIsNone(read_state(root, SPEC)["approval"])

    def test_CLI_APPROVE_AC02_is_stale(self) -> None:
        # CLI-APPROVE-AC02: is_stale is false without approval or with matching hash.
        from specone.approve import is_stale

        root = self.approved_project()
        path = root / spec_rel(SPEC)
        data = read_state(root, SPEC)
        spec = parse_spec(path.read_text(encoding="utf-8"), path, root)
        self.assertFalse(is_stale(spec, data))
        self.assertFalse(is_stale(spec, {**data, "approval": None}))
        self.edit_spec(root, "- **Then** it works", "- **Then** it breaks")
        spec = parse_spec(path.read_text(encoding="utf-8"), path, root)
        self.assertTrue(is_stale(spec, data))


class LateStatesAC03Test(ApproveCase):
    """CLI-APPROVE-AC03: untested ACs are errors in late states (design task 2.3)."""

    def late_project(self, state: str) -> Path:
        """Writes a project whose test file mentions only the first AC.

        Args:
            state: The state to put `DEMO` in.

        Returns:
            The project root.
        """
        root = self.project(tests=f"# {AC1}\n")
        history = path_to(state)
        write_state(root, SPEC, state=state, history=history, runs=green_runs(4))
        return root

    def untested(self, payload: dict[str, Any], severity: str) -> list[dict[str, Any]]:
        """Returns the `untested_ac` issues of one severity.

        Args:
            payload: The `specone.validate/1` payload.
            severity: `error` or `warning`.

        Returns:
            The matching issues.
        """
        return [
            i for i in payload["issues"] if i["code"] == "untested_ac" and i["severity"] == severity
        ]

    def test_CLI_APPROVE_AC03_untested_is_error_in_late_states(self) -> None:
        for state in ("reviewing", "verifying", "done"):
            with self.subTest(state=state):
                root = self.late_project(state)
                code, payload = self.cli(root, "validate")
                self.assertEqual(code, 1, payload)
                errors = self.untested(payload, "error")
                self.assertEqual(len(errors), 1, payload)
                self.assertIn(AC2, errors[0]["message"])
                self.assertEqual(errors[0]["file"], spec_rel(SPEC))
                # CLI-APPROVE-AC03: reported once, as the error, not also as a warning.
                self.assertEqual(self.untested(payload, "warning"), [], payload)
                self.assertGreaterEqual(payload["counts"]["errors"], 1)
                all_untested = [i for i in payload["issues"] if i["code"] == "untested_ac"]
                self.assertFalse(any(AC1 in i["message"] for i in all_untested), payload)

    def test_CLI_APPROVE_AC03_untested_is_warning_in_implementing(self) -> None:
        root = self.late_project("implementing")
        code, payload = self.cli(root, "validate")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.untested(payload, "error"), [], payload)
        warnings = self.untested(payload, "warning")
        self.assertEqual(len(warnings), 1, payload)
        self.assertIn(AC2, warnings[0]["message"])

    def test_CLI_APPROVE_AC03_all_tested_late_state_is_clean(self) -> None:
        # CLI-APPROVE-AC03: no untested AC -> no untested_ac error even in reviewing.
        root = self.project(tests=f"# {AC1}\n# {AC2}\n")
        write_state(root, SPEC, state="reviewing", history=path_to("reviewing"), runs=green_runs(4))
        code, payload = self.cli(root, "validate")
        self.assertEqual(code, 0, payload)
        self.assertEqual([i for i in payload["issues"] if i["code"] == "untested_ac"], [])

    def test_CLI_APPROVE_AC03_broken_state_file_does_not_crash_validate(self) -> None:
        # CLI-APPROVE-AC03 edge case: a broken state file is skipped by the check.
        root = self.project(tests=f"# {AC1}\n")
        path = state_file(root, SPEC)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{not json", encoding="utf-8")
        code, out, err = run_cli(["validate", "--root", str(root), "--json"])
        self.assertIn(code, (0, 1), (out, err))
        self.assertNotIn("Traceback", err)
        self.assertEqual(path.read_text(encoding="utf-8"), "{not json")


class ForceAC04Test(ApproveCase):
    """CLI-APPROVE-AC04: forced override (design task 3.1)."""

    def setUp(self) -> None:
        """Registers a temporary forceable guard on implementing -> reviewing."""
        import specone.cli  # noqa: F401  (imports every module, so all guards are registered)
        from specone import state
        from specone.state import Move, Refusal, register_guard

        def guard(move: Move) -> list[Refusal]:
            """Refuses implementing -> reviewing (forceable)."""
            if move.frm == "implementing" and move.to == "reviewing":
                return [Refusal("test_guard", "temporary test refusal", True)]
            return []

        register_guard(guard)
        self.addCleanup(state._GUARDS.remove, guard)

    def implementing_project(self) -> Path:
        """Writes a project with `DEMO` in implementing (full lane, green runs).

        Returns:
            The project root.
        """
        root = self.project()
        history = path_to("implementing")
        write_state(
            root, SPEC, state="implementing", history=history, runs=green_runs(len(history))
        )
        return root

    def test_CLI_APPROVE_AC04_refused_without_force(self) -> None:
        root = self.implementing_project()
        before = state_file(root, SPEC).read_bytes()
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        self.assertEqual(code, 1, payload)
        self.assertFalse(payload["moved"], payload)
        refusal = [r for r in payload["refusals"] if r["code"] == "test_guard"]
        self.assertEqual(len(refusal), 1, payload)
        self.assertTrue(refusal[0]["forceable"])
        self.assertEqual(state_file(root, SPEC).read_bytes(), before)

    def test_CLI_APPROVE_AC04_force_with_note_logged(self) -> None:
        root = self.implementing_project()
        note = "review fix F1, no behavior change"
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing", "--force", "--note", note)
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["moved"], payload)
        self.assertTrue(payload["forced"], payload)
        data = read_state(root, SPEC)
        self.assertEqual(data["state"], "reviewing")
        last = data["history"][-1]
        self.assertEqual((last["from"], last["to"]), ("implementing", "reviewing"))
        self.assertIs(last["forced"], True)
        self.assertEqual(last["note"], note)

    def test_CLI_APPROVE_AC04_force_without_note_is_usage_error(self) -> None:
        root = self.implementing_project()
        before = state_file(root, SPEC).read_bytes()
        for extra in (["--force"], ["--force", "--note", "  "]):
            code, _out, _err = run_cli(
                ["state", "set", SPEC, "reviewing", *extra, "--root", str(root), "--json"]
            )
            self.assertEqual(code, 2, extra)
            self.assertEqual(state_file(root, SPEC).read_bytes(), before)

    def test_CLI_APPROVE_AC04_unforced_move_not_marked_forced(self) -> None:
        # CLI-APPROVE-AC04: forced is true only when force overrode a refusal.
        root = self.implementing_project()
        code, payload = self.cli(
            root,
            "state",
            "set",
            SPEC,
            "blocked",
            "--question",
            "q?",
            "--force",
            "--note",
            "no refusal here",
        )
        self.assertEqual(code, 0, payload)
        self.assertIs(read_state(root, SPEC)["history"][-1]["forced"], False)


class AcceptedRecommendationsTest(ApproveCase):
    """Owner-accepted recommendations of 2026-12-01 (CLI-APPROVE AC01, AC02, AC04, AC05)."""

    def blocked_from(self, origin: str, *, stale: bool = False) -> Path:
        """Writes an approved project whose `DEMO` is blocked from a state.

        Args:
            origin: The `blocked_from` state.
            stale: Whether the ACs change after approval.

        Returns:
            The project root.
        """
        root = self.approved_project()
        data = read_state(root, SPEC)
        write_state(
            root,
            SPEC,
            state="blocked",
            blocked_from=origin,
            question="why?",
            approval=data["approval"],
            history=[*path_to(origin), history_entry(origin, "blocked")],
        )
        if stale:
            self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        return root

    def test_CLI_APPROVE_AC01_unblock_back_to_approved(self) -> None:
        # CLI-APPROVE-AC01 (step-1-5 item 17a): blocked -> approved with a fresh approval.
        root = self.blocked_from("approved")
        approval = read_state(root, SPEC)["approval"]
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertIn("approved", payload["allowed_next"])
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(
            payload["cli_command"], f"specone state set {SPEC} approved --by <name> --note <answer>"
        )
        code, payload = self.cli(root, "state", "set", SPEC, "approved", "--note", "answered")
        self.assertEqual(code, 0, payload)
        data = read_state(root, SPEC)
        self.assertEqual(data["state"], "approved")
        self.assertEqual(data["approval"], approval)
        self.assertIsNone(data["blocked_from"])

    def test_CLI_APPROVE_AC01_unblock_to_approved_refused_when_stale(self) -> None:
        # CLI-APPROVE-AC01: a stale approval cannot unblock to approved.
        root = self.blocked_from("approved", stale=True)
        before = state_file(root, SPEC).read_bytes()
        code, payload = self.cli(root, "state", "set", SPEC, "approved", "--note", "x")
        self.assertEqual(code, 1, payload)
        self.assertIn("approval_stale", self.codes(payload["refusals"]))
        self.assertEqual(state_file(root, SPEC).read_bytes(), before)
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(
            payload["cli_command"],
            f"specone state set {SPEC} spec_review --by <name> --note <answer>",
        )

    def test_CLI_APPROVE_AC01_use_approve_without_blocked(self) -> None:
        # CLI-APPROVE-AC01: the guard still refuses `state set approved` from elsewhere.
        from specone.approve import _use_approve_guard
        from specone.state import Move

        root = self.approved_project()
        spec = parse_spec(
            (root / spec_rel(SPEC)).read_text(encoding="utf-8"), root / spec_rel(SPEC), root
        )
        from specone.project import load_project

        project = load_project(str(root))
        data = read_state(root, SPEC)
        refused = _use_approve_guard(Move(project, spec, data, "planned", "approved", "state"))
        self.assertEqual([r.code for r in refused], ["use_approve"])
        unblock = _use_approve_guard(Move(project, spec, data, "blocked", "approved", "state"))
        self.assertEqual(unblock, [])
        none = _use_approve_guard(
            Move(project, spec, {**data, "approval": None}, "blocked", "approved", "state")
        )
        self.assertEqual([r.code for r in none], ["use_approve"])

    def test_CLI_APPROVE_AC02_blocked_to_spec_review_clears_approval(self) -> None:
        # CLI-APPROVE-AC02 with CLI-STATE-AC02 (step-1-5 item 17b): rework from blocked.
        root = self.blocked_from("planned", stale=True)
        _code, payload = self.cli(root, "validate")
        stale = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        self.assertIn(f"specone state set {SPEC} spec_review", stale[0]["hint"])
        self.assertNotIn("undo", stale[0]["hint"])
        old = read_state(root, SPEC)["approval"]["ac_hashes"]
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review", "--note", "rework")
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["rework"], payload)
        data = read_state(root, SPEC)
        self.assertIsNone(data["approval"])
        self.assertEqual(data["previous_ac_hashes"], old)
        code, payload = self.approve(root, by="bob")
        self.assertEqual(code, 0, payload)

    def test_CLI_APPROVE_AC02_stale_done_moves_to_draft(self) -> None:
        # CLI-APPROVE-AC02 (step-1-4 item 11): done -> draft is allowed while stale.
        root = self.approved_project()
        data = read_state(root, SPEC)
        write_state(root, SPEC, state="done", approval=data["approval"], history=path_to("done"))
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        _code, payload = self.cli(root, "validate")
        stale = [i for i in payload["issues"] if i["code"] == "approval_stale"]
        self.assertNotIn("undo", stale[0]["hint"])
        self.assertIn(f"specone state set {SPEC} draft", stale[0]["hint"])
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(payload["cli_command"], f"specone state set {SPEC} draft --by <name>")
        self.assertNotIn("undo", payload["reason"])
        code, payload = self.cli(root, "state", "set", SPEC, "draft", "--note", "reopen")
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        code, payload = self.approve(root, by="bob")
        self.assertEqual(code, 0, payload)

    def test_CLI_APPROVE_AC02_stale_blocked_from_draft_moves_to_draft(self) -> None:
        # CLI-APPROVE-AC02: blocked -> draft while stale when blocked_from is draft.
        root = self.blocked_from("draft", stale=True)
        code, payload = self.cli(root, "state", "set", SPEC, "draft", "--note", "answer")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["state"], "draft")

    def test_CLI_APPROVE_AC02_spec_review_keeps_previous_ac_hashes(self) -> None:
        # CLI-APPROVE-AC02 (step-1-4 item 13): the cleared approval's hashes are kept.
        root = self.approved_project()
        old = read_state(root, SPEC)["approval"]["ac_hashes"]
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("move-1")), [], payload)
        data = read_state(root, SPEC)
        self.assertIsNone(data["approval"])
        self.assertEqual(data["previous_ac_hashes"], old)
        code, payload = self.cli(root, "state", "get", SPEC)
        self.assertEqual(check(payload, load_schema("state-1")), [], payload)

    def test_CLI_APPROVE_AC01_records_git_identity(self) -> None:
        # CLI-APPROVE-AC01 (step-1-4 item 18): `git` = {name, email} from git config.
        from tests.git_support import git, git_env

        root = self.project()
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "config", "user.name", "Anna Git")
            git(root, "config", "user.email", "anna@example.invalid")
            code, payload = self.approve(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertEqual(
            read_state(root, SPEC)["approval"]["git"],
            {"name": "Anna Git", "email": "anna@example.invalid"},
        )

    def test_CLI_APPROVE_AC01_git_identity_null_outside_git(self) -> None:
        # CLI-APPROVE-AC01: outside git (or unset) each value is null.
        from tests.git_support import git_env

        root = self.project()
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        env = git_env({"GIT_CEILING_DIRECTORIES": str(root.parent)})
        with mock.patch.dict(os.environ, env, clear=True):
            code, payload = self.approve(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, SPEC)["approval"]["git"], {"name": None, "email": None})

    def test_CLI_APPROVE_AC04_validate_warns_forced_move(self) -> None:
        # CLI-APPROVE-AC04 (step-1-4 item 19): one warning per forced entry since approval.
        root = self.approved_project()
        data = read_state(root, SPEC)
        forced = {**history_entry("implementing", "reviewing"), "forced": True, "note": "F1"}
        old = {**history_entry("planned", "implementing"), "forced": True, "note": "old"}
        history = [*path_to("spec_review"), old, history_entry("spec_review", "approved")]
        history += [history_entry("approved", "planned"), history_entry("planned", "implementing")]
        history.append(forced)
        write_state(
            root,
            SPEC,
            state="reviewing",
            approval=data["approval"],
            history=history,
        )
        _code, payload = self.cli(root, "validate", SPEC)
        warnings = [i for i in payload["issues"] if i["code"] == "forced_move"]
        self.assertEqual(len(warnings), 1, payload)
        self.assertEqual(warnings[0]["severity"], "warning")
        self.assertIn("implementing -> reviewing", warnings[0]["message"])
        self.assertIn("F1", warnings[0]["message"])

    def test_CLI_APPROVE_AC05_approve_renames_review_request(self) -> None:
        # CLI-APPROVE-AC05 (step-1-5 item 7): the request becomes review-request.done.md.
        root = self.project()
        request = root / spec_rel(SPEC, "review-request.md")
        done = root / spec_rel(SPEC, "review-request.done.md")
        done.write_text("older\n", encoding="utf-8")
        request.write_text("please review\n", encoding="utf-8")
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.approve(root)
        self.assertEqual(code, 0, payload)
        self.assertFalse(request.exists())
        self.assertEqual(done.read_text(encoding="utf-8"), "please review\n")
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "status")
        self.assertEqual(payload["specs"][0]["waiting_for"], "approval")

    def test_CLI_APPROVE_AC05_refused_approve_keeps_review_request(self) -> None:
        # CLI-APPROVE-AC05: a refused approve leaves the file in place.
        root = self.project(spec_md(SPEC, open_questions=["Which email?"]))
        request = root / spec_rel(SPEC, "review-request.md")
        request.write_text("please review\n", encoding="utf-8")
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.approve(root)
        self.assertEqual(code, 1, payload)
        self.assertTrue(request.exists())
        self.assertFalse((root / spec_rel(SPEC, "review-request.done.md")).exists())


class ApproveByDefaultAC01Test(ApproveCase):
    """APPROVE-BY-DEFAULT-AC01: the approver defaults to the git `user.name`.

    Every test runs with `git_env()`: no global or system git config, so the
    developer's own git name never leaks in.
    """

    def review_project(self) -> Path:
        """Writes a project with `DEMO` in `spec_review`.

        Returns:
            The project root.
        """
        root = self.project()
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        return root

    def git_project(self, name: str | None) -> Path:
        """Writes a `spec_review` project inside its own git repository.

        Args:
            name: The repository's `user.name`, or None to leave it unset.

        Returns:
            The project root.
        """
        from tests.git_support import git, git_env

        root = self.review_project()
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(root, "init", "-q")
            git(root, "config", "user.email", "anna@example.invalid")
            if name is not None:
                git(root, "config", "user.name", name)
        return root

    def run_isolated(self, root: Path, *by: str) -> tuple[int, str, str]:
        """Runs `specone approve DEMO [--by ...]` with the git config isolated.

        Args:
            root: The project root.
            *by: Extra arguments, for example `"--by", "anna"` or `"--json"`.

        Returns:
            The exit code, stdout and stderr.
        """
        from tests.git_support import git_env

        env = git_env({"GIT_CEILING_DIRECTORIES": str(root.parent)})
        with mock.patch.dict(os.environ, env, clear=True):
            return run_cli(["approve", SPEC, *by, "--root", str(root)])

    def assert_approved_by(self, root: Path, result: tuple[int, str, str], name: str) -> None:
        """Checks that `DEMO` was approved and recorded with `name`.

        Args:
            root: The project root.
            result: The `run_isolated` result.
            name: The expected approver.
        """
        code, out, err = result
        self.assertEqual(code, 0, out + err)
        data = read_state(root, SPEC)
        self.assertEqual(data["state"], "approved")
        approval = data["approval"]
        self.assertEqual(approval["by"], name)
        last = data["history"][-1]
        self.assertEqual((last["from"], last["to"], last["by"]), ("spec_review", "approved", name))

    def assert_needs_name(self, root: Path, result: tuple[int, str, str]) -> None:
        """Checks the exit-2 usage error and that nothing was approved.

        Args:
            root: The project root.
            result: The `run_isolated` result.
        """
        code, out, err = result
        self.assertEqual(code, 2, out + err)
        self.assertIn('--by "Your Name"', out + err)
        data = read_state(root, SPEC)
        self.assertEqual(data["state"], "spec_review")
        self.assertIsNone(data.get("approval"))

    def test_APPROVE_BY_DEFAULT_AC01_no_by_uses_git_name(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: no `--by` -> approval.by == approval.git.name.
        root = self.git_project("Anna Git")
        result = self.run_isolated(root)
        self.assert_approved_by(root, result, "Anna Git")
        approval = read_state(root, SPEC)["approval"]
        self.assertEqual(approval["git"], {"name": "Anna Git", "email": "anna@example.invalid"})
        self.assertEqual(approval["by"], approval["git"]["name"])

    def test_APPROVE_BY_DEFAULT_AC01_no_by_payload_matches_schema(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: same result as `--by "<that name>"` would give.
        import json

        root = self.git_project("Anna Git")
        code, out, err = self.run_isolated(root, "--json")
        self.assertEqual(code, 0, out + err)
        payload = json.loads(out)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        self.assertTrue(payload["approved"], payload)
        self.assertEqual(payload["approval"]["by"], "Anna Git")

    def test_APPROVE_BY_DEFAULT_AC01_git_name_is_trimmed(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: the git name is trimmed before it is recorded.
        root = self.git_project("  Anna Git  ")
        result = self.run_isolated(root)
        self.assert_approved_by(root, result, "Anna Git")
        self.assertEqual(read_state(root, SPEC)["approval"]["git"]["name"], "Anna Git")

    def test_APPROVE_BY_DEFAULT_AC01_blank_by_uses_git_name(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: an empty or blank `--by` falls back to the git name.
        for blank in ("", "   "):
            with self.subTest(by=blank):
                root = self.git_project("Anna Git")
                result = self.run_isolated(root, "--by", blank)
                self.assert_approved_by(root, result, "Anna Git")
                approval = read_state(root, SPEC)["approval"]
                self.assertEqual(approval["by"], approval["git"]["name"])

    def test_APPROVE_BY_DEFAULT_AC01_explicit_by_wins(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: an explicit non-blank `--by` still wins.
        root = self.git_project("Anna Git")
        result = self.run_isolated(root, "--by", "  Bob  ")
        self.assert_approved_by(root, result, "Bob")
        self.assertEqual(read_state(root, SPEC)["approval"]["git"]["name"], "Anna Git")

    def test_APPROVE_BY_DEFAULT_AC01_outside_git_exits_2(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: outside a git repository there is no usable name.
        for by in ((), ("--by", ""), ("--by", "  ")):
            with self.subTest(by=by):
                root = self.review_project()
                self.assert_needs_name(root, self.run_isolated(root, *by))

    def test_APPROVE_BY_DEFAULT_AC01_unset_git_name_exits_2(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: an unset `user.name` (global config isolated) exits 2.
        root = self.git_project(None)
        self.assert_needs_name(root, self.run_isolated(root))

    def test_APPROVE_BY_DEFAULT_AC01_blank_git_name_exits_2(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: a blank `user.name` exits 2.
        root = self.git_project("   ")
        self.assert_needs_name(root, self.run_isolated(root, "--by", " "))

    def test_APPROVE_BY_DEFAULT_AC01_git_missing_exits_2(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: git missing -> no usable name -> exit 2.
        root = self.git_project("Anna Git")
        with mock.patch("specone.secrets.find_program", return_value=None):
            self.assert_needs_name(root, self.run_isolated(root))

    def test_APPROVE_BY_DEFAULT_AC01_failing_git_config_exits_2(self) -> None:
        # APPROVE-BY-DEFAULT-AC01: a failing `git config` -> no usable name -> exit 2.
        import specone.secrets as secrets_mod

        real_git = secrets_mod.git

        def failing_config(root: Path, *args: str) -> bytes | None:
            return None if args[:1] == ("config",) else real_git(root, *args)

        root = self.git_project("Anna Git")
        with mock.patch("specone.secrets.git", side_effect=failing_config):
            self.assert_needs_name(root, self.run_isolated(root))


if __name__ == "__main__":
    unittest.main()
