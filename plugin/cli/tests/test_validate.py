"""Tests for `specone validate` and the spec parsers (spec: CLI-VALIDATE).

`specone.frontmatter`, `specone.validate` and `specone.project` are imported inside
the tests, so a missing module fails only the tests that need it.

Example AC IDs in the fixtures are built from parts (`ac_id`), so that
`specone trace` does not count them as mentions of real ACs.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SPECS = "specs/features"

GWT = "- **Given** a thing\n- **When** it runs\n- **Then** it works\n"


def ac_id(prefix: str, number: int) -> str:
    """Builds an AC ID from its parts.

    Args:
        prefix: The spec root ID.
        number: The AC number.

    Returns:
        The AC ID, e.g. the prefix followed by `-AC` and two digits.
    """
    return f"{prefix}-AC{number:02d}"


def ac_block(prefix: str, number: int, body: str = GWT, title: str = "Something") -> str:
    """Builds one AC heading with its body.

    Args:
        prefix: The spec root ID.
        number: The AC number.
        body: The lines under the heading.
        title: The AC title.

    Returns:
        The Markdown text of the AC.
    """
    return f"### {ac_id(prefix, number)}: {title}\n\n{body}\n"


def spec_file(folder: str) -> str:
    """Returns the POSIX path of a spec relative to the project root.

    Args:
        folder: The spec folder name.

    Returns:
        The relative path of `spec.md`.
    """
    return f"{SPECS}/{folder}/spec.md"


def spec_text(
    spec_id: str = "ALPHA",
    *,
    status: str = "draft",
    drop: Sequence[str] = (),
    extra_front: str = "",
    acs: str | None = None,
    questions: str = "",
    skip_sections: Sequence[str] = (),
) -> str:
    """Builds a `spec.md` that is valid unless the arguments break it.

    Args:
        spec_id: The `id` field.
        status: The `status` field.
        drop: Front matter fields to leave out.
        extra_front: Extra raw front matter lines.
        acs: The body of the Acceptance criteria section; one valid AC by default.
        questions: The body of the Open questions section.
        skip_sections: Section names to leave out.

    Returns:
        The spec text.
    """
    fields = {"id": spec_id, "title": "A test spec", "status": status, "owner": "tester"}
    front = "".join(f"{key}: {value}\n" for key, value in fields.items() if key not in drop)
    if acs is None:
        acs = ac_block(spec_id.split(".")[0], 1)
    parts = ["---\n" + front + extra_front + "---\n", f"\n# {spec_id} title\n"]
    sections = (
        ("Purpose", "Why this exists.\n"),
        ("Acceptance criteria", acs),
        ("Constraints and non-goals", "- None.\n"),
        ("Open questions", questions),
        ("History", "- Created.\n"),
    )
    for name, body in sections:
        if name not in skip_sections:
            parts.append(f"\n## {name}\n\n{body}")
    return "".join(parts)


def line_of(text: str, needle: str, nth: int = 1) -> int:
    """Finds the 1-based line number of the nth line that contains a text.

    Args:
        text: The file text.
        needle: The text to look for.
        nth: Which occurrence to return (1-based).

    Returns:
        The line number.

    Raises:
        AssertionError: When there are fewer than `nth` matching lines.
    """
    seen = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            seen += 1
            if seen == nth:
                return number
    raise AssertionError(f"{needle!r} occurs fewer than {nth} times")


def issues_of(payload: Mapping[str, Any], code: str | None = None) -> list[dict[str, Any]]:
    """Returns the issues of a validate payload, optionally only one code.

    Args:
        payload: The decoded `specone.validate/1` payload.
        code: The issue code to keep, or None for all.

    Returns:
        The matching issues.
    """
    found: list[dict[str, Any]] = list(payload.get("issues", []))
    return [issue for issue in found if code is None or issue.get("code") == code]


class ValidateCase(unittest.TestCase):
    """Base class with project and CLI helpers.

    Each test runs with an empty check registry, so checks that other modules
    register on import (trace.py adds `untested_ac`) do not change the
    counts here, and a check a test registers does not leak into other tests.
    The trace checks are covered in test_trace.py (CLI-TRACE-AC03).
    """

    def setUp(self) -> None:
        """Isolates the global check registry for this test (CLI-VALIDATE-AC05)."""
        from specone import validate

        self.enterContext(mock.patch.object(validate, "_CHECKS", []))

    def project(
        self, specs: Mapping[str, str | bytes], extra: Mapping[str, str | bytes] | None = None
    ) -> Path:
        """Writes a temporary project with the given specs.

        Args:
            specs: Spec folder names mapped to `spec.md` content.
            extra: Other files, by POSIX path relative to the root.

        Returns:
            The resolved project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        files: dict[str, str | bytes] = {spec_file(f): text for f, text in specs.items()}
        files.update(extra or {})
        return make_project(tmp, files)

    def run_json(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone validate --root <root> --json <args>`.

        Args:
            root: The project root.
            *args: More arguments (IDs, flags).

        Returns:
            The exit code and the decoded stdout.
        """
        code, out, err = run_cli(["validate", "--root", str(root), "--json", *args])
        try:
            payload: dict[str, Any] = json.loads(out)
        except ValueError:
            self.fail(f"stdout is not one JSON document: {out!r}; stderr: {err!r}")
        return code, payload

    def assert_validate_payload(self, payload: Mapping[str, Any]) -> None:
        """Asserts the payload is a `specone.validate/1` document.

        Args:
            payload: The decoded stdout.
        """
        self.assertEqual(payload.get("schema"), "specone.validate/1", payload)

    def assert_one(
        self, payload: Mapping[str, Any], code: str, *, file: str | None, line: int | None
    ) -> dict[str, Any]:
        """Asserts exactly one issue with a code and checks its location.

        Args:
            payload: The decoded validate payload.
            code: The expected issue code.
            file: The expected file.
            line: The expected line.

        Returns:
            The issue.
        """
        self.assert_validate_payload(payload)
        found = issues_of(payload, code)
        self.assertEqual(len(found), 1, f"{code}: {payload.get('issues')}")
        issue = found[0]
        self.assertEqual(issue["file"], file, issue)
        self.assertEqual(issue["line"], line, issue)
        self.assertEqual(issue["severity"], "error", issue)
        self.assertTrue(issue["hint"], issue)
        return issue

    def codes(self, payload: Mapping[str, Any]) -> list[str]:
        """Lists the codes of all issues.

        Args:
            payload: The decoded validate payload.

        Returns:
            The issue codes in output order.
        """
        return [str(issue.get("code")) for issue in issues_of(payload)]


class FrontMatterAC01Test(unittest.TestCase):
    def test_CLI_VALIDATE_AC01_frontmatter_subset_parses(self) -> None:
        from specone.frontmatter import parse_frontmatter

        text = (
            "---\n"
            "# a comment\n"
            "id: ALPHA\n"
            'title: "Quoted title"\n'
            "other: 'single'\n"
            "tags: [a, b]\n"
            "empty: []\n"
            "\n"
            "items:\n"
            "  - one\n"
            "  - two\n"
            "---\n"
            "\n"
            "# Body: not: front matter\n"
        )
        front = parse_frontmatter(text)
        assert front is not None
        self.assertEqual(
            front.values,
            {
                "id": "ALPHA",
                "title": "Quoted title",
                "other": "single",
                "tags": ["a", "b"],
                "empty": [],
                "items": ["one", "two"],
            },
        )
        self.assertEqual(front.lines["id"], 3)
        self.assertEqual(front.lines["title"], 4)
        self.assertEqual(front.lines["tags"], 6)
        self.assertEqual(front.lines["items"], 9)
        self.assertEqual(front.end_line, 12)

    def test_CLI_VALIDATE_AC01_frontmatter_absent_returns_none(self) -> None:
        from specone.frontmatter import parse_frontmatter

        self.assertIsNone(parse_frontmatter("# Title\n\nid: ALPHA\n"))
        self.assertIsNone(parse_frontmatter(""))

    def test_CLI_VALIDATE_AC01_frontmatter_errors_have_line_numbers(self) -> None:
        from specone.frontmatter import FrontMatterError, parse_frontmatter

        cases = {
            "nested mapping": ("---\nid: ALPHA\nmeta:\n  nested: x\n---\n", 4),
            "indented key": ("---\nid: ALPHA\n  title: x\n---\n", 3),
            "stray item": ("---\nid: ALPHA\n- item\n---\n", 3),
            "duplicate key": ("---\nid: ALPHA\nid: BETA\n---\n", 3),
            "bad key": ("---\nid: ALPHA\n1bad: x\n---\n", 3),
        }
        for name, (text, line) in cases.items():
            with self.subTest(name), self.assertRaises(FrontMatterError) as info:
                parse_frontmatter(text)
            self.assertEqual(info.exception.line, line, name)
            self.assertTrue(info.exception.message, name)

        with self.assertRaises(FrontMatterError) as info:
            parse_frontmatter("---\nid: ALPHA\ntitle: x\n")
        self.assertGreaterEqual(info.exception.line, 1)


class ValidateAC01Test(ValidateCase):
    def test_CLI_VALIDATE_AC01_valid_spec_has_no_issues(self) -> None:
        root = self.project({"alpha": spec_text("ALPHA")})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(issues_of(payload), [])
        self.assertEqual(payload["counts"], {"errors": 0, "warnings": 0, "specs": 1})
        self.assertTrue(payload["ok"])
        self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC01_missing_frontmatter(self) -> None:
        text = "# Alpha\n\n## Purpose\n\nText.\n"
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_one(payload, "frontmatter_missing", file=spec_file("alpha"), line=1)
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_missing_required_fields(self) -> None:
        for field in ("id", "title", "status", "owner"):
            with self.subTest(field):
                text = spec_text("ALPHA", drop=(field,))
                root = self.project({"alpha": text})
                code, payload = self.run_json(root)
                issue = self.assert_one(
                    payload, "field_missing", file=spec_file("alpha"), line=line_of(text, "---", 2)
                )
                self.assertIn(field, issue["message"])
                self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_nested_mapping_rejected(self) -> None:
        text = spec_text("ALPHA", extra_front="meta:\n  nested: value\n")
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_one(
            payload, "frontmatter_syntax", file=spec_file("alpha"), line=line_of(text, "nested:")
        )
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_bad_id_format(self) -> None:
        bad = ("alpha", "A", "ALPHA_BETA", "ALPHA-", "1ALPHA", "A" * 41, "ALPHA.x", "ALPHA--BETA")
        for spec_id in bad:
            with self.subTest(spec_id):
                text = spec_text(spec_id)
                root = self.project({spec_id.lower(): text})
                code, payload = self.run_json(root)
                self.assert_one(
                    payload,
                    "id_format",
                    file=spec_file(spec_id.lower()),
                    line=line_of(text, "id: "),
                )
                self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_good_id_formats_accepted(self) -> None:
        for spec_id in ("AB", "A" * 40, "ALPHA.2", "CLI-VALIDATE", "A1-B2"):
            with self.subTest(spec_id):
                root = self.project({spec_id.lower(): spec_text(spec_id)})
                code, payload = self.run_json(root)
                self.assert_validate_payload(payload)
                self.assertEqual(issues_of(payload), [], spec_id)
                self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC01_folder_not_lowercase_id(self) -> None:
        for folder in ("alfa", "ALPHA"):
            with self.subTest(folder):
                text = spec_text("ALPHA")
                root = self.project({folder: text})
                code, payload = self.run_json(root)
                issue = self.assert_one(
                    payload, "folder_name", file=spec_file(folder), line=line_of(text, "id: ")
                )
                self.assertIn("alpha", issue["message"] + issue["hint"])
                self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_bad_status(self) -> None:
        text = spec_text("ALPHA", status="done")
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        issue = self.assert_one(
            payload, "status_invalid", file=spec_file("alpha"), line=line_of(text, "status: ")
        )
        self.assertIn("done", issue["message"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_statuses_accepted(self) -> None:
        for status in ("draft", "active", "deprecated"):
            with self.subTest(status):
                root = self.project({"alpha": spec_text("ALPHA", status=status)})
                code, payload = self.run_json(root)
                self.assert_validate_payload(payload)
                self.assertEqual(issues_of(payload), [])
                self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC01_missing_sections(self) -> None:
        for section in ("Purpose", "Acceptance criteria", "Constraints and non-goals"):
            with self.subTest(section):
                text = spec_text("ALPHA", skip_sections=(section,))
                root = self.project({"alpha": text})
                code, payload = self.run_json(root)
                issue = self.assert_one(
                    payload, "section_missing", file=spec_file("alpha"), line=None
                )
                self.assertIn(section.lower(), issue["message"].lower())
                self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_no_acs_is_an_error(self) -> None:
        # Recheck round 2 B1: a spec with no AC heading must never validate clean.
        for body in ("None yet.\n", "", "Some prose, no heading.\n"):
            with self.subTest(body=body):
                text = spec_text("ALPHA", acs=body)
                root = self.project({"alpha": text})
                code, payload = self.run_json(root)
                issue = self.assert_one(
                    payload,
                    "acs_missing",
                    file=spec_file("alpha"),
                    line=line_of(text, "## Acceptance criteria"),
                )
                self.assertIn("-AC01: <title>", issue["hint"])
                self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_deprecated_spec_needs_no_ac(self) -> None:
        # CLI-VALIDATE-AC01 (recheck round 3): a `deprecated` spec with no AC is fine.
        text = spec_text("ALPHA", status="deprecated", acs="None left.\n")
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assertEqual(issues_of(payload, "acs_missing"), [])
        self.assertEqual(code, 0, payload)

    def test_CLI_VALIDATE_AC01_section_names_ignore_case(self) -> None:
        text = spec_text("ALPHA").replace("## Purpose", "## purpose")
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(issues_of(payload, "section_missing"), [])
        self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC01_one_error_per_problem(self) -> None:
        text = spec_text("ALPHA", status="done", drop=("owner",), skip_sections=("Purpose",))
        root = self.project({"alfa": text})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(
            sorted(self.codes(payload)),
            ["field_missing", "folder_name", "section_missing", "status_invalid"],
        )
        for issue in issues_of(payload):
            self.assertEqual(issue["file"], spec_file("alfa"))
            self.assertEqual(issue["severity"], "error")
        self.assertEqual(payload["counts"]["errors"], 4)
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_broken_files_do_not_crash(self) -> None:
        cases = {
            "empty": ("", "frontmatter_missing"),
            "only opening line": ("---\n", "frontmatter_syntax"),
            "heading only": ("# Just a heading\n", "frontmatter_missing"),
        }
        for name, (text, expected) in cases.items():
            with self.subTest(name):
                root = self.project({"alpha": text})
                code, out, err = run_cli(["validate", "--root", str(root), "--json"])
                self.assertNotIn("internal error", out + err)
                payload: dict[str, Any] = json.loads(out)
                self.assert_validate_payload(payload)
                self.assertIn(expected, self.codes(payload))
                self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC01_text_report_names_file_and_line(self) -> None:
        text = spec_text("ALPHA", status="done")
        root = self.project({"alpha": text})
        code, out, _ = run_cli(["validate", "--root", str(root)])
        self.assertIn(f"{spec_file('alpha')}:{line_of(text, 'status: ')}", out)
        self.assertIn("status_invalid", out)
        self.assertEqual(code, 1)


class ValidateAC02Test(ValidateCase):
    def test_CLI_VALIDATE_AC02_heading_without_ac_id(self) -> None:
        headings = {
            "no id": "### Just a heading",
            "one digit": "### ALPHA-AC" + "1: Title",
            "no colon": f"### {ac_id('ALPHA', 2)} no colon",
            "no title": f"### {ac_id('ALPHA', 2)}:",
        }
        for name, heading in headings.items():
            with self.subTest(name):
                acs = ac_block("ALPHA", 1) + f"{heading}\n\n{GWT}\n"
                text = spec_text("ALPHA", acs=acs)
                root = self.project({"alpha": text})
                code, payload = self.run_json(root)
                self.assert_one(
                    payload, "ac_heading", file=spec_file("alpha"), line=line_of(text, heading)
                )
                self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC02_hint_never_repeats_an_invalid_id(self) -> None:
        # Tools E2E B5: `id: bad_one` must not give the hint `### bad_one-AC<nn>`.
        text = spec_text("bad_one", acs="### Just a heading\n\n" + GWT + "\n")
        root = self.project({"bad_one": text})
        _code, payload = self.run_json(root)
        hints = [i["hint"] for i in payload["issues"] if i["code"] == "ac_heading"]
        self.assertEqual(hints, ["Write the heading as `### <ID>-AC<nn>: <title>`."], payload)

    def test_CLI_VALIDATE_AC02_headings_outside_criteria_or_in_fences_ignored(self) -> None:
        acs = ac_block("ALPHA", 1) + "```markdown\n### Not a heading inside a fence\n```\n"
        text = spec_text("ALPHA", acs=acs).replace(
            "Why this exists.\n", "Why this exists.\n\n### A sub heading in Purpose\n"
        )
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(issues_of(payload), [])
        self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC02_wrong_prefix(self) -> None:
        bad = ac_id("OTHER", 2)
        acs = ac_block("ALPHA", 1) + ac_block("OTHER", 2)
        text = spec_text("ALPHA", acs=acs)
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        issue = self.assert_one(
            payload, "ac_prefix", file=spec_file("alpha"), line=line_of(text, bad)
        )
        self.assertIn(bad, issue["message"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC02_root_id_prefix_for_numbered_spec(self) -> None:
        root = self.project({"alpha.2": spec_text("ALPHA.2", acs=ac_block("ALPHA", 5))})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(issues_of(payload), [])
        self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC02_duplicate_ids_in_one_spec(self) -> None:
        dup = ac_id("ALPHA", 1)
        acs = ac_block("ALPHA", 1) + ac_block("ALPHA", 2) + ac_block("ALPHA", 1, title="Again")
        text = spec_text("ALPHA", acs=acs)
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        first, second = line_of(text, dup, 1), line_of(text, dup, 2)
        issue = self.assert_one(payload, "ac_duplicate", file=spec_file("alpha"), line=first)
        self.assertIn(dup, issue["message"])
        self.assertIn(f"{spec_file('alpha')}:{first}", issue["message"])
        self.assertIn(f"{spec_file('alpha')}:{second}", issue["message"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC02_duplicate_ids_across_specs(self) -> None:
        dup = ac_id("ALPHA", 1)
        first_text = spec_text("ALPHA")
        second_text = spec_text("ALPHA.2", acs=ac_block("ALPHA", 1))
        root = self.project({"alpha": first_text, "alpha.2": second_text})
        for ids in ((), ("ALPHA",), ("ALPHA.2",)):
            with self.subTest(ids=ids):
                code, payload = self.run_json(root, *ids)
                self.assert_validate_payload(payload)
                found = issues_of(payload, "ac_duplicate")
                self.assertEqual(len(found), 1, payload.get("issues"))
                message = found[0]["message"]
                self.assertIn(dup, message)
                self.assertIn(f"{spec_file('alpha')}:{line_of(first_text, dup)}", message)
                self.assertIn(f"{spec_file('alpha.2')}:{line_of(second_text, dup)}", message)
                self.assertEqual(found[0]["severity"], "error")
                self.assertEqual(code, 1)


class ValidateAC03Test(ValidateCase):
    def check_gwt(self, body: str, missing: Iterable[str]) -> None:
        """Validates one AC with the given body and checks the missing keywords.

        Args:
            body: The AC body.
            missing: The keywords that must be reported; empty means no issue.
        """
        heading = ac_id("ALPHA", 1)
        text = spec_text("ALPHA", acs=ac_block("ALPHA", 1, body=body))
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        missing = list(missing)
        found = issues_of(payload, "gwt_missing")
        if not missing:
            self.assertEqual(issues_of(payload), [], body)
            self.assertEqual(code, 0)
            return
        self.assertEqual(len(found), 1, payload.get("issues"))
        issue = found[0]
        self.assertEqual(issue["line"], line_of(text, heading))
        self.assertEqual(issue["file"], spec_file("alpha"))
        self.assertEqual(issue["severity"], "error")
        self.assertIn(heading, issue["message"])
        for keyword in ("Given", "When", "Then"):
            if keyword in missing:
                self.assertIn(keyword.lower(), issue["message"].lower(), body)
            else:
                self.assertNotIn(keyword.lower(), issue["message"].lower(), body)
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC03_missing_keywords_named(self) -> None:
        cases: dict[str, tuple[str, list[str]]] = {
            "no then": ("- **Given** a\n- **When** b\n", ["Then"]),
            "only then": ("- **Then** c\n", ["Given", "When"]),
            "no keywords": ("Some text.\n", ["Given", "When", "Then"]),
            "and before any keyword": ("- And a\n- **When** b\n- **Then** c\n", ["Given"]),
            "word starting with then": ("- Given a\n- When b\n- Thenceforth c\n", ["Then"]),
        }
        for name, (body, missing) in cases.items():
            with self.subTest(name):
                self.check_gwt(body, missing)

    def test_CLI_VALIDATE_AC03_case_markers_bold_and_continuations(self) -> None:
        bodies = {
            "lower case, no markers": "given a\nwhen b\nthen c\n",
            "mixed markers and bold": "* __Given__ a\n1. **When** b\n+ THEN c\n",
            "and continues given": "- **Given** a\n- **And** b\n- **When** c\n- **Then** d\n",
            "but continues then": "- Given a\n- When b\n- Then c\n- But not d\n",
        }
        for name, body in bodies.items():
            with self.subTest(name):
                self.check_gwt(body, [])


class ValidateAC04Test(ValidateCase):
    QUESTIONS = "- [ ] Should we do this?\n- [x] Already answered\n"

    def test_CLI_VALIDATE_AC04_open_question_warning_in_draft(self) -> None:
        text = spec_text("ALPHA", status="draft", questions=self.QUESTIONS)
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        found = issues_of(payload, "open_question")
        self.assertEqual(len(found), 1, payload.get("issues"))
        self.assertEqual(found[0]["severity"], "warning")
        self.assertEqual(found[0]["file"], spec_file("alpha"))
        self.assertEqual(found[0]["line"], line_of(text, "- [ ] Should"))
        self.assertEqual(payload["counts"]["warnings"], 1)
        self.assertEqual(payload["counts"]["errors"], 0)
        self.assertTrue(payload["ok"])
        self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC04_open_question_error_in_active(self) -> None:
        text = spec_text("ALPHA", status="active", questions=self.QUESTIONS)
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        issue = self.assert_one(
            payload, "open_question", file=spec_file("alpha"), line=line_of(text, "- [ ] Should")
        )
        self.assertEqual(issue["severity"], "error")
        self.assertFalse(payload["ok"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC04_checked_boxes_and_other_sections_ignored(self) -> None:
        text = spec_text("ALPHA", status="active", questions="- [x] Answered\n").replace(
            "Why this exists.\n", "Why this exists.\n\n- [ ] A task, not a question\n"
        )
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(issues_of(payload), [])
        self.assertEqual(code, 0)


class ValidateAC05Test(ValidateCase):
    def abc_project(self) -> Path:
        """Builds specs A (one error, one warning), B (valid) and C (not UTF-8).

        Returns:
            The project root.
        """
        alpha = spec_text(
            "ALPHA",
            status="draft",
            acs=ac_block("ALPHA", 1, body="- **Given** a\n- **When** b\n"),
            questions="- [ ] Open?\n",
        )
        gamma = b"---\nid: GAMMA\ntitle: \xff\xfe broken\n---\n"
        return self.project({"alpha": alpha, "beta": spec_text("BETA"), "gamma": gamma})

    def test_CLI_VALIDATE_AC05_report_for_a_b_c_nope(self) -> None:
        root = self.abc_project()
        code, payload = self.run_json(root, "ALPHA", "BETA", "GAMMA", "NOPE")
        self.assert_validate_payload(payload)
        issues = issues_of(payload)

        alpha = [i for i in issues if i["file"] == spec_file("alpha")]
        self.assertEqual(sorted(i["severity"] for i in alpha), ["error", "warning"], issues)
        self.assertEqual(sorted(i["code"] for i in alpha), ["gwt_missing", "open_question"])
        for issue in alpha:
            self.assertEqual(issue["spec_id"], "ALPHA")

        self.assertEqual([i for i in issues if i["file"] == spec_file("beta")], [])

        gamma = [i for i in issues if i["file"] == spec_file("gamma")]
        self.assertEqual(len(gamma), 1, issues)
        self.assertEqual(gamma[0]["severity"], "error")
        self.assertEqual(gamma[0]["code"], "read_error")
        self.assertIsNone(gamma[0]["line"])

        nope = issues_of(payload, "unknown_spec")
        self.assertEqual(len(nope), 1, issues)
        self.assertEqual(nope[0]["spec_id"], "NOPE")
        self.assertIn("NOPE", nope[0]["message"])
        self.assertIn("known IDs: ALPHA, BETA", nope[0]["message"])
        self.assertEqual(nope[0]["severity"], "error")
        self.assertIsNone(nope[0]["file"])
        self.assertIsNone(nope[0]["line"])

        self.assertEqual(len(issues), 4, issues)
        self.assertEqual(payload["counts"], {"errors": 3, "warnings": 1, "specs": 3})
        self.assertFalse(payload["ok"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC05_output_matches_schema(self) -> None:
        # Also covers CLI-CORE-AC03 for the validate command.
        root = self.abc_project()
        code, out, _ = run_cli(
            ["validate", "ALPHA", "BETA", "GAMMA", "NOPE", "--json", "--root", str(root)]
        )
        payload: dict[str, Any] = json.loads(out)
        self.assertEqual(check(payload, load_schema("validate-1")), [])
        self.assertEqual(payload["schema"], "specone.validate/1")
        for issue in issues_of(payload):
            self.assertEqual(
                list(issue), ["severity", "code", "spec_id", "file", "line", "message", "hint"]
            )
            self.assertTrue(issue["hint"], issue)
        keys = [
            (i["file"] or "", i["line"] or 0, i["code"], i["message"]) for i in issues_of(payload)
        ]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC05_unreadable_spec_does_not_stop_others(self) -> None:
        root = self.abc_project()
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(len(issues_of(payload, "read_error")), 1)
        self.assertEqual(len(issues_of(payload, "gwt_missing")), 1)
        self.assertEqual(payload["counts"]["specs"], 3)
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC05_ids_select_specs(self) -> None:
        root = self.project({"alpha": spec_text("ALPHA", status="done"), "beta": spec_text("BETA")})
        for arg in ("BETA", "beta"):
            with self.subTest(arg):
                code, payload = self.run_json(root, arg)
                self.assert_validate_payload(payload)
                self.assertEqual(issues_of(payload), [])
                self.assertEqual(payload["counts"]["specs"], 1)
                self.assertEqual(code, 0)
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(payload["counts"]["specs"], 2)
        self.assertEqual(self.codes(payload), ["status_invalid"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC05_warnings_only_exit_0(self) -> None:
        text = spec_text("ALPHA", status="draft", questions="- [ ] One?\n- [ ] Two?\n")
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(payload["counts"], {"errors": 0, "warnings": 2, "specs": 1})
        self.assertTrue(payload["ok"])
        self.assertEqual(code, 0)
        text_code, _, _ = run_cli(["validate", "--root", str(root)])
        self.assertEqual(text_code, 0)

    def test_CLI_VALIDATE_AC05_no_specs_warning(self) -> None:
        missing = self.project({})
        empty = self.project({}, extra={f"{SPECS}/README.md": "no specs here\n"})
        for name, root in (("missing specs_dir", missing), ("empty specs_dir", empty)):
            with self.subTest(name):
                code, payload = self.run_json(root)
                self.assert_validate_payload(payload)
                found = issues_of(payload, "no_specs")
                self.assertEqual(len(found), 1, payload.get("issues"))
                self.assertEqual(found[0]["severity"], "warning")
                self.assertEqual(found[0]["file"], SPECS)
                self.assertEqual(payload["counts"], {"errors": 0, "warnings": 1, "specs": 0})
                self.assertEqual(code, 0)

    def test_CLI_VALIDATE_AC05_no_specs_hint_names_the_portable_skill(self) -> None:
        # CLI-VALIDATE-AC05 hint (step-1-4 item 10): `specone-spec` when only other tools'
        # skills exist; `/specone:spec` otherwise.
        portable = self.project({}, extra={".agents/skills/specone-spec/SKILL.md": "x\n"})
        _code, payload = self.run_json(portable)
        hint = issues_of(payload, "no_specs")[0]["hint"]
        self.assertIn("the skill specone-spec", hint)
        self.assertNotIn("/specone:spec", hint)
        both = self.project(
            {},
            extra={
                ".agents/skills/specone-spec/SKILL.md": "x\n",
                ".claude/skills/specone-spec/SKILL.md": "x\n",
            },
        )
        _code, payload = self.run_json(both)
        # Recheck round 2: placed Claude Code skills are run as `/specone-spec`.
        self.assertIn("/specone-spec", issues_of(payload, "no_specs")[0]["hint"])
        plugin = self.project({})
        _code, payload = self.run_json(plugin)
        self.assertIn("/specone:spec", issues_of(payload, "no_specs")[0]["hint"])
        code, out, _err = run_cli(["status", "--root", str(portable)])
        self.assertEqual(code, 0, out)  # CLI-WORKFLOW-AC06: status text uses the same name
        self.assertIn("(or the skill specone-spec)", out)

    def test_CLI_VALIDATE_AC05_does_not_import_project_code(self) -> None:
        marker = "imported.txt"
        evil = f"from pathlib import Path\nPath(__file__).with_name({marker!r}).write_text('x')\n"
        root = self.project(
            {"alpha": spec_text("ALPHA")},
            extra={f"{SPECS}/alpha/__init__.py": evil, "conftest.py": evil, "spec.py": evil},
        )
        code, payload = self.run_json(root)
        self.assert_validate_payload(payload)
        self.assertEqual(code, 0)
        self.assertEqual(list(root.rglob(marker)), [])

    def test_CLI_VALIDATE_AC05_registered_check_adds_issues(self) -> None:
        from specone.project import load_project
        from specone.validate import CheckContext, Issue, register_check, validate

        active = [True]
        seen: list[CheckContext] = []

        def custom_check(ctx: CheckContext) -> list[Issue]:
            if not active[0]:
                return []
            seen.append(ctx)
            return [
                Issue(
                    severity="warning",
                    code="custom_check",
                    spec_id=None,
                    file=None,
                    line=None,
                    message="from a registered check",
                    hint="nothing to do",
                )
            ]

        self.addCleanup(active.__setitem__, 0, False)
        self.assertIs(register_check(custom_check), custom_check)
        register_check(custom_check)  # A second registration must not run it twice.

        root = self.project({"alpha": spec_text("ALPHA"), "beta": spec_text("BETA")})
        project = load_project(str(root))
        issues, checked = validate(project, ["ALPHA"], require_tests=True)
        self.assertEqual([i.code for i in issues], ["custom_check"])
        self.assertEqual(checked, 1)
        self.assertEqual(len(seen), 1)
        ctx = seen[0]
        self.assertTrue(ctx.require_tests)
        self.assertEqual(ctx.selected_ids, ["ALPHA"])
        self.assertEqual([s.id for s in ctx.selected], ["ALPHA"])
        self.assertEqual(sorted(str(s.id) for s in ctx.specs), ["ALPHA", "BETA"])
        self.assertEqual(issues[0].to_dict()["code"], "custom_check")

        code, payload = self.run_json(root, "--require-tests")
        self.assertEqual(self.codes(payload), ["custom_check"])
        self.assertEqual(payload["counts"]["warnings"], 1)
        self.assertEqual(code, 0)

        active[0] = False
        issues, _ = validate(project, [])
        self.assertEqual(issues, [])

    def test_CLI_PROJECT_AC02_validate_without_config_exits_2(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (tmp / SPECS / "alpha").mkdir(parents=True)
        (tmp / spec_file("alpha")).write_text(spec_text("ALPHA"), encoding="utf-8")
        code, out, err = run_cli(["validate", "--root", str(tmp)])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("specone init", err)


class ValidateRobustnessTest(ValidateCase):
    def test_CLI_VALIDATE_AC01_symlinked_spec_not_read(self) -> None:
        root = self.project({"alpha": spec_text("ALPHA")})
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (outside / ".env").write_text("---\nSECRET_TOKEN: x\n---\n")
        (outside / "beta").mkdir()
        (outside / "beta" / "spec.md").write_text(spec_text("BETA"))
        specs = root / SPECS
        try:
            (specs / "evil").mkdir()
            (specs / "evil" / "spec.md").symlink_to(outside / ".env")
            (specs / "beta").symlink_to(outside / "beta", target_is_directory=True)
        except OSError as exc:  # pragma: no cover - platform without symlinks
            self.skipTest(f"symlinks not available: {exc}")
        code, payload = self.run_json(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["counts"]["specs"], 1, payload)
        self.assertNotIn("SECRET_TOKEN", json.dumps(payload))

    def test_CLI_VALIDATE_AC01_long_heading_line_does_not_hang(self) -> None:
        import time

        text = spec_text("ALPHA") + "## a" + " " * 200_000 + "x\n### b" + " " * 200_000 + "y\n"
        root = self.project({"alpha": text})
        start = time.perf_counter()
        code, payload = self.run_json(root)
        self.assertLess(time.perf_counter() - start, 2.0)
        self.assert_validate_payload(payload)
        self.assertEqual(code, 0, payload)

    def test_CLI_VALIDATE_AC05_too_large_spec_is_read_error(self) -> None:
        from specone.spec import MAX_SPEC_BYTES

        big = spec_text("BETA") + "x" * (MAX_SPEC_BYTES + 1)
        root = self.project({"alpha": spec_text("ALPHA"), "beta": big})
        code, payload = self.run_json(root)
        found = self.assert_one(payload, "read_error", file=spec_file("beta"), line=None)
        self.assertIn("larger than", found["message"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC02_heading_without_colon_message(self) -> None:
        heading = f"### {ac_id('ALPHA', 1)} Title"
        text = spec_text("ALPHA", acs=f"{heading}\n\n{GWT}\n")
        root = self.project({"alpha": text})
        _, payload = self.run_json(root)
        issue = self.assert_one(
            payload, "ac_heading", file=spec_file("alpha"), line=line_of(text, heading)
        )
        self.assertIn("does not match", issue["message"])

    def test_CLI_VALIDATE_AC03_keyword_only_inside_code_fence_is_missing(self) -> None:
        body = "- **Given** a thing\n- **When** it runs\n\n```text\nThen it works\n```\n"
        text = spec_text("ALPHA", acs=ac_block("ALPHA", 1, body=body))
        root = self.project({"alpha": text})
        code, payload = self.run_json(root)
        issue = self.assert_one(
            payload, "gwt_missing", file=spec_file("alpha"), line=line_of(text, ac_id("ALPHA", 1))
        )
        self.assertIn("Then", issue["message"])
        self.assertEqual(code, 1)

    def test_CLI_VALIDATE_AC04_box_inside_code_fence_ignored(self) -> None:
        questions = "```markdown\n- [ ] An example, not a question\n```\n"
        root = self.project({"alpha": spec_text("ALPHA", status="active", questions=questions)})
        code, payload = self.run_json(root)
        self.assertEqual(issues_of(payload, "open_question"), [])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
