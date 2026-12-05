"""The open spec format doc, its schema and the validator agree (spec: CLI-VALIDATE-AC06)."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from specone.frontmatter import parse_frontmatter
from specone.spec import AC_HEADING_RE, SPEC_ID_RE, STATUSES
from specone.validate import REQUIRED_FIELDS, REQUIRED_SECTIONS
from tests.flow_support import json_out
from tests.schema_check import check, load_schema
from tests.support import make_project

REPO = Path(__file__).resolve().parents[3]
DOC = REPO / "docs" / "spec-format.md"


def doc() -> str:
    """Returns the spec format doc text."""
    return DOC.read_text(encoding="utf-8")


def example() -> str:
    """Returns the doc's example spec (the fenced `markdown` block)."""
    match = re.search(r"```markdown\n(.*?)```", doc(), re.DOTALL)
    assert match is not None, "no ```markdown example in docs/spec-format.md"
    return match.group(1)


def table_rows() -> dict[str, str]:
    """Returns the front matter table: field to its Required cell."""
    rows = re.findall(r"^\| `([a-z_]+)` \| (yes|no) \|", doc(), re.MULTILINE)
    return dict(rows)


class SpecFormatAC06Test(unittest.TestCase):
    """CLI-VALIDATE-AC06: doc, schema and validator agree."""

    def test_CLI_VALIDATE_AC06_schema_matches_validator(self) -> None:
        schema = load_schema("spec-format-1")
        self.assertEqual(schema["title"], "specone.spec-format/1")
        self.assertEqual(tuple(schema["required"]), REQUIRED_FIELDS)
        self.assertEqual(tuple(schema["properties"]["status"]["enum"]), STATUSES)
        self.assertEqual(schema["properties"]["id"]["pattern"], SPEC_ID_RE.pattern)

    def test_CLI_VALIDATE_AC06_doc_lists_fields_and_rules(self) -> None:
        schema = load_schema("spec-format-1")
        rows = table_rows()
        self.assertEqual(set(rows), set(schema["properties"]))
        required = {name for name, cell in rows.items() if cell == "yes"}
        self.assertEqual(required, set(REQUIRED_FIELDS))
        text = doc()
        self.assertIn("Format version: **1**", text)
        self.assertIn("schemas/spec-format-1.schema.json", text)
        for status in STATUSES:
            self.assertIn(f"`{status}`", text)
        for section in REQUIRED_SECTIONS:
            self.assertIn(f"`## {section}`", text)
        for keyword in ("**Given**", "**When**", "**Then**", "## History", "--require-tests"):
            self.assertIn(keyword, text)
        for kind in ("test", "feat", "fix", "docs"):
            self.assertIn(f"{kind}(<ID>): ", text)
        self.assertIn("`Task: <N>`", text)
        # Recheck round 3: the doc states the `acs_missing` rule and the AC prefix
        # of a dotted spec ID, as `specone validate` checks them.
        flat = " ".join(text.split())
        self.assertIn("A spec that is not `deprecated` has at least one AC.", flat)
        self.assertIn("The AC ID is the spec ID without its `.<number>` suffix", flat)

    def test_CLI_VALIDATE_AC06_example_is_valid_everywhere(self) -> None:
        # The doc's example passes the validator and the schema.
        text = example()
        front = parse_frontmatter(text)
        assert front is not None
        self.assertEqual(check(dict(front.values), load_schema("spec-format-1")), [])
        headings = [ln for ln in text.splitlines() if ln.startswith("### ")]
        self.assertTrue(headings)
        self.assertTrue(all(AC_HEADING_RE.match(h) for h in headings))
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(
                Path(tmp), {"specs/features/pwreset/spec.md": text, ".specone/config.toml": ""}
            )
            code, payload = json_out(["validate", "PWRESET", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assertEqual([i for i in payload["issues"] if i["severity"] == "error"], [])

    def test_CLI_VALIDATE_AC06_bad_front_matter_fails_both(self) -> None:
        # A missing owner, a bad status and a bad ID fail the schema and the validator.
        bad = example().replace("owner: ann\n", "").replace("status: draft", "status: done")
        bad = bad.replace("id: PWRESET", "id: pw-reset")
        front = parse_frontmatter(bad)
        assert front is not None
        errors = check(dict(front.values), load_schema("spec-format-1"))
        self.assertEqual(len(errors), 3, errors)
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(
                Path(tmp), {"specs/features/pwreset/spec.md": bad, ".specone/config.toml": ""}
            )
            _code, payload = json_out(["validate", "--root", str(root)])
        codes = {i["code"] for i in payload["issues"]}
        self.assertTrue({"field_missing", "status_invalid", "id_format"} <= codes, codes)

    def test_CLI_VALIDATE_AC06_repo_specs_match_schema(self) -> None:
        schema = load_schema("spec-format-1")
        for path in sorted((REPO / "specs" / "features").glob("*/spec.md")):
            with self.subTest(spec=path.parent.name):
                front = parse_frontmatter(path.read_text(encoding="utf-8"))
                assert front is not None
                self.assertEqual(check(dict(front.values), schema), [])


if __name__ == "__main__":
    unittest.main()
