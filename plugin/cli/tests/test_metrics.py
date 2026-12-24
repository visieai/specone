"""Tests for `specone metrics add` and `specone metrics record` (spec: CLI-METRICS).

`specone.metrics` is imported inside the tests, so a missing module fails only
the tests that need it. AC IDs of fixture specs are built from parts
(`flow_support.ac_ids`) so that tracing this repository does not count them
as mentions of real ACs.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import ac_ids, json_out, spec_md, spec_rel, write_state
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")


def entry(
    frm: str | None, to: str, at: str, *, rework: bool = False, forced: bool = False
) -> dict[str, Any]:
    """Builds one history entry.

    Args:
        frm: The state before (None for the entry `specone new` writes).
        to: The state after.
        at: The time of the move.
        rework: Whether the move went backward.
        forced: Whether the move was forced.

    Returns:
        A history entry as in the state file contract.
    """
    return {
        "from": frm,
        "to": to,
        "at": at,
        "by": "specone",
        "note": "",
        "rework": rework,
        "forced": forced,
    }


# draft 60 s, spec_review 30 s, draft 60 s (rework), spec_review 150 s; approved not counted.
HISTORY = [
    entry(None, "draft", "2026-12-01T10:00:00Z"),
    entry("draft", "spec_review", "2026-12-01T10:01:00Z"),
    entry("spec_review", "draft", "2026-12-01T10:01:30Z", rework=True),
    entry("draft", "spec_review", "2026-12-01T10:02:30Z"),
    entry("spec_review", "approved", "2026-12-01T10:05:00Z", forced=True),
]
SECONDS = {"draft": 120.0, "spec_review": 180.0}


def finding(number: int, lens: str, severity: str, status: str = "open") -> dict[str, Any]:
    """Builds one stored finding.

    Args:
        number: The finding number (ID `F<number>`).
        lens: The review lens.
        severity: blocker, major, minor or nit.
        status: open, fixed or waived.

    Returns:
        A stored finding as `specone findings add` writes it.
    """
    return {
        "id": f"F{number}",
        "lens": lens,
        "severity": severity,
        "slug": f"issue-{number}",
        "file": "src/app.py",
        "line": number,
        "ac": AC1,
        "summary": "Something is off",
        "evidence": "see the code",
        "verified": False,
        "cwe": None,
        "fix": None,
        "status": status,
        "first_seen": "2026-12-01T10:00:00Z",
        "fixed_at": None,
        "waiver": None,
    }


def sarif_text(findings: Sequence[dict[str, Any]]) -> str:
    """Builds a `review.sarif` with the shared SARIF writer.

    Args:
        findings: Stored findings.

    Returns:
        The SARIF text.
    """
    from specone.findings import sarif_log

    return json.dumps(sarif_log(list(findings), run_properties={"spec": SPEC}), indent=2)


class MetricsCase(unittest.TestCase):
    """Base class: a temporary project with the spec `DEMO` (two ACs)."""

    def project(self, *, acs: int = 2, extra: Mapping[str, str] | None = None) -> Path:
        """Writes a temporary project.

        Args:
            acs: The number of ACs of `DEMO`.
            extra: More files to write.

        Returns:
            The project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        files: dict[str, str | bytes] = {spec_rel(SPEC): spec_md(SPEC, acs=acs)}
        files.update(extra or {})
        return make_project(tmp, files)

    def metrics_file(self, root: Path, spec_id: str = SPEC) -> Path:
        """Returns the metrics file of a spec.

        Args:
            root: The project root.
            spec_id: The spec ID.

        Returns:
            `root/<specs>/<id-lower>/metrics.json` (D0045).
        """
        return root / spec_rel(spec_id, "metrics.json")

    def read(self, root: Path) -> dict[str, Any]:
        """Reads DEMO's metrics file.

        Args:
            root: The project root.

        Returns:
            The parsed JSON object.
        """
        data: dict[str, Any] = json.loads(self.metrics_file(root).read_text(encoding="utf-8"))
        return data

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone metrics ...` with `--root` and JSON output.

        Args:
            root: The project root.
            *args: Arguments after `metrics`.

        Returns:
            The exit code and the payload.
        """
        return json_out(["metrics", *args, "--root", str(root)])

    def assert_schema(self, payload: Mapping[str, Any]) -> None:
        """Checks a document against `metrics-1`.

        Args:
            payload: The metrics document or command output.
        """
        self.assertEqual(check(dict(payload), load_schema("metrics-1")), [], payload)


class AddAC01Test(MetricsCase):
    """CLI-METRICS-AC01: `specone metrics add`."""

    def test_CLI_METRICS_AC01_each_kind_appends_entry(self) -> None:
        # CLI-METRICS-AC01: question, spec_finding and tokens entries, file created.
        root = self.project()
        self.assertFalse(self.metrics_file(root).exists())
        calls = [
            (["--question", "Who can reset?"], "question", "Who can reset?", None),
            (["--spec-finding", "AC02 is vague"], "spec_finding", "AC02 is vague", None),
            (["--tokens", "5", "--step", "plan"], "tokens", 5, "plan"),
            (["--question", "Which email?", "--step", "spec"], "question", "Which email?", "spec"),
        ]
        for number, (args, kind, value, step) in enumerate(calls, start=1):
            with self.subTest(args=args):
                code, payload = self.cli(root, "add", SPEC, *args)
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload)
                self.assertEqual(payload["schema"], "specone.metrics/1")
                saved = self.read(root)
                self.assert_schema(saved)
                self.assertNotIn("ok", saved)
                self.assertEqual(saved["schema"], "specone.metrics/1")
                self.assertEqual(saved["schema_version"], 1)
                self.assertEqual(saved["id"], SPEC)
                self.assertEqual(len(saved["entries"]), number)
                added = saved["entries"][-1]
                # METRICS-BASELINE-AC01: tokens entries also carry `agents`
                # (null without --agents); other kinds keep exactly four keys.
                if kind == "tokens":
                    self.assertEqual(set(added), {"kind", "value", "step", "at", "agents"})
                    self.assertIsNone(added["agents"])
                else:
                    self.assertEqual(set(added), {"kind", "value", "step", "at"})
                self.assertEqual(added["kind"], kind)
                self.assertEqual(added["value"], value)
                self.assertIs(type(added["value"]), type(value))
                self.assertEqual(added["step"], step)
                self.assertRegex(added["at"], ISO_Z)
                self.assertEqual(payload["entries"], saved["entries"])
        self.assertIsNone(self.read(root)["summary"])

    def test_CLI_METRICS_AC01_tokens_zero_is_allowed(self) -> None:
        # CLI-METRICS-AC01: --tokens accepts 0.
        root = self.project()
        code, payload = self.cli(root, "add", SPEC, "--tokens", "0")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.read(root)["entries"][0]["value"], 0)

    def test_CLI_METRICS_AC01_bad_flags_are_usage_errors(self) -> None:
        # CLI-METRICS-AC01: none, two of the flags, or bad --tokens -> exit 2, nothing written.
        root = self.project()
        bad = [
            [],
            ["--step", "plan"],
            ["--question", "q", "--spec-finding", "f"],
            ["--question", "q", "--tokens", "3"],
            ["--spec-finding", "f", "--tokens", "3"],
            ["--tokens", "-1"],
            ["--tokens", "1.5"],
            ["--tokens", "abc"],
            ["--tokens", ""],
            ["--question", ""],
            # CLI-METRICS-AC01 (amended by FINISH-TOUCHES): above 10^15 is a usage error.
            ["--tokens", str(10**15 + 1)],
            ["--tokens", "5", "--agents", str(10**15 + 1)],
        ]
        for args in bad:
            with self.subTest(args=args):
                code, out, err = run_cli(["metrics", "add", SPEC, *args, "--root", str(root)])
                self.assertEqual(code, 2, out + err)
                self.assertNotIn("invalid choice", out + err)  # the command itself exists
                self.assertFalse(self.metrics_file(root).exists())

    def test_CLI_METRICS_AC01_unknown_id_writes_nothing(self) -> None:
        # CLI-METRICS-AC01: an unknown ID exits 1 and no metrics file is written.
        root = self.project()
        code, payload = self.cli(root, "add", "NOPE", "--question", "q")
        self.assertEqual(code, 1, payload)
        self.assertFalse(payload["ok"])
        self.assertIn("NOPE", payload["error"])
        metrics_dir = root / ".specone" / "metrics"
        self.assertFalse(self.metrics_file(root, "NOPE").exists())
        self.assertFalse(metrics_dir.exists() and any(metrics_dir.iterdir()))

    def test_CLI_METRICS_AC01_corrupt_file_is_not_overwritten(self) -> None:
        # CLI-METRICS-AC01: a broken metrics file exits 1 naming it and stays unchanged.
        root = self.project()
        path = self.metrics_file(root)
        path.write_text("{not json", encoding="utf-8")
        code, payload = self.cli(root, "add", SPEC, "--question", "q")
        self.assertEqual(code, 1, payload)
        self.assertIn(spec_rel(SPEC, "metrics.json"), payload["error"])
        self.assertEqual(path.read_text(encoding="utf-8"), "{not json")


class RecordAC02Test(MetricsCase):
    """CLI-METRICS-AC02: `specone metrics record`."""

    def full_project(self) -> Path:
        """Writes a project with entries, history, review.sarif and one tested AC of two.

        Returns:
            The project root.
        """
        sarif = sarif_text(
            [
                finding(1, "security", "blocker"),
                finding(2, "security", "major"),
                finding(3, "quality", "minor"),
            ]
        )
        root = self.project(
            extra={spec_rel(SPEC, "review.sarif"): sarif, "tests/test_demo.py": f"# covers {AC1}\n"}
        )
        write_state(root, SPEC, state="approved", history=HISTORY)
        for args in (
            ["--question", "q1"],
            ["--question", "q2"],
            ["--spec-finding", "f1"],
            ["--tokens", "100", "--step", "spec"],
            ["--tokens", "250"],
        ):
            code, payload = self.cli(root, "add", SPEC, *args)
            self.assertEqual(code, 0, payload)
        return root

    def test_CLI_METRICS_AC02_summary_values_and_schema(self) -> None:
        # CLI-METRICS-AC02: every summary value, computed from recorded data only.
        root = self.full_project()
        code, payload = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload)
        saved = self.read(root)
        self.assert_schema(saved)
        self.assertEqual(payload["summary"], saved["summary"])
        summary = saved["summary"]
        self.assertRegex(summary["recorded_at"], ISO_Z)
        self.assertEqual(summary["questions"], 2)
        self.assertEqual(summary["spec_findings"], 1)
        self.assertEqual(summary["tokens"], 350)
        self.assertEqual(
            summary["findings"]["by_severity"], {"blocker": 1, "major": 1, "minor": 1, "nit": 0}
        )
        self.assertEqual(summary["findings"]["by_lens"], {"security": 2, "quality": 1})
        self.assertEqual(summary["rework_loops"], 1)
        self.assertEqual(summary["forced_moves"], 1)
        self.assertEqual(summary["seconds_per_state"], SECONDS)
        self.assertEqual(summary["acs"], 2)
        self.assertEqual(summary["tested_acs"], 1)
        self.assertEqual(summary["ac_coverage"], 0.5)
        self.assertEqual(len(saved["entries"]), 5)

    def test_CLI_METRICS_AC02_no_sarif_zero_findings_null_tokens(self) -> None:
        # CLI-METRICS-AC02: no review.sarif -> zero findings; no tokens entries -> null.
        root = self.project()
        write_state(root, SPEC, history=HISTORY[:1])
        code, payload = self.cli(root, "add", SPEC, "--question", "q")
        self.assertEqual(code, 0, payload)
        code, payload = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload)
        summary = self.read(root)["summary"]
        self.assertIsNone(summary["tokens"])
        self.assertEqual(
            summary["findings"]["by_severity"], {"blocker": 0, "major": 0, "minor": 0, "nit": 0}
        )
        self.assertEqual(summary["findings"]["by_lens"], {})
        self.assertEqual(summary["questions"], 1)
        self.assertEqual(summary["spec_findings"], 0)
        self.assertEqual(summary["rework_loops"], 0)
        self.assertEqual(summary["forced_moves"], 0)
        self.assertEqual(summary["seconds_per_state"], {})
        self.assertEqual((summary["acs"], summary["tested_acs"]), (2, 0))
        self.assertEqual(summary["ac_coverage"], 0.0)

    def test_CLI_METRICS_AC02_record_without_entries_creates_file(self) -> None:
        # CLI-METRICS-AC02: record with no metrics file yet writes entries [] and a summary.
        root = self.project()
        code, payload = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, payload)
        saved = self.read(root)
        self.assert_schema(saved)
        self.assertEqual(saved["entries"], [])
        self.assertEqual((saved["summary"]["questions"], saved["summary"]["tokens"]), (0, None))

    def test_CLI_METRICS_AC02_record_twice_keeps_entries(self) -> None:
        # CLI-METRICS-AC02: record again replaces the summary and never adds entries twice.
        root = self.full_project()
        code, first = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, first)
        entries = self.read(root)["entries"]
        code, payload = self.cli(root, "add", SPEC, "--question", "q3")
        self.assertEqual(code, 0, payload)
        code, second = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, second)
        saved = self.read(root)
        self.assertEqual(saved["entries"][:-1], entries)
        self.assertEqual(len(saved["entries"]), len(entries) + 1)
        self.assertEqual(saved["summary"]["questions"], 3)
        self.assertNotIn("summaries", saved)

    def test_CLI_METRICS_AC02_repeated_record_after_commit_leaves_file(self) -> None:
        # CLI-METRICS-AC02 + Constraints (step-1-7 item 7): with nothing new since
        # the last run, `record` leaves the file byte for byte unchanged.
        from tests.git_support import commit_all, git

        root = self.full_project()
        git(root, "init", "-q", "-b", "main")
        code, first = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, first)
        commit_all(root, "record")
        before = self.metrics_file(root).read_bytes()
        later = "2099-01-01T00:00:00Z"  # a later run, so only recorded_at would differ
        with mock.patch("specone.metrics.now_iso", return_value=later):
            code, second = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, second)
        self.assertEqual(self.metrics_file(root).read_bytes(), before)
        self.assertEqual(git(root, "status", "--porcelain").strip(), "")
        self.assertEqual(second["summary"], first["summary"])
        # Something new (an entry) changes the summary again.
        self.assertEqual(self.cli(root, "add", SPEC, "--question", "q9")[0], 0)
        code, third = self.cli(root, "record", SPEC)
        self.assertEqual(third["summary"]["questions"], first["summary"]["questions"] + 1)

    def test_CLI_METRICS_AC02_no_acs_gives_null_coverage(self) -> None:
        # CLI-METRICS-AC02: a spec with no ACs has ac_coverage null.
        root = self.project(acs=0)
        code, payload = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, payload)
        summary = self.read(root)["summary"]
        self.assertEqual((summary["acs"], summary["tested_acs"]), (0, 0))
        self.assertIsNone(summary["ac_coverage"])

    def test_CLI_METRICS_AC02_unknown_id_exits_1(self) -> None:
        # CLI-METRICS-AC02: record of an unknown ID exits 1 and writes nothing.
        root = self.project()
        code, payload = self.cli(root, "record", "NOPE")
        self.assertEqual(code, 1, payload)
        self.assertFalse(self.metrics_file(root, "NOPE").exists())

    def test_CLI_METRICS_AC02_seconds_per_state(self) -> None:
        # CLI-METRICS-AC02: seconds between recorded moves; the current state is not counted.
        from specone.metrics import seconds_per_state

        self.assertEqual(seconds_per_state(HISTORY), SECONDS)
        self.assertEqual(seconds_per_state(HISTORY[:1]), {})
        self.assertEqual(seconds_per_state([]), {})


if __name__ == "__main__":
    unittest.main()
