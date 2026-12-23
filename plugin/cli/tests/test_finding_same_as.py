"""Tests for re-reporting a known finding under its ID (spec: FINDING-SAME-AS).

A reviewer item may carry `"same_as": "F<n>"`: the stored finding keeps its ID
and takes the new slug and fields. A wrong `same_as` is refused with exit 1
(APPROVE-PR-AC04 amends FINDING-SAME-AS-AC02) before anything is written.
`same_as` is input only and never stored.
"""

from __future__ import annotations

import json
from typing import Any

from tests.flow_support import json_out
from tests.schema_check import check, load_schema
from tests.test_findings import AC1, AC2, SPEC, FindingsCase, finding

# Words one of which the refusal message uses for each reason (FINDING-SAME-AS-AC02).
REASON_WORDS: dict[str, tuple[str, ...]] = {
    "shape": ("F<number>", "F<n>", "string", "not an id", "not a finding id"),
    "unknown": ("no stored finding", "unknown", "not found", "no finding", "does not exist"),
    "lens": ("lens",),
    "file": ("file",),
    "task": ("task",),
    "waived": ("waived",),
    "twice": ("twice", "more than once", "already used", "duplicate", "used again"),
    "collision": ("key", "F2"),
    "run_collision": ("key", "F1"),
}


class SameAsCase(FindingsCase):
    """A DEMO project with helpers for `same_as` runs."""

    def stored(self, payload: dict[str, Any], finding_id: str = "F1") -> dict[str, Any]:
        """Returns one finding of a payload by ID."""
        return self.by_id(payload)[finding_id]

    def ok_add(self, lens: str, data: object) -> dict[str, Any]:
        """Runs `findings add` and asserts it succeeded."""
        code, payload = self.add(lens, data)
        self.assertEqual(code, 0, payload)
        return payload

    def add_task(self, task: str, data: object) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings add DEMO --lens task --task <task>`."""
        self.inputs += 1
        path = self.root / f"input{self.inputs}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        argv = ["findings", "add", SPEC, "--lens", "task", "--task", task, "--input", str(path)]
        return json_out([*argv, "--root", str(self.root)])

    def assert_refused(
        self, result: tuple[int, dict[str, Any]], before: bytes, position: int, reason: str
    ) -> None:
        """Asserts a `bad_same_as` refusal that left review.sarif unchanged.

        Args:
            result: The exit code and payload of the run.
            before: The review.sarif bytes before the run.
            position: The 1-based position of the bad reported finding.
            reason: A key of REASON_WORDS.
        """
        code, payload = result
        # APPROVE-PR-AC04: a data refusal exits 1 (it was 2 before APPROVE-PR).
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload.get("schema"), "specone.error/1", payload)
        self.assertEqual(check(payload, load_schema("error-1")), [], payload)
        message = payload["error"]
        self.assertTrue(message.startswith("bad_same_as:"), message)
        self.assertIn(f"finding {position}", message)
        lowered = message.lower()
        self.assertTrue(
            any(word.lower() in lowered for word in REASON_WORDS[reason]),
            f"reason {reason!r} not named in: {message}",
        )
        self.assertEqual(self.sarif.read_bytes(), before)


class KeepsIdAC01Test(SameAsCase):
    """FINDING-SAME-AS-AC01: a re-reported finding keeps its ID."""

    def test_FINDING_SAME_AS_AC01_open_finding_takes_new_key_and_fields(self) -> None:
        self.ok_add("security", [finding()])
        item = finding(
            slug="query-built-from-input",
            line=7,
            ac=AC1,
            severity="major",
            summary="The query is built from request data.",
            evidence="src/db.py:7 joins strings.",
            cwe="CWE-89",
            fix="Use parameters.",
            same_as="F1",
        )
        payload = self.ok_add("security", [item])
        self.assertEqual(payload["added"], [])
        self.assertEqual(payload["fixed"], [])
        self.assertEqual([f["id"] for f in payload["findings"]], ["F1"])
        f1 = self.stored(payload)
        self.assertEqual(f1["slug"], "query-built-from-input")
        self.assertEqual(f1["line"], 7)
        self.assertEqual(f1["ac"], AC1)
        self.assertEqual(f1["severity"], "major")
        self.assertEqual(f1["summary"], "The query is built from request data.")
        self.assertEqual(f1["evidence"], "src/db.py:7 joins strings.")
        self.assertEqual(f1["cwe"], "CWE-89")
        self.assertEqual(f1["fix"], "Use parameters.")
        self.assertEqual(f1["file"], "src/db.py")
        self.assertEqual(f1["status"], "open")
        self.assertEqual(payload["open_blockers"], [])
        # same_as is an input directive only: never stored (FINDING-SAME-AS-AC01).
        self.assertNotIn("same_as", f1)
        self.assertNotIn("same_as", self.sarif.read_text(encoding="utf-8"))
        self.assertEqual(check(payload, load_schema("findings-1")), [], payload)

    def test_FINDING_SAME_AS_AC01_fixed_finding_is_reopened(self) -> None:
        self.ok_add("security", [finding()])
        (self.root / "src/db.py").write_text("x = 2\n" * 60, encoding="utf-8")
        payload = self.ok_add("security", [])
        self.assertEqual(self.stored(payload)["status"], "fixed")
        payload = self.ok_add("security", [finding(slug="unsafe-query", same_as="F1")])
        self.assertEqual(payload["added"], [])
        f1 = self.stored(payload)
        self.assertEqual(f1["slug"], "unsafe-query")
        self.assertEqual(f1["status"], "open")
        self.assertIsNone(f1["fixed_at"])
        self.assertIsNone(f1.get("fixed_by"))
        self.assertEqual(payload["open_blockers"], ["F1"])

    def test_FINDING_SAME_AS_AC01_counts_as_reported_not_closed(self) -> None:
        # The file changed, so an unreported F1 would close; with same_as it is reported.
        self.ok_add("security", [finding()])
        (self.root / "src/db.py").write_text("x = 3\n" * 60, encoding="utf-8")
        payload = self.ok_add("security", [finding(slug="unsafe-query", same_as="F1")])
        self.assertEqual(payload["fixed"], [])
        self.assertEqual(payload["added"], [])
        self.assertEqual(self.stored(payload)["status"], "open")
        self.assertEqual([f["id"] for f in payload["findings"]], ["F1"])

    def test_FINDING_SAME_AS_AC01_later_run_matches_new_key(self) -> None:
        self.ok_add("security", [finding()])
        self.ok_add("security", [finding(slug="unsafe-query", same_as="F1")])
        payload = self.ok_add("security", [finding(slug="unsafe-query", line=9)])
        self.assertEqual(payload["added"], [])
        self.assertEqual([f["id"] for f in payload["findings"]], ["F1"])
        self.assertEqual(self.stored(payload)["line"], 9)

    def test_FINDING_SAME_AS_AC01_ac_only_finding_without_file(self) -> None:
        self.ok_add("security", [finding(file=..., line=..., ac=AC1)])
        item = finding(file=..., line=..., ac=AC2, slug="ac-not-met", same_as="F1")
        payload = self.ok_add("security", [item])
        self.assertEqual(payload["added"], [])
        f1 = self.stored(payload)
        self.assertEqual((f1["slug"], f1["ac"], f1["file"]), ("ac-not-met", AC2, None))

    def test_FINDING_SAME_AS_AC01_same_task_review_keeps_id(self) -> None:
        item = finding(lens="task", severity="major", slug="duplicate-helper", file="src/app.py")
        code, payload = self.add_task("1.1", [item])
        self.assertEqual(code, 0, payload)
        again = finding(
            lens="task", severity="major", slug="copied-helper", file="src/app.py", same_as="F1"
        )
        code, payload = self.add_task("1.1", [again])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["added"], [])
        self.assertEqual(self.stored(payload)["slug"], "copied-helper")
        self.assertEqual(self.stored(payload)["task"], "1.1")

    def test_FINDING_SAME_AS_AC01_null_same_as_counts_as_absent(self) -> None:
        self.ok_add("security", [finding()])
        payload = self.ok_add("security", [finding(slug="weak-hash", same_as=None)])
        self.assertEqual(payload["added"], ["F2"])
        self.assertNotIn("same_as", self.stored(payload, "F2"))

    def test_FINDING_SAME_AS_AC01_without_same_as_matching_unchanged(self) -> None:
        # Constraint: without same_as a new slug is a new finding, as before.
        self.ok_add("security", [finding()])
        payload = self.ok_add("security", [finding(slug="unsafe-query")])
        self.assertEqual(payload["added"], ["F2"])
        payload = self.ok_add("security", [finding(line=3)])
        self.assertEqual(payload["added"], [])
        self.assertEqual(self.stored(payload)["line"], 3)

    def test_FINDING_SAME_AS_AC01_old_key_reported_again_is_a_new_finding(self) -> None:
        # FINDING-SAME-AS-AC01: in one run, F1 moves to a new slug via same_as
        # and a second item without same_as uses F1's old key; F1 takes the new
        # key and fields, the second item becomes a new finding.
        self.ok_add("security", [finding()])
        items = [
            finding(slug="unsafe-query", line=7, severity="major", same_as="F1"),
            finding(line=3),
        ]
        payload = self.ok_add("security", items)
        self.assertEqual(payload["added"], ["F2"])
        self.assertEqual(payload["fixed"], [])
        f1 = self.stored(payload)
        self.assertEqual((f1["slug"], f1["line"], f1["severity"]), ("unsafe-query", 7, "major"))
        self.assertEqual(f1["status"], "open")
        f2 = self.stored(payload, "F2")
        self.assertEqual((f2["slug"], f2["line"], f2["file"]), ("sql-injection", 3, "src/db.py"))
        self.assertEqual(f2["status"], "open")

    def test_FINDING_SAME_AS_AC01_schema_accepts_optional_same_as(self) -> None:
        payload = self.ok_add("security", [finding(cwe="CWE-89", fix="Use parameters.")])
        items_schema = load_schema("findings-1")["properties"]["findings"]["items"]
        self.assertIn("same_as", items_schema["properties"])
        self.assertNotIn("same_as", items_schema.get("required", []))
        old = self.stored(payload)
        self.assertEqual(check(old, items_schema), [], old)
        with_same_as = {**old, "same_as": "F8"}
        self.assertEqual(check(with_same_as, items_schema), [], with_same_as)


class RefusedAC02Test(SameAsCase):
    """FINDING-SAME-AS-AC02: a wrong same_as is refused before any change."""

    def seed(self) -> bytes:
        """Stores F1 (sql-injection) and F2 (weak-hash) in src/db.py; returns the bytes."""
        self.ok_add("security", [finding(), finding(slug="weak-hash", severity="major", line=7)])
        return self.sarif.read_bytes()

    def test_FINDING_SAME_AS_AC02_not_a_finding_id(self) -> None:
        before = self.seed()
        for value in (8, "8", "X8", "F", "f1", True, ["F1"]):
            with self.subTest(value=value):
                result = self.add("security", [finding(), finding(slug="new-one", same_as=value)])
                self.assert_refused(result, before, 2, "shape")

    def test_FINDING_SAME_AS_AC02_trailing_newline_is_not_a_finding_id(self) -> None:
        # FINDING-SAME-AS-AC02: "F1\n" is not a string F<number>, even though
        # F1 exists; it is refused for its format, not looked up.
        before = self.seed()
        for value in ("F1\n", " F1", "F1 "):
            with self.subTest(value=value):
                result = self.add("security", [finding(), finding(slug="new-one", same_as=value)])
                self.assert_refused(result, before, 2, "shape")
                message = result[1]["error"].lower()
                for word in REASON_WORDS["unknown"]:
                    self.assertNotIn(word, message, f"refused as unknown, not as format: {message}")

    def test_FINDING_SAME_AS_AC02_unknown_id(self) -> None:
        before = self.seed()
        result = self.add("security", [finding(), finding(slug="new-one", same_as="F99")])
        self.assert_refused(result, before, 2, "unknown")

    def test_FINDING_SAME_AS_AC02_other_lens(self) -> None:
        before = self.seed()
        item = finding(lens="correctness", slug="long-function", severity="major", same_as="F1")
        self.assert_refused(self.add("correctness", [item]), before, 1, "lens")

    def test_FINDING_SAME_AS_AC02_other_file(self) -> None:
        before = self.seed()
        other = finding(slug="new-one", file="src/app.py", same_as="F1")
        self.assert_refused(self.add("security", [finding(), other]), before, 2, "file")
        no_file = finding(slug="new-one", file=..., line=..., ac=AC1, same_as="F1")
        self.assert_refused(self.add("security", [finding(), no_file]), before, 2, "file")

    def test_FINDING_SAME_AS_AC02_other_task(self) -> None:
        item = finding(lens="task", severity="major", slug="duplicate-helper", file="src/app.py")
        code, payload = self.add_task("1.1", [item])
        self.assertEqual(code, 0, payload)
        before = self.sarif.read_bytes()
        again = finding(
            lens="task", severity="major", slug="copied-helper", file="src/app.py", same_as="F1"
        )
        self.assert_refused(self.add_task("1.2", [again]), before, 1, "task")

    def test_FINDING_SAME_AS_AC02_waived_finding(self) -> None:
        self.seed()
        code, payload = self.waive("F1", "--by", "anna", "--reason", "accepted risk")
        self.assertEqual(code, 0, payload)
        before = self.sarif.read_bytes()
        result = self.add("security", [finding(slug="new-one", same_as="F1")])
        self.assert_refused(result, before, 1, "waived")

    def test_FINDING_SAME_AS_AC02_accepted_finding(self) -> None:
        # WAIVE-ONE-AC04: `findings accept` was removed; an old accepted finding
        # reads as waived, so `same_as` naming it is refused as waived.
        self.seed()
        data = json.loads(self.sarif.read_text("utf-8"))
        for result in data["runs"][0]["results"]:
            if result["properties"]["id"] == "F2":
                result["properties"].update(
                    status="accepted", acceptance={"by": "anna", "at": "2026-01-01T00:00:00Z"}
                )
        self.sarif.write_text(json.dumps(data), encoding="utf-8")
        before = self.sarif.read_bytes()
        item = finding(slug="new-one", severity="major", line=7, same_as="F2")
        self.assert_refused(self.add("security", [finding(), item]), before, 2, "waived")

    def test_FINDING_SAME_AS_AC02_same_id_twice_in_one_run(self) -> None:
        before = self.seed()
        items = [
            finding(slug="first-name", same_as="F1"),
            finding(slug="second-name", same_as="F1"),
        ]
        self.assert_refused(self.add("security", items), before, 2, "twice")

    def test_FINDING_SAME_AS_AC02_new_key_of_another_finding(self) -> None:
        # F1 would take F2's key (security, weak-hash, src/db.py, no AC).
        before = self.seed()
        item = finding(slug="weak-hash", severity="major", line=7, same_as="F1")
        self.assert_refused(self.add("security", [item]), before, 1, "collision")

    def test_FINDING_SAME_AS_AC02_two_same_as_give_one_new_key(self) -> None:
        # FINDING-SAME-AS-AC02: F1 and F2 would both take the key
        # (security, x, src/db.py, no AC) in one run; the second is refused.
        before = self.seed()
        items = [
            finding(slug="x", same_as="F1"),
            finding(slug="x", severity="major", line=7, same_as="F2"),
        ]
        self.assert_refused(self.add("security", items), before, 2, "run_collision")

    def test_FINDING_SAME_AS_AC02_one_bad_item_records_nothing(self) -> None:
        before = self.seed()
        items = [
            finding(slug="unsafe-query", same_as="F1"),
            finding(slug="brand-new", line=3),
            finding(slug="another", same_as="F99"),
        ]
        self.assert_refused(self.add("security", items), before, 3, "unknown")
        code, payload = json_out(["findings", "list", SPEC, "--root", str(self.root)])
        self.assertEqual(code, 0, payload)
        self.assertEqual([f["id"] for f in payload["findings"]], ["F1", "F2"])
        self.assertEqual(self.stored(payload)["slug"], "sql-injection")
