"""Tests for FIX-BATCH-TWO: small fixes found while building v0.22.0."""

from __future__ import annotations

import re
import unittest
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from tests.flow_support import _run, json_out, read_state, write_state
from tests.schema_check import check, load_schema
from tests.test_human_next_step import PORTABLE, REPO, next_rule_texts
from tests.test_next_hint import CLOSING_START, closing_rule, closing_sentence
from tests.test_workflow import SPEC, WorkflowCase

PLUGIN_SKILLS = REPO / "plugin" / "skills"


class SkipProvenPhaseFirstAC01Test(WorkflowCase):
    """FIX-BATCH-TWO-AC01: the `--skip-proven` phase rule is checked before the test command."""

    def test_FIX_BATCH_TWO_AC01_phase_rule_before_missing_test_command(self) -> None:
        # FIX-BATCH-TWO-AC01: an app with no test command; `--skip-proven` with a phase
        # it does not support exits 2 with the phase usage error, does not report a
        # missing test command, and records no run. GREEN-ONCE-AC01 made `green`
        # supported, so the unsupported phase is now `red`.
        root = self.project()
        runs = [_run("red", 1, 0)]
        write_state(root, SPEC, state="implementing", runs=runs)
        argv = ["testrun", SPEC, "--phase", "red", "--skip-proven", "--root", str(root)]
        code, payload = json_out(argv)
        self.assertEqual(code, 2, payload)
        text = str(payload)
        self.assertIn("--skip-proven works with --phase green or verify only", text)
        self.assertNotIn("no test command", text)
        self.assertNotIn("skipped", payload)
        self.assertEqual(read_state(root, SPEC)["runs"], runs)


def run_payload() -> dict[str, Any]:
    """A `specone.testrun/1` payload with a recorded run."""
    return {"schema": "specone.testrun/1", "ok": True, "id": SPEC, "run": _run("verify", 0, 3)}


def skip_payload() -> dict[str, Any]:
    """A `specone.testrun/1` payload for `--skip-proven` with a proof."""
    return {
        "schema": "specone.testrun/1",
        "ok": True,
        "id": SPEC,
        "skipped": "proven",
        "proof": _run("green", 0, 2),
    }


class OneOfCheckerAC05Test(unittest.TestCase):
    """FIX-BATCH-TWO-AC05: the test schema checker supports `oneOf`."""

    SCHEMA: dict[str, Any] = {  # noqa: RUF012
        "oneOf": [
            {"type": "object", "required": ["a"]},
            {"type": "object", "required": ["b"]},
        ]
    }

    def test_FIX_BATCH_TWO_AC05_checker_one_of_exactly_one_branch(self) -> None:
        # FIX-BATCH-TWO-AC05: exactly one `oneOf` branch must match.
        self.assertEqual(check({"a": 1}, self.SCHEMA), [])
        self.assertEqual(check({"b": 1}, self.SCHEMA), [])
        self.assertTrue(check({"a": 1, "b": 1}, self.SCHEMA), "two branches match")
        self.assertTrue(check({"c": 1}, self.SCHEMA), "no branch matches")


class TestrunSchemaAC05Test(unittest.TestCase):
    """FIX-BATCH-TWO-AC05: testrun-1 requires exactly one of the run and skip shapes."""

    def errors(self, payload: dict[str, Any]) -> list[str]:
        return check(payload, load_schema("testrun-1"))

    def test_FIX_BATCH_TWO_AC05_accepts_run_only(self) -> None:
        # FIX-BATCH-TWO-AC05: `run` and no `skipped` or `proof` is valid.
        self.assertEqual(self.errors(run_payload()), [])

    def test_FIX_BATCH_TWO_AC05_accepts_skipped_and_proof_only(self) -> None:
        # FIX-BATCH-TWO-AC05: `skipped` and `proof` and no `run` is valid.
        self.assertEqual(self.errors(skip_payload()), [])

    def test_FIX_BATCH_TWO_AC05_refuses_run_with_skipped(self) -> None:
        # FIX-BATCH-TWO-AC05: `run` with `skipped` is refused.
        payload = {**run_payload(), "skipped": "proven"}
        self.assertTrue(self.errors(payload), "run + skipped accepted")

    def test_FIX_BATCH_TWO_AC05_refuses_run_with_proof(self) -> None:
        # FIX-BATCH-TWO-AC05: `run` with `proof` is refused.
        payload = {**run_payload(), "proof": _run("green", 0, 2)}
        self.assertTrue(self.errors(payload), "run + proof accepted")

    def test_FIX_BATCH_TWO_AC05_refuses_skipped_without_proof(self) -> None:
        # FIX-BATCH-TWO-AC05: `skipped` but no `proof` is refused.
        payload = skip_payload()
        del payload["proof"]
        self.assertTrue(self.errors(payload), "skipped without proof accepted")

    def test_FIX_BATCH_TWO_AC05_refuses_proof_without_skipped(self) -> None:
        # FIX-BATCH-TWO-AC05: `proof` but no `skipped` is refused.
        payload = skip_payload()
        del payload["skipped"]
        self.assertTrue(self.errors(payload), "proof without skipped accepted")

    def test_FIX_BATCH_TWO_AC05_refuses_none_of_the_three(self) -> None:
        # FIX-BATCH-TWO-AC05: no `run`, `skipped` or `proof` is refused.
        payload = {"schema": "specone.testrun/1", "ok": True, "id": SPEC}
        self.assertTrue(self.errors(payload), "payload with none of the three accepted")


def test_ids(suite: unittest.TestSuite) -> Iterator[str]:
    """Yields the IDs of every test in a (nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from test_ids(item)
        else:
            yield item.id()


class SharedHelpersAC03Test(unittest.TestCase):
    """FIX-BATCH-TWO-AC03: reusing the review helpers does not rerun HARDENING-AC03 tests."""

    def test_FIX_BATCH_TWO_AC03_hardening_ac03_tests_collected_once(self) -> None:
        # FIX-BATCH-TWO-AC03: each HARDENING-AC03 test ID appears exactly once.
        from tests import test_hardening_batch

        suite = unittest.defaultTestLoader.loadTestsFromModule(test_hardening_batch)
        names = Counter(
            test_id.rsplit(".", 1)[-1]
            for test_id in test_ids(suite)
            if test_id.rsplit(".", 1)[-1].startswith("test_HARDENING_AC03_")
        )
        self.assertTrue(names, "no test_HARDENING_AC03_* tests collected")
        repeated = {name: count for name, count in names.items() if count != 1}
        self.assertEqual(repeated, {}, "HARDENING-AC03 tests collected more than once")

    def test_FIX_BATCH_TWO_AC03_done_files_uses_helper_base(self) -> None:
        # FIX-BATCH-TWO-AC03: DoneFilesAC01Test gets the review helpers from a helper
        # base class with no `test_` methods, not from ReviewHashAC03Test.
        from tests import test_hardening_batch as hb

        self.assertFalse(
            issubclass(hb.DoneFilesAC01Test, hb.ReviewHashAC03Test),
            "DoneFilesAC01Test still derives from ReviewHashAC03Test",
        )
        owners = [cls for cls in hb.DoneFilesAC01Test.__mro__ if "reviewed" in vars(cls)]
        self.assertTrue(owners, "no class defines the `reviewed` helper")
        base = owners[0]
        for helper in ("reviewed", "at_head", "spec_changed"):
            self.assertIn(helper, vars(base), f"{base.__name__} lacks {helper}")
        tests = [name for name in dir(base) if name.startswith("test")]
        self.assertEqual(tests, [], f"helper base {base.__name__} defines tests")


class ClosingSentenceAC04Test(unittest.TestCase):
    """FIX-BATCH-TWO-AC04: the "in Claude Code" check reads the closing Next rule sentence."""

    def test_FIX_BATCH_TWO_AC04_earlier_sentence_does_not_count(self) -> None:
        # FIX-BATCH-TWO-AC04: a rule where only an earlier sentence says "in Claude Code"
        # gives a closing sentence without it, so such a skill fails the check.
        paragraph = (
            "Show the step as you would in Claude Code. Always end every reply with "
            "exactly one `Next:` line as the last line: `Next: <text>`, written "
            "`! <cli_command>` and the bare `cli_command` elsewhere. Use no condition word."
        )
        sentence = closing_sentence(paragraph)
        self.assertTrue(sentence.startswith(CLOSING_START), sentence)
        self.assertIn("the bare `cli_command` elsewhere", sentence)
        self.assertNotIn("in Claude Code", sentence)
        self.assertNotIn("Use no condition word", sentence)

    def test_FIX_BATCH_TWO_AC04_every_copy_names_claude_code_in_closing_sentence(self) -> None:
        # FIX-BATCH-TWO-AC04: all 12 copies say "in Claude Code" in the sentence
        # starting "Always end every reply".
        texts = next_rule_texts()  # help writes no `Next:` line (WAIVE-ONE-AC06)
        self.assertEqual(len(texts), 10)
        for name, text in texts.items():
            with self.subTest(copy=name):
                sentence = closing_sentence(closing_rule(text))
                self.assertTrue(sentence.startswith(CLOSING_START), f"{name}: {sentence!r}")
                self.assertIn("in Claude Code", sentence, name)


def split_spans(text: str) -> list[int]:
    """Line numbers where an inline code span opens and does not close on that line.

    Fenced (```) blocks are skipped. A span opens with a run of backticks and closes
    with the next run of the same length.
    """
    out: list[int] = []
    fenced = False
    open_len: int | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            open_len = None
            continue
        if fenced or not line.strip():
            open_len = None
            continue
        carried = open_len is not None
        for match in re.finditer(r"`+", line):
            length = len(match.group())
            if open_len is None:
                open_len = length
                carried = False
            elif length == open_len:
                open_len = None
        if open_len is not None and not carried:
            out.append(number)
    return out


def all_skill_copies() -> list[Path]:
    """Every plugin skill and every portable `specone-*` copy."""
    plugin = sorted(PLUGIN_SKILLS.glob("*/SKILL.md"))
    portable = sorted(PORTABLE.glob("specone-*/SKILL.md"))
    return plugin + portable


class OneLineSpansAC02Test(unittest.TestCase):
    """FIX-BATCH-TWO-AC02: no inline code span is split across lines."""

    def test_FIX_BATCH_TWO_AC02_split_spans_detected(self) -> None:
        # FIX-BATCH-TWO-AC02: the checker finds a split span and skips fenced blocks.
        self.assertEqual(split_spans("run `specone\ndone X` now\n"), [1])
        self.assertEqual(split_spans("```\na `b\n```\nok `c` and ``d`` here\n"), [])

    def test_FIX_BATCH_TWO_AC02_no_split_code_span_in_any_skill(self) -> None:
        # FIX-BATCH-TWO-AC02: every plugin/skills/*/SKILL.md and every portable
        # specone-*/SKILL.md keeps each inline code span on one line.
        files = all_skill_copies()
        self.assertGreaterEqual(len(files), 22)
        names = {path.parent.name for path in files}
        self.assertIn("done", names)
        self.assertIn("specone-done", names)
        for path in files:
            rel = path.relative_to(REPO).as_posix()
            with self.subTest(skill=rel):
                lines = split_spans(path.read_text("utf-8"))
                self.assertEqual(lines, [], f"{rel}: split code span opens on lines {lines}")


if __name__ == "__main__":
    unittest.main()
