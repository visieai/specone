"""Tests that a review flags drift in other specs' ACs (spec: DRIFT-CHECK).

`findings scope` lists the other approved specs whose files the kept files
are, with the ACs to check (AC01); `findings add` takes a non-blocking
`drift_ac` finding from the spec-compliance lens (AC02); such a finding
closes when that AC's text changed, and the review skill asks the owner to
amend or revert (AC03).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.flow_support import spec_md, spec_rel, write_state
from tests.git_support import git
from tests.test_review_reuse import OTHER, SECRET_NAME, ReuseCase
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
MINE = f"feat({SPEC}): mine"
ALPHA = "ALPHA"
APPROVAL = {"by": "tester", "at": "2026-12-01T00:00:00Z", "hash": "0" * 64, "ac_hashes": {}}
ALL_ACS = [
    {"id": f"{OTHER}-AC01", "title": "Behaviour 1"},
    {"id": f"{OTHER}-AC02", "title": "Behaviour 2"},
]


def drift(**fields: Any) -> dict[str, Any]:
    """One spec-compliance finding that names OTHER's AC01 as drifted."""
    item: dict[str, Any] = {
        "lens": "spec-compliance",
        "severity": "minor",
        "slug": f"drift-{OTHER.lower()}-ac01",
        "file": "src/x.py",
        "line": 1,
        "summary": f"{OTHER}-AC01 says it works; the code now does not.",
        "evidence": "x = 1",
        "verified": False,
        "drift_ac": f"{OTHER}-AC01",
    }
    item.update(fields)
    return item


class DriftCase(ReuseCase):
    """DEMO on `feat/demo` and a second spec OTHER, approved unless told otherwise."""

    def other(
        self,
        root: Path,
        spec_id: str = OTHER,
        *,
        code: str = "[src/x.py]",
        status: str = "active",
        state: dict[str, Any] | None = None,
    ) -> None:
        """Writes another spec with `code` and `status`, and its state when given."""
        text = spec_md(spec_id, status=status)
        if code:
            text = text.replace("owner: tester\n", f"owner: tester\ncode: {code}\n", 1)
        files = {spec_rel(spec_id): text}
        self.commit(root, files, f"docs({spec_id}): spec")
        if state is not None:
            write_state(root, spec_id, **state)
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", f"chore({spec_id}): state")

    def others(self, root: Path, *extra: str) -> list[dict[str, Any]]:
        return list(self.scope(root, *extra)["other_specs"])

    def ids(self, root: Path, *extra: str) -> list[str]:
        return [entry["id"] for entry in self.others(root, *extra)]

    def record(self, root: Path, items: list[dict[str, Any]]) -> tuple[int, dict[str, Any]]:
        source = self.tmp() / "drift.json"
        source.write_text(json.dumps(items), encoding="utf-8")
        args = ("findings", "add", SPEC, "--lens", "spec-compliance", "--input", str(source))
        return self.cli(root, *args)


class ScopeAC01Test(DriftCase):
    """DRIFT-CHECK-AC01: the scope lists other specs whose files the change touches."""

    def test_DRIFT_CHECK_AC01_entry_and_content_matches_sorted(self) -> None:
        # DRIFT-CHECK-AC01: OTHER by its `code` entry, ALPHA (approval, no
        # entries) by a file naming ALPHA's AC02; sorted by ID with the shape.
        root = self.branch()
        self.other(root)
        self.other(
            root, ALPHA, code="", status="draft", state={"state": "done", "approval": APPROVAL}
        )
        self.commit(root, {"src/x.py": "x = 1\n", "src/y.py": f"# {ALPHA}-AC02\n"}, MINE)
        found = self.others(root)
        self.assertEqual([e["id"] for e in found], [ALPHA, OTHER])
        alpha, other = found
        self.assertEqual(alpha["file"], spec_rel(ALPHA))
        self.assertEqual(alpha["files"], ["src/y.py"])
        self.assertEqual(alpha["acs"], [{"id": f"{ALPHA}-AC02", "title": "Behaviour 2"}])
        self.assertEqual(other["files"], ["src/x.py"])
        self.assertEqual(other["acs"], ALL_ACS)  # the files name none of OTHER's ACs

    def test_DRIFT_CHECK_AC01_acs_from_hunks_then_files_then_all(self) -> None:
        # DRIFT-CHECK-AC01: hunks first, then anywhere in the matched files, then all.
        filler = "".join(f"line{n} = {n}\n" for n in range(12))
        start = f"# {OTHER}-AC01\n{filler}end = 0\n"
        cases = {
            "hunk": (f"# {OTHER}-AC01\n{filler}end = 1  # {OTHER}-AC02\n", [ALL_ACS[1]]),
            "file": (f"# {OTHER}-AC01\n{filler}end = 1\n", [ALL_ACS[0]]),
        }
        for name, (changed, acs) in cases.items():
            with self.subTest(case=name):
                root = self.branch()
                self.other(root)
                base = self.commit(root, {"src/x.py": start}, f"feat({OTHER}): start")
                self.commit(root, {"src/x.py": changed}, MINE)
                self.assertEqual(self.others(root, "--base", base)[0]["acs"], acs)

    def test_DRIFT_CHECK_AC01_no_newline_marker_keeps_the_hunk(self) -> None:
        # DRIFT-CHECK-AC01: a `\ No newline at end of file` line does not end the
        # hunk, so AC IDs on its later lines still count.
        from specone.findings import _hunk_refs

        diff = (
            "diff --git a/src/x.py b/src/x.py\n--- a/src/x.py\n+++ b/src/x.py\n"
            "@@ -1 +1,2 @@\n-end = 0\n\\ No newline at end of file\n"
            f"+end = 1\n+# {OTHER}-AC02\n"
        )
        self.assertEqual(_hunk_refs(diff), {"src/x.py": {f"{OTHER}-AC02"}})

    def test_DRIFT_CHECK_AC01_spec_folder_files_never_match(self) -> None:
        # DRIFT-CHECK-AC01: an amend's History line in OTHER's spec.md lists nothing.
        root = self.branch()
        self.other(root, code="[specs/]")
        path = root / spec_rel(OTHER)
        text = path.read_text("utf-8") + f"- Amended by {SPEC}: {OTHER}-AC01 changed.\n"
        self.commit(root, {spec_rel(OTHER): text}, MINE)
        self.assertEqual(self.ids(root), [])

    def test_DRIFT_CHECK_AC01_only_specs_with_approved_acs(self) -> None:
        # DRIFT-CHECK-AC01: draft, spec_review, cancelled and deprecated
        # specs, and B itself, are never listed.
        cases: dict[str, dict[str, Any]] = {
            "draft, no state": {"status": "draft"},
            "spec_review": {
                "status": "draft",
                "state": {"state": "spec_review", "approval": APPROVAL},
            },
            "cancelled": {
                "status": "active",
                "state": {"state": "cancelled", "approval": APPROVAL},
            },
            "deprecated": {
                "status": "deprecated",
                "state": {"state": "done", "approval": APPROVAL},
            },
        }
        for name, fields in cases.items():
            with self.subTest(case=name):
                root = self.branch()
                self.other(root, **fields)
                self.commit(root, {"src/x.py": f"x = 1  # {SPEC}-AC01\n"}, MINE)
                self.assertEqual(self.ids(root), [], name)

    def test_DRIFT_CHECK_AC01_text_line_only_when_listed(self) -> None:
        # DRIFT-CHECK-AC01: no other spec: empty list and today's text; else one line.
        root = self.branch()
        self.other(root)
        self.commit(root, {"src/z.py": "z = 1\n"}, MINE)
        self.assertEqual(self.ids(root), [])
        self.assertNotIn("other specs touched", self.text(root))
        self.commit(root, {"src/x.py": "x = 1\n"}, MINE)
        self.assertIn(f"other specs touched: {OTHER}", self.text(root))

    def test_DRIFT_CHECK_AC01_secret_files_never_match_and_task_full_list_none(self) -> None:
        # DRIFT-CHECK-AC01: a secret file naming OTHER's AC01 lists nothing;
        # `--full` (and `--task`) never list other specs.
        root = self.branch()
        self.other(root, code="")
        self.commit(root, {SECRET_NAME: f"# {OTHER}-AC01\n"}, MINE)
        self.assertEqual(self.ids(root), [])
        self.other(root, code="[src/x.py]")
        self.commit(root, {"src/x.py": "x = 1\n"}, MINE)
        self.assertEqual(self.ids(root), [OTHER])
        self.assertEqual(self.ids(root, "--full"), [])


class FindingAC02Test(DriftCase):
    """DRIFT-CHECK-AC02: the reviewer records drift as a non-blocking finding."""

    def test_DRIFT_CHECK_AC02_skill_and_agent_pass_and_check_other_specs(self) -> None:
        # DRIFT-CHECK-AC02: the skill gives `other_specs` to the reviewer; the
        # agent (and its placed copy) reports `drift_ac`, minor, `drift-<ac-id-lower>`.
        skill = (REPO / "plugin/skills/review/SKILL.md").read_text("utf-8")
        self.assertIn("other_specs", skill)
        copies = (
            "plugin/agents/reviewer-spec-compliance.md",
            "plugin/cli/src/specone/templates/skills/specone-review/references/"
            "reviewer-spec-compliance.md",
        )
        for rel in copies:
            text = " ".join((REPO / rel).read_text("utf-8").split())
            for phrase in ("other_specs", "`drift_ac`", "`minor`", "drift-<ac-id-lower>"):
                self.assertIn(phrase, text, rel)

    def test_DRIFT_CHECK_AC02_add_stores_drift_ac_and_never_blocks(self) -> None:
        # DRIFT-CHECK-AC02: accepted with lens spec-compliance and minor; not a blocker.
        root = self.branch()
        self.other(root)
        self.commit(root, {"src/x.py": "x = 1\n"}, MINE)
        code, payload = self.record(root, [drift()])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["findings"][0]["drift_ac"], f"{OTHER}-AC01")
        self.assertEqual(payload["open_blockers"], [])

    def test_DRIFT_CHECK_AC02_bad_drift_ac_is_rejected(self) -> None:
        # DRIFT-CHECK-AC02: another lens, a blocking severity, B's own AC or
        # an unknown AC: exit 1 naming `drift_ac`.
        root = self.branch()
        self.other(root)
        self.commit(root, {"src/x.py": "x = 1\n"}, MINE)
        cases = {
            "lens": drift(lens="security"),
            "severity": drift(severity="major"),
            "own AC": drift(drift_ac=f"{SPEC}-AC01"),
            "unknown AC": drift(drift_ac=f"{OTHER}-AC09"),
        }
        for name, item in cases.items():
            with self.subTest(case=name):
                lens = item["lens"]
                source = self.tmp() / "bad.json"
                source.write_text(json.dumps([item]), encoding="utf-8")
                args = ("findings", "add", SPEC, "--lens", lens, "--input", str(source))
                code, payload = self.cli(root, *args)
                self.assertEqual(code, 1, name)
                self.assertIn("drift_ac", [e["field"] for e in payload["errors"]], name)


class DecideAC03Test(DriftCase):
    """DRIFT-CHECK-AC03: the owner decides amend or revert."""

    def test_DRIFT_CHECK_AC03_decide_asks_amend_or_revert(self) -> None:
        # DRIFT-CHECK-AC03: never fixed without asking; amend runs `specone amend`.
        text = " ".join((REPO / "plugin/skills/review/findings.md").read_text("utf-8").split())
        self.assertIn("no longer matches. Amend <drift_ac>, or revert the change?", text)
        self.assertIn("specone amend <other ID> --note -", text)

    def test_DRIFT_CHECK_AC03_closes_when_the_ac_text_changed(self) -> None:
        # DRIFT-CHECK-AC03: unchanged file and AC: open, `file unchanged`;
        # the AC's text changed since the report: fixed.
        root = self.branch()
        self.other(root)
        self.commit(root, {"src/x.py": "x = 1\n"}, MINE)
        self.assertEqual(self.record(root, [drift()])[0], 0)
        code, payload = self.record(root, [])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["kept_open"], [{"id": "F1", "reason": "file unchanged"}])
        path = root / spec_rel(OTHER)
        old = f"### {OTHER}-AC01: Behaviour 1\n\n- **Given** a thing"
        path.write_text(path.read_text("utf-8").replace(old, f"{old} now"), "utf-8")
        code, payload = self.record(root, [])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["fixed"], ["F1"])
