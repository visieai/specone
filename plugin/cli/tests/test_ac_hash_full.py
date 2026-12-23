"""Tests for whole-clause AC hashes (spec: AC-HASH-FULL).

AC IDs of fixture specs are built from parts (`flow_support.ac_ids`) so that
tracing this repository does not count them as mentions of real ACs. The
expected hashes are computed here from the rules in the spec's Glossary, not
with `specone.approve`.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from specone.spec import parse_spec
from specone.validate import _KEYWORD_RE, bare_line
from tests.flow_support import GWT, ac_ids, read_state, spec_md, spec_rel, write_state
from tests.schema_check import check, load_schema
from tests.test_approve import AC1, AC2, SPEC, path_to
from tests.test_legacy_baseline import A, BaselineCase
from tests.test_spec_amend import REASON, AmendCase, flat
from tests.test_spec_pr_sync import REVIEWER, ImportCase

THEN = "- **Then** it works"
WRAPPED = f"{THEN} and\n  prints the result\n  - a fixed message\n"
FIRST_WORD = ("  prints the result", "  prints the outcome")
NESTED_WORD = ("  - a fixed message", "  - a fixed warning")


def wrapped_spec(spec_id: str = SPEC) -> str:
    """The default two-AC spec whose AC01 Then clause wraps onto two lines."""
    text = spec_md(spec_id)
    marker = f"### {ac_ids(spec_id, 1)[0]}: Behaviour 1\n\n{GWT}"
    return text.replace(marker, marker.replace(f"{THEN}\n", WRAPPED), 1)


def _sha(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def v1_lines(text: str) -> dict[str, list[str]]:
    """The version 1 hash lines per AC: heading and keyword lines only."""
    spec = parse_spec(text, Path("/p/specs/features/demo/spec.md"), Path("/p"))
    found: dict[str, list[str]] = {}
    for ac in spec.acs:
        lines = [_collapse(f"{ac.id}: {ac.title}")]
        lines += [_collapse(line) for _, line in ac.body if _KEYWORD_RE.match(bare_line(line))]
        found[str(ac.id)] = lines
    return found


def v1_approval(text: str) -> dict[str, Any]:
    """An approval made before this spec: no `hash_version`, version 1 hashes."""
    lines = v1_lines(text)
    return {
        "by": "anna",
        "at": "2026-12-01T09:00:00Z",
        "hash": _sha([line for ac in lines.values() for line in ac]),
        "ac_hashes": {ac: _sha(value) for ac, value in lines.items()},
    }


def stale(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The `approval_stale` issues of a validate payload."""
    return [i for i in payload["issues"] if i["code"] == "approval_stale"]


class HashCase(AmendCase):
    """A project whose `DEMO` AC01 has a wrapped Then clause."""

    def project(self, spec_text: str | None = None, *, tests: str | None = None) -> Path:
        return super().project(wrapped_spec() if spec_text is None else spec_text, tests=tests)

    def with_v1_approval(self, root: Path) -> None:
        """Replaces the approval with a version 1 one of the current text."""
        text = (root / spec_rel(SPEC)).read_text(encoding="utf-8")
        data = read_state(root, SPEC)
        write_state(root, SPEC, **{**data, "approval": v1_approval(text)})

    def validate(self, root: Path) -> list[dict[str, Any]]:
        _code, payload = self.cli(root, "validate", SPEC)
        return stale(payload)


class NewApprovalAC01Test(HashCase):
    """AC-HASH-FULL-AC01: new approvals record hash version 2."""

    def test_AC_HASH_FULL_AC01_approve_records_version_2_clause_hashes(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="spec_review", history=path_to("spec_review"))
        code, payload = self.approve(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("approve-1")), [], payload)
        approval = read_state(root, SPEC)["approval"]
        self.assertEqual(approval.get("hash_version"), 2, approval)
        self.assertEqual(payload["approval"], approval)
        clause = "- **Then** it works and prints the result - a fixed message"
        v2 = [
            f"{AC1}: Behaviour 1",
            "- **Given** a thing",
            "- **When** it runs",
            clause,
        ]
        self.assertEqual(approval["ac_hashes"][AC1], _sha(v2))
        self.assertNotEqual(
            approval["ac_hashes"][AC1], v1_approval(wrapped_spec())["ac_hashes"][AC1]
        )
        self.assertEqual(approval["hash"], _sha(v2 + v1_lines(wrapped_spec())[AC2]))


class PrApprovalAC01Test(ImportCase):
    """AC-HASH-FULL-AC01: `approve --pr` records hash version 2."""

    def test_AC_HASH_FULL_AC01_pr_approval_records_version_2(self) -> None:
        data = self.assert_imported(REVIEWER, 101)
        self.assertEqual(data["approval"].get("hash_version"), 2, data["approval"])


class BaselineApprovalAC01Test(BaselineCase):
    """AC-HASH-FULL-AC01: `approve --baseline` records hash version 2."""

    def test_AC_HASH_FULL_AC01_baseline_records_version_2(self) -> None:
        text = wrapped_spec(A)
        root = self.project({spec_rel(A): text})
        code, payload = self.baseline(root, A)
        self.assertEqual(code, 0, payload)
        approval = read_state(root, A)["approval"]
        self.assertEqual(approval.get("hash_version"), 2, approval)
        self.assertEqual(payload["results"][0]["approval"], approval)
        first = ac_ids(A, 1)[0]
        self.assertNotEqual(approval["ac_hashes"][first], v1_approval(text)["ac_hashes"][first])
        # Constraints: a second run compares by version 2, so a wrapped-line edit is stale.
        self.assertEqual(self.baseline(root, A)[1]["results"][0]["outcome"], "unchanged")
        (root / spec_rel(A)).write_text(text.replace(*FIRST_WORD), encoding="utf-8")
        _code, again = self.baseline(root, A)
        codes = [r["code"] for r in again["results"][0]["refusals"]]
        self.assertEqual(codes, ["approval_stale"], again)


class ClauseEditAC02Test(HashCase):
    """AC-HASH-FULL-AC02: any edit inside a clause makes a version 2 approval stale."""

    def test_AC_HASH_FULL_AC02_continuation_edit_is_stale_and_amended(self) -> None:
        for old, new in (FIRST_WORD, NESTED_WORD):
            with self.subTest(edit=new):
                root = self.late_project("implementing")
                self.edit_spec(root, old, new)
                found = self.validate(root)
                self.assertEqual(len(found), 1, found)
                self.assertIn(AC1, found[0]["message"])
                self.assertNotIn(AC2, found[0]["message"])
                code, out, err = self.amend(root, REASON, "--json")
                self.assertEqual(code, 0, f"exit {code}; {out}{err}")
                self.assertIn(AC1, flat(out))

    def test_AC_HASH_FULL_AC02_layout_edits_keep_approval(self) -> None:
        edits = [
            ("  prints the result\n", "\n  prints the result\n\n"),
            (f"### {AC2}", f"\n\n### {AC2}"),
            ("  prints the result", "      prints   the result  "),
            ("- **When** it runs", "-   **When**  it\truns"),
        ]
        for old, new in edits:
            with self.subTest(edit=new):
                root = self.approved_project()
                self.edit_spec(root, old, new)
                self.assertEqual(self.validate(root), [])
        root = self.approved_project()
        path = root / spec_rel(SPEC)
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.validate(root), [])

    def test_AC_HASH_FULL_AC02_heading_edit_stale_keyword_only_hash_unchanged(self) -> None:
        root = self.approved_project()
        self.edit_spec(root, f"### {AC1}: Behaviour 1", f"### {AC1}: Renamed")
        found = self.validate(root)
        self.assertEqual(len(found), 1, found)
        self.assertIn(AC1, found[0]["message"])
        from specone.approve import ac_hashes, spec_hash

        heading_only = spec_md(SPEC).replace(
            f"### {AC2}: Behaviour 2\n\n{GWT}", f"### {AC2}: Behaviour 2\n\n\n"
        )
        for text in (spec_md(SPEC), heading_only):
            with self.subTest(text=text[-200:]):
                spec = parse_spec(text, Path("/p/specs/features/demo/spec.md"), Path("/p"))
                old = v1_approval(text)
                self.assertEqual(ac_hashes(spec), old["ac_hashes"])
                self.assertEqual(spec_hash(spec), old["hash"])


class OldApprovalAC03Test(HashCase):
    """AC-HASH-FULL-AC03: older approvals keep the old check."""

    def test_AC_HASH_FULL_AC03_validate_uses_version_1_rule(self) -> None:
        root = self.approved_project()
        self.with_v1_approval(root)
        self.assertEqual(self.validate(root), [])
        self.edit_spec(root, *FIRST_WORD)
        self.assertEqual(self.validate(root), [])
        for old, new in (
            ("- **Given** a thing", "- **Given** another thing"),
            (f"### {AC1}: Behaviour 1", f"### {AC1}: Renamed"),
        ):
            with self.subTest(edit=new):
                root = self.approved_project()
                self.with_v1_approval(root)
                self.edit_spec(root, old, new)
                found = self.validate(root)
                self.assertEqual(len(found), 1, found)
                self.assertIn(AC1, found[0]["message"])

    def test_AC_HASH_FULL_AC03_amend_uses_version_1_rule(self) -> None:
        root = self.late_project("implementing")
        self.with_v1_approval(root)
        self.edit_spec(root, *FIRST_WORD)
        code, out, err = self.amend(root, REASON)
        self.assertEqual(code, 1, f"exit {code}; {out}{err}")
        self.assertIn("no AC changed since approval", flat(out + err))
        self.edit_spec(root, "- **Given** a thing", "- **Given** another thing")
        code, out, err = self.amend(root, REASON, "--json")
        self.assertEqual(code, 0, f"exit {code}; {out}{err}")
        self.assertIn(AC1, flat(out))

    def test_AC_HASH_FULL_AC03_unknown_hash_version_is_stale(self) -> None:
        for value in (3, 0, "2", None, True):
            with self.subTest(value=value):
                root = self.approved_project()
                data = read_state(root, SPEC)
                data["approval"]["hash_version"] = value
                write_state(root, SPEC, **data)
                found = self.validate(root)
                self.assertEqual(len(found), 1, found)
                text = f"unknown hash_version {json.dumps(value)}; approve again"
                self.assertIn(text, found[0]["message"])


class LaneAC04Test(HashCase):
    """AC-HASH-FULL-AC04: the lane check uses the cleared approval's version."""

    def clear(self, root: Path) -> dict[str, Any]:
        code, payload = self.cli(root, "state", "set", SPEC, "spec_review")
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("move-1")), [], payload)
        return read_state(root, SPEC)

    def test_AC_HASH_FULL_AC04_clear_keeps_previous_hash_version(self) -> None:
        root = self.approved_project()
        data = self.clear(root)
        self.assertEqual(data.get("previous_hash_version"), 2, data)
        root = self.approved_project()
        self.with_v1_approval(root)
        data = self.clear(root)
        self.assertNotIn("previous_hash_version", data)
        self.assertIsNotNone(data.get("previous_ac_hashes"))

    def test_AC_HASH_FULL_AC04_lane_counts_with_cleared_version(self) -> None:
        root = self.approved_project()
        self.with_v1_approval(root)
        self.clear(root)
        _code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(payload["changed_acs"], [], payload)
        code, payload = self.approve(root)
        self.assertEqual(code, 0, payload)
        data = self.clear(root)
        self.assertEqual(data.get("previous_hash_version"), 2, data)
        _code, payload = self.cli(root, "lane", SPEC, "quick")
        self.assertEqual(payload["changed_acs"], [], payload)


def both_hashes(extra: str) -> tuple[str, str]:
    """The version 1 and 2 hashes of AC01 with `extra` after its Then line."""
    from specone.approve import ac_hash

    marker = f"{THEN}\n"
    text = spec_md(SPEC).replace(marker, marker + extra, 1)
    spec = parse_spec(text, Path("/p/specs/features/demo/spec.md"), Path("/p"))
    ac = spec.acs[0]
    return ac_hash(ac, 1), ac_hash(ac, 2)


class HiddenTextAC02Test(HashCase):
    """AC-HASH-FULL-AC02: fenced code and text after `-->` are hashed in version 2."""

    def hashes(self, extra: str) -> tuple[str, str]:
        return both_hashes(extra)

    def test_AC_HASH_FULL_AC02_fenced_code_in_clause_is_hashed(self) -> None:
        old = self.hashes("\n  ```\n  exit 1\n  ```\n")
        new = self.hashes("\n  ```\n  exit 2\n  ```\n")
        self.assertNotEqual(old[1], new[1])
        self.assertEqual(old[0], new[0])

    def test_AC_HASH_FULL_AC02_text_after_comment_end_is_hashed(self) -> None:
        old = self.hashes("  <!-- note --> prints one line\n")
        new = self.hashes("  <!-- note --> prints two lines\n")
        self.assertNotEqual(old[1], new[1])
        self.assertEqual(self.hashes("  <!-- other --> prints one line\n")[1], old[1])
        block = self.hashes("  <!-- a\n  b --> shown\n")
        self.assertNotEqual(block[1], self.hashes("  <!-- a\n  b --> hidden\n")[1])


class CommentEdgeAC02Test(HashCase):
    """AC-HASH-FULL-AC02: only a real comment hides text; clauses stay hashed."""

    def hashes(self, extra: str) -> tuple[str, str]:
        return both_hashes(extra)

    def assert_hashed(self, before: str, after: str = "") -> None:
        old = self.hashes(f"{before}- **And** it keeps every file\n{after}")
        new = self.hashes(f"{before}- **And** it deletes every file\n{after}")
        self.assertNotEqual(old[1], new[1], before)

    def test_AC_HASH_FULL_AC02_short_comments_close_on_their_line(self) -> None:
        self.assert_hashed("<!-->\n")
        self.assert_hashed("<!--->\n")
        self.assert_hashed("<!-- a --> <!--\n", "-->\n")

    def test_AC_HASH_FULL_AC02_unclosed_or_indented_opener_hides_nothing(self) -> None:
        self.assert_hashed("<!-- note\n")
        self.assert_hashed("        <!-- a\n", "-->\n")
        self.assert_hashed("  <!-- a\n", "  -->\n")

    def test_AC_HASH_FULL_AC02_change_inside_a_comment_block_is_not_hashed(self) -> None:
        clause = self.hashes("\n<!--\n- **And** it keeps every file\n-->\n")
        other = self.hashes("\n<!--\n- **And** it deletes every file\n-->\n")
        self.assertEqual(clause[1], other[1])
        fence = self.hashes("\n<!--\n```\nexit 1\n```\n-->\n")
        self.assertEqual(fence[1], self.hashes("\n<!--\n```\nexit 2\n```\n-->\n")[1])

    def test_AC_HASH_FULL_AC02_only_space_or_tab_may_precede_an_opener(self) -> None:
        # Markdown ends a line only at LF or CR, so `<FF><!--` is text.
        for char in "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029\xa0\u3000":
            self.assert_hashed(f"{char}<!--\n", "-->\n")
            self.assert_hashed(f"   {char}<!--\n    ", "-->\n")


class FenceAC02Test(HashCase):
    """AC-HASH-FULL-AC02: a fence ends only where a renderer ends it."""

    def assert_code(self, fence: str, inner: str) -> None:
        def text(word: str) -> str:
            body = f"{inner}\n<!--\nexpect: {word}\n-->\nmore\n"
            return f"\n{fence}\nsample\n{body}{fence}\n"

        self.assertNotEqual(both_hashes(text("keep"))[1], both_hashes(text("rm -rf"))[1], inner)

    def test_AC_HASH_FULL_AC02_fence_closes_on_a_bare_marker_run_only(self) -> None:
        self.assert_code("```", "``` js")
        self.assert_code("````", "```")
        self.assert_code("~~~", "```")
