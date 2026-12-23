"""Tests for the amending specs shown per AC (spec: AMENDED-BY).

Fixture AC IDs are built from parts (`ac`), so tracing this repository does
not count them as mentions of real ACs (CLI-TRACE design, Risks).
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from specone import spec as spec_module
from specone.state import default_state
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SPECS = "specs/features"
GWT = "- **Given** a thing\n- **When** it runs\n- **Then** it works\n"
TRACE = "CLI-" + "TRACE"
SHIP = "FLOW-" + "SHIP"
OLD = "OLD"


def ac(spec_id: str, number: int) -> str:
    """Builds an AC ID from parts."""
    return f"{spec_id}-AC{number:02d}"


def spec_md(spec_id: str, count: int, history: list[str] | None = None) -> str:
    """Builds a valid spec with `count` ACs and the given History items."""
    acs = "".join(f"### {ac(spec_id, n)}: Title {n}\n\n{GWT}\n" for n in range(1, count + 1))
    items = "\n".join(history or ["- 2026-12-01: Created."])
    return (
        f"---\nid: {spec_id}\ntitle: A spec\nstatus: draft\nowner: tester\n---\n\n"
        f"# {spec_id}\n\n## Purpose\n\nWhy.\n\n## Acceptance criteria\n\n{acs}"
        f"## Constraints and non-goals\n\n- None.\n\n## Open questions\n\n"
        f"## History\n\n{items}\n"
    )


ITEMS = [
    f"- 2026-12-22: Amended by {ac(SHIP, 2)}: {ac(TRACE, 4)} lists ...",
    "- 2026-12-22: Changed by CI-DEDUP and EARLY-SYNC (owner decision): AC03's warning ...",
    f"- 2026-12-22: Amended by {ac(SHIP, 2)}/AC03: AC04 also ...",
]
QUIET_ITEMS = [
    f"- 2026-12-22: Amended by {SHIP}: {ac(TRACE, 9)} and SPEC-{ac(TRACE, 5)} ...",
    "- 2026-12-22: Changed by the product owner: AC01 ...",
    "- 2026-12-22: Amended by NO-SUCH-SPEC: AC02 ...",
    f"- 2026-12-22: Amended by {TRACE}: AC05 ...",
]
WRAPPED = [
    "- 2026-12-22: Amended by CI-DEDUP: the macOS job",
    "  now skips AC06 on docs-only pull requests.",
]
SOURCES = (SHIP, "CI-DEDUP", "EARLY-SYNC")
EXPECTED = {
    ac(TRACE, 3): ["CI-DEDUP", "EARLY-SYNC"],
    ac(TRACE, 4): [ac(SHIP, 2), ac(SHIP, 3)],
    ac(TRACE, 6): ["CI-DEDUP"],
}


class AmendedByTestCase(unittest.TestCase):
    """Shared fixture: CLI-TRACE with the eight History items of AC01."""

    def tmp(self) -> Path:
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def project(self, extra: dict[str, str] | None = None) -> Path:
        files = {
            f"{SPECS}/{TRACE.lower()}/spec.md": spec_md(
                TRACE, 6, ITEMS[:2] + QUIET_ITEMS + ITEMS[2:] + WRAPPED
            ),
            **{f"{SPECS}/{s.lower()}/spec.md": spec_md(s, 3) for s in SOURCES},
            **(extra or {}),
        }
        return make_project(self.tmp(), files)

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        import specone.trace  # noqa: F401  (registers the trace checks)

        code, out, _err = run_cli([*args, "--root", str(root), "--json"])
        return code, json.loads(out)

    def text(self, root: Path, *args: str) -> tuple[int, str]:
        code, out, _err = run_cli([*args, "--root", str(root)])
        return code, out


def parsed(history: list[str]) -> dict[str, list[str]]:
    """Parses a CLI-TRACE spec with the given History and returns its amended_by map."""
    path = Path("/p") / SPECS / "cli-trace" / "spec.md"
    spec = spec_module.parse_spec(spec_md(TRACE, 6, history), path, Path("/p"))
    return spec_module.amended_by(spec, {TRACE, *SOURCES})


class AmendedByAC01Test(AmendedByTestCase):
    """AMENDED-BY-AC01: amend lines are read from History."""

    def test_AMENDED_BY_AC01_trace_ties_sources_in_history_order(self) -> None:
        # AMENDED-BY-AC01: items 1, 2, 3 and 8 tie as listed; a repeated source
        # is added once; the order follows the History items.
        _code, payload = self.cli(self.project(), "trace", TRACE)
        got = {row["id"]: row["amended_by"] for row in payload["specs"][0]["acs"]}
        self.assertEqual(got, {ac(TRACE, n): EXPECTED.get(ac(TRACE, n), []) for n in range(1, 7)})

    def test_AMENDED_BY_AC01_items_4_to_7_tie_nothing(self) -> None:
        # AMENDED-BY-AC01: an unknown AC, another spec's ID, no spec ID, an
        # unknown spec and the spec itself tie nothing.
        self.assertEqual(parsed(QUIET_ITEMS), {})

    def test_AMENDED_BY_AC01_ac_after_slash_belongs_to_source(self) -> None:
        # AMENDED-BY-AC01: `AC03` right after `/` in item 3 is FLOW-SHIP-AC03.
        self.assertEqual(parsed(ITEMS[2:]), {ac(TRACE, 4): [ac(SHIP, 2), ac(SHIP, 3)]})

    def test_AMENDED_BY_AC01_own_ac_after_join_is_named_not_a_source(self) -> None:
        # AMENDED-BY-AC01: a spec never amends itself, so its own AC after
        # ` and ` ends the source list and is the AC the line names.
        item = f"- 2026-12-22: Amended by {SHIP} and {ac(TRACE, 4)}: it changed"
        self.assertEqual(parsed([item]), {ac(TRACE, 4): [SHIP]})


class AmendedByAC02Test(AmendedByTestCase):
    """AMENDED-BY-AC02: `specone context` lists the amending specs per AC."""

    def test_AMENDED_BY_AC02_context_rows_with_and_without_role(self) -> None:
        # AMENDED-BY-AC02: each spec.acs row has amended_by ([] when not
        # amended), with and without --role; the payload fits the schema.
        root = self.project()
        for extra in ([], ["--role", "implement"]):
            with self.subTest(extra=extra):
                code, payload = self.cli(root, "context", TRACE, *extra)
                self.assertEqual(code, 0)
                got = {row["id"]: row["amended_by"] for row in payload["spec"]["acs"]}
                self.assertEqual(got[ac(TRACE, 4)], EXPECTED[ac(TRACE, 4)])
                self.assertEqual(got[ac(TRACE, 1)], [])
                self.assertEqual(check(payload, load_schema("context-1")), [])

    def test_AMENDED_BY_AC02_text_lines_and_brief_unchanged(self) -> None:
        # AMENDED-BY-AC02: one text line per amended AC; --brief has no amended_by.
        root = self.project()
        _code, out = self.text(root, "context", TRACE)
        lines = [line for line in out.splitlines() if " amended by " in line]
        self.assertEqual(len(lines), 3)
        self.assertIn(f"  {ac(TRACE, 4)} amended by {ac(SHIP, 2)}, {ac(SHIP, 3)}", lines)
        _code, brief = self.cli(root, "context", TRACE, "--brief")
        self.assertNotIn("amended_by", json.dumps(brief))


class AmendedByAC03Test(AmendedByTestCase):
    """AMENDED-BY-AC03: `specone trace` lists the amending specs per AC."""

    def test_AMENDED_BY_AC03_json_rows_counts_and_schema(self) -> None:
        # AMENDED-BY-AC03: a spec with no amend lines has [] on every AC;
        # tested, total and the exit code are unchanged; the schema holds.
        code, payload = self.cli(self.project(), "trace")
        self.assertEqual(code, 0)
        other = next(s for s in payload["specs"] if s["id"] == "EARLY-SYNC")
        self.assertEqual([row["amended_by"] for row in other["acs"]], [[], [], []])
        self.assertEqual(payload["counts"], {"tested": 0, "total": 15})
        self.assertEqual(check(payload, load_schema("trace-1")), [])

    def test_AMENDED_BY_AC03_text_line_ends_with_amenders(self) -> None:
        # AMENDED-BY-AC03: the amended AC line ends with the list; others as today.
        code, out = self.text(self.project(), "trace", TRACE)
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertIn(
            f"  {ac(TRACE, 4)} Title 4: no tests (amended by {ac(SHIP, 2)}, {ac(SHIP, 3)})", lines
        )
        self.assertIn(f"  {ac(TRACE, 1)} Title 1: no tests", lines)


def state_json(spec_id: str, state: str) -> str:
    return json.dumps({**default_state(spec_id), "state": state})


class AmendedByAC04Test(AmendedByTestCase):
    """AMENDED-BY-AC04: validate warns about an amend line it cannot read."""

    LINE = "- 2026-12-23: Amended by NEW: the done step now ..."

    def old_new(self, line: str, new_state: str | None = "spec_review") -> Path:
        files = {
            f"{SPECS}/old/spec.md": spec_md("OLD", 2, ["- 2026-12-01: Created.", line]),
            f"{SPECS}/new/spec.md": spec_md("NEW", 1),
        }
        if new_state is not None:
            files[f"{SPECS}/new/state.json"] = new_state
        return make_project(self.tmp(), files)

    def warnings(self, root: Path) -> tuple[int, list[dict[str, Any]]]:
        code, payload = self.cli(root, "validate", "OLD")
        return code, [i for i in payload["issues"] if i["code"] == "amend_line_no_ac"]

    def test_AMENDED_BY_AC04_warns_with_line_message_hint_same_exit(self) -> None:
        # AMENDED-BY-AC04: one warning on the line, with its message and hint;
        # the exit code equals that of the same project with NEW done.
        root = self.old_new(self.LINE, state_json("NEW", "spec_review"))
        code, found = self.warnings(root)
        text = (root / SPECS / "old" / "spec.md").read_text(encoding="utf-8")
        line = text.splitlines().index(self.LINE) + 1
        self.assertEqual(len(found), 1)
        issue = found[0]
        self.assertEqual(
            (issue["severity"], issue["spec_id"], issue["line"]), ("warning", "OLD", line)
        )
        self.assertEqual(issue["message"], "History line amended by NEW names no AC of OLD")
        self.assertEqual(
            issue["hint"],
            f"Name the ACs it changes, such as `{ac(OLD, 1)}`, or write `no AC changed`.",
        )
        quiet = self.old_new(self.LINE, state_json("NEW", "done"))
        self.assertEqual(self.warnings(quiet), (code, []))

    def test_AMENDED_BY_AC04_no_warning_when_an_ac_is_named(self) -> None:
        # AMENDED-BY-AC04: the full or short ID of AC02, or "no AC changed" in
        # any letter case, keep it quiet.
        for tail in (f"{ac(OLD, 2)} now ...", "AC02 now ...", "No Ac Changed."):
            with self.subTest(tail=tail):
                root = self.old_new(
                    f"- 2026-12-23: Amended by NEW: {tail}", state_json("NEW", "spec_review")
                )
                self.assertEqual(self.warnings(root)[1], [])

    def test_AMENDED_BY_AC04_no_warning_for_settled_or_unknown_sources(self) -> None:
        # AMENDED-BY-AC04: done, cancelled, no state.json, an unreadable state
        # or no such spec: no warning.
        cases = [
            (self.LINE, state_json("NEW", "done")),
            (self.LINE, state_json("NEW", "cancelled")),
            (self.LINE, None),
            (self.LINE, "{not json"),
            (
                "- 2026-12-23: Amended by GONE: the done step now ...",
                state_json("NEW", "spec_review"),
            ),
        ]
        for line, state in cases:
            with self.subTest(line=line, state=state):
                self.assertEqual(self.warnings(self.old_new(line, state))[1], [])


if __name__ == "__main__":
    unittest.main()
