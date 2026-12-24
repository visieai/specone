"""Tests for SECURITY-NEXT: security results end with how to fix them.

Every test name carries the AC it covers. No test touches the network: the
audit tests reuse the fake OSV transport of `tests/osv_records.py` and the
`AuditTestCase` base of `tests/test_audit.py`. Skill files are read as text
with whitespace joined, so only their meaning is checked.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any

from tests import test_audit as audit_tests
from tests.osv_records import CVSS_CRITICAL, FakeOsv
from tests.test_scheduled_audit import REQUESTS, fake_with, osv_record, table_rows

REPO = Path(__file__).resolve().parents[3]
SKILL = REPO / "plugin" / "skills" / "security" / "SKILL.md"
PORTABLE = (
    REPO
    / "plugin"
    / "cli"
    / "src"
    / "specone"
    / "templates"
    / "skills"
    / "specone-security"
    / "SKILL.md"
)
# The most severe advisory of audit_tests.PROJECT with the default fake OSV:
# critical requests 2.19.0, upgrade_to 2.20.0.
TOP_FIX = "upgrade requests to 2.20.0 (GHSA-dddd-eeee-ffff)"
NO_FIX_ID = "GHSA-nnnn-nnnn-nnnn"
LATER_FIX_ID = "PYSEC-2099-50"


def flat(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def last_line(out: str) -> str:
    """The last non-empty line of an output."""
    lines = [line for line in out.splitlines() if line.strip()]
    return lines[-1].strip() if lines else ""


def next_line(project: str, fix: str = TOP_FIX) -> str:
    """The expected audit `next:` line for one way of naming the skills."""
    forms = {
        "plugin": ("/specone:security", "/specone:fix"),
        "claude": ("/specone-security", "/specone-fix"),
        "agents": ("the skill specone-security", "the skill specone-fix"),
    }
    security, fix_skill = forms[project]
    return f"next: {security} fixes them with tests, or {fix_skill} {fix} for one"


def no_fix_line(project: str) -> str:
    """The expected `next:` line when no advisory has a fixed version (AC02, 2026-12-22)."""
    security = {
        "plugin": "/specone:security",
        "claude": "/specone-security",
        "agents": "the skill specone-security",
    }[project]
    return f"next: {security} reviews them; no fixed version yet"


def no_fix_first() -> FakeOsv:
    """A fake OSV: a critical advisory with no fix, then an unrated one with a fix."""
    fake = fake_with({NO_FIX_ID: [], LATER_FIX_ID: ["2.20.0"]})
    for key, record in fake.records.items():
        if record["id"] == NO_FIX_ID:
            fake.records[key] = {
                **osv_record(NO_FIX_ID, []),
                "severity": [{"type": "CVSS_V3", "score": CVSS_CRITICAL}],
            }
    return fake


class AuditNextTests(audit_tests.AuditTestCase):
    """SECURITY-NEXT-AC02: `specone audit` names the fix command."""

    def audit_out(
        self,
        files: dict[str, str],
        *args: str,
        fake: FakeOsv | None = None,
        skills: str | None = None,
    ) -> str:
        """Runs `specone audit` on a temporary project and returns stdout."""
        with audit_tests.temp_dir() as tmp:
            root = audit_tests.write(tmp, files)
            if skills is not None:
                for name in ("security", "fix"):
                    (root / skills / "skills" / f"specone-{name}").mkdir(parents=True)
            code, out, err = self.cli(root, *args, fake=fake or FakeOsv())
        self.assertEqual(code, 0, err)
        return out

    def test_SECURITY_NEXT_AC02_text_ends_with_next_line(self) -> None:
        # SECURITY-NEXT-AC02: the last line names /specone:security and the most
        # severe advisory's fix command (plugin form by default).
        out = self.audit_out(audit_tests.PROJECT)
        self.assertEqual(last_line(out), next_line("plugin"), out)

    def test_SECURITY_NEXT_AC02_placed_claude_skills_named_as_slash_skills(self) -> None:
        # SECURITY-NEXT-AC02: with .claude/skills/specone-* the skills are /specone-<name>.
        out = self.audit_out(audit_tests.PROJECT, skills=".claude")
        self.assertEqual(last_line(out), next_line("claude"), out)

    def test_SECURITY_NEXT_AC02_agents_skills_named_as_the_skill(self) -> None:
        # SECURITY-NEXT-AC02: with only .agents/skills/specone-* the line names the skill.
        out = self.audit_out(audit_tests.PROJECT, skills=".agents")
        self.assertEqual(last_line(out), next_line("agents"), out)

    def test_SECURITY_NEXT_AC02_most_severe_with_fixed_version_is_picked(self) -> None:
        # SECURITY-NEXT-AC02: an advisory with no fixed version is skipped; the
        # most severe one with a fixed version gives the fix command.
        out = self.audit_out(REQUESTS, fake=no_fix_first())
        expected = next_line("plugin", f"upgrade requests to 2.20.0 ({LATER_FIX_ID})")
        self.assertEqual(last_line(out), expected, out)

    def test_SECURITY_NEXT_AC02_no_advisory_no_next_line_and_json_null(self) -> None:
        # SECURITY-NEXT-AC02: with no advisory there is no next line; --json next is null.
        clean = {"a/requirements.txt": "flask==3.0.0\n"}
        out = self.audit_out(clean)
        self.assertFalse(
            [line for line in out.splitlines() if line.strip().startswith("next:")], out
        )
        payload = json.loads(self.audit_out(clean, "--json"))
        self.assertIn("next", payload, "--json has no `next` field")
        self.assertIsNone(payload["next"])

    def test_SECURITY_NEXT_AC02_json_next_matches_text_line(self) -> None:
        # SECURITY-NEXT-AC02: --json gains `next` with the text after `next: `.
        payload: dict[str, Any] = json.loads(self.audit_out(audit_tests.PROJECT, "--json"))
        self.assertIn("next", payload, "--json has no `next` field")
        self.assertEqual(payload["next"], next_line("plugin").removeprefix("next: "))

    # SECURITY-NEXT-AC02 (amended 2026-12-22): with advisories but none with a
    # fixed version, the next line still names the security command.

    def test_SECURITY_NEXT_AC02_no_fixed_version_next_line_names_security(self) -> None:
        # SECURITY-NEXT-AC02: no fixed version -> `next: /specone:security reviews
        # them; no fixed version yet` is the last line.
        out = self.audit_out(REQUESTS, fake=fake_with({NO_FIX_ID: []}))
        self.assertIn(NO_FIX_ID, out, "advisory missing from the report")
        self.assertEqual(last_line(out), no_fix_line("plugin"), out)

    def test_SECURITY_NEXT_AC02_no_fixed_version_claude_skill_form(self) -> None:
        # SECURITY-NEXT-AC02: the security command is named per project.skill_ref.
        out = self.audit_out(REQUESTS, fake=fake_with({NO_FIX_ID: []}), skills=".claude")
        self.assertEqual(last_line(out), no_fix_line("claude"), out)

    def test_SECURITY_NEXT_AC02_no_fixed_version_agents_skill_form(self) -> None:
        # SECURITY-NEXT-AC02: with only .agents skills the line names the skill.
        out = self.audit_out(REQUESTS, fake=fake_with({NO_FIX_ID: []}), skills=".agents")
        self.assertEqual(last_line(out), no_fix_line("agents"), out)

    def test_SECURITY_NEXT_AC02_no_fixed_version_json_next(self) -> None:
        # SECURITY-NEXT-AC02: --json `next` is the text after `next: `.
        payload: dict[str, Any] = json.loads(
            self.audit_out(REQUESTS, "--json", fake=fake_with({NO_FIX_ID: []}))
        )
        self.assertIn("next", payload, "--json has no `next` field")
        self.assertEqual(payload["next"], no_fix_line("plugin").removeprefix("next: "))


class AuditIssueHowToFixTests(audit_tests.AuditTestCase):
    """SECURITY-NEXT-AC03: the weekly issue says how to fix."""

    def issue(self, files: dict[str, str], fake: FakeOsv) -> dict[str, Any]:
        """Runs `specone audit --issue --json` and returns the payload."""
        with audit_tests.temp_dir() as tmp:
            code, out, err = self.cli(audit_tests.write(tmp, files), "--issue", "--json", fake=fake)
        self.assertEqual(code, 0, err)
        payload: dict[str, Any] = json.loads(out)
        return payload

    def how_to_fix(self, issue: str) -> str | None:
        """The flattened text from a "How to fix" heading to the end, or None."""
        lines = issue.splitlines()
        for i, line in enumerate(lines):
            if re.match(r"^\s*(#+\s*|\*\*)?How to fix\b", line, re.IGNORECASE):
                return flat("\n".join(lines[i:]))
        return None

    def test_SECURITY_NEXT_AC03_how_to_fix_after_table_names_security_skill(self) -> None:
        # SECURITY-NEXT-AC03: a "How to fix" section after the table names
        # /specone:security and the skill specone-security for other tools.
        payload = self.issue(audit_tests.PROJECT, FakeOsv())
        issue = payload["issue"]
        section = self.how_to_fix(issue)
        self.assertIsNotNone(section, f"no How to fix heading:\n{issue}")
        assert section is not None
        lines = issue.splitlines()
        heading = next(i for i, x in enumerate(lines) if re.search(r"How to fix", x, re.I))
        last_row = max(i for i, x in enumerate(lines) if x.strip().startswith("|"))
        self.assertGreater(heading, last_row, "How to fix is not after the table")
        self.assertIn("/specone:security", section)
        self.assertIn("specone-security", section.replace("/specone:security", ""))

    def test_SECURITY_NEXT_AC03_fix_command_per_row_with_fixed_version(self) -> None:
        # SECURITY-NEXT-AC03: one fix command per advisory row with a fixed version.
        payload = self.issue(audit_tests.PROJECT, FakeOsv())
        section = self.how_to_fix(payload["issue"])
        self.assertIsNotNone(section, payload["issue"])
        assert section is not None
        self.assertTrue(table_rows(payload["issue"]))
        fixable = [a for a in payload["advisories"] if a["upgrade_to"]]
        self.assertTrue(fixable)
        for item in fixable:
            command = f"fix upgrade {item['package']} to {item['upgrade_to']} ({item['id']})"
            self.assertIn(command, section)

    def test_SECURITY_NEXT_AC03_no_fixed_version_gets_no_command(self) -> None:
        # SECURITY-NEXT-AC03: a row without a fixed version gets no fix command.
        payload = self.issue(REQUESTS, no_fix_first())
        section = self.how_to_fix(payload["issue"])
        self.assertIsNotNone(section, payload["issue"])
        assert section is not None
        self.assertIn(f"fix upgrade requests to 2.20.0 ({LATER_FIX_ID})", section)
        self.assertNotIn(f"({NO_FIX_ID})", section)

    def test_SECURITY_NEXT_AC03_no_advisories_no_section(self) -> None:
        # SECURITY-NEXT-AC03: with no advisory there is no How to fix section.
        payload = self.issue({"a/requirements.txt": "flask==3.0.0\n"}, FakeOsv())
        self.assertIsNone(self.how_to_fix(payload["issue"]), payload["issue"])


def summary_step(text: str) -> str:
    """The flattened summary step of the security skill (to the next `## ` heading)."""
    match = re.search(r"\*\*Summary\.\*\*(.*?)(?=^## )", text, re.S | re.M)
    return flat(match.group(1)) if match else ""


class SecuritySkillSummaryTests(unittest.TestCase):
    """SECURITY-NEXT-AC01: the security skill gives a fix command per open item."""

    def check_skill(self, path: Path, portable: bool) -> None:
        """Checks one copy of the security skill."""
        self.assertTrue(path.is_file(), f"missing {path}")
        text = path.read_text(encoding="utf-8")
        step = summary_step(text)
        self.assertTrue(step, f"no **Summary.** step in {path}")
        fix_forms = ["/specone:fix"]
        if portable:
            fix_forms += ["the skill specone-fix", "$specone-fix", "specone-fix"]
        self.assertRegex(step, r"most severe first", f"{path}: open items not most severe first")
        self.assertTrue(
            any(f"{form} <summary> (<file>:<line>)" in step for form in fix_forms),
            f"{path}: no code finding fix command",
        )
        self.assertTrue(
            any(
                f"{form} upgrade <package> to <upgrade_to> (<advisory ID>)" in step
                for form in fix_forms
            ),
            f"{path}: no advisory fix command",
        )
        # SECURITY-NEXT-AC01 as amended by AUDIT-NO-FIX-AC03: an advisory with no
        # fixed version now has a fix command too; the "watch" line is gone.
        self.assertTrue(
            any(
                f"{form} <advisory ID> in <package> <version> has no fixed version" in flat(step)
                for form in fix_forms
            ),
            f"{path}: no fix command for an advisory with no fixed version",
        )
        self.assertNotIn("no fixed version yet: watch", step, f"{path}: watch text kept")
        whole = flat(text)
        self.assertRegex(
            whole,
            r"Next:[^.]{0,200}most severe|most severe[^.]{0,200}Next:",
            f"{path}: no Next: line with the most severe item's fix command",
        )

    def test_SECURITY_NEXT_AC01_plugin_skill_summary_lists_fix_commands(self) -> None:
        # SECURITY-NEXT-AC01: plugin skill summary lists open items with fix commands.
        self.check_skill(SKILL, portable=False)

    def test_SECURITY_NEXT_AC01_portable_skill_summary_lists_fix_commands(self) -> None:
        # SECURITY-NEXT-AC01: the portable copy says the same (skill form allowed).
        self.check_skill(PORTABLE, portable=True)


if __name__ == "__main__":
    unittest.main()


class FinishNoFixCommandTests(unittest.TestCase):
    """SECURITY-NEXT-AC01 (amended by AUDIT-NO-FIX-AC03): every open item has a fix command."""

    def test_SECURITY_NEXT_AC01_finish_has_no_no_fix_command_fallback(self) -> None:
        # SECURITY-NEXT-AC01 as amended by AUDIT-NO-FIX-AC03: every open item has a
        # fix command, so the Finish has no "no fix command" fallback.
        for path in (SKILL, PORTABLE):
            finish = flat(path.read_text("utf-8")).split("## Finish", 1)[1]
            with self.subTest(path=str(path)):
                self.assertNotIn("When no open item has a fix command", finish)
                self.assertNotIn("reviews them; no fixed version yet", finish)

    def test_SECURITY_NEXT_AC01_no_open_item_after_fixes_asks_push_and_pr(self) -> None:
        # SECURITY-NEXT-AC01: no open item and step 6 made fixes: FLOW-SHIP's push and PR question.
        for path in (SKILL, PORTABLE):
            finish = flat(path.read_text("utf-8")).split("## Finish", 1)[1]
            with self.subTest(path=str(path)):
                self.assertIn("Push `<branch>` and open a PR? Recommended: yes", finish)
                self.assertIn("`specone pr <ID> --json` only on the user's yes", finish)
                # The untested-fix branch line comes only after the push and PR question.
                self.assertLess(
                    finish.index("Push `<branch>`"), finish.index("commit the branch"), finish
                )

    def test_SECURITY_NEXT_AC02_schema_next_describes_no_fixed_version(self) -> None:
        schema = json.loads((REPO / "docs" / "schemas" / "audit-1.schema.json").read_text("utf-8"))
        text = schema["properties"]["next"]["description"]
        self.assertIn("reviews them; no fixed version yet", text)
        self.assertIn("null only with no advisory", text)
