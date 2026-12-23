"""Tests for WAIVER-HUMAN: only the owner stores an advisory waiver.

`specone audit waive` stores one advisory waiver; the report run keeps its
input waivers in the report only; `/specone:waive` also takes an advisory;
the guard refuses an agent's `audit waive`; the security skill shows the
owner's command.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from tests import test_audit as audit_tests
from tests.osv_records import LODASH_ID, REQUESTS_GHSA
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_findings_close import CloseCase, finding
from tests.test_guard_gaps_two import bash, reason
from tests.test_owner_commands_cli import owner, owner_env, snapshot
from tests.test_waiver_store import (
    HEADER,
    STORE,
    TODAY,
    UNTIL,
    YESTERDAY,
    StoreCase,
    entry,
    flat,
    results_by_id,
    store,
)

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"
NEW_ID = "GHSA-zzzz-none-0000"  # listed by no audit: stored without a network call
ADVISORY_USAGE = "/specone:waive <advisory ID> <reason>"


class WaiveCase(audit_tests.AuditTestCase):
    """Runs `specone audit waive` on a temporary project (no network: setUp refuses it)."""

    def waive(
        self, *args: str, waivers: str | None = None, mkdir_store: bool = False
    ) -> tuple[int, str, str | None]:
        """Returns the exit code, stdout plus stderr and the waiver file after the run."""
        with audit_tests.temp_dir() as tmp:
            root = audit_tests.write(tmp, audit_tests.PROJECT)
            if waivers is not None or mkdir_store:
                (root / ".specone").mkdir()
            if waivers is not None:
                (root / STORE).write_text(waivers, encoding="utf-8")
            if mkdir_store:
                (root / STORE).mkdir()
            with audit_tests.chdir(root):
                code, out, err = self.cli(root, *args)
            path = root / STORE
            after = path.read_text(encoding="utf-8") if path.is_file() else None
            return code, out + err, after


class AuditWaiveAC01(WaiveCase):
    """WAIVER-HUMAN-AC01: `specone audit waive` stores one advisory waiver."""

    def test_WAIVER_HUMAN_AC01_stores_replaces_drops_expired_and_prints(self) -> None:
        token = "ghp_" + "C" * 36
        old = store(
            entry(REQUESTS_GHSA, by="Old", reason="old words"),
            entry("GHSA-aaaa-old0-0000", until=YESTERDAY),
            entry(LODASH_ID),
        )
        code, out, after = self.waive(
            "waive", REQUESTS_GHSA, "--reason", f"not reachable {token}", "--by", "Dev", "--json",
            waivers=old,
        )  # fmt: skip
        self.assertEqual(code, 0, out)
        payload = json.loads(out)
        self.assertEqual(check(payload, load_schema("audit-waive-1")), [])
        shown = {"id": REQUESTS_GHSA, "by": "Dev", "at": TODAY, "until": UNTIL}
        self.assertEqual({k: payload["waiver"][k] for k in shown}, shown)
        self.assertEqual((payload["schema"], payload["ok"]), ("specone.audit-waive/1", True))
        assert after is not None
        self.assertEqual(after.splitlines()[0], HEADER)
        stored = tomllib.loads(after)["waivers"]
        self.assertEqual([s["id"] for s in stored], [LODASH_ID, REQUESTS_GHSA])  # sorted by id
        self.assertNotIn(token, after)
        self.assertEqual(stored[0], tomllib.loads(entry(LODASH_ID))["waivers"][0])
        code, out, _after = self.waive("waive", NEW_ID, "--reason", "r", "--by", "Dev")
        self.assertEqual((code, out.strip()), (0, f"Waived {NEW_ID} until {UNTIL}."))

    def test_WAIVER_HUMAN_AC01_by_from_git_else_exit_2(self) -> None:
        identity = "specone.approve.git_identity"
        with mock.patch(identity, return_value={"name": "Git Name", "email": None}):
            code, out, after = self.waive("waive", NEW_ID, "--reason", "r", "--json")
        self.assertEqual(code, 0, out)
        assert after is not None
        self.assertEqual(tomllib.loads(after)["waivers"][0]["by"], "Git Name")
        with mock.patch(identity, return_value={"name": " ", "email": None}):
            code, out, after = self.waive("waive", NEW_ID, "--reason", "r", "--by", " ")
        self.assertEqual((code, after), (2, None), out)
        self.assertIn("git config user.name", out)
        self.assertIn(f"specone audit waive {NEW_ID} --reason", out)
        self.assertIn("--by <name>", out)

    def test_WAIVER_HUMAN_AC01_waive_must_follow_audit(self) -> None:
        for before in (("--issue",), ("--sarif", "r.sarif"), ("--input", "x.json")):
            with self.subTest(before=before):
                code, out, after = self.waive(*before, "waive", NEW_ID, "--reason", "r")
                self.assertEqual((code, after), (2, None), out)

    def test_WAIVER_HUMAN_AC01_bad_id_reason_or_file_writes_nothing(self) -> None:
        cases = {
            "finding id": ("F1", "r"),
            "no prefix": ("lodash-1", "r"),
            "prefix only": ("GHSA-", "r"),
            "bad char": ("GHSA-a/b", "r"),
            "empty reason": (NEW_ID, ""),
            "blank reason": (NEW_ID, "  "),
            "placeholder": (NEW_ID, "because <reason>"),
        }
        for name, (ident, text) in cases.items():
            with self.subTest(case=name):
                code, out, after = self.waive("waive", ident, "--reason", text, "--by", "D")
                self.assertEqual((code, after), (2, None), out)
        broken = store(entry(LODASH_ID, by=""))
        cases_file: dict[str, dict[str, Any]] = {
            "broken": {"waivers": broken},
            "folder": {"mkdir_store": True},
        }
        for name, kwargs in cases_file.items():
            with self.subTest(case=name):
                code, out, after = self.waive(
                    "waive", NEW_ID, "--reason", "r", "--by", "D", **kwargs
                )
                self.assertEqual(code, 1, out)
                self.assertIn(STORE, out)
                self.assertEqual(after, broken if name == "broken" else None)

    def test_WAIVER_HUMAN_AC01_schema_is_documented(self) -> None:
        text = (REPO / "docs" / "cli-json.md").read_text(encoding="utf-8")
        self.assertIn("specone.audit-waive/1", text)
        self.assertIn("schemas/audit-waive-1.schema.json", text)


class ReportOnlyAC02(StoreCase):
    """WAIVER-HUMAN-AC02: the report run no longer stores waivers."""

    def test_WAIVER_HUMAN_AC02_input_waiver_in_report_only_file_unchanged(self) -> None:
        data = {"findings": [], "waivers": [{"id": REQUESTS_GHSA, "by": "Dev", "reason": "r"}]}
        old = store(entry(LODASH_ID, by="Owner"), entry("GHSA-aaaa-old0-0000", until=YESTERDAY))
        for before in (old, None):
            with self.subTest(file=before is not None):
                code, out, after, written = self.run_audit("--json", waivers=before, data=data)
                self.assertEqual(code, 0, out)
                self.assertEqual(after, before)
                assert written is not None
                results = results_by_id(written)
                self.assertEqual(results[REQUESTS_GHSA]["properties"]["waiver"]["by"], "Dev")
                if before is not None:  # the stored waiver still shows (WAIVER-STORE-AC02)
                    self.assertEqual(results[LODASH_ID]["properties"]["waiver"]["by"], "Owner")

    def test_WAIVER_HUMAN_AC02_broken_file_still_exits_1(self) -> None:
        broken = store(entry(LODASH_ID, until="2099-13-40"))
        data = {"findings": [], "waivers": [{"id": REQUESTS_GHSA, "by": "D", "reason": "r"}]}
        code, out, after, written = self.run_audit("--json", waivers=broken, data=data)
        self.assertEqual((code, after, written), (1, broken, None), out)


class OwnerAdvisoryAC03(CloseCase):
    """WAIVER-HUMAN-AC03: `/specone:waive` also takes an advisory."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, owner_env(), clear=True))

    def test_WAIVER_HUMAN_AC03_advisory_reason_kept_and_next_shown(self) -> None:
        root = self.repo()
        words = f'{NEW_ID} it\'s "not" $(reachable)\n  second line\n'
        code, out, err = owner(root, "waive", words)
        self.assertEqual(code, 0, (out, err))
        stored = tomllib.loads((root / STORE).read_text(encoding="utf-8"))["waivers"]
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["id"], NEW_ID)
        self.assertEqual(stored[0]["reason"], 'it\'s "not" $(reachable) second line')
        today = datetime.now(UTC).date()
        self.assertIn(f"Waived {NEW_ID} until {today + timedelta(days=30)}.", out)
        _c, next_out, _e = run_cli(["next", "--root", str(root), "--json"])
        step = json.loads(next_out)
        shown = step.get("owner_command") or step.get("command") or step.get("cli_command")
        self.assertTrue(out.rstrip().endswith(f"Next: {shown}"), (out, step))

    def test_WAIVER_HUMAN_AC03_spec_first_as_today_else_both_usages(self) -> None:
        root = self.repo()
        self.add(root, [finding()])
        code, out, err = owner(root, "waive", "DEMO F1 false-positive checked by hand")
        self.assertEqual(code, 0, (out, err))
        self.assertFalse((root / STORE).exists())
        before = snapshot(root)
        for words in ("lodash it is fine", f"{NEW_ID}", f"{NEW_ID}   \n"):
            with self.subTest(words=words):
                code, out, err = owner(root, "waive", words)
                self.assertEqual(code, 2, (out, err))
                # WAIVER-HUMAN-AC03 (amended by WAIVE-ONE): the finding form takes a reason type.
                self.assertIn(
                    "/specone:waive <ID> <finding>... "
                    "<false-positive|accepted-risk|wont-fix> <reason>",
                    out + err,
                )
                self.assertIn(ADVISORY_USAGE, out + err)
                self.assertEqual(snapshot(root), before)

    def test_WAIVER_HUMAN_AC03_skill_front_matter_names_both_forms(self) -> None:
        text = (SKILLS / "waive" / "SKILL.md").read_text(encoding="utf-8")
        head = text.split("---")[1]
        description = re.search(r"^description: (.*)$", head, re.M)
        hint = re.search(r"^argument-hint: (.*)$", head, re.M)
        assert description is not None and hint is not None
        self.assertIn("advisory", description.group(1))
        self.assertIn(
            "<ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason>", hint.group(1)
        )
        self.assertIn("<advisory ID> <reason>", hint.group(1))
        tools = 'Bash("${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" owner waive --exit-zero *)'
        tools = f"allowed-tools: {tools}"
        self.assertIn(tools, head)
        self.assertIn("<<'SPECONE_OWNER_WORDS_END'", text)


class GuardAC04(unittest.TestCase):
    """WAIVER-HUMAN-AC04: the guard refuses an agent's `audit waive`."""

    def test_WAIVER_HUMAN_AC04_every_form_is_denied(self) -> None:
        tail = f"audit waive {NEW_ID} --reason fine"
        for command in (
            f"specone {tail}",
            f"specone --root . {tail}",
            f"cd x && specone {tail}",
            f"python3 -m specone {tail}",
            f"python3 -m specone.cli {tail}",
            f"/opt/SPECONE {tail}",
            f"specone audit --json waive {NEW_ID} --reason fine",
            f'specone {tail} "unbalanced',
        ):
            with self.subTest(command=command):
                text = reason(bash(command))
                self.assertIn(f"`{ADVISORY_USAGE}`", text)
                self.assertRegex(text, r"human-only command \([^)]*\baudit waive\b")

    def test_WAIVER_HUMAN_AC04_help_other_audits_and_reads_allowed(self) -> None:
        for command in (
            f"specone audit waive {NEW_ID} --help",
            "specone audit waive -h",
            "specone audit --json",
            "specone audit --sarif r.sarif --input - --json",
            "specone audit --issue",
            f"cat {STORE}",
        ):
            with self.subTest(command=command):
                self.assertEqual(reason(bash(command)), "")


def skill_copies() -> dict[str, str]:
    """The security skill and its portable copy, flattened."""
    return {
        "plugin": flat((SKILLS / "security" / "SKILL.md").read_text(encoding="utf-8")),
        "portable": flat((PORTABLE / "specone-security" / "SKILL.md").read_text(encoding="utf-8")),
    }


class SkillAC05(unittest.TestCase):
    """WAIVER-HUMAN-AC05: the security skill shows the owner's command."""

    def each(self, check_one: Any) -> None:
        for name, text in skill_copies().items():
            with self.subTest(copy=name):
                check_one(text)

    def test_WAIVER_HUMAN_AC05_step8_keeps_waivers_in_report_only(self) -> None:
        def one(text: str) -> None:
            step8 = text[text.index("8. **Report**") : text.index("9. **Summary.**")]
            self.assertIn("each input waiver is kept in this report only", step8)
            self.assertNotRegex(step8, r"stored by the CLI|is stored")
            self.assertIn("never run `specone audit waive` or `specone owner`", text)

        self.each(one)

    def test_WAIVER_HUMAN_AC05_step9_lists_the_owner_command(self) -> None:
        def one(text: str) -> None:
            step9 = text[text.index("9. **Summary.**") : text.index("## Blocked and handoff")]
            self.assertIn("`Kept in this report only. To keep a waiver for 30 days, type:`", step9)
            # waive is owner-only with no portable copy, so both copies keep the
            # Claude Code slash command (OWNER-COMMANDS-AC02).
            self.assertIn("in Claude Code `/specone:waive <ID> <their reason>`", step9)
            self.assertIn("`specone audit waive <ID> --reason '<their reason>'`", step9)
            self.assertIn("`'\\''`", step9)
            self.assertNotIn("Waived until <until>", text)

        self.each(one)

    def test_WAIVER_HUMAN_AC05_both_copies_say_the_same(self) -> None:
        from tests.flow_support import portable_skill_text

        portable = (PORTABLE / "specone-security" / "SKILL.md").read_bytes().decode("utf-8")
        self.assertEqual(flat(portable), flat(portable_skill_text("security")))


if __name__ == "__main__":
    unittest.main()
