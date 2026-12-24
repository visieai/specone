"""Tests for the one-time baseline approval of legacy specs (spec: LEGACY-BASELINE).

`specone approve --baseline [<ID>...]` records an approval with `baseline: true`
for each legacy spec and leaves it in `draft` (AC01); a second run changes
nothing (AC03); non-legacy and broken specs are refused (AC04); a baselined
spec stays legacy until it moves (AC05); the stale check and `specone amend`
work for it (AC06); only the owner runs it (AC07).

Fixture AC IDs come from `flow_support.ac_ids`, so tracing this repository does
not count them as mentions of real ACs.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
from pathlib import Path
from typing import Any, cast
from unittest import mock

from specone import approve as approve_mod
from specone.spec import parse_spec
from tests.flow_support import (
    ac_ids,
    read_state,
    spec_md,
    spec_rel,
    state_file,
    status_rows,
    write_state,
)
from tests.git_support import git, git_env
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli
from tests.test_approve import path_to
from tests.test_context import SK_ID, SK_SOURCE, ContextCase, generated_md
from tests.test_human_only import bash, denied

REPO = Path(__file__).resolve().parents[3]
A = "ALPHA"
B = "BRAVO"
OWNER = "Owner Name"


class BaselineCase(ContextCase):
    """Base class: a temporary project with two legacy specs A and B."""

    def project(self, files: dict[str, str | bytes] | None = None) -> Path:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        base: dict[str, str | bytes] = {spec_rel(A): spec_md(A), spec_rel(B): spec_md(B, acs=3)}
        return make_project(tmp, {**base, **(files or {})})

    def text(self, root: Path, *args: str) -> tuple[int, str, str]:
        return run_cli([*args, "--root", str(root)])

    def baseline(self, root: Path, *ids: str) -> tuple[int, dict[str, Any]]:
        return self.cli(root, "approve", "--baseline", *ids, "--by", OWNER)

    def schema_ok(self, payload: dict[str, Any], name: str) -> None:
        self.assertEqual(check(payload, load_schema(name)), [], payload)

    def edit_ac(self, root: Path, spec_id: str) -> None:
        path = root / spec_rel(spec_id)
        path.write_text(
            path.read_text(encoding="utf-8").replace("Behaviour 1", "Behaviour one"),
            encoding="utf-8",
        )

    def files(self, root: Path) -> dict[str, bytes]:
        return {
            p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and ".specone/state" not in p.relative_to(root).as_posix()
        }


class BaselineAC01Test(BaselineCase):
    """LEGACY-BASELINE-AC01: the baseline records hashes without moving the spec."""

    def test_LEGACY_BASELINE_AC01_state_and_payload(self) -> None:
        root = self.project()
        code, payload = self.baseline(root, A, B)
        self.assertEqual(code, 0, payload)
        self.schema_ok(payload, "approve-1")
        self.assertIs(payload["baseline"], True)
        self.assertEqual([r["id"] for r in payload["results"]], [A, B])
        for result, spec_id, count in zip(payload["results"], (A, B), (2, 3), strict=True):
            state = read_state(root, spec_id)
            _c, got = self.cli(root, "state", "get", spec_id)
            self.schema_ok(got, "state-1")
            _c, got = self.cli(root, "context", spec_id)
            self.schema_ok(got, "context-1")  # the baseline flag in context too
            self.assertEqual(
                (state["state"], state["lane"], state["history"]), ("draft", "full", [])
            )
            approval = state["approval"]
            path = root / spec_rel(spec_id)
            spec = parse_spec(path.read_text(encoding="utf-8"), path, root)
            self.assertEqual(approval["by"], OWNER)
            self.assertIs(approval["baseline"], True)
            self.assertEqual(approval["hash"], approve_mod.spec_hash(spec))
            self.assertEqual(approval["ac_hashes"], approve_mod.ac_hashes(spec))
            self.assertEqual(approval["test_hash"], approve_mod.test_hash(spec))
            self.assertEqual(approval["test_field_hashes"], approve_mod.test_field_hashes(spec))
            self.assertIn("git", approval)
            self.assertEqual(
                result,
                {
                    "id": spec_id,
                    "approved": False,
                    "outcome": "recorded",
                    "acs": ac_ids(spec_id, count),
                    "refusals": [],
                    "approval": approval,
                    "state": "draft",
                },
            )

    def test_LEGACY_BASELINE_AC01_validates_the_project_once(self) -> None:
        # Review nit validate-per-spec: one validate for every spec of the baseline.
        root = self.project({spec_rel("CHARLIE"): spec_md("CHARLIE")})
        with mock.patch.object(
            approve_mod, "validate", wraps=cast(Any, approve_mod).validate
        ) as spy:
            code, payload = self.baseline(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(len(payload["results"]), 3)
        self.assertEqual(spy.call_count, 1)

    def test_LEGACY_BASELINE_AC01_text_line_per_spec(self) -> None:
        root = self.project()
        code, out, err = self.text(root, "approve", "--baseline", A, B, "--by", OWNER)
        self.assertEqual(code, 0, err)
        self.assertEqual(
            out.splitlines(),
            [
                f"{A}: baseline recorded for 2 ACs by {OWNER}",
                f"{B}: baseline recorded for 3 ACs by {OWNER}",
            ],
        )

    def test_LEGACY_BASELINE_AC01_by_defaults_to_git_name(self) -> None:
        root = self.project()
        env = git_env(
            {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.name", "GIT_CONFIG_VALUE_0": OWNER}
        )
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        git(root, "init", "-q", "-b", "main")
        code, payload = self.cli(root, "approve", "--baseline", A)
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(root, A)["approval"]["by"], OWNER)
        self.assertEqual(read_state(root, A)["approval"]["git"]["name"], OWNER)

    def test_LEGACY_BASELINE_AC01_blank_by_without_git_name_is_usage_error(self) -> None:
        root = self.project()
        self.enterContext(mock.patch.dict(os.environ, git_env(), clear=True))
        before = self.files(root)
        code, _payload = self.cli(root, "approve", "--baseline", A, "--by", " ")
        self.assertEqual(code, 2)
        self.assertEqual(self.files(root), before)

    def test_LEGACY_BASELINE_AC01_no_id_records_every_legacy_spec(self) -> None:
        extra: dict[str, str | bytes] = {
            spec_rel("CHARLIE"): spec_md("CHARLIE"),
            spec_rel(SK_ID): generated_md(SK_ID, "spec-kit", SK_SOURCE),
        }
        root = self.project(extra)
        write_state(root, "CHARLIE", history=path_to("draft"))
        tracked = state_file(root, "CHARLIE").read_bytes()
        code, payload = self.cli(root, "approve", "--baseline", "--by", OWNER)
        self.assertEqual(code, 0, payload)
        self.assertEqual([r["id"] for r in payload["results"]], [A, B])  # folder path order
        self.assertEqual(state_file(root, "CHARLIE").read_bytes(), tracked)
        self.assertFalse(state_file(root, SK_ID).exists())

    def test_LEGACY_BASELINE_AC01_no_legacy_spec_writes_nothing(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = make_project(tmp, {spec_rel(A): spec_md(A)})
        write_state(root, A, history=path_to("draft"))
        before = self.files(root)
        code, payload = self.cli(root, "approve", "--baseline", "--by", OWNER)
        self.assertEqual((code, payload["results"]), (0, []), payload)
        _code, out, _err = self.text(root, "approve", "--baseline", "--by", OWNER)
        self.assertEqual(out.strip(), "no legacy specs")
        self.assertEqual(self.files(root), before)


class BaselineAC03Test(BaselineCase):
    """LEGACY-BASELINE-AC03: running it again changes nothing."""

    def test_LEGACY_BASELINE_AC03_second_run_unchanged(self) -> None:
        root = self.project()
        self.baseline(root, A, B)
        before = self.files(root)
        code, payload = self.baseline(root, A, B)
        self.assertEqual(code, 0, payload)
        self.assertEqual([r["outcome"] for r in payload["results"]], ["unchanged", "unchanged"])
        _c, out, _e = self.text(root, "approve", "--baseline", A, "--by", OWNER)
        at = read_state(root, A)["approval"]["at"]
        self.assertEqual(out.strip(), f"{A}: baseline already recorded by {OWNER} on {at}")
        self.assertEqual(self.files(root), before)

    def test_LEGACY_BASELINE_AC03_changed_spec_refused_stale(self) -> None:
        root = self.project()
        self.baseline(root, A, B)
        self.edit_ac(root, A)
        path = root / spec_rel(B)
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "owner: tester\n", "owner: tester\ntest: make t\n"
            ),
            encoding="utf-8",
        )
        states = {i: state_file(root, i).read_bytes() for i in (A, B)}
        code, payload = self.baseline(root, A, B)
        self.assertEqual(code, 1, payload)
        for result in payload["results"]:
            self.assertEqual(result["outcome"], "refused")
            self.assertEqual([r["code"] for r in result["refusals"]], ["approval_stale"])
        self.assertIn(ac_ids(A, 1)[0], payload["results"][0]["refusals"][0]["message"])
        self.assertIn("`test`", payload["results"][1]["refusals"][0]["message"])
        self.assertEqual({i: state_file(root, i).read_bytes() for i in (A, B)}, states)

    def test_LEGACY_BASELINE_AC03_test_only_change_names_the_reapprove_path(self) -> None:
        # LEGACY-BASELINE-AC03, AC06 (release audit): amend needs a changed AC, so a
        # baseline whose only change is `tests` names state set, then approve.
        root = self.project()
        self.baseline(root, A, B)
        self.edit_ac(root, A)
        path = root / spec_rel(B)
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "owner: tester\n", "owner: tester\ntest: make t\n"
            ),
            encoding="utf-8",
        )
        _code, payload = self.baseline(root, A, B)
        first, second = (r["refusals"][0]["message"] for r in payload["results"])
        self.assertIn(f"specone amend {A}", first)
        self.assertNotIn("specone amend", second)
        self.assertIn(f"specone state set {B} spec_review", second)
        self.assertEqual(self.cli(root, "state", "set", B, "spec_review", "--by", OWNER)[0], 0)
        code, out = self.cli(root, "approve", B, "--by", OWNER)
        self.assertEqual(code, 0, out)


class BaselineAC04Test(BaselineCase):
    """LEGACY-BASELINE-AC04: non-legacy and broken specs are refused."""

    def test_LEGACY_BASELINE_AC04_each_refused_in_order(self) -> None:
        extra: dict[str, str | bytes] = {
            spec_rel("TRACKED"): spec_md("TRACKED"),
            spec_rel(SK_ID): generated_md(SK_ID, "spec-kit", SK_SOURCE),
            spec_rel("LOST"): spec_md("LOST"),
            spec_rel("LOST", "metrics.json"): "[]\n",
            spec_rel("BROKEN"): spec_md("BROKEN"),
            spec_rel("BROKEN", "state.json"): "{",
            spec_rel("EMPTY"): spec_md("EMPTY", acs=0),
            spec_rel("ASKING"): spec_md("ASKING", open_questions=["Which one?"]),
        }
        root = self.project(extra)
        write_state(root, "TRACKED", state="approved", history=path_to("approved"))
        before = self.files(root)
        ids = ["TRACKED", SK_ID, "LOST", "BROKEN", "NOPE", "EMPTY", "ASKING", A]
        code, payload = self.baseline(root, *ids)
        self.assertEqual(code, 1, payload)
        self.schema_ok(payload, "approve-1")
        results = payload["results"]
        self.assertEqual([r["id"] for r in results], ids)
        codes = [{r["code"] for r in result["refusals"]} for result in results]
        self.assertEqual(
            codes,
            [
                {"not_legacy"},
                {"not_legacy"},
                {"not_legacy"},
                {"state_unreadable"},
                {"unknown_spec"},
                {"validation_errors"},
                {"open_questions"},
                set(),
            ],
        )
        self.assertEqual((results[4]["approval"], results[4]["state"]), (None, None))
        self.assertEqual(results[-1]["outcome"], "recorded")
        # Review F1: each not_legacy message names its own reason.
        messages = [result["refusals"][0]["message"] for result in results[:3]]
        self.assertIn("(state approved)", messages[0])
        self.assertIn("generated", messages[1])
        self.assertIn("lost its state.json", messages[2])
        self.assertTrue(all("(state draft)" not in m for m in messages[1:]), messages)
        after = self.files(root)
        after.pop(spec_rel(A, "state.json"))
        self.assertEqual(after, before)

    def test_LEGACY_BASELINE_AC04_shared_id_written_for_none(self) -> None:
        # Review F1: two folders with one ID are refused, never written.
        root = self.project({"specs/features/alpha-copy/spec.md": spec_md(A, acs=0)})
        code, payload = self.baseline(root, A)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["results"][0]["refusals"][0]["code"], "validation_errors")
        self.assertFalse(state_file(root, A).exists())

    def test_LEGACY_BASELINE_AC04_usage_errors_write_nothing(self) -> None:
        root = self.project()
        before = self.files(root)
        for extra in ([A, A], [A, "--pr", "3"], [A, "--note", "x"]):
            code, _payload = self.cli(root, "approve", "--baseline", *extra, "--by", OWNER)
            self.assertEqual(code, 2, extra)
        self.assertEqual(self.files(root), before)


class BaselineAC05Test(BaselineCase):
    """LEGACY-BASELINE-AC05: a baselined spec stays legacy until it moves."""

    def test_LEGACY_BASELINE_AC05_status_next_and_state_get(self) -> None:
        root = self.project()
        self.baseline(root, A)
        self.edit_ac(root, A)  # also when its approval is stale
        row = status_rows(self, root)[A]
        # LEGACY-SPECS-AC02: a spec whose only record is a baseline gets the legacy row.
        self.assertEqual(
            (row["state"], row["lane"], row["waiting_for"]), ("legacy", "full", "none")
        )
        # LEGACY-SPECS-AC01: `next` skips it the same way.
        _c, step = self.cli(root, "next")
        self.assertIn("spec_id", step)
        self.assertNotEqual(step["spec_id"], A, step)
        _c, got = self.cli(root, "state", "get", A)
        self.assertEqual(got["state"], "draft")
        self.assertIs(got["approval"]["baseline"], True)

    def test_LEGACY_BASELINE_AC05_open_blocker_still_shows(self) -> None:
        root = self.project()
        self.baseline(root, A)
        self.add_blocker(root, A)
        row = status_rows(self, root)[A]
        self.assertEqual((row["state"], row["waiting_for"]), ("legacy", "open_blockers"))

    def test_LEGACY_BASELINE_AC05_moved_spec_is_no_longer_legacy(self) -> None:
        root = self.project()
        self.baseline(root, A)
        code, moved = self.cli(root, "state", "set", A, "spec_review", "--by", OWNER)
        self.assertEqual(code, 0, moved)
        self.assertEqual(len(read_state(root, A)["history"]), 1)
        row = status_rows(self, root)[A]
        self.assertEqual(row["state"], "spec_review")


class BaselineAC06Test(BaselineCase):
    """LEGACY-BASELINE-AC06: guards and amend work for a baselined spec."""

    def test_LEGACY_BASELINE_AC06_validate_stale_then_amend(self) -> None:
        root = self.project()
        self.baseline(root, A)
        self.edit_ac(root, A)
        changed = ac_ids(A, 1)[0]
        _c, report = self.cli(root, "validate", A)
        stale = [i for i in report["issues"] if i["code"] == "approval_stale"]
        self.assertEqual(len(stale), 1, report)
        self.assertEqual(stale[0]["severity"], "error")
        self.assertIn(changed, stale[0]["message"])
        with mock.patch("sys.stdin", io.StringIO("clearer wording")):
            code, amended = self.cli(root, "amend", A, "--note", "-")
        self.assertEqual(code, 0, amended)
        self.assertEqual((amended["from"], amended["changed"]), ("draft", [changed]))
        self.assertEqual(read_state(root, A)["state"], "spec_review")
        self.assertIn(
            f"{changed} amended: clearer wording", (root / spec_rel(A)).read_text("utf-8")
        )

    def test_LEGACY_BASELINE_AC06_no_change_and_plain_draft_refused(self) -> None:
        root = self.project()
        self.baseline(root, A)
        write_state(root, B, history=path_to("draft"))
        code, out, err = self.text(root, "amend", A, "--note", "x")
        self.assertEqual(code, 1)
        self.assertIn("no AC changed since approval", out + err)
        code, _out, err = self.text(root, "amend", B, "--note", "x")
        self.assertEqual(code, 1)
        self.assertIn("amend needs an approved spec", err)


class BaselineAC07Test(BaselineCase):
    """LEGACY-BASELINE-AC07: only the owner runs it."""

    def test_LEGACY_BASELINE_AC07_guard_refuses_agent(self) -> None:
        refused, _reason = denied(bash("specone approve --baseline"))
        self.assertTrue(refused)

    def test_LEGACY_BASELINE_AC07_owner_words_pass_baseline(self) -> None:
        root = self.project()
        env = git_env(
            {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.name", "GIT_CONFIG_VALUE_0": OWNER}
        )
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        git(root, "init", "-q", "-b", "main")
        with mock.patch("sys.stdin", io.StringIO(f"--baseline {A}\n")):
            code, out, err = run_cli(["owner", "approve", "--root", str(root), "--json"])
        self.assertEqual(code, 0, (out, err))
        payload = json.loads(out)
        self.assertEqual(payload["results"][0]["outcome"], "recorded")
        self.assertIs(read_state(root, A)["approval"]["baseline"], True)
        with mock.patch("sys.stdin", io.StringIO(f"--dry-run {A}\n")):
            code, _out, _err = run_cli(["owner", "approve", "--root", str(root)])
        self.assertEqual(code, 2)

    def test_LEGACY_BASELINE_AC07_argument_hint_names_baseline(self) -> None:
        skill = (REPO / "plugin/skills/approve/SKILL.md").read_text(encoding="utf-8")
        hint = next(line for line in skill.splitlines() if line.startswith("argument-hint:"))
        self.assertIn("--baseline", hint)
