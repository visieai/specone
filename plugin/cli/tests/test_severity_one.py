"""Tests for SEVERITY-ONE: one severity mapping, stated where the two scales meet.

Every test name carries the AC it covers. Docs and skill text are read with
whitespace joined, so only the meaning is checked, never the layout.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any

from specone import audit, findings
from tests.test_skill_wording import copies as skill_copies

REPO = Path(__file__).resolve().parents[3]
LINE = (
    "critical = blocker (SARIF error), high and unknown = major (error), "
    "medium = minor (warning), low = nit (note)"
)
ROWS = [
    ("critical", "blocker", "error"),
    ("high", "major", "error"),
    ("unknown", "major", "error"),
    ("medium", "minor", "warning"),
    ("low", "nit", "note"),
]
SEVERITY_WORDS = re.compile(
    r"\bcritical\b|\b(?:high|medium|low)\b[^.]{0,40}\bseverit|severit[^.]{0,40}\b(?:high|medium|low)\b",
    re.IGNORECASE,
)


def norm(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def section(text: str, heading: str) -> str:
    """The body of one `## ` section of a Markdown file."""
    match = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match.group(1) if match else ""


def table_rows(text: str) -> list[tuple[str, ...]]:
    """The body rows of the Markdown tables in `text`, cells stripped of backticks."""
    rows = []
    for line in text.splitlines():
        if not line.strip().startswith("|") or re.match(r"^\s*\|[\s:|-]+\|\s*$", line):
            continue
        cells = tuple(c.strip().strip("`").lower() for c in line.strip().strip("|").split("|"))
        rows.append(cells)
    return rows[1:]  # the header row


def report_data(report: dict[str, Any] | None) -> dict[str, Any]:
    """The smallest audit result `_text` renders."""
    return {
        "advisories": [],
        "not_checkable": [],
        "packages": [],
        "checked": 0,
        "warnings": [],
        "report": report,
        "next": None,
    }


REPORT = {"path": "r.sarif", "results": 1, "code_findings": 1, "advisories": 0, "waived": 0}


def step(text: str, number: int) -> str:
    """The text of one numbered step of a skill, whitespace joined."""
    match = re.search(rf"^{number}\. (.*?)(?=^\d+\. |^## |\Z)", text, re.M | re.S)
    return norm(match.group(1)) if match else ""


class DocsTableTest(unittest.TestCase):
    def test_SEVERITY_ONE_AC01_security_doc_has_the_five_rows_in_order(self) -> None:
        # SEVERITY-ONE-AC01: one table, five rows, in this order.
        doc = (REPO / "docs" / "security.md").read_text(encoding="utf-8")
        body = section(doc, "Severity levels")
        self.assertEqual(table_rows(body), ROWS)

    def test_SEVERITY_ONE_AC01_rows_equal_the_code_maps(self) -> None:
        # SEVERITY-ONE-AC01: each row equals audit.FINDING_SEVERITY and findings.LEVELS.
        from_code = [
            (shown, audit.FINDING_SEVERITY[shown], findings.LEVELS[audit.FINDING_SEVERITY[shown]])
            for shown, _stored, _level in ROWS
        ]
        self.assertEqual(from_code, ROWS)
        self.assertEqual(set(audit.FINDING_SEVERITY), {row[0] for row in ROWS})


class ReportLineTest(unittest.TestCase):
    def test_SEVERITY_ONE_AC02_levels_line_follows_the_report_line(self) -> None:
        # SEVERITY-ONE-AC02: the line after `report: ...` is the exact mapping line.
        lines = audit._text(report_data(REPORT), False).splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith("report: "))
        self.assertEqual(lines[index + 1], f"levels: {LINE}")

    def test_SEVERITY_ONE_AC02_no_levels_line_without_a_report(self) -> None:
        # SEVERITY-ONE-AC02: printed only when a report is written.
        self.assertNotIn("levels:", audit._text(report_data(None), False))

    def test_SEVERITY_ONE_AC02_json_and_schema_unchanged(self) -> None:
        # SEVERITY-ONE-AC02: --json output and audit-1.schema.json do not change.
        schema = (REPO / "docs" / "schemas" / "audit-1.schema.json").read_text(encoding="utf-8")
        self.assertNotIn("levels", json.loads(schema).get("properties", {}))
        self.assertNotIn(LINE, schema)


class SkillTest(unittest.TestCase):
    def texts(self) -> dict[str, str]:
        return {
            label: path.read_text(encoding="utf-8")
            for label, path in skill_copies("security").items()
        }

    def test_SEVERITY_ONE_AC03_step5_states_the_line_and_keeps_specone_levels(self) -> None:
        # SEVERITY-ONE-AC03: step 5 holds the line in place of the old sentence.
        old = (
            "a code finding shows blocker as critical, major as high, "
            "minor as medium and nit as low"
        )
        for label, text in self.texts().items():
            with self.subTest(copy=label):
                five = step(text, 5)
                self.assertIn(LINE, five)
                self.assertNotIn(old, norm(text))
                self.assertRegex(five, r"/specone:status|specone-status")
                self.assertIn("blocker, major, minor and nit", five)

    def test_SEVERITY_ONE_AC03_mapping_appears_once(self) -> None:
        # SEVERITY-ONE-AC03: `critical = blocker` appears exactly once in the skill.
        for label, text in self.texts().items():
            with self.subTest(copy=label):
                self.assertEqual(norm(text).count("critical = blocker"), 1)

    def test_SEVERITY_ONE_AC03_step9_shows_levels_after_the_report_path(self) -> None:
        # SEVERITY-ONE-AC03: step 9 shows `Levels: ` after the report path, never without one.
        for label, text in self.texts().items():
            with self.subTest(copy=label):
                nine = step(text, 9)
                self.assertIn("Levels: ", nine)
                self.assertRegex(nine, r"line after the report path")
                self.assertRegex(nine, r"never when there is no report|never when no report")

    def test_SEVERITY_ONE_AC03_no_other_skill_or_agent_names_the_words(self) -> None:
        # SEVERITY-ONE-AC03: no other skill, agent or portable copy names them as a severity.
        plugin = REPO / "plugin"
        files = [p for p in (plugin / "skills").rglob("*.md") if "security" not in p.parts]
        files += list((plugin / "agents").glob("*.md"))
        portable = plugin / "cli" / "src" / "specone" / "templates" / "skills"
        files += [p for p in portable.rglob("*.md") if "specone-security" not in p.parts]
        self.assertTrue(files)
        hits = [
            str(p.relative_to(REPO))
            for p in files
            if SEVERITY_WORDS.search(norm(p.read_text(encoding="utf-8")))
        ]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
