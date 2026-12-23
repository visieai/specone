"""Tests for review findings, the SARIF file and the blocker guard (CLI-FINDINGS).

`specone.findings` is imported inside the tests, so a missing module fails only
the tests that need it. Tests run through `specone.cli.main`, which imports
every command module, so fixtures satisfy the other guards: a `design.md`
covering every AC (plan guard), `green_runs` (red/green guard) and no
`approval` (stale-approval guard).
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

from specone.project import load_project
from tests.flow_support import (
    ac_ids,
    design_md,
    green_runs,
    json_out,
    read_state,
    spec_md,
    spec_rel,
    write_state,
)
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SARIF_REL = spec_rel(SPEC, "review.sarif")


def finding(**fields: Any) -> dict[str, Any]:
    """Builds a valid security finding, with some fields replaced.

    Args:
        **fields: Fields to set; a value of `...` removes the key.

    Returns:
        The finding dict.
    """
    data: dict[str, Any] = {
        "lens": "security",
        "severity": "blocker",
        "slug": "sql-injection",
        "file": "src/db.py",
        "line": 42,
        "ac": None,
        "summary": "User input reaches the SQL query.",
        "evidence": "src/db.py:42 builds the query with an f-string.",
        "verified": False,
    }
    for key, value in fields.items():
        if value is ...:
            data.pop(key, None)
        else:
            data[key] = value
    return data


class FindingsCase(unittest.TestCase):
    """Base class: a project with spec `DEMO` and its `design.md`."""

    def setUp(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = make_project(
            tmp,
            {
                spec_rel(SPEC): spec_md(SPEC),
                spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
                # Findings name real files and lines (owner plan C.3).
                "src/db.py": "x = 1\n" * 60,
                "src/app.py": "x = 1\n" * 60,
            },
        )
        self.sarif = self.root / SARIF_REL
        self.inputs = 0

    def add(self, lens: str, data: object) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings add` with JSON input from a file.

        Args:
            lens: The `--lens` value.
            data: The reviewer output to write as JSON.

        Returns:
            The exit code and the payload.
        """
        self.inputs += 1
        path = self.root / f"input{self.inputs}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return json_out(
            [
                "findings",
                "add",
                SPEC,
                "--lens",
                lens,
                "--input",
                str(path),
                "--root",
                str(self.root),
            ]
        )

    def waive(self, finding_id: str, *extra: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings waive`.

        Args:
            finding_id: The finding ID, for example `F1`.
            *extra: Arguments after the finding ID.

        Returns:
            The exit code and the payload.
        """
        # WAIVE-ONE (CLI-FINDINGS-AC03 amended): a waiver names a reason type.
        kind = () if "--type" in extra else ("--type", "wont-fix")
        argv = ["findings", "waive", SPEC, finding_id, *kind, *extra, "--root", str(self.root)]
        return json_out(argv)

    def move(self, to: str, *extra: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone state set DEMO <to>`.

        Args:
            to: The target state.
            *extra: More arguments.

        Returns:
            The exit code and the payload.
        """
        return json_out(["state", "set", SPEC, to, *extra, "--root", str(self.root)])

    def by_id(self, payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Indexes the payload's findings by ID.

        Args:
            payload: A `specone.findings/1` payload.

        Returns:
            Finding ID mapped to the finding.
        """
        return {f["id"]: f for f in payload["findings"]}

    def sarif_log(self) -> dict[str, Any]:
        """Reads `review.sarif`.

        Returns:
            The parsed SARIF log.
        """
        data: dict[str, Any] = json.loads(self.sarif.read_text(encoding="utf-8"))
        return data


class RecordFindings(FindingsCase):
    """CLI-FINDINGS-AC01: record findings."""

    def test_CLI_FINDINGS_AC01_records_reviewer_output(self) -> None:
        reviewer = {
            "status": "findings",
            "findings": [finding(), finding(severity="minor", slug="weak-hash", line=7)],
        }
        code, payload = self.add("security", reviewer)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("findings-1")), [], payload)
        self.assertEqual(payload["schema"], "specone.findings/1")
        self.assertEqual(payload["id"], SPEC)
        self.assertEqual(payload["file"], SARIF_REL)
        self.assertEqual(payload["errors"], [])
        self.assertEqual(payload["added"], ["F1", "F2"])
        self.assertEqual(payload["open_blockers"], ["F1"])
        stored = self.by_id(payload)
        self.assertEqual(stored["F1"]["severity"], "blocker")
        self.assertEqual(stored["F1"]["status"], "open")
        self.assertFalse(stored["F1"]["verified"])
        self.assertEqual((stored["F2"]["file"], stored["F2"]["line"]), ("src/db.py", 7))
        self.assertRegex(stored["F1"]["first_seen"], ISO_Z)
        self.assertTrue(self.sarif.exists())

    def test_CLI_FINDINGS_AC01_secret_input_name_never_opened(self) -> None:
        # CLI-FINDINGS-AC01 (security recheck round 2): `--input` refuses a name on
        # the secret denylist, as `audit --input` does.
        path = self.root / ".env"
        path.write_text("TOKEN=x\n", encoding="utf-8")
        argv = ["findings", "add", SPEC, "--lens", "security", "--input", str(path)]
        code, payload = json_out([*argv, "--root", str(self.root)])
        self.assertNotEqual(code, 0, payload)
        self.assertIn("secret denylist", payload["error"])

    def test_CLI_FINDINGS_AC01_file_and_line_must_exist(self) -> None:
        # CLI-FINDINGS-AC01 (owner plan C.3, recheck round 2): a finding names a
        # real file and a line inside it; nothing is written otherwise.
        for item, field in (
            (finding(file="src/invented.py", line=3), "file"),
            (finding(file="src/db.py", line=61), "line"),
            (finding(file="../outside.py", line=1), "file"),
        ):
            with self.subTest(item=item["file"]):
                code, payload = self.add("security", [item])
                self.assertEqual(code, 1, payload)
                self.assertIn(field, [e["field"] for e in payload["errors"]], payload)
                self.assertFalse(self.sarif.exists())
        code, payload = self.add("security", [finding(file="src/db.py", line=60)])
        self.assertEqual(code, 0, payload)

    def test_CLI_FINDINGS_AC01_deleted_file_known_to_git_is_allowed(self) -> None:
        # CLI-FINDINGS-AC01: a file the change deletes still has history in git.
        import os
        from unittest import mock

        from tests.git_support import git, git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(self.root, "init", "-q")
            (self.root / "src/old.py").write_text("o = 1\n", encoding="utf-8")
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", "base")
            (self.root / "src/old.py").unlink()
            code, payload = self.add("security", [finding(file="src/old.py", line=1)])
        self.assertEqual(code, 0, payload)

    def test_CLI_FINDINGS_AC01_folder_or_other_branch_file_refused(self) -> None:
        # CLI-FINDINGS-AC01 (recheck round 3): a folder is not a file, and a file
        # that exists only on another branch is not part of this change.
        import os
        from unittest import mock

        from tests.git_support import git, git_env

        code, payload = self.add("security", [finding(file="src", line=1)])
        self.assertEqual(code, 1, payload)
        self.assertIn("file", [e["field"] for e in payload["errors"]])
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(self.root, "init", "-q", "-b", "main")
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", "base")
            git(self.root, "switch", "-q", "-c", "other")
            (self.root / "src/elsewhere.py").write_text("e = 1\n", encoding="utf-8")
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", "other")
            git(self.root, "switch", "-q", "main")
            code, payload = self.add("security", [finding(file="src/elsewhere.py", line=1)])
        self.assertEqual(code, 1, payload)

    def test_CLI_FINDINGS_AC01_bare_list_input(self) -> None:
        code, payload = self.add("security", [finding(ac=AC1)])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["added"], ["F1"])
        self.assertEqual(self.by_id(payload)["F1"]["ac"], AC1)

    def test_CLI_FINDINGS_AC01_invalid_field_named_nothing_written(self) -> None:
        cases: dict[str, dict[str, Any]] = {
            "severity": finding(severity="high"),
            "file": finding(file=..., line=...),
            "line": finding(line=0),
            "verified": finding(verified=True),
            "surprise": finding(surprise="x"),
            "lens": finding(lens="correctness"),
            "ac": finding(ac=f"{SPEC}-AC99"),
            "summary": finding(summary=""),
            "evidence": finding(evidence=...),
            "slug": finding(slug="Not A Slug"),
        }
        for field, bad in cases.items():
            with self.subTest(field=field):
                code, payload = self.add("security", [finding(slug="fine"), bad])
                self.assertEqual(code, 1, payload)
                self.assertEqual(check(payload, load_schema("findings-1")), [], payload)
                self.assertIn(
                    (1, field), [(e["index"], e["field"]) for e in payload["errors"]], payload
                )
                self.assertFalse(self.sarif.exists())

    def test_CLI_FINDINGS_AC01_invalid_field_keeps_existing_file(self) -> None:
        code, _ = self.add("security", [finding()])
        self.assertEqual(code, 0)
        before = self.sarif.read_bytes()
        code, payload = self.add("security", [finding(severity="critical")])
        self.assertEqual(code, 1, payload)
        self.assertEqual(self.sarif.read_bytes(), before)

    def test_CLI_FINDINGS_AC01_input_not_json_exit_1(self) -> None:
        path = self.root / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        code, payload = json_out(
            [
                "findings",
                "add",
                SPEC,
                "--lens",
                "security",
                "--input",
                str(path),
                "--root",
                str(self.root),
            ]
        )
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertFalse(self.sarif.exists())

    def test_CLI_FINDINGS_AC01_ac_only_finding_allowed(self) -> None:
        from specone.findings import check_findings

        items = [finding(file=None, line=None, ac=AC2)]
        normalized, errors = check_findings(items, lens="security", ac_ids=[AC1, AC2])
        self.assertEqual(errors, [])
        self.assertEqual(len(normalized), 1)
        self.assertIsNone(normalized[0]["file"])
        self.assertIsNone(normalized[0]["line"])
        self.assertEqual(normalized[0]["ac"], AC2)

        _normalized, errors = check_findings(
            [finding(file=None, line=None)], lens="security", ac_ids=[AC1, AC2]
        )
        self.assertIn("file", [e.field for e in errors])

        code, payload = self.add("security", [finding(file=..., line=..., ac=AC2)])
        self.assertEqual(code, 0, payload)
        self.assertIsNone(self.by_id(payload)["F1"]["file"])

    def test_CLI_FINDINGS_AC01_optional_cwe_and_fix(self) -> None:
        from specone.findings import check_findings

        _ok, errors = check_findings(
            [finding(cwe="CWE-89", fix="Use parameters.")], lens="security", ac_ids=None
        )
        self.assertEqual(errors, [])
        _ok, errors = check_findings([finding(cwe="89")], lens="security", ac_ids=None)
        self.assertIn("cwe", [e.field for e in errors])

    def test_CLI_FINDINGS_AC01_unreported_open_finding_marked_fixed(self) -> None:
        code, payload = self.add(
            "security", [finding(), finding(slug="weak-hash", severity="major")]
        )
        self.assertEqual(code, 0, payload)
        code, payload = self.add(
            "correctness", [finding(lens="correctness", slug="long-function", severity="major")]
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["added"], ["F3"])

        # F1 closes only after its file changed (FINDINGS-CLOSE-AC02).
        (self.root / "src/db.py").write_text("x = 2\n" * 60, encoding="utf-8")
        code, payload = self.add("security", [finding(slug="weak-hash", severity="major")])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["added"], [])
        self.assertEqual(payload["fixed"], ["F1"])
        stored = self.by_id(payload)
        self.assertEqual(stored["F1"]["status"], "fixed")
        self.assertRegex(stored["F1"]["fixed_at"], ISO_Z)
        self.assertEqual(stored["F2"]["status"], "open")
        self.assertEqual(stored["F3"]["status"], "open")
        self.assertEqual(payload["open_blockers"], [])

        code, payload = self.add(
            "security", [finding(), finding(slug="weak-hash", severity="major")]
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["added"], [])
        stored = self.by_id(payload)
        self.assertEqual(stored["F1"]["status"], "open")
        self.assertIsNone(stored["F1"]["fixed_at"])
        self.assertEqual(payload["open_blockers"], ["F1"])


class GenericSecrets(FindingsCase):
    """CLI-FINDINGS-AC04: generic secret assignments are masked."""

    def test_CLI_FINDINGS_AC04_quoted_values_masked_names_kept(self) -> None:
        value = "s3cr3tVALUE99"
        summary = f'API_KEY = "{value}" is in config'
        evidence = f'db_password: \'{value}\' and AUTH_TOKEN="{value}" and name = "{value}"'
        code, payload = self.add(
            "security", [finding(summary=summary, evidence=evidence, severity="minor")]
        )
        self.assertEqual(code, 0, payload)
        stored = payload["findings"][0]
        self.assertEqual(stored["summary"], 'API_KEY = "***" is in config')
        self.assertIn("db_password: '***'", stored["evidence"])
        self.assertIn('AUTH_TOKEN="***"', stored["evidence"])
        self.assertIn(f'name = "{value}"', stored["evidence"])
        self.assertNotIn(
            value, self.sarif.read_text(encoding="utf-8").replace(f'name = \\"{value}', "")
        )

    def test_CLI_FINDINGS_AC04_short_values_left_alone(self) -> None:
        from specone.secrets import mask_secret_values

        self.assertEqual(mask_secret_values('API_KEY = "short"'), 'API_KEY = "short"')
        self.assertEqual(mask_secret_values("Secret_Key='abcdefgh'"), "Secret_Key='***'")
        self.assertEqual(mask_secret_values('color = "abcdefghij"'), 'color = "abcdefghij"')

    def test_CLI_FINDINGS_AC04_long_input_masks_in_linear_time(self) -> None:
        import time

        from specone.secrets import mask_secret_values

        for text in ("key-" * 25_000, "x" * 100_000 + "_token", "a.b-" * 25_000 + " = 1"):
            with self.subTest(start=text[:8]):
                started = time.monotonic()
                self.assertEqual(mask_secret_values(text), text)
                self.assertLess(time.monotonic() - started, 1.0)
        long_name = "my-" * 30 + "password"
        self.assertEqual(mask_secret_values(f'{long_name} = "abcdefghij"'), f'{long_name} = "***"')
        self.assertEqual(mask_secret_values("x.api_key:'abcdefghij'"), "x.api_key:'***'")


class UnquotedSecretsAC04Test(unittest.TestCase):
    """CLI-FINDINGS-AC04 (step-1-7 item 19): unquoted secret values are masked."""

    def test_CLI_FINDINGS_AC04_unquoted_values_masked(self) -> None:
        from specone.secrets import mask_secret_values

        cases = {
            "PASSWORD=hunter2hunter2": "PASSWORD=***",
            "password: s3cr3tVALUE99 in prod": "password: *** in prod",
            "db.Api_Key = abcdefghij\nnext": "db.Api_Key = ***\nnext",
            "AUTH_TOKEN=abcdefgh": "AUTH_TOKEN=***",
            "token: short1": "token: short1",
            "color=abcdefghijkl": "color=abcdefghijkl",
            'API_KEY = "s3cr3tVALUE99"': 'API_KEY = "***"',
            "PASSWORD=***": "PASSWORD=***",
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(mask_secret_values(text), want)

    def test_CLI_FINDINGS_AC04_unquoted_linear_time(self) -> None:
        import time

        from specone.secrets import mask_secret_values

        for text in ("key=" * 25_000, "token: " * 15_000, "secret=" + "x" * 100_000):
            with self.subTest(start=text[:8]):
                started = time.monotonic()
                mask_secret_values(text)
                self.assertLess(time.monotonic() - started, 1.0)


class SarifFile(FindingsCase):
    """CLI-FINDINGS-AC02: the SARIF file."""

    def test_CLI_FINDINGS_AC02_sarif_shape_and_levels(self) -> None:
        items = [
            finding(severity="blocker", slug="sql-injection"),
            finding(severity="major", slug="missing-check", line=3),
            finding(severity="minor", slug="weak-hash", line=9),
            finding(severity="nit", slug="naming", file=..., line=..., ac=AC1),
        ]
        code, payload = self.add("security", items)
        self.assertEqual(code, 0, payload)
        log = self.sarif_log()
        self.assertEqual(log["version"], "2.1.0")
        self.assertIn("sarif", log["$schema"])
        self.assertEqual(len(log["runs"]), 1)
        run = log["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "specone")
        results = run["results"]
        self.assertEqual(len(results), 4)
        expected = {
            "security/sql-injection": "error",
            "security/missing-check": "error",
            "security/weak-hash": "warning",
            "security/naming": "note",
        }
        self.assertEqual({r["ruleId"]: r["level"] for r in results}, expected)
        rules = sorted(rule["id"] for rule in run["tool"]["driver"]["rules"])
        self.assertEqual(rules, sorted(expected))
        by_rule = {r["ruleId"]: r for r in results}
        sql = by_rule["security/sql-injection"]
        self.assertEqual(sql["message"]["text"], "User input reaches the SQL query.")
        location = sql["locations"][0]["physicalLocation"]
        self.assertEqual(location["artifactLocation"]["uri"], "src/db.py")
        self.assertEqual(location["region"]["startLine"], 42)
        self.assertNotIn("locations", by_rule["security/naming"])
        self.assertNotIn("suppressions", sql)
        props = sql["properties"]
        for key in (
            "id",
            "lens",
            "severity",
            "slug",
            "file",
            "line",
            "ac",
            "summary",
            "evidence",
            "verified",
            "status",
            "first_seen",
        ):
            self.assertIn(key, props)
        self.assertEqual(
            (props["id"], props["lens"], props["severity"]), ("F1", "security", "blocker")
        )
        self.assertEqual(by_rule["security/naming"]["properties"]["ac"], AC1)

    def test_CLI_FINDINGS_AC02_levels_and_result_mapping(self) -> None:
        from specone.findings import LEVELS, sarif_log, sarif_result

        self.assertEqual(
            LEVELS, {"blocker": "error", "major": "error", "minor": "warning", "nit": "note"}
        )
        stored = {
            **finding(severity="minor", file=None, line=None, ac=AC1),
            "id": "F1",
            "cwe": None,
            "fix": None,
            "status": "open",
            "first_seen": "2026-12-01T10:00:00Z",
            "fixed_at": None,
            "waiver": None,
        }
        result = sarif_result(stored)
        self.assertEqual(result["ruleId"], "security/sql-injection")
        self.assertEqual(result["level"], "warning")
        self.assertNotIn("locations", result)
        self.assertEqual(result["properties"]["id"], "F1")
        log = sarif_log([stored])
        self.assertEqual(log["version"], "2.1.0")
        self.assertEqual(log["runs"][0]["tool"]["driver"]["name"], "specone")

    def test_CLI_FINDINGS_AC02_corrupt_sarif_exit_1_not_overwritten(self) -> None:
        self.sarif.write_text("{corrupt", encoding="utf-8")
        code, payload = self.add("security", [finding()])
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn("review.sarif", payload["error"])
        self.assertEqual(self.sarif.read_text(encoding="utf-8"), "{corrupt")
        # Deeply nested JSON is the same refusal, never a traceback.
        deep = "[" * 200_000 + "]" * 200_000
        self.sarif.write_text(deep, encoding="utf-8")
        code, payload = self.add("security", [finding()])
        self.assertEqual(code, 1, payload)
        self.assertIn("review.sarif", payload["error"])
        self.assertEqual(self.sarif.read_text(encoding="utf-8"), deep)

    def test_CLI_FINDINGS_AC01_fix_and_waiver_masked(self) -> None:
        # CLI-FINDINGS-AC01 (D0019): secret values in `fix` and in the waiver are masked.
        token = "ghp_" + "D" * 36
        code, _ = self.add("security", [finding(fix=f"rotate {token}", severity="minor")])
        self.assertEqual(code, 0)
        code, payload = self.waive("F1", "--by", "Dev", "--reason", f"old {token}")
        self.assertEqual(code, 0, payload)
        self.assertNotIn(token, self.sarif.read_text(encoding="utf-8"))


class BlockerGuard(FindingsCase):
    """CLI-FINDINGS-AC03: open blockers stop the spec until fixed or waived."""

    def test_CLI_FINDINGS_AC03_open_blocker_refuses_verifying(self) -> None:
        code, _ = self.add("security", [finding(), finding(slug="xss", severity="blocker")])
        self.assertEqual(code, 0)
        state_path = write_state(self.root, SPEC, state="reviewing")
        before = state_path.read_bytes()
        code, payload = self.move("verifying")
        self.assertEqual(code, 1, payload)
        refusal = [r for r in payload["refusals"] if r["code"] == "open_blockers"]
        self.assertEqual(len(refusal), 1, payload)
        self.assertIn("F1", refusal[0]["message"])
        self.assertIn("F2", refusal[0]["message"])
        self.assertFalse(refusal[0]["forceable"])
        self.assertEqual(state_path.read_bytes(), before)

        code, payload = self.move("verifying", "--force", "--note", "ship it")
        self.assertEqual(code, 1, payload)
        self.assertEqual(state_path.read_bytes(), before)

        write_state(self.root, SPEC, state="implementing", lane="quick", runs=green_runs(0))
        code, payload = self.move("verifying")
        self.assertEqual(code, 1, payload)
        self.assertIn("open_blockers", [r["code"] for r in payload["refusals"]])
        self.assertEqual(read_state(self.root, SPEC)["state"], "implementing")

    def test_CLI_FINDINGS_AC03_open_major_refuses_done(self) -> None:
        # CLI-FINDINGS-AC03 (owner plan C.5 and C.6, recheck round 3): an open
        # major finding refuses done (forceable); waiving it clears it,
        # and it never refuses verifying.
        code, _ = self.add("security", [finding(severity="major", slug="duplicate-helper")])
        self.assertEqual(code, 0)
        write_state(self.root, SPEC, state="verifying")
        code, payload = self.move("done")
        refusal = [r for r in payload["refusals"] if r["code"] == "open_majors"]
        self.assertEqual(len(refusal), 1, payload)
        self.assertTrue(refusal[0]["forceable"])
        self.assertIn("F1", refusal[0]["message"])
        write_state(self.root, SPEC, state="reviewing")
        code, payload = self.move("verifying")
        self.assertNotIn("open_majors", [r["code"] for r in payload["refusals"]])
        # CLI-FINDINGS-AC03 (amended by WAIVE-ONE): `findings accept` was removed.
        code, payload = self.waive(
            "F1", "--type", "accepted-risk", "--by", "anna", "--reason", "ok"
        )
        self.assertEqual(code, 0, payload)
        write_state(self.root, SPEC, state="verifying")
        code, payload = self.move("done")
        self.assertNotIn("open_majors", [r["code"] for r in payload["refusals"]])

    def test_CLI_FINDINGS_AC03_missing_sarif_after_review_refuses(self) -> None:
        # CLI-FINDINGS-AC03 (item 32): a recorded review whose review.sarif is gone
        # refuses the blocker-guarded moves; backward moves still pass.
        code, _ = self.add("security", [finding(severity="minor")])
        self.assertEqual(code, 0)
        recorded = read_state(self.root, SPEC)["last_review"]
        self.assertEqual(sorted(recorded), ["at", "commit"])
        self.sarif.unlink()
        cases = (
            ("reviewing", "verifying", "full"),
            ("implementing", "verifying", "quick"),
            ("verifying", "done", "full"),
        )
        for frm, to, lane in cases:
            with self.subTest(to=to, frm=frm):
                write_state(
                    self.root,
                    SPEC,
                    state=frm,
                    lane=lane,
                    runs=green_runs(0),
                    last_review=recorded,
                )
                code, payload = self.move(to)
                self.assertEqual(code, 1, payload)
                found = [r for r in payload["refusals"] if r["code"] == "review_missing"]
                self.assertEqual(len(found), 1, payload)
                self.assertEqual(
                    found[0]["message"], "review.sarif is missing; run the review again"
                )
                self.assertFalse(found[0]["forceable"])
        write_state(self.root, SPEC, state="reviewing", last_review=recorded)
        code, payload = self.move("implementing")
        self.assertEqual(code, 0, payload)

    def test_CLI_FINDINGS_AC03_open_blocker_refuses_done(self) -> None:
        # CLI-FINDINGS-AC03 with CLI-WORKFLOW-AC03 (step-1-4 item 14): no done with a blocker.
        code, _ = self.add("security", [finding()])
        self.assertEqual(code, 0)
        path = write_state(self.root, SPEC, state="verifying")
        before = path.read_bytes()
        for extra in ([], ["--force", "--note", "ship it"]):
            code, payload = self.move("done", *extra)
            self.assertEqual(code, 1, payload)
            refusal = [r for r in payload["refusals"] if r["code"] == "open_blockers"]
            self.assertIn("F1", refusal[0]["message"])
            self.assertEqual(path.read_bytes(), before)

    def test_CLI_CONTEXT_AC02_next_reports_blockers_of_done_spec(self) -> None:
        # CLI-CONTEXT-AC02 (step-1-4 item 14): a done spec with an open blocker.
        code, _ = self.add("security", [finding()])
        self.assertEqual(code, 0)
        write_state(self.root, SPEC, state="done")
        code, payload = json_out(["next", SPEC, "--root", str(self.root)])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "fix blockers")
        code, payload = json_out(["next", "--root", str(self.root)])
        self.assertEqual(payload["action"], "fix blockers")

    def test_CLI_FINDINGS_AC01_secret_values_are_masked(self) -> None:
        # CLI-FINDINGS-AC01 (step-1-4 item 16): secret values become *** before writing.
        key = "-----BEGIN RSA PRIVATE KEY-----\nMIIEabc\n-----END RSA PRIVATE KEY-----"
        aws = "AKIA" + "ABCDEFGHIJKLMNOP"
        ghp = "ghp_" + "a" * 36
        code, payload = self.add(
            "security",
            [finding(summary=f"Key {aws} is committed.", evidence=f"{key} and token {ghp}")],
        )
        self.assertEqual(code, 0, payload)
        stored = payload["findings"][0]
        self.assertEqual(stored["summary"], "Key *** is committed.")
        self.assertEqual(stored["evidence"], "*** and token ***")
        text = self.sarif.read_text(encoding="utf-8")
        for secret in (aws, ghp, "MIIEabc"):
            self.assertNotIn(secret, text)

    def test_CLI_FINDINGS_AC03_non_blockers_do_not_refuse(self) -> None:
        code, _ = self.add("security", [finding(severity="major")])
        self.assertEqual(code, 0)
        write_state(self.root, SPEC, state="reviewing")
        code, payload = self.move("verifying")
        self.assertEqual(code, 0, payload)

    def test_CLI_FINDINGS_AC03_waiver_records_and_unblocks(self) -> None:
        code, _ = self.add("security", [finding()])
        self.assertEqual(code, 0)
        write_state(self.root, SPEC, state="reviewing")
        code, payload = self.waive("F1", "--by", "anna", "--reason", "accepted risk")
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("findings-1")), [], payload)
        stored = self.by_id(payload)["F1"]
        self.assertEqual(stored["status"], "waived")
        self.assertEqual(stored["waiver"]["by"], "anna")
        self.assertEqual(stored["waiver"]["reason"], "accepted risk")
        self.assertRegex(stored["waiver"]["at"], ISO_Z)
        self.assertEqual(payload["open_blockers"], [])

        result = self.sarif_log()["runs"][0]["results"][0]
        self.assertEqual(result["suppressions"][0]["justification"], "accepted risk")
        self.assertEqual(result["properties"]["waiver"]["by"], "anna")

        code, payload = self.move("verifying")
        self.assertEqual(code, 0, payload)
        self.assertEqual(read_state(self.root, SPEC)["state"], "verifying")

    def test_CLI_FINDINGS_AC03_waive_text_has_no_add_counts(self) -> None:
        # CLI-FINDINGS-AC03: a waiver adds and fixes nothing, so the text says neither.
        code, _ = self.add("security", [finding()])
        self.assertEqual(code, 0)
        code, out, _err = run_cli(
            [
                "findings",
                "waive",
                SPEC,
                "F1",
                "--type",
                "wont-fix",
                "--by",
                "anna",
                "--reason",
                "ok",
                "--root",
                str(self.root),
            ]
        )
        self.assertEqual(code, 0, out)
        self.assertIn("F1 waived (wont-fix) by anna", out)
        self.assertNotIn("added 0", out)
        self.assertNotIn("fixed 0", out)

    def test_CLI_FINDINGS_AC03_waived_finding_stays_waived_when_reported(self) -> None:
        self.add("security", [finding()])
        self.waive("F1", "--by", "anna", "--reason", "accepted risk")
        code, payload = self.add("security", [finding()])
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.by_id(payload)["F1"]["status"], "waived")
        self.assertEqual(payload["open_blockers"], [])

    def test_CLI_FINDINGS_AC03_waiver_kept_when_reported_with_another_ac(self) -> None:
        # The same lens, slug and file is the same finding: the waiver is kept.
        self.add("security", [finding()])
        self.waive("F1", "--by", "anna", "--reason", "accepted risk")
        code, payload = self.add("security", [finding(ac=AC1)])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["added"], [])
        self.assertEqual(self.by_id(payload)["F1"]["status"], "waived")
        self.assertEqual(payload["open_blockers"], [])

    def test_CLI_FINDINGS_AC03_second_waiver_refused(self) -> None:
        self.add("security", [finding()])
        self.waive("F1", "--by", "anna", "--reason", "accepted risk")
        before = self.sarif.read_bytes()
        code, payload = self.waive("F1", "--by", "bob", "--reason", "again")
        self.assertEqual(code, 1, payload)
        self.assertIn("already waived by anna", payload["error"])
        self.assertEqual(self.sarif.read_bytes(), before)

    def test_CLI_FINDINGS_AC01_lens_defaults_and_no_lock_next_to_spec(self) -> None:
        code, payload = self.add("security", [finding(lens=...)])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["findings"][0]["lens"], "security")
        self.assertEqual(list(self.sarif.parent.glob("*.lock")), [])

    def test_CLI_FINDINGS_AC03_waive_errors(self) -> None:
        self.add("security", [finding(), finding(slug="xss", severity="minor")])
        (self.root / "src/db.py").write_text("x = 2\n" * 60, encoding="utf-8")
        self.add("security", [finding()])  # F2 is now fixed (its file changed)
        before = self.sarif.read_bytes()
        for finding_id in ("F9", "F2"):
            with self.subTest(finding=finding_id):
                code, payload = self.waive(finding_id, "--by", "anna", "--reason", "r")
                self.assertEqual(code, 1, payload)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertIn(finding_id, payload["error"])
                self.assertEqual(self.sarif.read_bytes(), before)
        code, payload = self.waive("F1", "--by", "anna")
        self.assertEqual(code, 2, payload)
        code, payload = self.waive("F1", "--by", "", "--reason", "r")
        self.assertEqual(code, 2, payload)

    def test_CLI_FINDINGS_AC03_backward_moves_never_refused(self) -> None:
        code, _ = self.add("security", [finding()])
        self.assertEqual(code, 0)
        for target in ("implementing", "spec_review"):
            with self.subTest(target=target):
                write_state(self.root, SPEC, state="reviewing")
                code, payload = self.move(target, "--note", "fix blockers")
                self.assertEqual(code, 0, payload)
                self.assertEqual(read_state(self.root, SPEC)["state"], target)

    def test_CLI_FINDINGS_AC03_open_blockers_helper(self) -> None:
        from specone.findings import open_blockers
        from specone.state import find_spec

        self.add("security", [finding(), finding(slug="minor-one", severity="minor")])
        spec = find_spec(load_project(str(self.root)), SPEC)
        self.assertEqual(open_blockers(spec), ["F1"])


# --- CLI-FINDINGS-AC05: per-task review (owner plan 2026-12-02, C6) ---------


class TaskReviewAC05Test(FindingsCase):
    """CLI-FINDINGS-AC05: `findings scope --task` and `findings add --task`."""

    def commit(self, message: str, files: dict[str, str]) -> str:
        """Writes files and commits them.

        Args:
            message: The commit message.
            files: Root-relative paths and their text.

        Returns:
            The new commit.
        """
        from tests.git_support import git

        for rel, text in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(text, encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)
        return git(self.root, "rev-parse", "HEAD").strip()

    def history(self) -> list[str]:
        """Builds base, task 1.1 (two commits), task 1.2 and another spec's commit.

        Returns:
            The commits in order.
        """
        from tests.git_support import git

        git(self.root, "init", "-q", "-b", "main")
        base = self.commit("base", {"README.md": "x\n"})
        one = self.commit(
            f"test({SPEC}): failing tests for {AC1}\n\nTask: 1.1",
            {"tests/test_a.py": "def test_a(): ...\n"},
        )
        two = self.commit(f"feat({SPEC}): add a\n\nTask: 1.1", {"src/a.py": "a = 1\n"})
        three = self.commit(
            f"feat({SPEC}): add b\n\nTask: 1.2",
            {
                "src/b.py": "b = 1\n",
                "AGENTS.md": "y\n",
                f"specs/features/{SPEC.lower()}/review.sarif": '{"runs": [{"results": []}]}\n',
                "src/__pycache__/b.cpython-312.pyc": "x\n",
            },
        )
        four = self.commit("feat(OTHER): other\n\nTask: 1.1", {"src/other.py": "o = 1\n"})
        return [base, one, two, three, four]

    def scope(self, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings scope DEMO` with JSON output."""
        return json_out(["findings", "scope", SPEC, *args, "--root", str(self.root)])

    def test_CLI_FINDINGS_AC05_scope_of_one_task(self) -> None:
        import os
        from unittest import mock

        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            base, _one, two, three, four = self.history()
            code, payload = self.scope("--task", "1.1")
            self.assertEqual(code, 0, payload)
            self.assertEqual(check(payload, load_schema("findings-scope-1")), [], payload)
            self.assertEqual((payload["task"], payload["base"], payload["end"]), ("1.1", base, two))
            self.assertEqual(payload["head"], four)
            self.assertEqual(payload["changed_files"], ["src/a.py", "tests/test_a.py"])
            self.assertEqual(payload["diff_file"], f".specone/state/{SPEC}.task-1.1.review.diff")
            diff = (self.root / payload["diff_file"]).read_text(encoding="utf-8")
            self.assertIn("+a = 1", diff)
            self.assertNotIn("other", diff)
            self.assertFalse(payload["reuse"])
            code, payload = self.scope("--task", "1.2")
            self.assertEqual((payload["base"], payload["end"]), (two, three))
            # AGENTS.md is init's; review.sarif and Python caches never count (round 2 B3).
            self.assertEqual(payload["changed_files"], ["src/b.py"])
            diff = (self.root / payload["diff_file"]).read_text(encoding="utf-8")
            self.assertNotIn("__pycache__", diff)
            code, payload = self.scope()
            self.assertIsNone(payload["task"])
            self.assertEqual(payload["end"], payload["head"])
            code, payload = self.scope("--task", "9.9")
            self.assertEqual(code, 1, payload)
            self.assertIn("Task: 9.9", payload["error"])
            code, _out, _err = run_cli(
                [
                    "findings",
                    "scope",
                    SPEC,
                    "--task",
                    "1.1",
                    "--base",
                    base,
                    "--root",
                    str(self.root),
                ]
            )
            self.assertEqual(code, 2)

    def test_CLI_FINDINGS_AC05_diff_never_written_through_a_symlink(self) -> None:
        # CLI-FINDINGS-AC05 (security recheck round 1): a cloned repo may ship a
        # symlink at the diff path; the file it points to never changes.
        import os
        import tempfile
        from unittest import mock

        from tests.git_support import git_env

        outside = Path(self.enterContext(tempfile.TemporaryDirectory())) / "target.txt"
        outside.write_text("keep\n", encoding="utf-8")
        with mock.patch.dict(os.environ, git_env(), clear=True):
            self.history()
            state_dir = self.root / ".specone" / "state"
            state_dir.mkdir(parents=True, exist_ok=True)
            for name in (f"{SPEC}.task-1.1.review.diff", f"{SPEC}.review.diff"):
                (state_dir / name).symlink_to(outside)
            for args in (("--task", "1.1"), ("--base", "HEAD~4")):
                with self.subTest(args=args):
                    code, payload = self.scope(*args)
                    self.assertEqual(code, 0, payload)
                    self.assertFalse((self.root / payload["diff_file"]).is_symlink())
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep\n")

    def add_task(self, task: str, data: object) -> tuple[int, dict[str, Any]]:
        """Runs `specone findings add DEMO --lens task --task <task>`."""
        self.inputs += 1
        path = self.root / f"input{self.inputs}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        argv = ["findings", "add", SPEC, "--lens", "task", "--task", task, "--input", str(path)]
        return json_out([*argv, "--root", str(self.root)])

    def test_CLI_FINDINGS_AC05_task_with_a_newline_is_refused(self) -> None:
        # CLI-FINDINGS-AC05 (security recheck round 2): `--task` is the whole value.
        code, _out, _err = run_cli(
            ["findings", "scope", SPEC, "--task", "1.2\n", "--root", str(self.root)]
        )
        self.assertEqual(code, 2)

    def test_CLI_FINDINGS_AC05_task_findings_keep_last_review(self) -> None:
        item = finding(lens="task", severity="major", slug="duplicate-helper", file="src/app.py")
        code, payload = self.add_task("1.1", [item])
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("findings-1")), [], payload)
        self.assertEqual(payload["findings"][0]["task"], "1.1")
        _code, state = json_out(["state", "get", SPEC, "--root", str(self.root)])
        self.assertNotIn("last_review", state)
        sarif = json.loads(self.sarif.read_text(encoding="utf-8"))
        self.assertNotIn("last_review", sarif["runs"][0]["properties"])
        # Another task's review never closes it; the same task's review does.
        code, payload = self.add_task("1.2", [])
        self.assertEqual((code, payload["fixed"]), (0, []))
        (self.root / "src/app.py").write_text("x = 2\n" * 60, encoding="utf-8")
        code, payload = self.add_task("1.1", [])
        self.assertEqual(payload["fixed"], ["F1"])
        # The end review (no --task) records the last review as before.
        code, payload = self.add("security", [])
        self.assertEqual(code, 0, payload)
        self.assertIn("last_review", read_state(self.root, SPEC))

    def test_CLI_FINDINGS_AC05_task_reviews_recorded_and_guarded(self) -> None:
        # CLI-FINDINGS-AC05 (owner plan C.6, recheck round 3): in git, each task
        # review stores its commit in `last_review.task_reviews`; leaving
        # implementing is refused (forceable) while a finished code task but the
        # last has no task review, or a task-lens major is open.
        import os
        from unittest import mock

        from tests.git_support import git, git_env

        design = (
            f"# Design\n\n## Host plan\n\nNone.\n\n## Tasks\n\n"
            f"- [x] 1.1 Write failing tests (covers: {AC1}, {AC2})\n"
            f"- [x] 1.2 Add a (covers: {AC1}; new pattern: x)\n"
            f"- [x] 1.3 Add b (covers: {AC2}; new pattern: y)\n"
        )
        (self.root / spec_rel(SPEC, "design.md")).write_text(design, encoding="utf-8")
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(self.root, "init", "-q", "-b", "main")
            self.commit("base", {"README.md": "x\n"})
            # TASK-REVIEW-SINCE: only tasks with a task commit in this build count.
            self.commit(f"feat({SPEC}): a\n\nTask: 1.2", {"src/a.py": "a = 1\n"})
            head = self.commit(f"feat({SPEC}): b\n\nTask: 1.3", {"src/b.py": "b = 1\n"})
            history = [
                {
                    "from": f,
                    "to": t,
                    "at": "2026-12-01T09:00:00Z",
                    "by": "s",
                    "note": "",
                    "rework": False,
                    "forced": False,
                }
                for f, t in (
                    (None, "draft"),
                    ("draft", "spec_review"),
                    ("spec_review", "approved"),
                    ("approved", "planned"),
                    ("planned", "implementing"),
                )
            ]
            write_state(
                self.root,
                SPEC,
                state="implementing",
                history=history,
                runs=green_runs(len(history)),
            )
            code, payload = self.move("reviewing")
            refusal = [r for r in payload["refusals"] if r["code"] == "task_review_missing"]
            self.assertEqual(len(refusal), 1, payload)
            self.assertTrue(refusal[0]["forceable"])
            self.assertIn("1.2", refusal[0]["message"])
            self.assertNotIn("1.3", refusal[0]["message"])  # the last task: end review
            major = finding(lens="task", severity="major", slug="dup", file="src/app.py")
            code, payload = self.add_task("1.2", [major])
            self.assertEqual(code, 0, payload)
            last = self.sarif_log()["runs"][0]["properties"]["last_review"]
            self.assertEqual(last["task_reviews"], {"1.2": head})
            code, payload = self.move("reviewing")
            refusal = [r for r in payload["refusals"] if r["code"] == "task_review_missing"]
            self.assertIn("F1", refusal[0]["message"])
            (self.root / "src/app.py").write_text("x = 2\n" * 60, encoding="utf-8")
            self.add_task("1.2", [])
            code, payload = self.move("reviewing")
            self.assertEqual(code, 0, payload)

    def since_case(
        self,
        commits: list[tuple[str, str]],
        moves: list[tuple[str | None, str, str]],
    ) -> None:
        """A git project for TASK-REVIEW-SINCE: tasks 1.1 to 6.1, dated commits, history.

        Args:
            commits: (task, committer date) per task commit, oldest first.
            moves: (from, to, at) history entries; the spec ends in `implementing`.
        """
        from tests.git_support import git, git_env

        tasks = "".join(
            f"- [x] {n} Add part {n} (covers: {AC1}; new pattern: p{n})\n"
            for n in ("1.1", "2.1", "3.1", "4.1", "5.1", "6.1")
        )
        design = (
            f"# Design\n\n## Host plan\n\nNone.\n\n## Tasks\n\n"
            f"- [x] 0.1 Write failing tests (covers: {AC1}, {AC2})\n{tasks}"
        )
        (self.root / spec_rel(SPEC, "design.md")).write_text(design, encoding="utf-8")
        git(self.root, "init", "-q", "-b", "main")
        dated = [("base", "README.md", "2026-10-01T00:00:00Z")] + [
            (f"feat({SPEC}): {task}\n\nTask: {task}", f"src/t{index}.py", date)
            for index, (task, date) in enumerate(commits)
        ]
        for message, rel, date in dated:
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text("x\n", encoding="utf-8")
            env = git_env({"GIT_COMMITTER_DATE": date})
            git(self.root, "add", "-A", env=env)
            git(self.root, "commit", "-q", "-m", message, env=env)
        history = [
            {"from": f, "to": t, "at": at, "by": "s", "note": "", "rework": False, "forced": False}
            for f, t, at in moves
        ]
        write_state(
            self.root, SPEC, state="implementing", history=history, runs=green_runs(len(history))
        )

    def refused_tasks(self) -> str | None:
        """The `task_review_missing` message of a move to reviewing, or None."""
        _code, payload = self.move("reviewing")
        found = [r for r in payload["refusals"] if r["code"] == "task_review_missing"]
        return found[0]["message"] if found else None

    BUILD = (
        (None, "draft", "2026-09-01T00:00:00Z"),
        ("draft", "spec_review", "2026-09-01T00:00:00Z"),
        ("spec_review", "approved", "2026-09-01T00:00:00Z"),
        ("approved", "planned", "2026-09-01T00:00:00Z"),
        ("planned", "implementing", "2026-09-02T00:00:00Z"),
        ("implementing", "reviewing", "2026-10-15T00:00:00Z"),
        ("reviewing", "verifying", "2026-10-15T00:00:00Z"),
        ("verifying", "done", "2026-10-15T00:00:00Z"),
        ("done", "draft", "2026-12-01T00:00:00Z"),
        ("draft", "spec_review", "2026-12-01T00:00:00Z"),
        ("spec_review", "approved", "2026-12-01T00:00:00Z"),
        ("approved", "planned", "2026-12-01T00:00:00Z"),
        ("planned", "implementing", "2026-12-02T00:00:00Z"),
    )

    def test_TASK_REVIEW_SINCE_AC01_old_tasks_do_not_count(self) -> None:
        # TASK-REVIEW-SINCE-AC01: ticked old tasks with no task commit in this
        # build, alone or next to one new task 6.1, do not refuse the move.
        import os
        from unittest import mock

        from tests.git_support import git_env

        for commits in ([], [("6.1", "2026-12-03T00:00:00Z")]):
            with self.subTest(commits=commits), mock.patch.dict(os.environ, git_env(), clear=True):
                self.setUp()  # a fresh project per case
                self.since_case(commits, list(self.BUILD))
                self.assertIsNone(self.refused_tasks())

    def test_TASK_REVIEW_SINCE_AC01_old_build_commits_do_not_count(self) -> None:
        # TASK-REVIEW-SINCE-AC01: task commits of an older build do not count.
        import os
        from unittest import mock

        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            old = [(t, "2026-10-01T00:00:00Z") for t in ("1.1", "2.1", "3.1")]
            self.since_case([*old, ("6.1", "2026-12-03T00:00:00Z")], list(self.BUILD))
            self.assertIsNone(self.refused_tasks())

    def test_TASK_REVIEW_SINCE_AC02_this_build_needs_reviews(self) -> None:
        # TASK-REVIEW-SINCE-AC02: this build's tasks but the last need task reviews.
        import os
        from unittest import mock

        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            new = [(t, "2026-12-03T00:00:00Z") for t in ("4.1", "5.1", "6.1")]
            self.since_case([("1.1", "2026-10-01T00:00:00Z"), *new], list(self.BUILD))
            message = self.refused_tasks() or ""
            self.assertTrue(message)
            self.assertIn("4.1", message)
            self.assertIn("5.1", message)
            self.assertNotIn("6.1", message)
            self.assertNotIn("1.1", message)

    def test_TASK_REVIEW_SINCE_AC02_backdated_tip_and_bad_dates(self) -> None:
        # TASK-REVIEW-SINCE-AC02 (security review F1, F2): each commit is judged
        # by its own date, so a back-dated commit at the tip hides nothing; a
        # build start that is not a valid past time falls back to every task
        # commit on the branch.
        import os
        from unittest import mock

        from tests.git_support import git_env

        new = [(t, "2026-12-03T00:00:00Z") for t in ("4.1", "5.1")]
        with mock.patch.dict(os.environ, git_env(), clear=True):
            self.since_case([*new, ("6.1", "2026-01-01T00:00:00Z")], list(self.BUILD))
            message = self.refused_tasks() or ""
            self.assertIn("4.1", message)
        for bad in ("yesterday", "2999-01-01T00:00:00Z"):
            moves = [*self.BUILD[:-1], ("planned", "implementing", bad)]
            with self.subTest(at=bad), mock.patch.dict(os.environ, git_env(), clear=True):
                self.setUp()  # a fresh project per case
                self.since_case([(t, "2026-12-03T00:00:00Z") for t in ("1.1", "2.1")], moves)
                self.assertIn("1.1", self.refused_tasks() or "")

    def test_TASK_REVIEW_SINCE_AC02_old_build_major_still_blocks(self) -> None:
        # TASK-REVIEW-SINCE-AC02: an open task-review major recorded for an old
        # build's task still refuses the move.
        import os
        from unittest import mock

        from tests.git_support import git_env

        with mock.patch.dict(os.environ, git_env(), clear=True):
            new = [(t, "2026-12-03T00:00:00Z") for t in ("4.1", "5.1")]
            self.since_case(new, list(self.BUILD))
            major = finding(lens="task", severity="major", slug="old", file="src/app.py")
            self.assertEqual(self.add_task("1.1", [major])[0], 0)
            self.assertEqual(self.add_task("4.1", [])[0], 0)
            self.assertIn("F1", self.refused_tasks() or "")

    def test_TASK_REVIEW_SINCE_AC02_offset_build_start_read(self) -> None:
        # TASK-REVIEW-SINCE-AC02: a build start with a `+00:00` offset is read like
        # `Z` (state.parse_time), so an older build's commit is still left out.
        import os
        from unittest import mock

        from tests.git_support import git_env

        moves = [*self.BUILD[:-1], ("planned", "implementing", "2026-12-02T00:00:00+00:00")]
        with mock.patch.dict(os.environ, git_env(), clear=True):
            new = [(t, "2026-12-03T00:00:00Z") for t in ("4.1", "5.1")]
            self.since_case([("1.1", "2026-10-01T00:00:00Z"), *new], moves)
            message = self.refused_tasks() or ""
            self.assertIn("4.1", message)
            self.assertNotIn("1.1", message)

    def test_TASK_REVIEW_SINCE_AC03_blocked_return_keeps_the_build(self) -> None:
        # TASK-REVIEW-SINCE-AC03: implementing -> blocked -> implementing keeps the
        # build, so task 1.1 (committed before the block) still needs a review.
        import os
        from unittest import mock

        from tests.git_support import git_env

        moves = [
            *self.BUILD[:4],
            ("planned", "implementing", "2026-12-02T00:00:00Z"),
            ("implementing", "blocked", "2026-12-04T00:00:00Z"),
            ("blocked", "implementing", "2026-12-05T00:00:00Z"),
        ]
        with mock.patch.dict(os.environ, git_env(), clear=True):
            commits = [("1.1", "2026-12-03T00:00:00Z"), ("2.1", "2026-12-06T00:00:00Z")]
            self.since_case(commits, moves)
            message = self.refused_tasks() or ""
            self.assertTrue(message)
            self.assertIn("1.1", message)

    def test_CLI_FINDINGS_AC05_end_review_keeps_task_reviews(self) -> None:
        # CLI-FINDINGS-AC05 (SKILL-TICKET proof, 2026-12-06): recording an
        # end-review lens keeps `last_review.task_reviews`, so a spec sent back
        # to `implementing` by the review can leave it again without new task
        # reviews.
        import os
        from unittest import mock

        from tests.git_support import git, git_env

        design = (
            f"# Design\n\n## Host plan\n\nNone.\n\n## Tasks\n\n"
            f"- [x] 1.1 Write failing tests (covers: {AC1}, {AC2})\n"
            f"- [x] 1.2 Add a (covers: {AC1}; new pattern: x)\n"
            f"- [x] 1.3 Add b (covers: {AC2}; new pattern: y)\n"
        )
        (self.root / spec_rel(SPEC, "design.md")).write_text(design, encoding="utf-8")
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(self.root, "init", "-q", "-b", "main")
            head = self.commit("base", {"README.md": "x\n"})
            history = [
                {
                    "from": f,
                    "to": t,
                    "at": "2026-12-01T09:00:00Z",
                    "by": "s",
                    "note": "",
                    "rework": False,
                    "forced": False,
                }
                for f, t in (
                    (None, "draft"),
                    ("draft", "spec_review"),
                    ("spec_review", "approved"),
                    ("approved", "planned"),
                    ("planned", "implementing"),
                )
            ]
            write_state(
                self.root,
                SPEC,
                state="implementing",
                history=history,
                runs=green_runs(len(history)),
            )
            self.add_task("1.2", [])
            for lens in ("spec-compliance", "security"):
                code, payload = self.add(lens, [])
                self.assertEqual(code, 0, payload)
            last = self.sarif_log()["runs"][0]["properties"]["last_review"]
            self.assertEqual(last.get("task_reviews"), {"1.2": head})
            self.assertEqual(last["lenses"], {"spec-compliance": head, "security": head})
            code, payload = self.move("reviewing")
            self.assertEqual(code, 0, payload)


class DirtyEndReviewAC03Test(FindingsCase):
    """CLI-WORKFLOW-AC03 (D0051 A2): an end review made with uncommitted feature files."""

    def add_clean(self, lens: str) -> tuple[int, dict[str, Any]]:
        """Records an empty end review of one lens, with the input outside the project.

        Args:
            lens: The `--lens` value.

        Returns:
            The exit code and the payload.
        """
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        path = folder / "input.json"
        path.write_text("[]", encoding="utf-8")
        argv = ["findings", "add", SPEC, "--lens", lens, "--input", str(path)]
        return json_out([*argv, "--root", str(self.root)])

    def dirty_lenses(self) -> list[str]:
        """Returns `last_review.dirty_lenses` from `review.sarif`, sorted.

        Returns:
            The lenses; empty when the key is missing.
        """
        last = self.sarif_log()["runs"][0]["properties"]["last_review"]
        return sorted(last.get("dirty_lenses") or [])

    def done_refusal(self, code: str) -> dict[str, Any] | None:
        """Requests `verifying -> done` and returns one refusal.

        Args:
            code: The refusal code.

        Returns:
            The refusal, or None when the move was not refused for it.
        """
        _code, payload = self.move("done")
        found = [r for r in payload.get("refusals", []) if r["code"] == code]
        return found[0] if found else None

    def test_CLI_WORKFLOW_AC03_dirty_end_review_lens_does_not_count(self) -> None:
        # CLI-WORKFLOW-AC03 (D0051 A2): an end review added while a feature file
        # is uncommitted puts its lens in `last_review.dirty_lenses`, and
        # `done_review_missing` names it; a clean re-review clears it.
        import os
        from unittest import mock

        from tests.git_support import git, git_env

        history = [
            {
                "from": f,
                "to": t,
                "at": "2026-12-01T09:00:00Z",
                "by": "s",
                "note": "",
                "rework": False,
                "forced": False,
            }
            for f, t in (
                (None, "draft"),
                ("draft", "spec_review"),
                ("spec_review", "approved"),
                ("approved", "planned"),
                ("planned", "implementing"),
                ("implementing", "reviewing"),
                ("reviewing", "verifying"),
            )
        ]
        with mock.patch.dict(os.environ, git_env(), clear=True):
            git(self.root, "init", "-q", "-b", "main")
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", "base")
            write_state(self.root, SPEC, state="verifying", history=history)
            code, payload = self.add_clean("security")
            self.assertEqual(code, 0, payload)
            (self.root / "src/app.py").write_text("x = 2\n", encoding="utf-8")
            code, payload = self.add_clean("spec-compliance")
            self.assertEqual(code, 0, payload)
            self.assertEqual(self.dirty_lenses(), ["spec-compliance"])
            refusal = self.done_refusal("done_review_missing")
            self.assertIsNotNone(refusal, "done_review_missing expected")
            assert refusal is not None
            self.assertIn("spec-compliance", refusal["message"])
            code, payload = self.add_clean("security")
            self.assertEqual(code, 0, payload)
            self.assertEqual(self.dirty_lenses(), ["security", "spec-compliance"])
            git(self.root, "checkout", "-q", "--", "src/app.py")
            code, payload = self.add_clean("spec-compliance")
            self.assertEqual(code, 0, payload)
            self.assertEqual(self.dirty_lenses(), ["security"])
            code, payload = self.add_clean("security")
            self.assertEqual(code, 0, payload)
            self.assertEqual(self.dirty_lenses(), [])
            self.assertIsNone(self.done_refusal("done_review_missing"))


if __name__ == "__main__":
    unittest.main()
