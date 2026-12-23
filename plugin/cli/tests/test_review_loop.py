"""Tests for the pipelined task review with a bounded fix loop (spec: REVIEW-LOOP).

The CLI counts the fix rounds of each task review (`task_round`, AC01) and of
the end review (`review_fix_rounds`, refusing a fourth move back with
`review_round_limit`, AC02); the implement, review and spec skills stop at
the limit and ask the owner (AC03, AC04).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import read_state, spec_rel, write_state
from tests.git_support import git, git_env
from tests.test_findings_close import CloseCase, finding
from tests.test_plugin_files import normalize
from tests.test_skill_spec import section
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"


def major(**fields: Any) -> dict[str, Any]:
    """One task-lens major finding in src/a.py."""
    return finding(lens="task", severity="major", **fields)


def move(frm: str | None, to: str, at: str, note: str = "") -> dict[str, Any]:
    """One state history item."""
    return {
        "from": frm,
        "to": to,
        "at": at,
        "by": "t",
        "note": note,
        "rework": False,
        "forced": False,
    }


def write_metrics(root: Path, *entries: tuple[str, str]) -> None:
    """Writes metrics.json with `question` entries of `(step, at)`."""
    path = root / spec_rel(SPEC, "metrics.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    items = [{"kind": "question", "value": "go on?", "step": s, "at": at} for s, at in entries]
    path.write_text(
        json.dumps({"schema_version": 1, "id": SPEC, "entries": items}), encoding="utf-8"
    )


class LoopCase(CloseCase):
    """CloseCase with task reviews, commits and the stored last review."""

    def task(
        self, root: Path, items: list[dict[str, Any]], task: str = "1.1", lens: str = "task"
    ) -> dict[str, Any]:
        source = self.tmp() / "input.json"
        source.write_text(json.dumps(items), encoding="utf-8")
        args = ("findings", "add", SPEC, "--lens", lens, "--task", task, "--input", str(source))
        code, payload = self.cli(root, *args)
        self.assertEqual(code, 0, payload)
        return payload

    def commit(self, root: Path) -> str:
        path = root / "src/b.py"
        path.write_text(path.read_text("utf-8") + "z = 0\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "change")
        return git(root, "rev-parse", "HEAD")

    def sarif_path(self, root: Path) -> Path:
        return root / spec_rel(SPEC, "review.sarif")

    def last_review(self, root: Path) -> dict[str, Any]:
        sarif = json.loads(self.sarif_path(root).read_text("utf-8"))
        return dict(sarif["runs"][0]["properties"]["last_review"])

    def set_last_review(self, root: Path, **fields: Any) -> None:
        path = self.sarif_path(root)
        sarif = json.loads(path.read_text("utf-8"))
        sarif["runs"][0]["properties"]["last_review"].update(fields)
        path.write_text(json.dumps(sarif), encoding="utf-8")

    def rounds(self, root: Path, count: int) -> dict[str, Any]:
        """The first review of task 1.1 plus `count` re-reviews at new commits."""
        payload = self.task(root, [major()])
        for _ in range(count):
            self.commit(root)
            payload = self.task(root, [major()])
        return payload


class TaskRoundsAC01Test(LoopCase):
    """REVIEW-LOOP-AC01: the CLI counts task review rounds."""

    def test_REVIEW_LOOP_AC01_item_added_only_at_a_new_commit(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            first = git(root, "rev-parse", "HEAD")
            payload = self.task(root, [major()])
            self.assertEqual(
                payload["task_round"],
                {"task": "1.1", "fix_rounds": 0, "open": ["F1"], "limit_reached": False},
            )
            # Another lens of the same round adds nothing.
            self.task(root, [], lens="security")
            items = self.last_review(root)["task_rounds"]["1.1"]
            self.assertEqual([i["commit"] for i in items], [first])
            self.assertTrue(items[0]["at"])
            second = self.commit(root)
            payload = self.task(root, [major()])
            items = self.last_review(root)["task_rounds"]["1.1"]
            self.assertEqual([i["commit"] for i in items], [first, second])
            self.assertEqual(payload["task_round"]["fix_rounds"], 1)

    def test_REVIEW_LOOP_AC01_limit_reached_only_with_three_rounds_and_open(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            payload = self.rounds(root, 2)
            self.assertEqual(payload["task_round"]["fix_rounds"], 2)
            self.assertFalse(payload["task_round"]["limit_reached"])
            self.commit(root)
            payload = self.task(root, [major()])
            self.assertEqual(payload["task_round"]["fix_rounds"], 3)
            self.assertEqual(payload["task_round"]["open"], ["F1"])
            self.assertTrue(payload["task_round"]["limit_reached"])
            # Fixed: nothing open, so the limit is not reached.
            (root / "src/a.py").write_text("x = 2\n", encoding="utf-8")
            git(root, "commit", "-qam", "fix")
            payload = self.task(root, [])
            self.assertEqual(payload["task_round"]["open"], [])
            self.assertFalse(payload["task_round"]["limit_reached"])

    def test_REVIEW_LOOP_AC01_rounds_count_after_approval_and_question(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.rounds(root, 3)
            items = self.last_review(root)["task_rounds"]["1.1"]
            times = ["2020-01-01T10:00:00Z", "2020-01-01T11:00:00Z"]
            times += ["2020-01-01T12:00:00Z", "2020-01-01T13:00:00Z"]
            for item, at in zip(items, times, strict=True):
                item["at"] = at
            self.set_last_review(root, task_rounds={"1.1": items})
            # A question with step implement at 11:30: only 12:00 and 13:00 count.
            write_metrics(
                root, ("implement", "2020-01-01T11:30:00Z"), ("review", "2020-01-01T12:30:00Z")
            )
            payload = self.task(root, [], lens="security")
            self.assertEqual(payload["task_round"]["fix_rounds"], 2)
            # A later move into approved (12:30) leaves only 13:00.
            approved = move("spec_review", "approved", "2020-01-01T12:30:00Z")
            write_state(root, SPEC, history=[approved])
            payload = self.task(root, [], lens="security")
            self.assertEqual(payload["task_round"]["fix_rounds"], 1)
            self.assertFalse(payload["task_round"]["limit_reached"])

    def test_REVIEW_LOOP_AC01_no_head_and_old_data_count_as_empty(self) -> None:
        root = self.project(extra={"src/a.py": "x = 1\n"})
        payload = self.task(root, [major()])
        self.assertEqual(payload["task_round"]["fix_rounds"], 0)
        self.assertNotIn("task_rounds", self.sarif_path(root).read_text("utf-8"))
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.task(root, [major()])
            self.set_last_review(root, task_rounds="broken")
            head = self.commit(root)
            payload = self.task(root, [major()])
            self.assertEqual(payload["task_round"]["fix_rounds"], 0)
            last = self.last_review(root)
            self.assertEqual([i["commit"] for i in last["task_rounds"]["1.1"]], [head])
            # task_reviews is kept as before.
            self.assertEqual(last["task_reviews"]["1.1"], head)
            self.set_last_review(root, task_rounds={"1.1": [{"commit": 3}, "x"]})
            payload = self.task(root, [], lens="security")
            self.assertEqual(payload["task_round"]["fix_rounds"], 0)

    def test_REVIEW_LOOP_AC01_end_review_keeps_rounds_and_has_no_task_round(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            self.rounds(root, 1)
            payload = self.add(root, [])
            self.assertNotIn("task_round", payload)
            self.assert_schema(payload, "findings-1")
            self.assertEqual(len(self.last_review(root)["task_rounds"]["1.1"]), 2)

    def test_REVIEW_LOOP_AC01_schema_and_docs_describe_task_round(self) -> None:
        with mock.patch.dict(os.environ, git_env(), clear=True):
            root = self.repo()
            payload = self.task(root, [major()])
        self.assert_schema(payload, "findings-1")
        schema = json.loads((REPO / "docs/schemas/findings-1.schema.json").read_text("utf-8"))
        self.assertIn("task_round", schema["properties"])
        self.assertNotIn("task_round", schema["required"])
        docs = normalize((REPO / "docs/cli-json.md").read_text("utf-8"))
        self.assertIn("task_round", docs)
        self.assertIn("limit_reached", docs)
        self.assertIn("task_rounds", docs)


def review_history(rounds: int, start: str = "2020-01-01T10") -> list[dict[str, Any]]:
    """Approved, then `rounds` reviewing -> implementing moves, ending in reviewing."""
    history = [move("spec_review", "approved", "2020-01-01T09:00:00Z")]
    for n in range(rounds):
        history.append(move("implementing", "reviewing", f"{start}:{n:02d}:00Z"))
        history.append(move("reviewing", "implementing", f"{start}:{n:02d}:30Z", "review fixes"))
    history.append(move("implementing", "reviewing", f"{start}:59:00Z"))
    return history


class ReviewRoundsAC02Test(LoopCase):
    """REVIEW-LOOP-AC02: the CLI stops the end review loop after 3 rounds."""

    def test_REVIEW_LOOP_AC02_state_get_and_brief_count_after_approval_and_question(
        self,
    ) -> None:
        root = self.project()
        history = [move("reviewing", "implementing", "2020-01-01T08:00:00Z")]
        history += review_history(3)
        write_state(root, SPEC, state="reviewing", history=history)
        write_metrics(root, ("review", "2020-01-01T10:00:45Z"), ("verify", "2020-01-01T10:02:45Z"))
        code, payload = self.cli(root, "state", "get", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "state-1")
        self.assertEqual(payload["review_fix_rounds"], 2)
        code, brief = self.cli(root, "context", SPEC, "--brief")
        self.assertEqual(code, 0, brief)
        self.assert_schema(brief, "context-brief-1")
        self.assertEqual(brief["review_fix_rounds"], 2)
        write_state(root, SPEC, state="draft")
        code, payload = self.cli(root, "state", "get", SPEC)
        self.assertEqual(payload["review_fix_rounds"], 0)

    def test_REVIEW_LOOP_AC02_fourth_move_back_refused_until_question(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="reviewing", history=review_history(3))
        code, payload = self.move(root, SPEC, "implementing", "--by", "t", "--note", "fixes")
        self.assertNotEqual(code, 0, payload)
        refusal = self.refusal(payload, "review_round_limit")
        self.assertTrue(refusal["forceable"])
        self.assertIn("3", refusal["message"])
        self.assertIn("owner", refusal["message"])
        self.assertIn(f"specone metrics add {SPEC} --question - --step review", refusal["message"])
        self.assertEqual(read_state(root, SPEC)["state"], "reviewing")
        # After the owner's question, the count starts again from 0.
        write_metrics(root, ("review", "2020-01-01T10:59:30Z"))
        code, payload = self.move(root, SPEC, "implementing", "--by", "t", "--note", "fixes")
        self.assertEqual(code, 0, payload)

    def test_REVIEW_LOOP_AC02_two_rounds_move_and_forced_move(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="reviewing", history=review_history(2))
        code, payload = self.move(root, SPEC, "implementing", "--by", "t", "--note", "fixes")
        self.assertEqual(code, 0, payload)
        write_state(root, SPEC, state="reviewing", history=review_history(3))
        code, payload = self.move(
            root, SPEC, "implementing", "--by", "t", "--note", "owner said go", "--force"
        )
        self.assertEqual(code, 0, payload)

    def test_REVIEW_LOOP_AC02_damaged_metrics_refusal_is_forceable(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="reviewing", history=review_history(1))
        (root / spec_rel(SPEC, "metrics.json")).write_text("{broken", encoding="utf-8")
        code, payload = self.move(root, SPEC, "implementing", "--by", "t", "--note", "fixes")
        self.assertEqual(code, 0, payload)
        write_state(root, SPEC, state="reviewing", history=review_history(3))
        code, payload = self.move(root, SPEC, "implementing", "--by", "t", "--note", "fixes")
        self.assertTrue(self.refusal(payload, "review_round_limit")["forceable"])
        code, payload = self.move(
            root, SPEC, "implementing", "--by", "t", "--note", "owner said go", "--force"
        )
        self.assertEqual(code, 0, payload)

    def test_REVIEW_LOOP_AC02_schemas_list_set_and_docs(self) -> None:
        for name in ("context-brief-1", "state-1"):
            schema = json.loads((REPO / f"docs/schemas/{name}.schema.json").read_text("utf-8"))
            field = schema["properties"]["review_fix_rounds"]
            self.assertEqual((field["type"], field["minimum"]), ("integer", 0))
        brief = json.loads((REPO / "docs/schemas/context-brief-1.schema.json").read_text("utf-8"))
        self.assertIn("review_fix_rounds", brief["required"])
        root = self.project()
        write_state(root, SPEC, state="reviewing", history=review_history(1))
        _code, listed = self.cli(root, "state", "list")
        self.assertNotIn("review_fix_rounds", listed["specs"][0])
        _code, moved = self.move(root, SPEC, "implementing", "--by", "t", "--note", "fixes")
        self.assertNotIn("review_fix_rounds", moved["state"])
        docs = normalize((REPO / "docs/cli-json.md").read_text("utf-8"))
        self.assertIn("review_fix_rounds", docs)
        self.assertIn("review_round_limit", docs)
        self.assertIn("last_review.task_rounds", docs)


def flat(rel: str) -> str:
    """A skill file of plugin/skills, whitespace collapsed."""
    return normalize((SKILLS / rel).read_text("utf-8"))


class SkillsTest(LoopCase):
    """REVIEW-LOOP-AC03 and AC04: the skills run the loop and stop at the limit."""

    def lane_item(self) -> str:
        text = flat("implement/full-lane.md")
        start = text.index("**Review next to the build**")
        return text[start : start + 2500]

    def test_REVIEW_LOOP_AC03_reviewer_in_background_one_writer(self) -> None:
        item = self.lane_item()
        self.assertIn("background", item)
        self.assertIn("as soon as", item)
        self.assertIn("only after the running implementer has returned", item)
        self.assertIn("one writer at a time", item)

    def test_REVIEW_LOOP_AC03_fix_loop_on_open(self) -> None:
        item = self.lane_item()
        self.assertIn("fresh implementer", item)
        self.assertIn("reviewed again in the background", item)
        self.assertIn("`task_round.open`", item)

    def test_REVIEW_LOOP_AC03_limit_stops_and_asks(self) -> None:
        item = self.lane_item()
        self.assertIn("`task_round.limit_reached`", item)
        self.assertIn("starts no new agent", item)
        self.assertIn("specone metrics add <ID> --question - --step implement --json", item)
        self.assertIn("recommended answer", item)
        self.assertIn("`stopped`", item)

    def test_REVIEW_LOOP_AC04_review_skill_stops_at_limit(self) -> None:
        # The skill names the refusal and reads its rule from the findings.md part.
        self.assertIn("`review_round_limit`: follow **Round limit**", flat("review/SKILL.md"))
        raw = (SKILLS / "review/findings.md").read_text("utf-8")
        text = normalize(section(raw, "Round limit"))
        start = text.index("`review_round_limit`")
        part = text[start - 200 : start + 600]
        self.assertIn("--step review", part)
        self.assertIn("recommended answer", part)
        self.assertIn("`stopped`", part)
        self.assertIn("never force", part.lower())

    def test_REVIEW_LOOP_AC04_spec_skill_lists_review_limit(self) -> None:
        skill = (SKILLS / "spec/SKILL.md").read_text("utf-8")
        text = normalize(section(skill, "When to stop and ask"))
        self.assertIn("verify still failing after 3 rounds", text)
        self.assertIn("3 rounds per task review", text)
        self.assertIn("3 per end review", text)
