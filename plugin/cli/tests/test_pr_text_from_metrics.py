"""Tests for PR-TEXT-FROM-METRICS: the CLI writes the review counts.

AC01: `specone metrics record` returns `review_text`, one exact line built
from the findings summary, never stored in `metrics.json`. AC02: the done
step runs metrics before it writes the change note and `pr.md`, and copies
that line unchanged.
"""

from __future__ import annotations

import json
import unittest
from typing import Any

from tests.flow_support import spec_rel
from tests.schema_check import check, load_schema
from tests.test_flow_trim import skill_copies
from tests.test_skill_done import PORTABLE, SPEC, TEMPLATE, DoneCase, read

NONE = "Review: no findings."


def summary(
    severity: dict[str, int],
    lens: dict[str, int],
    status: dict[str, int],
    kinds: dict[str, int] | None = None,
) -> dict[str, Any]:
    """A metrics summary with only the findings counts filled in."""
    full_severity = {"blocker": 0, "major": 0, "minor": 0, "nit": 0, **severity}
    full_status = {"open": 0, "fixed": 0, "waived": 0, **status}
    by_type = {"false-positive": 0, "accepted-risk": 0, "wont-fix": 0, **(kinds or {})}
    return {
        "findings": {
            "by_severity": full_severity,
            "by_lens": lens,
            "by_status": full_status,
            "waived_by_type": by_type,
        }
    }


class ReviewTextLineAC01Test(unittest.TestCase):
    """PR-TEXT-FROM-METRICS-AC01: the exact Review line."""

    def text(self, data: dict[str, Any]) -> object:
        from specone import metrics

        build = getattr(metrics, "review_text", None)  # missing: the test fails on its assert
        return build(data) if build is not None else None

    def test_PR_TEXT_FROM_METRICS_AC01_spec_example(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01 (amended by WAIVE-ONE): one security major waived
        # as false-positive, one task minor waived as accepted-risk.
        data = summary(
            {"major": 1, "minor": 1},
            {"task": 1, "security": 1},
            {"waived": 2},
            {"false-positive": 1, "accepted-risk": 1},
        )
        self.assertEqual(
            self.text(data),
            "Review: 2 findings; by severity: blocker 0, major 1, minor 1, nit 0; "
            "by lens: security 1, task 1; open 0, fixed 0, waived 2. "
            "Waived: false-positive 1, accepted-risk 1, wont-fix 0.",
        )

    def test_PR_TEXT_FROM_METRICS_AC01_no_findings(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01: none at all.
        self.assertEqual(self.text(summary({}, {}, {})), NONE)

    def test_PR_TEXT_FROM_METRICS_AC01_one_finding_singular(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01: `finding` for exactly 1; zero counts still printed.
        line = self.text(summary({"nit": 1}, {"spec-compliance": 1}, {"fixed": 1}))
        self.assertEqual(
            line,
            "Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; "
            "by lens: spec-compliance 1; open 0, fixed 1, waived 0.",
        )

    def test_PR_TEXT_FROM_METRICS_AC01_lenses_by_code_point(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01: lenses above 0 only, sorted by code point
        # (upper case before lower case), ac-tested included.
        lens = {"task": 2, "Zeta": 1, "ac-tested": 1, "security": 0, "spec-compliance": 1}
        line = self.text(summary({"minor": 5}, lens, {"open": 5}))
        self.assertIn("by lens: Zeta 1, ac-tested 1, spec-compliance 1, task 2;", str(line))
        self.assertNotIn("security", str(line))
        self.assertTrue(str(line).startswith("Review: 5 findings;"), line)


class RecordAC01Test(DoneCase):
    """PR-TEXT-FROM-METRICS-AC01: `metrics record` returns the line."""

    def test_PR_TEXT_FROM_METRICS_AC01_no_review_sarif(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01: no `review.sarif` at all gives no findings.
        self.build()
        (self.root / spec_rel(SPEC, "review.sarif")).unlink()
        payload = self.ok("metrics", "record", SPEC)
        self.assertEqual(payload.get("review_text"), NONE)

    def test_PR_TEXT_FROM_METRICS_AC01_closed_findings_still_shown(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01: a waived finding still counts.
        self.build()
        self.add_finding("major")
        self.ok(
            "findings", "waive", SPEC, "F1", "--type", "accepted-risk", "--by", "Ann",
            "--reason", "Internal tool.",
        )  # fmt: skip
        payload = self.ok("metrics", "record", SPEC)
        self.assertEqual(
            payload.get("review_text"),
            "Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; "
            "by lens: security 1; open 0, fixed 0, waived 1. "
            "Waived: false-positive 0, accepted-risk 1, wont-fix 0.",
        )
        self.assertEqual(check(payload, load_schema("metrics-1")), [], payload)

    def test_PR_TEXT_FROM_METRICS_AC01_not_stored(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01: not in metrics.json; a re-run keeps the file.
        self.build()
        self.add_finding("minor")
        self.ok("metrics", "record", SPEC)
        path = self.root / spec_rel(SPEC, "metrics.json")
        before = path.read_bytes()
        self.assertNotIn("review_text", json.loads(before))
        payload = self.ok("metrics", "record", SPEC)
        self.assertIn("review_text", payload)
        self.assertEqual(path.read_bytes(), before)

    def test_PR_TEXT_FROM_METRICS_AC01_schema_names_field(self) -> None:
        # PR-TEXT-FROM-METRICS-AC01: metrics-1 names `review_text`.
        self.assertIn("review_text", load_schema("metrics-1")["properties"])


def done_text() -> dict[str, str]:
    """The done skill's SKILL.md plus change-note-rules.md, plugin and portable copy."""
    main = skill_copies("done")
    rules = skill_copies("done", "change-note-rules.md")
    return {name: main[name] + " " + rules[name] for name in main}


class DoneCopiesAC02Test(unittest.TestCase):
    """PR-TEXT-FROM-METRICS-AC02: the done step copies the line."""

    def test_PR_TEXT_FROM_METRICS_AC02_template_has_review_line(self) -> None:
        # PR-TEXT-FROM-METRICS-AC02: both template copies have `- Review: {{REVIEW}}`.
        for path in (TEMPLATE, PORTABLE / "references" / "change-note.md"):
            with self.subTest(path=str(path)):
                lines = [line.strip() for line in read(path).splitlines()]
                self.assertIn("- Review: {{REVIEW}}", lines)

    def test_PR_TEXT_FROM_METRICS_AC02_metrics_before_change_note_and_pr(self) -> None:
        # PR-TEXT-FROM-METRICS-AC02: metrics record runs before the change
        # note is written and before pr.md.
        for name, text in skill_copies("done").items():
            with self.subTest(copy=name):
                record = text.index("`specone metrics record <ID> --json`")
                self.assertLess(record, text.index("Write `changes/"))
                self.assertLess(record, text.index("Write `pr.md`"))

    def test_PR_TEXT_FROM_METRICS_AC02_copies_review_text(self) -> None:
        # PR-TEXT-FROM-METRICS-AC02: pr.md's first line under `## Review` is
        # `review_text` exactly; `{{REVIEW}}` gets it minus `Review: `; the
        # skill never counts findings.
        for name, text in done_text().items():
            with self.subTest(copy=name):
                for needle in (
                    "`review_text`",
                    "`{{REVIEW}}`",
                    "minus its leading `Review: `",
                    "first non-empty line",
                    "`## Review`",
                    "never count findings",
                ):
                    self.assertIn(needle, text)
