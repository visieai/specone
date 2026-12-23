"""Tests for WAIVER-STORE: stored waivers for audit advisories, with an expiry date.

Every test name carries the AC it covers. No test touches the network: the
audit runs in process with the fake OSV of `tests/osv_records.py` and the
`AuditTestCase` base of `tests/test_audit.py` (today is `DATE`). The guard
hook runs in process too. Skill files are read as text with whitespace
joined, so only their meaning is checked.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
import unittest
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from tests import test_audit as audit_tests
from tests.osv_records import (
    LODASH_CVE,
    LODASH_ID,
    MODERATE_ID,
    REQUESTS_GHSA,
    REQUESTS_PYSEC,
    UNRATED_ID,
    FakeOsv,
)
from tests.schema_check import check, load_schema
from tests.test_guard_gaps_two import bash, payload, reason

STORE = ".specone/audit-waivers.toml"
HEADER = "# Written by specone audit; edit until or delete entries by hand."
TODAY = audit_tests.DATE
UNTIL = (date.fromisoformat(TODAY) + timedelta(days=30)).isoformat()
YESTERDAY = (date.fromisoformat(TODAY) - timedelta(days=1)).isoformat()
REPO = Path(__file__).resolve().parents[3]
SKILL = REPO / "plugin" / "skills" / "security" / "SKILL.md"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills" / "specone-security"
ALL_IDS = (REQUESTS_GHSA, LODASH_ID, MODERATE_ID, UNRATED_ID)


def entry(ident: str, until: str = UNTIL, **fields: str) -> str:
    """One `[[waivers]]` table; a field set to "" is left out."""
    values = {"id": ident, "by": "Dev", "reason": "not reachable", "at": TODAY, "until": until}
    values.update(fields)
    lines = ["[[waivers]]"] + [f'{k} = "{v}"' for k, v in values.items() if v != ""]
    return "\n".join(lines) + "\n"


def store(*entries: str) -> str:
    """A waiver file with these entries."""
    return HEADER + "\n\n" + "\n".join(entries)


def flat(text: str) -> str:
    """Joins all whitespace (CRLF included) into single spaces."""
    return " ".join(text.replace("\r\n", "\n").split())


class StoreCase(audit_tests.AuditTestCase):
    """Runs `specone audit` on a temporary project with an optional waiver file."""

    def run_audit(
        self,
        *args: str,
        waivers: str | None = None,
        data: Any = None,
        fake: Any = None,
        sarif: str = "out/secure.sarif",
    ) -> tuple[int, str, str | None, Any]:
        """Returns the exit code, stdout, the waiver file after the run and the report."""
        with audit_tests.temp_dir() as tmp:
            root = audit_tests.write(tmp, audit_tests.PROJECT)
            if waivers is not None:
                (root / ".specone").mkdir()
                (root / STORE).write_text(waivers, encoding="utf-8")
            extra: tuple[str, ...] = ()
            if data is not None:
                (root / "input.json").write_text(json.dumps(data), encoding="utf-8")
                extra = ("--sarif", sarif, "--input", "input.json")
            with audit_tests.chdir(root):
                code, out, err = self.cli(root, *extra, *args, fake=fake or FakeOsv())
            path = root / STORE
            after = path.read_text(encoding="utf-8") if path.is_file() else None
            report = root / sarif
            written = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None
            return code, out + err, after, written

    def json_run(self, *args: str, **kwargs: Any) -> dict[str, Any]:
        code, out, _after, _w = self.run_audit("--json", *args, **kwargs)
        self.assertEqual(code, 0, out)
        data: dict[str, Any] = json.loads(out)
        return data


def results_by_id(written: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The report results by finding ID (one per advisory in PROJECT)."""
    return {r["properties"]["id"]: r for r in written["runs"][0]["results"]}


def waiver(by: str = "Dev", reason: str = "not reachable", until: str = UNTIL) -> dict[str, str]:
    return {"by": by, "at": TODAY, "reason": reason, "until": until}


class ReportStoresAC01(StoreCase):
    """WAIVER-STORE-AC01: the report run stores advisory waivers."""

    def test_WAIVER_STORE_AC01_advisory_waiver_is_stored_and_reported(self) -> None:
        token = "ghp_" + "C" * 36
        data = {
            "findings": [],
            "waivers": [{"id": REQUESTS_PYSEC, "by": "Dev", "reason": f"key {token}"}],
        }
        code, out, after, written = self.run_audit("--json", data=data)
        self.assertEqual(code, 0, out)
        assert after is not None and written is not None
        self.assertEqual(after.splitlines()[0], HEADER)
        stored = tomllib.loads(after)["waivers"]
        self.assertEqual(len(stored), 1)
        self.assertEqual(set(stored[0]), {"id", "by", "reason", "at", "until"})
        self.assertEqual(stored[0]["id"], REQUESTS_GHSA)  # the listed ID, not the alias
        self.assertEqual((stored[0]["at"], stored[0]["until"]), (TODAY, UNTIL))
        self.assertNotIn(token, after)
        result = results_by_id(written)[REQUESTS_GHSA]
        self.assertIn("suppressions", result)
        shown = {k: stored[0][k] for k in ("by", "at", "reason", "until")}
        self.assertEqual(result["properties"]["waiver"], shown)

    def test_WAIVER_STORE_AC01_code_finding_waiver_is_not_stored(self) -> None:
        data = {
            "findings": [audit_tests.code_finding()],
            "waivers": [{"id": "F1", "by": "Dev", "reason": "test data only"}],
        }
        code, out, after, written = self.run_audit("--json", data=data)
        self.assertEqual(code, 0, out)
        self.assertIsNone(after)
        assert written is not None
        self.assertIn("suppressions", results_by_id(written)["F1"])

    def test_WAIVER_STORE_AC01_replace_drop_expired_keep_others(self) -> None:
        old = store(
            entry("GHSA-zzzz-gone-0000"),
            entry(REQUESTS_GHSA, by="Old", reason="old words"),
            entry("GHSA-aaaa-old0-0000", until=YESTERDAY),
        )
        data = {"findings": [], "waivers": [{"id": REQUESTS_GHSA, "by": "New", "reason": "new"}]}
        code, out, after, _w = self.run_audit("--json", waivers=old, data=data)
        self.assertEqual(code, 0, out)
        assert after is not None
        stored = tomllib.loads(after)["waivers"]
        self.assertEqual([s["id"] for s in stored], [REQUESTS_GHSA, "GHSA-zzzz-gone-0000"])
        self.assertEqual((stored[0]["by"], stored[0]["reason"]), ("New", "new"))
        self.assertEqual(stored[1], tomllib.loads(entry("GHSA-zzzz-gone-0000"))["waivers"][0])

    def test_WAIVER_STORE_AC01_failed_run_leaves_file_unchanged(self) -> None:
        old = store(entry("GHSA-zzzz-gone-0000"))
        good = {"findings": [], "waivers": [{"id": REQUESTS_GHSA, "by": "D", "reason": "r"}]}
        bad = {"findings": [audit_tests.code_finding(severity="huge")], "waivers": []}

        def offline(method: str, path: str, body: object | None) -> object:
            raise audit_tests.audit().OsvError("no route")

        cases: dict[str, dict[str, Any]] = {
            "bad input": {"data": bad},
            "offline": {"data": good, "fake": offline},
            "refused path": {"data": good, "sarif": "../outside.sarif"},
        }
        for name, kwargs in cases.items():
            with self.subTest(case=name):
                code, out, after, written = self.run_audit("--json", waivers=old, **kwargs)
                self.assertEqual(code, 1, out)
                self.assertEqual(after, old)
                self.assertIsNone(written)

    def test_WAIVER_STORE_AC01_unwritable_store_exits_1_without_report(self) -> None:
        data = {"findings": [], "waivers": [{"id": REQUESTS_GHSA, "by": "D", "reason": "r"}]}
        for kind in ("folder", "symlink"):
            with self.subTest(kind=kind), audit_tests.temp_dir() as tmp:
                root = audit_tests.write(tmp, audit_tests.PROJECT)
                (root / ".specone").mkdir()
                if kind == "folder":
                    (root / STORE).mkdir()
                else:
                    (root / "elsewhere.toml").write_text("", encoding="utf-8")
                    os.symlink(root / "elsewhere.toml", root / STORE)
                (root / "input.json").write_text(json.dumps(data), encoding="utf-8")
                with audit_tests.chdir(root):
                    code, out, err = self.cli(
                        root,
                        "--sarif",
                        "r.sarif",
                        "--input",
                        "input.json",
                        "--json",
                        fake=FakeOsv(),
                    )
                self.assertEqual(code, 1, out)
                self.assertIn(STORE, out + err)
                self.assertFalse((root / "r.sarif").exists())
                if kind == "symlink":
                    self.assertEqual((root / "elsewhere.toml").read_text(encoding="utf-8"), "")

    def test_WAIVER_STORE_AC01_report_write_failure_restores_file(self) -> None:
        from unittest import mock

        data = {"findings": [], "waivers": [{"id": REQUESTS_GHSA, "by": "D", "reason": "r"}]}
        failing = mock.patch.object(
            audit_tests.audit(), "write_json_atomic", side_effect=OSError(28, "No space left")
        )
        for old in (store(entry("GHSA-zzzz-gone-0000")), None):
            with self.subTest(old=old is not None), failing:
                code, out, after, written = self.run_audit("--json", waivers=old, data=data)
                self.assertEqual(code, 1, out)
                self.assertEqual(after, old)
                self.assertIsNone(written)


class OutputsAC02(StoreCase):
    """WAIVER-STORE-AC02: every audit output shows a stored waiver."""

    def test_WAIVER_STORE_AC02_json_waiver_by_id_or_alias(self) -> None:
        payload_ = self.json_run(waivers=store(entry(LODASH_CVE, until=TODAY)))
        self.assertEqual(check(payload_, load_schema("audit-1")), [])
        got = {a["id"]: a["waiver"] for a in payload_["advisories"]}
        self.assertEqual(got[LODASH_ID], waiver(until=TODAY))
        self.assertTrue(all(v is None for k, v in got.items() if k != LODASH_ID), got)

    def test_WAIVER_STORE_AC02_text_and_report_show_stored_waiver(self) -> None:
        stored = store(entry(LODASH_ID))
        code, out, _after, _w = self.run_audit(waivers=stored)
        self.assertEqual(code, 0, out)
        line = next(x for x in out.splitlines() if LODASH_ID in x and "fixed:" in x)
        self.assertTrue(line.endswith(f"waived until {UNTIL}"), line)
        code, out, after, written = self.run_audit(
            "--json", waivers=stored, data={"findings": [], "waivers": []}
        )
        self.assertEqual(code, 0, out)
        self.assertEqual(after, stored)  # nothing new to store: the file is untouched
        assert written is not None
        result = results_by_id(written)[LODASH_ID]
        self.assertIn("suppressions", result)
        self.assertEqual(result["properties"]["waiver"], waiver())
        self.assertEqual(json.loads(out)["report"]["waived"], 1)

    def test_WAIVER_STORE_AC02_next_counts_only_unwaived(self) -> None:
        payload_ = self.json_run(waivers=store(entry(REQUESTS_GHSA)))
        self.assertIn(f"({LODASH_ID})", payload_["next"])
        every = store(*(entry(i) for i in sorted(ALL_IDS)))
        self.assertIsNone(self.json_run(waivers=every)["next"])

    def test_WAIVER_STORE_AC02_issue_leaves_waived_out(self) -> None:
        line = f"1 waived in {STORE} until their dates."
        issue = self.json_run("--issue", waivers=store(entry(LODASH_ID)))["issue"]
        self.assertNotIn(LODASH_ID, issue)
        self.assertIn(REQUESTS_GHSA, issue)
        self.assertIn(line, issue)
        every = store(*(entry(i) for i in sorted(ALL_IDS)))
        issue = self.json_run("--issue", waivers=every)["issue"]
        self.assertIn("No known advisories.", issue)
        self.assertIn(f"4 waived in {STORE} until their dates.", issue)
        self.assertNotIn("| Package |", issue)


def skill_texts() -> dict[str, str]:
    """The plugin skill and its portable copy, flattened."""
    return {
        "plugin": flat(SKILL.read_text(encoding="utf-8")),
        "portable": flat((PORTABLE / "SKILL.md").read_text(encoding="utf-8")),
    }


class SkillAC03(unittest.TestCase):
    """WAIVER-STORE-AC03: the security skill does not ask again."""

    def each(self, *patterns: str) -> None:
        for name, text in skill_texts().items():
            for pattern in patterns:
                with self.subTest(copy=name, pattern=pattern):
                    self.assertRegex(text, pattern)

    def test_WAIVER_STORE_AC03_step5_lists_waived_and_never_asks(self) -> None:
        self.each(
            re.escape("`Waived:`"),
            re.escape("`<ID> <package> <version>, until <until> (<by>: <reason>)`"),
            r"not an item to pick, is not in the recommended set and gets no \"Why not fix\"",
            r"with no other item left to pick, the \"Which should I fix\?\" question is not asked",
        )

    def test_WAIVER_STORE_AC03_step8_and_9_use_the_store(self) -> None:
        self.each(
            r"(?i)send no input waiver for an advisory with a stored waiver",
            r"counts as waived, not open, and it is never the `Next:` command",
            r"`waive` choice[^.]*stored[^.]*30 days",
            re.escape("`Waived until <until>`"),
        )

    def test_WAIVER_STORE_AC03_both_copies_say_the_same(self) -> None:
        from tests.flow_support import portable_skill_text

        portable = (PORTABLE / "SKILL.md").read_bytes().decode("utf-8")
        self.assertEqual(flat(portable), flat(portable_skill_text("security")))


class BrokenAC04(StoreCase):
    """WAIVER-STORE-AC04: an expired or broken waiver never hides an advisory."""

    def warnings(self, payload_: dict[str, Any]) -> list[dict[str, Any]]:
        return [w for w in payload_["warnings"] if STORE in w["files"]]

    def test_WAIVER_STORE_AC04_expired_entry_is_open_with_warning(self) -> None:
        payload_ = self.json_run(waivers=store(entry(LODASH_ID, until=YESTERDAY)))
        self.assertIsNone(next(a for a in payload_["advisories"] if a["id"] == LODASH_ID)["waiver"])
        [warning] = self.warnings(payload_)
        self.assertIn(f"waiver for {LODASH_ID} expired on {YESTERDAY}", warning["message"])

    def test_WAIVER_STORE_AC04_broken_entries_and_file_waive_nothing(self) -> None:
        cases = {
            "not toml": (HEADER + "\n[[waivers]\nid = \n", "line"),
            "no reason": (store(entry(LODASH_ID, reason="")), LODASH_ID),
            "bad date": (store(entry(LODASH_ID, until="2099-13-40")), LODASH_ID),
            "unknown key": (store(entry(LODASH_ID) + 'extra = "x"\n'), LODASH_ID),
            "no id": (store(entry("", by="Dev")), "line 3"),
        }
        for name, (text, named) in cases.items():
            with self.subTest(case=name):
                payload_ = self.json_run(waivers=text)
                self.assertTrue(all(a["waiver"] is None for a in payload_["advisories"]))
                [warning] = self.warnings(payload_)
                self.assertIn(named, warning["message"])

    def test_WAIVER_STORE_AC04_sarif_with_broken_file_exits_1(self) -> None:
        broken = store(entry(LODASH_ID, by=""))
        data: dict[str, list[Any]] = {"findings": [], "waivers": []}
        code, out, after, written = self.run_audit("--json", waivers=broken, data=data)
        self.assertEqual(code, 1, out)
        self.assertIn(STORE, out)
        self.assertEqual(after, broken)
        self.assertIsNone(written)

    def test_WAIVER_STORE_AC04_specone_folder_outside_root_is_not_read(self) -> None:
        with audit_tests.temp_dir() as tmp:
            root = audit_tests.write(tmp / "app", audit_tests.PROJECT)
            outside = tmp / "outside"
            outside.mkdir()
            (outside / "audit-waivers.toml").write_text(store(entry(LODASH_ID)), "utf-8")
            os.symlink(outside, root / ".specone")
            with audit_tests.chdir(root):
                code, out, _err = self.cli(root, "--json", fake=FakeOsv())
        self.assertEqual(code, 0, out)
        payload_ = json.loads(out)
        self.assertTrue(all(a["waiver"] is None for a in payload_["advisories"]))
        [warning] = self.warnings(payload_)
        self.assertIn("outside the project root", warning["message"])

    def test_WAIVER_STORE_AC04_missing_file_no_warning(self) -> None:
        payload_ = self.json_run()
        self.assertEqual(self.warnings(payload_), [])
        self.assertTrue(all(a["waiver"] is None for a in payload_["advisories"]))


class GuardAC05(unittest.TestCase):
    """WAIVER-STORE-AC05: agents cannot write the waiver file."""

    def test_WAIVER_STORE_AC05_every_write_form_is_denied(self) -> None:
        target = "/project/.specone/audit-waivers.toml"
        calls = [
            payload("Edit", file_path=target, old_string="a", new_string="b"),
            payload("Write", file_path="/project/.specone/AUDIT-WAIVERS.TOML", content="x"),
            payload("MultiEdit", file_path=target, edits=[]),
            payload("NotebookEdit", notebook_path=target, new_source="x"),
        ] + [
            bash(command)
            for command in (
                "echo x > .specone/audit-waivers.toml",
                "echo x | tee .specone/Audit-Waivers.toml",
                "cp /tmp/w.toml .specone/audit-waivers.toml",
                "mv /tmp/audit-waivers.toml .specone/",
                "rm .specone/audit-waivers.toml",
                "sed -i s/a/b/ .specone/audit-waivers.toml",
                "dd if=/tmp/w of=.specone/audit-waivers.toml",
                "ln -sf /tmp/audit-waivers.toml .specone/",
                "rsync /tmp/audit-waivers.toml .specone/",
            )
        ]
        for call in calls:
            with self.subTest(call=call["tool_input"]):
                text = reason(call)
                self.assertIn("only the specone CLI writes", text)
                self.assertIn("owner edits it by hand", text)

    def test_WAIVER_STORE_AC05_reads_and_git_are_allowed(self) -> None:
        for command in (
            "cat .specone/audit-waivers.toml",
            "git add .specone/audit-waivers.toml",
            "git diff .specone/audit-waivers.toml",
        ):
            with self.subTest(command=command):
                self.assertEqual(reason(bash(command)), "")
        read = payload("Read", file_path="/project/.specone/audit-waivers.toml")
        self.assertEqual(reason(read), "")


if __name__ == "__main__":
    unittest.main()
