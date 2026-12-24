"""Tests for METRICS-SINCE: `metrics summary --since <ref>` and `fill_refused` entries.

Each `--since` fixture is a real git repository: the state files are
committed and tagged `v1`, then changed in the working tree. Fixture spec
IDs have no AC IDs of this repository's specs in them.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import spec_md, spec_rel, write_state
from tests.git_support import commit_all, git
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli
from tests.test_map_fill_branch import OLD_REASON, FillBranchCase, files_bytes
from tests.test_metrics_baseline import at, metrics_doc, move

SEVERITIES = ("blocker", "major", "minor", "nit")
ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

# Histories: one move into `done`, two moves into `done`, none.
DONE_ONCE = [
    move(None, "draft", at("10:00")),
    move("draft", "approved", at("10:01")),
    move("approved", "implementing", at("10:02")),
    move("implementing", "reviewing", at("10:03")),
    move("reviewing", "verifying", at("10:04")),
    move("verifying", "done", at("10:05")),
]
NOT_DONE = DONE_ONCE[:4]


def history(*, reviews: int, done: int = 1) -> list[dict[str, Any]]:
    """A history with `reviews` moves from implementing to reviewing and `done` moves into done."""
    moves = [move(None, "draft", at("09:00")), move("draft", "approved", at("09:01"))]
    for _ in range(done):
        moves.append(move("approved", "implementing", at("09:02")))
        for _ in range(reviews):
            moves.append(move("implementing", "reviewing", at("09:03")))
            moves.append(move("reviewing", "implementing", at("09:04"), rework=True))
        moves.append(move("implementing", "verifying", at("09:05")))
        moves.append(move("verifying", "done", at("09:06")))
    return moves


def summary(
    *,
    verify: int | None = None,
    questions: Any = 0,
    spec_findings: Any = None,
    severity: Any = None,
) -> dict[str, Any]:
    """A stored summary; a None argument leaves that field out (an older summary)."""
    data: dict[str, Any] = {"recorded_at": at("12:00"), "questions": questions, "lane": "full"}
    if verify is not None:
        data["verify_rounds_total"] = verify
    if spec_findings is not None:
        data["spec_findings"] = spec_findings
    if severity is not None:
        by_severity = (
            dict(zip(SEVERITIES, severity, strict=True))
            if isinstance(severity, tuple)
            else severity
        )
        data["findings"] = {"by_severity": by_severity}
    return data


class SinceCase(unittest.TestCase):
    """Helpers: git projects with state files at a tag and now."""

    def repo(
        self,
        at_ref: Mapping[str, list[dict[str, Any]] | str | None],
        now: Mapping[str, tuple[str, list[dict[str, Any]]]],
        metrics: Mapping[str, str] | None = None,
        prefix: str = "",
    ) -> Path:
        """Writes specs, commits their state files at tag `v1`, then writes the current ones.

        Args:
            at_ref: Spec ID to its history at `v1`, the raw text of its state
                file, or None for no state file.
            now: Spec ID to its current state and history.
            metrics: Spec ID to the text of its `metrics.json`.
            prefix: The project folder inside the repository.

        Returns:
            The project root.
        """
        repo = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = repo / prefix if prefix else repo
        root.mkdir(parents=True, exist_ok=True)
        files: dict[str, str | bytes] = {spec_rel(i): spec_md(i, acs=1) for i in now}
        for spec_id, text in (metrics or {}).items():
            files[spec_rel(spec_id, "metrics.json")] = text
        make_project(root, files)
        for spec_id, old in at_ref.items():
            if isinstance(old, list):
                write_state(root, spec_id, state="done", history=old)
            elif isinstance(old, str):
                (root / spec_rel(spec_id, "state.json")).write_text(old, encoding="utf-8")
        git(repo, "init", "-q", "-b", "main")
        commit_all(repo, "at the ref")
        git(repo, "tag", "v1")
        for spec_id, (state, moves) in now.items():
            write_state(root, spec_id, state=state, history=moves)
        return root

    def summary(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `metrics summary <args> --json` in the project."""
        code, out, err = run_cli(["metrics", "summary", *args, "--root", str(root), "--json"])
        try:
            payload: dict[str, Any] = json.loads(out)
        except json.JSONDecodeError:
            self.fail(f"stdout is not JSON: {out}{err}")
        return code, payload

    def snapshot(self, root: Path) -> dict[str, bytes]:
        """Every file outside `.git` with its bytes."""
        return files_bytes(root)


def batch_project(case: SinceCase) -> Path:
    """The AC01 and AC02 fixture: four picked specs with a summary and five left out."""
    return case.repo(
        at_ref={
            "OLDDONE": DONE_ONCE,  # done at the ref and now: not picked
            "NEWA": NOT_DONE,  # done since the ref
            "AGAIN": history(reviews=1),  # done again since the ref
            "BADREF": "{not json",  # a copy that cannot be read: no move into done
            "OLDBAD": DONE_ONCE,  # not picked, so its broken metrics file does not count
            "BUSY": NOT_DONE,
            "NOSUM": NOT_DONE,
        },
        now={
            "OLDDONE": ("done", DONE_ONCE),
            "NEWA": ("done", history(reviews=2)),
            "NEWB": ("done", history(reviews=1)),  # no copy at the ref
            "AGAIN": ("done", history(reviews=1, done=2)),
            "BADREF": ("done", history(reviews=1)),
            "OLDBAD": ("done", DONE_ONCE),
            "BUSY": ("implementing", NOT_DONE),
            "NOSUM": ("done", DONE_ONCE),
        },
        metrics={
            "OLDDONE": metrics_doc("OLDDONE", [], summary(verify=9, questions=9)),
            "NEWA": metrics_doc(
                "NEWA", [], summary(verify=0, questions=2, spec_findings=1, severity=(0, 1, 0, 2))
            ),
            "NEWB": metrics_doc("NEWB", [], summary(verify=1, questions=0, severity=(0, 1, 1, 0))),
            "AGAIN": metrics_doc("AGAIN", [], summary(verify=2, questions=1, spec_findings=3)),
            "BADREF": metrics_doc(
                "BADREF", [], summary(questions=1, spec_findings=0, severity=(0, 0, 0, 0))
            ),
            "OLDBAD": "{broken",
            "BUSY": metrics_doc("BUSY", [], summary(verify=9)),
        },
    )


PICKED = ["AGAIN", "BADREF", "NEWA", "NEWB"]


class PickAC01Test(SinceCase):
    """METRICS-SINCE-AC01: pick the specs finished since a ref."""

    def test_METRICS_SINCE_AC01_picks_specs_with_more_moves_into_done(self) -> None:
        # METRICS-SINCE-AC01: done now with more moves into done than the
        # copy at the ref; a missing or unreadable copy counts as none.
        root = batch_project(self)
        code, payload = self.summary(root, "--since", "v1")
        self.assertEqual(code, 0, payload)
        since = payload["since"]
        self.assertEqual(since["specs"], PICKED)
        self.assertEqual(since["ref"], "v1")
        self.assertEqual(since["commit"], git(root, "rev-parse", "v1^{commit}"))
        self.assertEqual(check(dict(payload), load_schema("metrics-summary-1")), [], payload)

    def test_METRICS_SINCE_AC01_lanes_missing_unreadable_over_picked_only(self) -> None:
        # METRICS-SINCE-AC01: lanes, missing_summary and unreadable cover the picked specs only.
        root = batch_project(self)
        _code, payload = self.summary(root, "--since", "v1")
        self.assertEqual(payload["lanes"]["full"]["specs"], 4)
        self.assertEqual(payload["lanes"]["full"]["verify_rounds_total"]["max"], 2)
        self.assertEqual(payload["missing_summary"], ["NOSUM"])
        self.assertEqual(payload["unreadable"], [])

    def test_METRICS_SINCE_AC01_project_in_a_subfolder(self) -> None:
        # METRICS-SINCE-AC01: the copy at the ref is found when the project
        # is a subfolder of the repository.
        root = self.repo(
            {"OLDDONE": DONE_ONCE},
            {"OLDDONE": ("done", DONE_ONCE), "NEWB": ("done", DONE_ONCE)},
            {i: metrics_doc(i, [], summary(verify=0)) for i in ("OLDDONE", "NEWB")},
            prefix="app",
        )
        _code, payload = self.summary(root, "--since", "v1")
        self.assertEqual(payload["since"]["specs"], ["NEWB"])

    def test_METRICS_SINCE_AC01_without_since_output_as_today(self) -> None:
        # METRICS-SINCE-AC01: without --since every done spec counts and since is null.
        root = batch_project(self)
        code, payload = self.summary(root)
        self.assertEqual(code, 1, payload)  # OLDBAD's metrics file, as today
        self.assertIsNone(payload["since"])
        self.assertEqual(payload["lanes"]["full"]["specs"], 5)
        self.assertEqual([u["id"] for u in payload["unreadable"]], ["OLDBAD"])


class MeasuresAC02Test(SinceCase):
    """METRICS-SINCE-AC02: medians and totals of the batch."""

    def test_METRICS_SINCE_AC02_median_and_total_per_measure(self) -> None:
        # METRICS-SINCE-AC02: {median, total} per measure; a spec without a
        # value is left out of that measure; review rounds from the history.
        root = batch_project(self)
        _code, payload = self.summary(root, "--since", "v1")
        since = payload["since"]

        def pair(median: float | None, total: int) -> dict[str, Any]:
            return {"median": median, "total": total}

        self.assertEqual(since["verify_rounds"], pair(1, 3))  # BADREF has none
        self.assertEqual(since["review_rounds"], pair(1.5, 6))  # 2, 1, 2, 1
        self.assertEqual(since["questions"], pair(1, 4))
        self.assertEqual(since["spec_findings"], pair(1, 4))  # NEWB has none
        self.assertEqual(
            since["findings_by_severity"],
            {"blocker": pair(0, 0), "major": pair(1, 2), "minor": pair(0, 1), "nit": pair(0, 2)},
        )

    def test_METRICS_SINCE_AC02_fill_refused_specs_and_no_value(self) -> None:
        # METRICS-SINCE-AC02: picked specs with a summary and a fill_refused
        # entry count once; no value at all gives median null and total 0.
        refused = {"kind": "fill_refused", "value": "old", "step": None, "at": at("09:00")}
        root = self.repo(
            {"OLD": DONE_ONCE},
            {i: ("done", DONE_ONCE) for i in ("OLD", "TWICE", "NONE", "NOSUM")},
            {
                "OLD": metrics_doc("OLD", [refused], summary(verify=0)),
                "TWICE": metrics_doc("TWICE", [refused, refused], summary(verify=0)),
                "NONE": metrics_doc("NONE", [], summary(verify=0)),
                "NOSUM": metrics_doc("NOSUM", [refused], None),
            },
        )
        _code, payload = self.summary(root, "--since", "v1")
        self.assertEqual(payload["since"]["specs"], ["NONE", "TWICE"])
        self.assertEqual(payload["since"]["fill_refused_specs"], 1)
        self.assertEqual(payload["since"]["spec_findings"], {"median": None, "total": 0})

    def test_METRICS_SINCE_AC02_bad_value_is_unreadable(self) -> None:
        # METRICS-SINCE-AC02: not a whole number from 0 to 10^15, or a
        # by_severity that is not an object, lists the spec in unreadable.
        root = self.repo(
            {},
            {i: ("done", DONE_ONCE) for i in ("HALF", "LIST", "HUGE", "GOOD")},
            {
                "HALF": metrics_doc("HALF", [], summary(questions=1.5)),
                "LIST": metrics_doc("LIST", [], summary(severity=[1, 2])),
                "HUGE": metrics_doc("HUGE", [], summary(spec_findings=10**15 + 1)),
                "GOOD": metrics_doc("GOOD", [], summary(questions=10**15)),
            },
        )
        code, payload = self.summary(root, "--since", "v1")
        self.assertEqual(code, 1, payload)
        self.assertEqual([u["id"] for u in payload["unreadable"]], ["HALF", "HUGE", "LIST"])
        self.assertEqual(payload["since"]["specs"], ["GOOD"])

    def test_METRICS_SINCE_AC02_text_line(self) -> None:
        # METRICS-SINCE-AC02: without --json one more line after the lane lines.
        root = batch_project(self)
        _code, out, _err = run_cli(["metrics", "summary", "--since", "v1", "--root", str(root)])
        lines = out.strip().splitlines()
        self.assertTrue(lines[-2].startswith("full: "), out)
        self.assertEqual(
            lines[-1],
            "since v1: 4 specs, verify rounds median 1 total 3, review rounds median 1.5 "
            "total 6, findings blocker 0 major 2 minor 1 nit 2, fill refused 0",
        )


class BadRefAC03Test(SinceCase):
    """METRICS-SINCE-AC03: a ref that cannot be used."""

    def assert_error(self, root: Path, ref: str, reason: str) -> None:
        before = self.snapshot(root)
        code, payload = self.summary(root, "--since", ref)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn(ref, payload["error"])
        self.assertIn(reason, payload["error"])
        self.assertEqual(self.snapshot(root), before)

    def test_METRICS_SINCE_AC03_unknown_ref_and_no_work_tree(self) -> None:
        # METRICS-SINCE-AC03: an unknown ref, or a project outside a git work tree.
        root = self.repo({}, {"DEMO": ("done", DONE_ONCE)})
        self.assert_error(root, "v9", "cannot resolve")
        plain = make_project(Path(self.enterContext(tempfile.TemporaryDirectory())).resolve(), {})
        self.assert_error(plain, "v1", "not in a git work tree")

    def test_METRICS_SINCE_AC03_git_not_installed(self) -> None:
        # METRICS-SINCE-AC03: git is not installed.
        root = self.repo({}, {"DEMO": ("done", DONE_ONCE)})
        with mock.patch("specone.secrets.find_program", return_value=None):
            self.assert_error(root, "v1", "git is not installed")

    def test_METRICS_SINCE_AC03_empty_or_dash_is_usage_error(self) -> None:
        # METRICS-SINCE-AC03: an empty value or one starting with `-` exits 2.
        root = self.repo({}, {"DEMO": ("done", DONE_ONCE)})
        for value in ("--since=", "--since=-p"):
            with self.subTest(value=value):
                code, _out, _err = run_cli(["metrics", "summary", value, "--root", str(root)])
                self.assertEqual(code, 2)


class FillRefusedAC04Test(FillBranchCase):
    """METRICS-SINCE-AC04: an old-branch refusal is recorded."""

    def metrics(self, root: Path) -> Path:
        return root / spec_rel("DEMO", "metrics.json")

    def test_METRICS_SINCE_AC04_old_branch_adds_one_entry(self) -> None:
        # METRICS-SINCE-AC04: one fill_refused entry per refused run; the
        # message and exit code are as MAP-FILL-BRANCH-AC01 says.
        root, _first = self.old_branch()
        for runs in (1, 2):
            message = self.refused(root)
            self.assertIn(OLD_REASON.format(branch="feat/demo", base="main"), message)
            doc = json.loads(self.metrics(root).read_text(encoding="utf-8"))
            self.assertEqual(len(doc["entries"]), runs)
            entry = doc["entries"][-1]
            self.assertEqual(
                {k: v for k, v in entry.items() if k != "at"},
                {"kind": "fill_refused", "value": message, "step": None},
            )
            self.assertRegex(entry["at"], ISO)
        self.assertEqual(check(doc, load_schema("metrics-1")), [], doc)

    def test_METRICS_SINCE_AC04_other_refusals_add_nothing(self) -> None:
        # METRICS-SINCE-AC04: only "has no merge base", or a missing branch: no entry.
        root, _first = self.repo()
        self.assertIn("no branch feat/demo", self.refused(root))
        git(root, "checkout", "-q", "--orphan", "feat/demo")
        commit_all(root, "unrelated")
        git(root, "checkout", "-q", "main")
        self.assertIn("has no merge base with main", self.refused(root))
        self.assertFalse(self.metrics(root).exists())

    def test_METRICS_SINCE_AC04_entry_not_written_refusal_same(self) -> None:
        # METRICS-SINCE-AC04: an unreadable file, a busy lock or the size
        # limit: the same refusal and nothing written.
        from specone.project import load_project
        from specone.state import local_file, locked

        root, _first = self.old_branch()
        expected = self.refused(root)
        self.metrics(root).unlink()
        big = metrics_doc("DEMO", [{"kind": "question", "value": "", "step": None, "at": "x"}])
        big = big.replace('"value": ""', '"value": "' + "q" * (999_990 - len(big)) + '"')
        for name, text in (("unreadable", "{broken"), ("limit", big), ("busy", None)):
            with self.subTest(name=name):
                if text is not None:
                    self.metrics(root).write_text(text, encoding="utf-8")
                before = self.metrics(root).read_bytes() if text is not None else None
                if name == "busy":
                    lock = local_file(load_project(str(root)), "DEMO.metrics.json")
                    with locked(lock):
                        message = self.refused(root)
                else:
                    message = self.refused(root)
                self.assertEqual(message, expected)
                after = self.metrics(root).read_bytes() if self.metrics(root).exists() else None
                self.assertEqual(after, before)
                if before is not None:
                    self.metrics(root).unlink()

    def test_METRICS_SINCE_AC04_record_keeps_entry_and_add_has_no_flag(self) -> None:
        # METRICS-SINCE-AC04: `metrics record` keeps the entry and its summary
        # is unchanged by it; `metrics add` has no flag for this kind.
        refused = {"kind": "fill_refused", "value": "old", "step": None, "at": at("09:00")}
        summaries = []
        for entries in ([], [refused]):
            tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
            root = make_project(
                tmp,
                {
                    spec_rel("DEMO"): spec_md("DEMO", acs=1),
                    spec_rel("DEMO", "metrics.json"): metrics_doc("DEMO", entries),
                },
            )
            write_state(root, "DEMO", state="implementing", history=NOT_DONE)
            code, out, _err = run_cli(["metrics", "record", "DEMO", "--root", str(root), "--json"])
            self.assertEqual(code, 0, out)
            payload = json.loads(out)
            self.assertEqual(payload["entries"], entries)
            summaries.append({k: v for k, v in payload["summary"].items() if k != "recorded_at"})
        self.assertEqual(summaries[0], summaries[1])
        code, _out, _err = run_cli(
            ["metrics", "add", "DEMO", "--fill-refused", "x", "--root", str(root)]
        )
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
