"""Tests for the amend path (spec: AMEND-PROOF).

`specone amend X --source SRC` names the spec that built and proved the
behavior an amended AC now describes. After the owner's approval X moves
straight on to `verifying`, with one `green` run linked to SRC's proof
(`proven_by`). The move `approved -> verifying` is guarded and cannot be
forced, and done waits while SRC has no proof.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import (
    GWT,
    json_out,
    read_state,
    spec_md,
    spec_rel,
    state_file,
    write_state,
)
from tests.git_support import git
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_spec_amend import REASON, today_values
from tests.test_verify_once import (
    APP_CONFIG,
    COPIED,
    OTHER,
    THIRD,
    SharedProofCase,
    clean_run,
    failed_run,
)
from tests.test_workflow import AC1, AC2, SPEC, entry, path_to

IMPL_INDEX = len(path_to("implementing"))
REBUILD = "amend without --source to rebuild"


def amended_history(source: str = OTHER) -> list[dict[str, Any]]:
    """A history up to `spec_review` whose last move names the amend source."""
    history = [*path_to("approved"), entry("approved", "spec_review")]
    history[-1]["amend_source"] = source
    return history


class AmendProofCase(SharedProofCase):
    """DEMO (X), OTHER (SRC) and ZETA in one git project; the app's test is a marker command."""

    def setUp(self) -> None:
        """Commits the project once per test."""
        super().setUp()
        config = APP_CONFIG + f"test = '''{self.cmd}'''\n"
        extra = {spec_rel(o): spec_md(o) for o in (OTHER, THIRD)}
        extra.update({"tests/test_demo.py": f"# covers {AC1} and {AC2}\n", "src.py": "x = 1\n"})
        self.root = self.project(config=config, extra=extra)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")

    def proof_run(self, **fields: Any) -> dict[str, Any]:
        """SRC's clean passing green run of the app's test at HEAD."""
        fields.setdefault("phase", "green")
        fields.setdefault("move_index", IMPL_INDEX)
        return clean_run(self.cmd, self.head(self.root), **fields)

    def source(self, runs: list[dict[str, Any]] | None = None, **fields: Any) -> None:
        """Writes OTHER in implementing with runs (by default one proof run)."""
        fields.setdefault("state", "implementing")
        fields.setdefault("history", path_to("implementing"))
        write_state(self.root, OTHER, runs=[self.proof_run()] if runs is None else runs, **fields)

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--root` and JSON output."""
        return json_out([*args, "--root", str(root)])

    def approve(self) -> tuple[int, dict[str, Any]]:
        """Runs `specone approve DEMO --by anna --json`."""
        return self.cli(self.root, "approve", SPEC, "--by", "anna")

    def amend(self, *extra: str) -> tuple[int, str, str]:
        """Runs `specone amend DEMO --note - [extra]` with REASON on stdin."""
        with mock.patch("sys.stdin", io.StringIO(REASON + "\n")):
            return run_cli(["amend", SPEC, "--note", "-", "--root", str(self.root), *extra])

    def approved_then_edited(self) -> None:
        """Approves DEMO (its first text) through the CLI, then edits AC1."""
        (self.root / spec_rel(SPEC)).write_text(spec_md(SPEC), encoding="utf-8")
        write_state(self.root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.approve()
        self.assertEqual(code, 0, payload)
        path = self.root / spec_rel(SPEC)
        marker = f"### {AC1}: Behaviour 1\n\n{GWT}"
        text = path.read_text(encoding="utf-8")
        self.assertIn(marker, text)
        changed = marker.replace("**Then** it works", "**Then** it warns")
        path.write_text(text.replace(marker, changed, 1), encoding="utf-8")

    def history_lines(self) -> list[str]:
        """The list lines of DEMO's `## History` section."""
        text = (self.root / spec_rel(SPEC)).read_text(encoding="utf-8")
        section = text.split("## History", 1)[-1] if "## History" in text else ""
        return [line.strip() for line in section.splitlines() if line.strip().startswith("- ")]

    def snapshot(self) -> tuple[bytes, bytes]:
        """DEMO's spec.md and state.json bytes."""
        return (self.root / spec_rel(SPEC)).read_bytes(), state_file(self.root, SPEC).read_bytes()

    def refusal_codes(self, payload: dict[str, Any]) -> list[str]:
        """The refusal codes of a payload."""
        return [r["code"] for r in payload.get("refusals", [])]


class AmendSourceAC01Test(AmendProofCase):
    """AMEND-PROOF-AC01: amend names the spec that built the behavior."""

    def test_AMEND_PROOF_AC01_history_line_and_state_name_source(self) -> None:
        # AMEND-PROOF-AC01 (Then): `Amended by SRC: <AC IDs> amended: <reason>`;
        # the move into spec_review has amend_source.
        self.source()
        self.approved_then_edited()
        before = self.history_lines()
        code, out, err = self.amend("--source", OTHER, "--json")
        self.assertEqual(code, 0, out + err)
        added = self.history_lines()[len(before) :]
        self.assertEqual(len(added), 1, added)
        match = re.fullmatch(rf"- (\S+): Amended by {OTHER}: {AC1} amended: (.+)", added[0])
        self.assertIsNotNone(match, added[0])
        assert match is not None
        self.assertIn(match.group(1), today_values())
        self.assertEqual(match.group(2), REASON)
        last = read_state(self.root, SPEC)["history"][-1]
        self.assertEqual((last["to"], last.get("amend_source")), ("spec_review", OTHER))

    def test_AMEND_PROOF_AC01_result_has_source_proof_and_says_verifying(self) -> None:
        # AMEND-PROOF-AC01 (And): `source`, `proof` (SRC's run); text names verifying.
        self.source()
        self.approved_then_edited()
        code, payload = self.cli(self.root, "amend", SPEC, "--note", REASON, "--source", OTHER)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["source"], OTHER)
        self.assertEqual(payload["proof"], self.proof_run())
        self.assertEqual(check(payload, load_schema("amend-1")), [], payload)
        self.source()
        self.approved_then_edited()
        code, out, _err = self.amend("--source", OTHER)
        self.assertEqual(code, 0, out)
        self.assertIn("verifying", out)

    def test_AMEND_PROOF_AC01_refused_cases_write_nothing(self) -> None:
        # AMEND-PROOF-AC01 (And): no such spec, X itself, cancelled, no proof run.
        cases: dict[str, tuple[str, dict[str, Any]]] = {
            "NO-SUCH": ("NO-SUCH", {}),
            "itself": (SPEC, {}),
            "cancelled": (OTHER, {"state": "cancelled"}),
            "no proof": (OTHER, {"runs": []}),
        }
        for name, (source, fields) in cases.items():
            with self.subTest(case=name):
                self.source(**fields)
                self.approved_then_edited()
                before = self.snapshot()
                code, out, err = self.amend("--source", source)
                self.assertEqual(code, 1, out + err)
                self.assertIn(REBUILD, out + err)
                self.assertIn(source if name != "no proof" else "proof", out + err)
                self.assertEqual(self.snapshot(), before)

    def test_AMEND_PROOF_AC01_proof_rule_rejects_runs_that_do_not_count(self) -> None:
        # AMEND-PROOF-AC01 (And, Glossary proof rule): spec-scoped, reused, dirty,
        # before implementing, another command, or spoiled by a failed run.
        head = self.head(self.root)
        cases = {
            "scope": [self.proof_run(scope="spec")],
            "proven_by": [self.proof_run(proven_by=THIRD)],
            "dirty": [self.proof_run(dirty=True)],
            "old round": [self.proof_run(move_index=IMPL_INDEX - 1)],
            "other command": [clean_run("true", head, phase="green", move_index=IMPL_INDEX)],
            "red": [self.proof_run(phase="red")],
        }
        for name, runs in cases.items():
            with self.subTest(case=name):
                self.source(runs)
                self.approved_then_edited()
                code, out, err = self.amend("--source", OTHER)
                self.assertEqual(code, 1, f"{name}: {out}{err}")
        with self.subTest(case="spoiled"):
            self.source()
            write_state(self.root, THIRD, runs=[failed_run(self.cmd, head, move_index=0)])
            self.approved_then_edited()
            code, out, err = self.amend("--source", OTHER)
            self.assertEqual(code, 1, out + err)
            self.assertIn(REBUILD, out + err)

    def test_AMEND_PROOF_AC01_without_source_nothing_changes(self) -> None:
        # AMEND-PROOF-AC01 (And): the plain History line and no amend_source.
        self.source()
        self.approved_then_edited()
        before = self.history_lines()
        code, out, err = self.amend()
        self.assertEqual(code, 0, out + err)
        added = self.history_lines()[len(before) :]
        self.assertRegex(added[0], rf"^- \S+: {AC1} amended: ")
        self.assertNotIn("amend_source", read_state(self.root, SPEC)["history"][-1])


class ApproveAC02Test(AmendProofCase):
    """AMEND-PROOF-AC02: approval moves the spec straight to verifying."""

    def amended(self) -> None:
        """DEMO in spec_review, its last move naming OTHER."""
        write_state(self.root, SPEC, state="spec_review", history=amended_history())

    def test_AMEND_PROOF_AC02_approve_moves_to_verifying_with_note(self) -> None:
        # AMEND-PROOF-AC02 (Then): approved, then verifying with the note and amend_source.
        self.source()
        self.amended()
        code, payload = self.approve()
        self.assertEqual(code, 0, payload)
        state = read_state(self.root, SPEC)
        self.assertEqual(state["state"], "verifying")
        self.assertIsInstance(state["approval"], dict)
        moves = [(h["from"], h["to"]) for h in state["history"][-2:]]
        self.assertEqual(moves, [("spec_review", "approved"), ("approved", "verifying")])
        last = state["history"][-1]
        self.assertEqual(last["note"], f"amend proof from {OTHER}")
        self.assertEqual(last["amend_source"], OTHER)

    def test_AMEND_PROOF_AC02_one_green_run_proven_by_source(self) -> None:
        # AMEND-PROOF-AC02 (And): one green run copying SRC's run, move_index of the move.
        self.source()
        self.amended()
        code, payload = self.approve()
        self.assertEqual(code, 0, payload)
        state = read_state(self.root, SPEC)
        self.assertEqual(len(state["runs"]), 1, state["runs"])
        run = state["runs"][0]
        source = self.proof_run()
        self.assertEqual((run["phase"], run["proven_by"]), ("green", OTHER))
        # move_index as testrun records it right after the move (runs since entering verifying)
        self.assertEqual(run["move_index"], len(state["history"]))
        for key in COPIED:
            self.assertEqual(run[key], source[key], key)

    def test_AMEND_PROOF_AC02_result_and_next_step(self) -> None:
        # AMEND-PROOF-AC02 (And): `amend_proof` and `state` verifying; next is /specone:spec.
        self.source()
        self.amended()
        code, payload = self.approve()
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["state"], "verifying")
        self.assertEqual(payload["amend_proof"], read_state(self.root, SPEC)["runs"][0])
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        code, state = self.cli(self.root, "state", "get", SPEC)
        self.assertEqual(check(state, load_schema("state-1")), [], state)
        code, step = self.cli(self.root, "next", SPEC)
        self.assertEqual(code, 0, step)
        self.assertIn(f"/specone:spec {SPEC}", str(step))

    def test_AMEND_PROOF_AC02_no_proof_stays_approved_and_says_why(self) -> None:
        # AMEND-PROOF-AC02 (And): the approval is written; X stays approved; null proof.
        self.source(runs=[])
        self.amended()
        code, payload = self.approve()
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["state"], "approved")
        self.assertIsNone(payload["amend_proof"])
        state = read_state(self.root, SPEC)
        self.assertEqual(state["state"], "approved")
        self.assertIsInstance(state["approval"], dict)
        self.assertEqual(state["runs"], [])
        write_state(self.root, SPEC, state="spec_review", history=amended_history())
        code, out, _err = run_cli(["approve", SPEC, "--by", "anna", "--root", str(self.root)])
        self.assertEqual(code, 0, out)
        self.assertIn("plan", out)
        self.assertIn(f"state set {SPEC} verifying", out)


class GuardAC03Test(AmendProofCase):
    """AMEND-PROOF-AC03: the move from approved to verifying is guarded."""

    def approved(self, history: list[dict[str, Any]]) -> None:
        """DEMO in approved with a history and an approval of its current ACs."""
        write_state(self.root, SPEC, state="spec_review", history=history)
        code, payload = self.approve()
        self.assertEqual(code, 0, payload)

    def test_AMEND_PROOF_AC03_state_set_does_what_ac02_does(self) -> None:
        # AMEND-PROOF-AC03 (Then): allowed on the amend path; records the proven_by run.
        self.source(runs=[])
        self.approved(amended_history())
        self.source()
        code, payload = self.cli(self.root, "state", "set", SPEC, "verifying", "--by", "x")
        self.assertEqual(code, 0, payload)
        state = read_state(self.root, SPEC)
        self.assertEqual(state["state"], "verifying")
        self.assertEqual(state["history"][-1]["amend_source"], OTHER)
        self.assertEqual([r["proven_by"] for r in state["runs"]], [OTHER])

    def test_AMEND_PROOF_AC03_refused_unforceable_names_missing_part(self) -> None:
        # AMEND-PROOF-AC03 (And): amend_proof_missing, --force cannot override, nothing written.
        self.source(runs=[])
        self.approved(amended_history())
        lane_trip = read_state(self.root, SPEC)["history"] + [
            entry("approved", "implementing"),
            entry("implementing", "approved"),
        ]
        cases = {
            "no source": (path_to("approved"), "amend"),
            "no proof": (None, "proof"),
            "implementing since": (lane_trip, "implementing"),
        }
        for name, (history, word) in cases.items():
            with self.subTest(case=name):
                if history is not None:
                    data = read_state(self.root, SPEC)
                    data["history"] = history
                    write_state(self.root, SPEC, **{k: v for k, v in data.items() if k != "id"})
                before = state_file(self.root, SPEC).read_bytes()
                for extra in ((), ("--force", "--note", "go")):
                    argv = ("state", "set", SPEC, "verifying", "--by", "x", *extra)
                    code, payload = self.cli(self.root, *argv)
                    self.assertEqual(code, 1, payload)
                    found = [r for r in payload["refusals"] if r["code"] == "amend_proof_missing"]
                    self.assertEqual(len(found), 1, payload)
                    self.assertFalse(found[0]["forceable"])
                    self.assertIn(word, found[0]["message"])
                    self.assertEqual(state_file(self.root, SPEC).read_bytes(), before)

    def test_AMEND_PROOF_AC03_other_moves_keep_the_table(self) -> None:
        # AMEND-PROOF-AC03 (And): approved still goes to planned; the rest of the table holds.
        from specone.state import BACKWARD, FORWARD, allowed_moves, default_state

        data = default_state(SPEC)
        data.update(state="approved")
        self.assertEqual(
            allowed_moves(data), ["spec_review", "planned", "verifying", "blocked", "cancelled"]
        )
        self.assertNotIn(("approved", "verifying"), FORWARD | BACKWARD)
        self.source()
        self.approved(amended_history())
        code, payload = self.cli(self.root, "state", "set", SPEC, "spec_review", "--by", "x")
        self.assertEqual(code, 0, payload)


class DoneAC04Test(AmendProofCase):
    """AMEND-PROOF-AC04: done waits while the source has no proof."""

    def on_amend_path(self, extra: list[dict[str, Any]] | None = None) -> None:
        """DEMO in verifying through the amend path (state written directly)."""
        history = [*amended_history(), entry("spec_review", "approved")]
        history.append({**entry("approved", "verifying"), "amend_source": OTHER})
        history += extra or []
        write_state(self.root, SPEC, state=history[-1]["to"], history=history)

    def done(self) -> tuple[int, dict[str, Any]]:
        """Tries `state set DEMO done`."""
        return self.cli(self.root, "state", "set", SPEC, "done", "--by", "x")

    def test_AMEND_PROOF_AC04_source_without_proof_refuses_done(self) -> None:
        # AMEND-PROOF-AC04 (Then, And): SRC sent back to implementing has no proof:
        # amend_source_open names SRC and its state.
        self.source(history=[*path_to("implementing"), entry("verifying", "implementing")])
        self.on_amend_path()
        code, payload = self.done()
        self.assertEqual(code, 1, payload)
        found = [r for r in payload["refusals"] if r["code"] == "amend_source_open"]
        self.assertEqual(len(found), 1, payload)
        self.assertIn(OTHER, found[0]["message"])
        self.assertIn("implementing", found[0]["message"])

    def test_AMEND_PROOF_AC04_verify_and_review_stay_required(self) -> None:
        # AMEND-PROOF-AC04 (And): with SRC's proof, the verify run and end review still count.
        self.source()
        self.on_amend_path()
        code, payload = self.done()
        self.assertEqual(code, 1, payload)
        codes = self.refusal_codes(payload)
        self.assertNotIn("amend_source_open", codes)
        self.assertIn("done_verify_missing", codes)
        self.assertIn("done_review_missing", codes)

    def test_AMEND_PROOF_AC04_back_in_implementing_normal_path(self) -> None:
        # AMEND-PROOF-AC04 (And): after implementing, AC04 no longer applies; red then green.
        self.source(runs=[])
        self.on_amend_path([entry("verifying", "implementing"), entry("implementing", "verifying")])
        code, payload = self.done()
        self.assertNotIn("amend_source_open", self.refusal_codes(payload))
        write_state(
            self.root,
            SPEC,
            state="implementing",
            history=read_state(self.root, SPEC)["history"][:-1],
        )
        code, payload = self.cli(self.root, "state", "set", SPEC, "reviewing", "--by", "x")
        self.assertEqual(code, 1, payload)
        self.assertIn("red_green_missing", self.refusal_codes(payload))
