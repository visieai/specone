"""Tests for `--no-behavior-change` (spec: NO-BEHAVIOR-CHANGE).

It waives only the red/green guard on the move out of `implementing`, still
needs a passing green run, is recorded, and replaces `--force` in the fix
steps of the skills.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tests.flow_support import read_state, spec_rel, write_state
from tests.test_workflow import AC1, AC2, APP_TEST_CONFIG, SPEC, GuardHelpers, path_to, run

REPO = Path(__file__).resolve().parents[3]
FLAG = "--no-behavior-change"
DESIGN = (
    "# Design\n\n## Host plan\n\nNone.\n\n## Tasks\n\n"
    f"- [x] 1.1 Write failing tests (covers: {AC1}, {AC2})\n"
    f"- [x] 1.2 Add it (covers: {AC1}, {AC2}; new pattern: one task)\n"
)


class FlagCase(GuardHelpers):
    """DEMO in `implementing`, full lane, with a design whose tasks are done."""

    def implementing(self, runs: list[dict[str, Any]] | None = None) -> Path:
        root = self.project(
            config=APP_TEST_CONFIG, extra={"tests/test_demo.py": f"# {AC1} {AC2}\n"}
        )
        (root / spec_rel(SPEC, "design.md")).write_text(DESIGN, encoding="utf-8")
        history = path_to("implementing")
        default = [run("green", matched=True, move_index=len(history))]
        write_state(
            root,
            SPEC,
            state="implementing",
            history=history,
            runs=default if runs is None else runs,
        )
        return root

    def nbc(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        return self.cli(root, "state", "set", SPEC, "reviewing", FLAG, "--note", "lint fix", *extra)


class WaiveAC01Test(FlagCase):
    """NO-BEHAVIOR-CHANGE-AC01: only the red/green guard is waived."""

    def test_NO_BEHAVIOR_CHANGE_AC01_moves_and_records(self) -> None:
        root = self.implementing()
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing", "--note", "x")
        self.assertEqual(code, 1, payload)
        self.assertEqual(self.codes(payload["refusals"]), ["red_green_missing"])
        code, payload = self.nbc(root)
        self.assertEqual(code, 0, payload)
        self.assertIs(payload["no_behavior_change"], True)
        self.assertIs(payload["forced"], False)
        entry = read_state(root, SPEC)["history"][-1]
        self.assertIs(entry["no_behavior_change"], True)
        self.assertEqual(entry["note"], "lint fix")
        self.assertIs(entry["forced"], False)

    def test_NO_BEHAVIOR_CHANGE_AC01_plain_move_reports_false(self) -> None:
        root = self.implementing()
        _code, payload = self.cli(root, "state", "set", SPEC, "reviewing", "--note", "x")
        self.assertIs(payload["no_behavior_change"], False)


class OthersAC02Test(FlagCase):
    """NO-BEHAVIOR-CHANGE-AC02: other refusals still apply."""

    def test_NO_BEHAVIOR_CHANGE_AC02_other_refusals_block(self) -> None:
        root = self.implementing()
        # Two code tasks and no task review: `task_review_missing` stays.
        two = DESIGN + f"- [x] 1.3 Add more (covers: {AC1}; new pattern: second task)\n"
        (root / spec_rel(SPEC, "design.md")).write_text(two, encoding="utf-8")
        before = read_state(root, SPEC)
        code, payload = self.nbc(root)
        self.assertEqual(code, 1, payload)
        self.assertIs(payload["moved"], False)
        codes = self.codes(payload["refusals"])
        self.assertNotIn("red_green_missing", codes)
        self.assertIn("task_review_missing", codes)
        self.assertEqual(read_state(root, SPEC), before)
        _code, out, _err = self.text_cli(root)
        self.assertNotIn("--force", out)

    def text_cli(self, root: Path) -> tuple[int, str, str]:
        from tests.support import run_cli

        return run_cli(
            ["--root", str(root), "state", "set", SPEC, "reviewing", FLAG, "--note", "lint fix"]
        )


class GreenAC03Test(FlagCase):
    """NO-BEHAVIOR-CHANGE-AC03: a passing green run is still needed."""

    def test_NO_BEHAVIOR_CHANGE_AC03_no_green_run_refused(self) -> None:
        root = self.implementing(runs=[])
        code, payload = self.nbc(root)
        self.assertEqual(code, 1, payload)
        refusal = next(r for r in payload["refusals"] if r["code"] == "green_missing")
        self.assertIs(refusal["forceable"], False)
        self.assertIn("--phase green", refusal["message"])

    def test_NO_BEHAVIOR_CHANGE_AC03_failed_last_green_refused(self) -> None:
        history = path_to("implementing")
        runs = [
            run("green", matched=True, move_index=len(history)),
            run("green", matched=False, move_index=len(history)),
        ]
        root = self.implementing(runs=runs)
        code, payload = self.nbc(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("green_missing", self.codes(payload["refusals"]))


class UsageAC04Test(FlagCase):
    """NO-BEHAVIOR-CHANGE-AC04: the flag is checked."""

    def test_NO_BEHAVIOR_CHANGE_AC04_usage_errors(self) -> None:
        root = self.implementing()
        before = read_state(root, SPEC)
        cases = {
            "no note": ["state", "set", SPEC, "reviewing", FLAG],
            "with force": ["state", "set", SPEC, "reviewing", FLAG, "--force", "--note", "x"],
            "other move": ["state", "set", SPEC, "blocked", FLAG, "--note", "x", "--question", "q"],
        }
        for name, argv in cases.items():
            with self.subTest(case=name):
                code, payload = self.cli(root, *argv)
                self.assertEqual(code, 2, payload)
                self.assertEqual(read_state(root, SPEC), before)

    def test_NO_BEHAVIOR_CHANGE_AC04_not_from_implementing(self) -> None:
        root = self.implementing()
        write_state(root, SPEC, state="reviewing", history=path_to("reviewing"))
        code, payload = self.cli(root, "state", "set", SPEC, "verifying", FLAG, "--note", "x")
        self.assertEqual(code, 2, payload)


class SkillsAC05Test(GuardHelpers):
    """NO-BEHAVIOR-CHANGE-AC05: the fix steps use the flag, never --force."""

    SKILLS = ("implement", "review", "verify")

    def texts(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for name in self.SKILLS:
            found[name] = (REPO / "plugin/skills" / name / "SKILL.md").read_text("utf-8")
            portable = (
                REPO / "plugin/cli/src/specone/templates/skills" / f"specone-{name}" / "SKILL.md"
            )
            found[f"specone-{name}"] = portable.read_text("utf-8")
        return found

    def test_NO_BEHAVIOR_CHANGE_AC05_fix_steps_use_the_flag(self) -> None:
        for name, text in self.texts().items():
            with self.subTest(skill=name):
                if "implement" in name or "verify" in name:
                    self.assertIn(f"{FLAG} --note", " ".join(text.split()))
                for line in text.splitlines():
                    if "--force" in line:
                        self.assertIn("Never", line, f"{name}: {line}")
