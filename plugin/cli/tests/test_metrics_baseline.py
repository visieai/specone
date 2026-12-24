"""Tests for METRICS-BASELINE: agent runs, more summary fields, `metrics summary`.

`specone.metrics` is imported inside the tests, so a missing function fails
only the tests that need it. AC IDs of fixture specs are built from parts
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
from typing import Any, ClassVar
from unittest import mock

from tests.flow_support import ac_ids, spec_md, spec_rel, write_state
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL_COPIES = (
    REPO / "plugin" / "skills" / "spec" / "SKILL.md",
    CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-spec" / "SKILL.md",
)
METRICS_CALL = "`specone metrics add <ID> --tokens <n> --step <step> --json`"

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
OLD_KEYS = {
    "recorded_at",
    "questions",
    "spec_findings",
    "tokens",
    "findings",
    "rework_loops",
    "forced_moves",
    "seconds_per_state",
    "acs",
    "tested_acs",
    "ac_coverage",
}


def move(
    frm: str | None, to: str, at: str, *, note: str = "", rework: bool = False
) -> dict[str, Any]:
    """Builds one history entry.

    Args:
        frm: The state before (None for the entry `specone new` writes).
        to: The state after.
        at: The time of the move.
        note: The move note.
        rework: Whether the move went backward.

    Returns:
        A history entry as in the state file contract.
    """
    return {
        "from": frm,
        "to": to,
        "at": at,
        "by": "specone",
        "note": note,
        "rework": rework,
        "forced": False,
    }


def at(clock: str) -> str:
    """Returns a time stamp on 2026-12-01 at `clock` (HH:MM) UTC."""
    return f"2026-12-01T{clock}:00Z"


# Approved twice; three verifying -> implementing moves, two with a
# `verify failed:` note (one before the re-approval). The last move into
# approved is 10:30, the last move 11:30: build time 3600 s.
HISTORY = [
    move(None, "draft", at("10:00")),
    move("draft", "spec_review", at("10:01")),
    move("spec_review", "approved", at("10:02")),
    move("approved", "implementing", at("10:05")),
    move("implementing", "verifying", at("10:10")),
    move("verifying", "implementing", at("10:12"), note="verify failed: tests red", rework=True),
    move("implementing", "spec_review", at("10:20"), rework=True),
    move("spec_review", "approved", at("10:30")),
    move("approved", "implementing", at("10:31")),
    move("implementing", "verifying", at("10:40")),
    move("verifying", "implementing", at("10:41"), note="verify failed: again", rework=True),
    move("implementing", "verifying", at("10:50")),
    move("verifying", "implementing", at("10:51"), note="the owner asked for more", rework=True),
    move("implementing", "verifying", at("11:00")),
    move("verifying", "done", at("11:30")),
]


def finding(number: int, lens: str, severity: str, status: str) -> dict[str, Any]:
    """Builds one stored finding.

    Args:
        number: The finding number (ID `F<number>`).
        lens: The review lens.
        severity: blocker, major, minor or nit.
        status: open, fixed, waived, or `accepted` as an older specone stored it
            (read as an accepted-risk waiver, WAIVE-ONE-AC04).

    Returns:
        A stored finding as `specone findings add` writes it.
    """
    legacy = status == "accepted"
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
        "fixed_at": "2026-12-01T10:30:00Z" if status == "fixed" else None,
        "waiver": {"by": "tester", "at": at("10:30"), "reason": "fine"}
        if status == "waived"
        else None,
        **({"acceptance": {"by": "tester", "at": at("10:30")}} if legacy else {}),
    }


FINDINGS = [
    finding(1, "security", "blocker", "open"),
    finding(2, "security", "major", "fixed"),
    finding(3, "quality", "minor", "waived"),
    finding(4, "quality", "nit", "waived"),
    finding(5, "tests", "major", "accepted"),
]


def sarif_text(findings: Sequence[dict[str, Any]]) -> str:
    """Builds a `review.sarif` with the shared SARIF writer.

    Args:
        findings: Stored findings.

    Returns:
        The SARIF text.
    """
    from specone.findings import sarif_log

    return json.dumps(sarif_log(list(findings), run_properties={"spec": SPEC}), indent=2)


def tokens(value: int, step: str | None, **extra: Any) -> dict[str, Any]:
    """Builds one stored tokens entry.

    Args:
        value: The token count.
        step: The step, or None.
        **extra: More fields, such as `agents`.

    Returns:
        The entry as stored in `metrics.json`.
    """
    return {"kind": "tokens", "value": value, "step": step, "at": at("09:00"), **extra}


def metrics_doc(
    spec_id: str, entries: Sequence[dict[str, Any]], summary: dict[str, Any] | None = None
) -> str:
    """Builds a `metrics.json` text.

    Args:
        spec_id: The spec ID.
        entries: The entries.
        summary: The summary, or None.

    Returns:
        The JSON text.
    """
    doc = {
        "schema": "specone.metrics/1",
        "schema_version": 1,
        "id": spec_id,
        "entries": list(entries),
        "summary": summary,
    }
    return json.dumps(doc, indent=2) + "\n"


class BaselineCase(unittest.TestCase):
    """Base class: temporary projects and CLI helpers."""

    def root(self, files: Mapping[str, str | bytes]) -> Path:
        """Writes a temporary project.

        Args:
            files: The files to write.

        Returns:
            The project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(tmp, files)

    def project(self, extra: Mapping[str, str] | None = None) -> Path:
        """Writes a project with the spec `DEMO` (two ACs).

        Args:
            extra: More files to write.

        Returns:
            The project root.
        """
        files: dict[str, str | bytes] = {spec_rel(SPEC): spec_md(SPEC, acs=2)}
        files.update(extra or {})
        return self.root(files)

    def metrics_file(self, root: Path, spec_id: str = SPEC) -> Path:
        """Returns the metrics file of a spec."""
        return root / spec_rel(spec_id, "metrics.json")

    def read(self, root: Path) -> dict[str, Any]:
        """Reads DEMO's metrics file."""
        data: dict[str, Any] = json.loads(self.metrics_file(root).read_text(encoding="utf-8"))
        return data

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any], str]:
        """Runs `specone metrics ...` with `--root` and `--json`.

        Args:
            root: The project root.
            *args: Arguments after `metrics`.

        Returns:
            The exit code, the parsed payload ({} when stdout is not JSON)
            and stdout plus stderr.
        """
        code, out, err = run_cli(["metrics", *args, "--root", str(root), "--json"])
        try:
            payload = json.loads(out)
        except json.JSONDecodeError:
            payload = {}
        return code, payload if isinstance(payload, dict) else {}, out + err

    def assert_option_exists(self, output: str, option: str) -> None:
        """Fails when argparse did not know an option or action."""
        self.assertNotIn("unrecognized arguments", output, f"{option} is not an option yet")
        self.assertNotIn("invalid choice", output, f"{option} is not an action yet")

    def record(self, root: Path) -> dict[str, Any]:
        """Runs `metrics record DEMO` and returns the stored summary."""
        code, payload, output = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, output)
        summary: dict[str, Any] = self.read(root)["summary"]
        self.assertEqual(payload["summary"], summary)
        return summary

    def assert_schema(self, document: Mapping[str, Any], name: str) -> None:
        """Checks a document against a JSON schema in docs/schemas."""
        self.assertEqual(check(dict(document), load_schema(name)), [], document)


class AgentsAC01Test(BaselineCase):
    """METRICS-BASELINE-AC01: `--agents` on `metrics add --tokens`."""

    def test_METRICS_BASELINE_AC01_tokens_entry_stores_agents(self) -> None:
        # METRICS-BASELINE-AC01: `--agents <k>` is stored on the tokens entry (0 allowed).
        root = self.project()
        for number, (args, agents) in enumerate(
            [
                (["--tokens", "120", "--step", "plan", "--agents", "3"], 3),
                (["--tokens", "5", "--agents", "0"], 0),
            ],
            start=1,
        ):
            with self.subTest(args=args):
                code, payload, output = self.cli(root, "add", SPEC, *args)
                self.assert_option_exists(output, "--agents")
                self.assertEqual(code, 0, output)
                saved = self.read(root)
                self.assertEqual(len(saved["entries"]), number)
                added = saved["entries"][-1]
                self.assertEqual(added["kind"], "tokens")
                self.assertIn("agents", added, "the tokens entry has no `agents`")
                self.assertEqual(added["agents"], agents)
                self.assertIs(type(added["agents"]), int)
                self.assertEqual(payload["entries"], saved["entries"])
                self.assert_schema(saved, "metrics-1")

    def test_METRICS_BASELINE_AC01_agents_null_without_flag(self) -> None:
        # METRICS-BASELINE-AC01: a tokens entry without `--agents` stores `agents: null`;
        # other entry kinds are written as before.
        root = self.project()
        code, _payload, output = self.cli(root, "add", SPEC, "--tokens", "40", "--step", "plan")
        self.assertEqual(code, 0, output)
        entry = self.read(root)["entries"][-1]
        self.assertIn("agents", entry, "a tokens entry without --agents must store agents: null")
        self.assertIsNone(entry["agents"])
        self.assertEqual(set(entry), {"kind", "value", "step", "at", "agents"})
        for args in (["--question", "Who?"], ["--spec-finding", "AC02 is vague"]):
            with self.subTest(args=args):
                code, _payload, output = self.cli(root, "add", SPEC, *args)
                self.assertEqual(code, 0, output)
                other = self.read(root)["entries"][-1]
                self.assertEqual(set(other), {"kind", "value", "step", "at"})
        self.assert_schema(self.read(root), "metrics-1")

    def test_METRICS_BASELINE_AC01_bad_agents_exit_2_nothing_written(self) -> None:
        # METRICS-BASELINE-AC01: `--agents` without `--tokens`, or not a whole
        # number of 0 or more, exits 2 and writes nothing.
        root = self.project()
        bad = [
            ["--agents", "2"],
            ["--question", "q", "--agents", "2"],
            ["--spec-finding", "f", "--agents", "2"],
            ["--tokens", "10", "--agents", "-1"],
            ["--tokens", "10", "--agents", "1.5"],
            ["--tokens", "10", "--agents", "abc"],
            ["--tokens", "10", "--agents", ""],
        ]
        for args in bad:
            with self.subTest(args=args):
                code, _payload, output = self.cli(root, "add", SPEC, *args)
                self.assert_option_exists(output, "--agents")
                self.assertEqual(code, 2, output)
                self.assertFalse(self.metrics_file(root).exists())

    def test_METRICS_BASELINE_AC01_unknown_id_writes_nothing(self) -> None:
        # METRICS-BASELINE-AC01: an unknown ID with valid `--agents` exits 1, writes nothing.
        root = self.project()
        code, payload, output = self.cli(root, "add", "NOPE", "--tokens", "5", "--agents", "1")
        self.assert_option_exists(output, "--agents")
        self.assertEqual(code, 1, output)
        self.assertIn("NOPE", payload.get("error", ""))
        self.assertFalse(self.metrics_file(root, "NOPE").exists())
        self.assertFalse(self.metrics_file(root).exists())

    def test_METRICS_BASELINE_AC01_skill_tokens_line_names_agents(self) -> None:
        # METRICS-BASELINE-AC01: in both spec skill copies the tokens line keeps the
        # command, names `--agents <k>` and says to leave it out when not shown.
        for path in SKILL_COPIES:
            with self.subTest(copy=str(path.relative_to(REPO))):
                item = " ".join(tokens_item(path).split())
                self.assertIn(METRICS_CALL.strip("`"), item)
                self.assertIn("--agents <k>", item, "the tokens line does not name --agents <k>")
                self.assertRegex(
                    item,
                    r"\b(leave|leaving|left)\b.{0,60}\bout\b|\bomit",
                    "the tokens line does not say to leave --agents out when not shown",
                )


def tokens_item(path: Path) -> str:
    """Returns the numbered list item of a skill that records tokens.

    Args:
        path: The skill file.

    Returns:
        The item's lines, from its number to the next item or blank line.

    Raises:
        AssertionError: When no item names `metrics add <ID> --tokens`.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    hit = next((i for i, line in enumerate(lines) if "metrics add <ID> --tokens" in line), None)
    if hit is None:
        raise AssertionError(f"{path}: no line records tokens")
    start = hit
    while start > 0 and not re.match(r"\s*\d+\. ", lines[start]):
        start -= 1
    end = start + 1
    while end < len(lines) and lines[end].strip() and not re.match(r"\s*\d+\. ", lines[end]):
        end += 1
    return "\n".join(lines[start:end])


class SummaryAC02Test(BaselineCase):
    """METRICS-BASELINE-AC02: new fields in the `metrics record` summary."""

    ENTRIES: ClassVar[list[dict[str, Any]]] = [
        tokens(100, "plan", agents=2),
        tokens(50, "plan", agents=1),
        tokens(200, "implement", agents=3),
        tokens(30, None, agents=0),
        {"kind": "question", "value": "Why?", "step": "verify", "at": at("10:45")},
    ]

    def full_project(self, *, lane: str = "quick") -> Path:
        """Writes DEMO with entries, the HISTORY above, findings and one tested AC.

        Args:
            lane: The lane in the state file.

        Returns:
            The project root.
        """
        root = self.project(
            {
                spec_rel(SPEC, "review.sarif"): sarif_text(FINDINGS),
                spec_rel(SPEC, "metrics.json"): metrics_doc(SPEC, self.ENTRIES),
                "tests/test_demo.py": f"# covers {AC1}\n",
            }
        )
        write_state(root, SPEC, state="done", lane=lane, history=HISTORY)
        return root

    def test_METRICS_BASELINE_AC02_new_fields(self) -> None:
        # METRICS-BASELINE-AC02: lane, tokens_by_step, agent_runs, build_seconds,
        # findings.by_status and lifetime verify_rounds_total.
        root = self.full_project()
        summary = self.record(root)
        self.assertEqual(summary.get("lane"), "quick")
        self.assertEqual(
            summary.get("tokens_by_step"), {"plan": 150, "implement": 200, "unknown": 30}
        )
        self.assertEqual(summary.get("agent_runs"), 6)
        self.assertEqual(summary.get("build_seconds"), 3600)
        self.assertEqual(
            summary["findings"].get("by_status"),
            # METRICS-BASELINE-AC02 (amended by WAIVE-ONE): the old accepted finding
            # counts as waived; waivers are also counted by reason type.
            {"open": 1, "fixed": 1, "waived": 3},
        )
        self.assertEqual(
            summary["findings"].get("waived_by_type"),
            # WAIVE-ONE-AC02 (amended): waivers stored without a type count as untyped.
            {"false-positive": 0, "accepted-risk": 1, "wont-fix": 0, "untyped": 2},
        )
        # Lifetime: one round before the re-approval, one after, even after a
        # verify question; the move with another note is not a round.
        self.assertEqual(summary.get("verify_rounds_total"), 2)
        self.assert_schema(self.read(root), "metrics-1")

    def test_METRICS_BASELINE_AC02_lane_full(self) -> None:
        # METRICS-BASELINE-AC02: `lane` is the state file's lane when record runs.
        root = self.full_project(lane="full")
        self.assertEqual(self.record(root).get("lane"), "full")

    def test_METRICS_BASELINE_AC02_existing_fields_unchanged(self) -> None:
        # METRICS-BASELINE-AC02: every existing field keeps its meaning and value.
        from specone.metrics import seconds_per_state

        root = self.full_project()
        summary = self.record(root)
        self.assertTrue(set(summary) >= OLD_KEYS, set(summary))
        self.assertEqual(summary["questions"], 1)
        self.assertEqual(summary["spec_findings"], 0)
        self.assertEqual(summary["tokens"], 380)
        self.assertEqual(
            summary["findings"]["by_severity"], {"blocker": 1, "major": 2, "minor": 1, "nit": 1}
        )
        self.assertEqual(summary["findings"]["by_lens"], {"security": 2, "quality": 2, "tests": 1})
        self.assertEqual(summary["rework_loops"], 4)
        self.assertEqual(summary["forced_moves"], 0)
        self.assertEqual(summary["seconds_per_state"], seconds_per_state(HISTORY))
        self.assertEqual(
            (summary["acs"], summary["tested_acs"], summary["ac_coverage"]), (2, 1, 0.5)
        )
        self.assertIn("by_status", summary["findings"])

    def test_METRICS_BASELINE_AC02_nulls_and_zeros(self) -> None:
        # METRICS-BASELINE-AC02: no tokens -> tokens_by_step and agent_runs null;
        # never approved -> build_seconds null; no findings -> by_status all 0.
        root = self.project()
        write_state(root, SPEC, history=[move(None, "draft", at("10:00"))])
        summary = self.record(root)
        for key in ("tokens_by_step", "agent_runs", "build_seconds"):
            with self.subTest(key=key):
                self.assertIn(key, summary)
                self.assertIsNone(summary[key])
        self.assertEqual(summary.get("lane"), "full")
        self.assertEqual(
            summary["findings"].get("by_status"),
            {"open": 0, "fixed": 0, "waived": 0},
        )
        self.assertEqual(
            summary["findings"].get("waived_by_type"),
            {"false-positive": 0, "accepted-risk": 0, "wont-fix": 0, "untyped": 0},
        )
        self.assertEqual(summary.get("verify_rounds_total"), 0)
        self.assert_schema(self.read(root), "metrics-1")

    def test_METRICS_BASELINE_AC02_agent_runs_null_when_any_entry_lacks_agents(self) -> None:
        # METRICS-BASELINE-AC02: agent_runs is null when any tokens entry has no
        # `agents` (an old entry without the key, or null); tokens without a step
        # count under `unknown`.
        for odd in (tokens(7, None), tokens(7, None, agents=None)):
            with self.subTest(entry=odd):
                root = self.project(
                    {
                        spec_rel(SPEC, "metrics.json"): metrics_doc(
                            SPEC, [tokens(3, "plan", agents=1), odd]
                        )
                    }
                )
                summary = self.record(root)
                self.assertIn("agent_runs", summary)
                self.assertIsNone(summary["agent_runs"])
                self.assertEqual(summary.get("tokens_by_step"), {"plan": 3, "unknown": 7})

    def test_METRICS_BASELINE_AC02_build_seconds_zero_when_approved_is_last(self) -> None:
        # METRICS-BASELINE-AC02: from the last move into approved to the last move.
        root = self.project()
        history = [
            move(None, "draft", at("10:00")),
            move("draft", "spec_review", at("10:01")),
            move("spec_review", "approved", at("10:05")),
        ]
        write_state(root, SPEC, state="approved", history=history)
        self.assertEqual(self.record(root).get("build_seconds"), 0)

    def test_METRICS_BASELINE_AC02_build_seconds_null_when_last_time_unparsable(self) -> None:
        # METRICS-BASELINE-AC02: build_seconds is null when the time of the last
        # history entry cannot be parsed.
        root = self.project()
        history = [
            move(None, "draft", at("10:00")),
            move("draft", "spec_review", at("10:01")),
            move("spec_review", "approved", at("10:05")),
            move("approved", "implementing", "not a time"),
        ]
        write_state(root, SPEC, state="implementing", history=history)
        summary = self.record(root)
        self.assertIn("build_seconds", summary)
        self.assertIsNone(summary["build_seconds"])

    def test_METRICS_BASELINE_AC02_second_run_byte_identical(self) -> None:
        # METRICS-BASELINE-AC02: an old summary without the new fields is rewritten
        # once; a second run with nothing new leaves the file byte for byte.
        root = self.full_project()
        old_summary = {
            "recorded_at": "2026-12-01T12:00:00Z",
            "questions": 1,
            "spec_findings": 0,
            "tokens": 380,
            "findings": {"by_severity": {}, "by_lens": {}},
            "rework_loops": 4,
            "forced_moves": 0,
            "seconds_per_state": {},
            "acs": 2,
            "tested_acs": 1,
            "ac_coverage": 0.5,
        }
        self.metrics_file(root).write_text(
            metrics_doc(SPEC, self.ENTRIES, old_summary), encoding="utf-8"
        )
        first = self.record(root)
        self.assertIn("verify_rounds_total", first, "the old summary was not rewritten")
        before = self.metrics_file(root).read_bytes()
        with mock.patch("specone.metrics.now_iso", return_value="2099-01-01T00:00:00Z"):
            code, _payload, output = self.cli(root, "record", SPEC)
        self.assertEqual(code, 0, output)
        self.assertEqual(self.metrics_file(root).read_bytes(), before)


def lane_stat(lane: Mapping[str, Any], name: str) -> Any:
    """Reads one statistic of a lane.

    `findings.by_status.waived` may be a literal key or a nested path.

    Args:
        lane: The lane object.
        name: The statistic name.

    Returns:
        The `{median, min, max}` object.

    Raises:
        AssertionError: When the lane has no such statistic.
    """
    if name in lane:
        return lane[name]
    node: Any = lane
    for part in name.split("."):
        if not isinstance(node, Mapping) or part not in node:
            raise AssertionError(f"lane has no {name}: {dict(lane)}")
        node = node[part]
    return node


STATS = (
    "tokens",
    "agent_runs",
    "build_seconds",
    "verify_rounds_total",
    "findings.by_status.waived",
)


def summary_of(
    *,
    tokens: int | None,
    agent_runs: int | None,
    build_seconds: float | None,
    verify_rounds_total: int,
    waived: int,
) -> dict[str, Any]:
    """Builds a stored per-spec summary with the fields the summary reads."""
    return {
        "recorded_at": at("12:00"),
        "questions": 0,
        "spec_findings": 0,
        "tokens": tokens,
        "findings": {
            "by_severity": {"blocker": 0, "major": 0, "minor": 0, "nit": 0},
            "by_lens": {},
            "by_status": {"open": 0, "fixed": 0, "waived": waived, "accepted": 0},
        },
        "rework_loops": 0,
        "forced_moves": 0,
        "seconds_per_state": {},
        "acs": 1,
        "tested_acs": 0,
        "ac_coverage": 0.0,
        "lane": "full",
        "tokens_by_step": None if tokens is None else {"unknown": tokens},
        "agent_runs": agent_runs,
        "build_seconds": build_seconds,
        "verify_rounds_total": verify_rounds_total,
    }


class AcrossSpecsAC03Test(BaselineCase):
    """METRICS-BASELINE-AC03: `specone metrics summary`."""

    def specs_project(self, extra: Mapping[str, str] | None = None) -> Path:
        """Writes done specs in both lanes, done specs without a summary and a busy spec.

        Args:
            extra: More files to write.

        Returns:
            The project root.
        """
        summaries = {
            "FULLA": summary_of(
                tokens=100, agent_runs=2, build_seconds=60, verify_rounds_total=0, waived=1
            ),
            "FULLB": summary_of(
                tokens=300, agent_runs=None, build_seconds=120, verify_rounds_total=2, waived=0
            ),
            "FULLC": summary_of(
                tokens=None, agent_runs=None, build_seconds=None, verify_rounds_total=1, waived=3
            ),
            "QUICKA": summary_of(
                tokens=None, agent_runs=None, build_seconds=None, verify_rounds_total=0, waived=0
            ),
            "BUSY": summary_of(
                tokens=999, agent_runs=9, build_seconds=9, verify_rounds_total=9, waived=9
            ),
        }
        files: dict[str, str | bytes] = {}
        for spec_id in (*summaries, "MISSB", "MISSA"):
            files[spec_rel(spec_id)] = spec_md(spec_id, acs=1)
        for spec_id, summary in summaries.items():
            files[spec_rel(spec_id, "metrics.json")] = metrics_doc(spec_id, [], summary)
        files[spec_rel("MISSB", "metrics.json")] = metrics_doc("MISSB", [], None)
        files.update(extra or {})
        root = self.root(files)
        for spec_id in ("FULLA", "FULLB", "FULLC", "MISSA", "MISSB"):
            write_state(root, spec_id, state="done", lane="full")
        write_state(root, "QUICKA", state="done", lane="quick")
        write_state(root, "BUSY", state="implementing", lane="full")
        return root

    def summary(self, root: Path) -> tuple[int, dict[str, Any], str]:
        """Runs `metrics summary --json` and checks the action exists."""
        code, payload, output = self.cli(root, "summary")
        self.assert_option_exists(output, "summary")
        self.assertTrue(payload, f"stdout is not a JSON object: {output}")
        return code, payload, output

    def snapshot(self, root: Path) -> dict[str, bytes]:
        """Returns every file under the root with its bytes."""
        return {
            str(path.relative_to(root)): path.read_bytes()
            for path in sorted(root.rglob("*"))
            if path.is_file()
        }

    def test_METRICS_BASELINE_AC03_lanes_and_missing_summary(self) -> None:
        # METRICS-BASELINE-AC03: lanes from the state files, counts and the sorted
        # `missing_summary`; a spec not in `done` is left out.
        root = self.specs_project()
        code, payload, output = self.summary(root)
        self.assertEqual(code, 0, output)
        self.assertEqual(payload["schema"], "specone.metrics-summary/1")
        self.assertEqual(payload["missing_summary"], ["MISSA", "MISSB"])
        self.assertEqual(payload.get("unreadable"), [])
        full, quick = payload["lanes"]["full"], payload["lanes"]["quick"]
        self.assertEqual((full["specs"], full["with_tokens"]), (3, 2))
        self.assertEqual((quick["specs"], quick["with_tokens"]), (1, 0))
        self.assert_schema(payload, "metrics-summary-1")

    def test_METRICS_BASELINE_AC03_median_min_max(self) -> None:
        # METRICS-BASELINE-AC03: median, min and max over the specs that have a
        # value; null when none has one.
        root = self.specs_project()
        _code, payload, _output = self.summary(root)
        full, quick = payload["lanes"]["full"], payload["lanes"]["quick"]
        expected_full = {
            "tokens": (200, 100, 300),
            "agent_runs": (2, 2, 2),
            "build_seconds": (90, 60, 120),
            "verify_rounds_total": (1, 0, 2),
            "findings.by_status.waived": (1, 0, 3),
        }
        for name, (median, low, high) in expected_full.items():
            with self.subTest(lane="full", stat=name):
                stat = lane_stat(full, name)
                self.assertEqual((stat["median"], stat["min"], stat["max"]), (median, low, high))
        for name in ("tokens", "agent_runs", "build_seconds"):
            with self.subTest(lane="quick", stat=name):
                stat = lane_stat(quick, name)
                self.assertEqual((stat["median"], stat["min"], stat["max"]), (None, None, None))
        for name in ("verify_rounds_total", "findings.by_status.waived"):
            with self.subTest(lane="quick", stat=name):
                stat = lane_stat(quick, name)
                self.assertEqual((stat["median"], stat["min"], stat["max"]), (0, 0, 0))

    def test_METRICS_BASELINE_AC03_no_specs_exit_0(self) -> None:
        # METRICS-BASELINE-AC03: with no specs every value is 0 or null; exit 0.
        root = self.root({})
        code, payload, output = self.summary(root)
        self.assertEqual(code, 0, output)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["missing_summary"], [])
        self.assertEqual(payload.get("unreadable"), [])
        for lane_name in ("quick", "full"):
            lane = payload["lanes"][lane_name]
            with self.subTest(lane=lane_name):
                self.assertEqual((lane["specs"], lane["with_tokens"]), (0, 0))
                for name in STATS:
                    stat = lane_stat(lane, name)
                    self.assertEqual(
                        (stat["median"], stat["min"], stat["max"]), (None, None, None), name
                    )
        self.assert_schema(payload, "metrics-summary-1")

    def test_METRICS_BASELINE_AC03_unreadable_exit_1(self) -> None:
        # METRICS-BASELINE-AC03: a spec whose metrics or state file cannot be read
        # is listed in `unreadable` (ID and message), left out, and exits 1.
        root = self.specs_project(
            {
                spec_rel("BADMET"): spec_md("BADMET", acs=1),
                spec_rel("BADMET", "metrics.json"): "{not json",
                spec_rel("BADSTATE"): spec_md("BADSTATE", acs=1),
            }
        )
        write_state(root, "BADMET", state="done", lane="full")
        (root / spec_rel("BADSTATE", "state.json")).write_text("{not json", encoding="utf-8")
        code, payload, output = self.summary(root)
        self.assertEqual(code, 1, output)
        self.assertFalse(payload["ok"])
        unreadable: Any = payload.get("unreadable")
        self.assertIsInstance(unreadable, list, output)
        self.assertEqual(sorted(item["id"] for item in unreadable), ["BADMET", "BADSTATE"])
        for item in unreadable:
            with self.subTest(id=item["id"]):
                self.assertIsInstance(item.get("message"), str)
                self.assertTrue(item["message"])
        self.assertEqual(payload["lanes"]["full"]["specs"], 3)
        self.assertNotIn("BADMET", payload["missing_summary"])
        self.assertNotIn("BADSTATE", payload["missing_summary"])

    def test_METRICS_BASELINE_AC03_writes_no_file(self) -> None:
        # METRICS-BASELINE-AC03: the summary writes no file, with or without --json.
        root = self.specs_project()
        before = self.snapshot(root)
        self.summary(root)
        run_cli(["metrics", "summary", "--root", str(root)])
        self.assertEqual(self.snapshot(root), before)

    def test_METRICS_BASELINE_AC03_text_one_line_per_lane(self) -> None:
        # METRICS-BASELINE-AC03: without --json it prints one line per lane.
        root = self.specs_project()
        code, out, err = run_cli(["metrics", "summary", "--root", str(root)])
        self.assert_option_exists(out + err, "summary")
        self.assertEqual(code, 0, out + err)
        lines = [line for line in out.splitlines() if line.strip()]
        self.assertEqual(len(lines), 2, out)
        self.assertEqual(sum("quick" in line for line in lines), 1, out)
        self.assertEqual(sum("full" in line for line in lines), 1, out)

    def bad_tokens_project(self, metrics_text: str) -> Path:
        """Writes one good done spec (GOOD, tokens 100) and one done spec BAD.

        Args:
            metrics_text: The text of BAD's metrics file.

        Returns:
            The project root.
        """
        good = summary_of(
            tokens=100, agent_runs=1, build_seconds=60, verify_rounds_total=0, waived=0
        )
        root = self.root(
            {
                spec_rel("GOOD"): spec_md("GOOD", acs=1),
                spec_rel("GOOD", "metrics.json"): metrics_doc("GOOD", [], good),
                spec_rel("BAD"): spec_md("BAD", acs=1),
                spec_rel("BAD", "metrics.json"): metrics_text,
            }
        )
        for spec_id in ("GOOD", "BAD"):
            write_state(root, spec_id, state="done", lane="full")
        return root

    def assert_bad_listed(self, root: Path, field: str | None) -> dict[str, Any]:
        """Runs the summary and checks BAD is unreadable, exit 1, no internal error.

        Args:
            root: The project root.
            field: A field name the message must name, or None.

        Returns:
            The payload.
        """
        code, out, err = run_cli(["metrics", "summary", "--root", str(root), "--json"])
        output = out + err
        self.assertNotIn("internal error", output)
        self.assertNotIn("NaN", out)
        self.assertNotIn("Infinity", out)
        try:
            payload: dict[str, Any] = json.loads(out)
        except json.JSONDecodeError:
            self.fail(f"stdout is not strict JSON: {output}")
        self.assertIsInstance(payload, dict, output)
        self.assertEqual(code, 1, output)
        unreadable: Any = payload.get("unreadable")
        self.assertIsInstance(unreadable, list, output)
        self.assertEqual([item.get("id") for item in unreadable], ["BAD"], output)
        if field is not None:
            self.assertIn(field, unreadable[0].get("message", ""))
        self.assertEqual(payload["lanes"]["full"]["specs"], 1, output)
        self.assert_numbers_or_null(payload["lanes"])
        return payload

    def assert_numbers_or_null(self, node: Any) -> None:
        """Fails when any median, min or max under node is not a number or null."""
        if isinstance(node, Mapping):
            for key, value in node.items():
                if key in ("median", "min", "max"):
                    ok = value is None or (
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and value == value
                        and value not in (float("inf"), float("-inf"))
                    )
                    self.assertTrue(ok, f"{key} is {value!r}")
                else:
                    self.assert_numbers_or_null(value)

    def test_METRICS_BASELINE_AC03_string_tokens_unreadable(self) -> None:
        # METRICS-BASELINE-AC03: a stored summary whose `tokens` is a string does
        # not crash the summary: the spec is listed in `unreadable` with a message
        # naming the field, exit 1, and every statistic is a number or null.
        bad = summary_of(
            tokens=100, agent_runs=1, build_seconds=60, verify_rounds_total=0, waived=0
        )
        bad["tokens"] = "12"
        root = self.bad_tokens_project(metrics_doc("BAD", [], bad))
        payload = self.assert_bad_listed(root, "tokens")
        tokens_stat = payload["lanes"]["full"]["tokens"]
        self.assertEqual((tokens_stat["median"], tokens_stat["min"]), (100, 100))

    def test_METRICS_BASELINE_AC03_nan_tokens_unreadable(self) -> None:
        # METRICS-BASELINE-AC03: a stored `tokens` written as the JSON token NaN
        # lists the spec in `unreadable`; the output contains no NaN.
        bad = summary_of(
            tokens=4242, agent_runs=1, build_seconds=60, verify_rounds_total=0, waived=0
        )
        text = metrics_doc("BAD", [], bad).replace('"tokens": 4242', '"tokens": NaN')
        self.assertIn('"tokens": NaN', text)
        root = self.bad_tokens_project(text)
        self.assert_bad_listed(root, None)

    def bad_tokens_text(self, literal: str) -> str:
        """Builds BAD's metrics text whose stored `tokens` is the given JSON literal.

        Args:
            literal: The raw JSON text to put after `"tokens": `.

        Returns:
            The metrics text.
        """
        bad = summary_of(
            tokens=4242, agent_runs=1, build_seconds=60, verify_rounds_total=0, waived=0
        )
        text = metrics_doc("BAD", [], bad).replace('"tokens": 4242', f'"tokens": {literal}')
        self.assertIn(f'"tokens": {literal}', text)
        return text

    def test_METRICS_BASELINE_AC03_huge_int_tokens_unreadable(self) -> None:
        # METRICS-BASELINE-AC03: a stored `tokens` that is a 400-digit integer
        # (too large for a float) lists the spec in `unreadable`, the message
        # names the field, exit 1, no internal error.
        root = self.bad_tokens_project(self.bad_tokens_text("9" * 400))
        payload: dict[str, Any] = self.assert_bad_listed(root, "tokens")
        tokens_stat = payload["lanes"]["full"]["tokens"]
        self.assertEqual((tokens_stat["median"], tokens_stat["min"]), (100, 100))

    def test_METRICS_BASELINE_AC03_negative_tokens_unreadable(self) -> None:
        # METRICS-BASELINE-AC03: a stored `tokens` of -5 is not a valid count:
        # the spec is listed in `unreadable` naming the field, exit 1.
        root = self.bad_tokens_project(self.bad_tokens_text("-5"))
        payload: dict[str, Any] = self.assert_bad_listed(root, "tokens")
        tokens_stat = payload["lanes"]["full"]["tokens"]
        self.assertEqual((tokens_stat["median"], tokens_stat["min"]), (100, 100))

    def test_METRICS_BASELINE_AC03_int_over_digit_limit_unreadable(self) -> None:
        # METRICS-BASELINE-AC03: an integer literal longer than Python's
        # int-string limit (4300 digits) makes json.loads raise ValueError; the
        # spec is listed in `unreadable`, exit 1, no internal error.
        text = self.bad_tokens_text("9" * 5000)
        self.assertLess(len(text.encode("utf-8")), 1_000_000)
        with self.assertRaises(ValueError):
            json.loads(text)
        root = self.bad_tokens_project(text)
        self.assert_bad_listed(root, None)

    def test_METRICS_BASELINE_AC03_deeply_nested_metrics_unreadable(self) -> None:
        # METRICS-BASELINE-AC03: a metrics file nested deeper than the recursion
        # limit is listed in `unreadable`, exit 1, no internal error. The file
        # stays under the 1,000,000-byte read bound so the JSON decoder (not the
        # size check) is what fails; the precondition proves json.loads raises
        # RecursionError on this Python, so the RecursionError branch is reached.
        depth = 400_000
        text = "[" * depth + "]" * depth
        self.assertLess(len(text.encode("utf-8")), 1_000_000)
        with self.assertRaises(RecursionError):
            json.loads(text)
        root = self.bad_tokens_project(text)
        self.assert_bad_listed(root, None)

    def test_METRICS_BASELINE_AC03_non_object_summary_unreadable(self) -> None:
        # METRICS-BASELINE-AC03: a done spec whose stored `summary` is not an
        # object (a string or a list) is listed in `unreadable`, not in
        # `missing_summary`; exit 1, no internal error.
        cases: list[tuple[str, Any]] = [("string", "oops"), ("list", [1])]
        for label, value in cases:
            with self.subTest(summary=label):
                doc: dict[str, Any] = json.loads(metrics_doc("BAD", []))
                doc["summary"] = value
                root = self.bad_tokens_project(json.dumps(doc, indent=2) + "\n")
                payload: dict[str, Any] = self.assert_bad_listed(root, None)
                self.assertNotIn("BAD", payload.get("missing_summary", []))


if __name__ == "__main__":
    unittest.main()
