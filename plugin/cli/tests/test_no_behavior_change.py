"""Tests for `--no-behavior-change` (spec: NO-BEHAVIOR-CHANGE).

It waives only the red/green guard on the move out of `implementing`, still
needs a passing green run, is recorded, and replaces `--force` in the fix
steps of the skills.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.flow_support import read_state, spec_rel, with_parts, write_state
from tests.git_support import git, git_env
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

    def task_commits(self, root: Path, *tasks: str) -> None:
        """Commits the project, then one task commit per task (TASK-REVIEW-SINCE)."""
        env = git_env()
        git(root, "init", "-q", "-b", "main", env=env)
        git(root, "add", "-A", env=env)
        git(root, "commit", "-q", "-m", "base", env=env)
        for task in tasks:
            (root / "src").mkdir(exist_ok=True)
            (root / "src" / f"t{task}.py").write_text("x = 1\n", encoding="utf-8")
            git(root, "add", "-A", env=env)
            git(root, "commit", "-q", "-m", f"feat({SPEC}): {task}\n\nTask: {task}", env=env)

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
        self.task_commits(root, "1.2", "1.3")  # this build's tasks (TASK-REVIEW-SINCE)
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
            found[name] = with_parts(REPO / "plugin/skills" / name / "SKILL.md")
            portable = (
                REPO / "plugin/cli/src/specone/templates/skills" / f"specone-{name}" / "SKILL.md"
            )
            found[f"specone-{name}"] = with_parts(portable)
        return found

    def test_NO_BEHAVIOR_CHANGE_AC05_fix_steps_use_the_flag(self) -> None:
        for name, text in self.texts().items():
            with self.subTest(skill=name):
                if "implement" in name or "verify" in name:
                    self.assertIn(f"{FLAG} --note", " ".join(text.split()))
                for line in text.splitlines():
                    if "--force" in line:
                        self.assertIn("Never", line, f"{name}: {line}")


class ReviewFixesTest(FlagCase):
    """NO-BEHAVIOR-CHANGE-AC01 to NO-BEHAVIOR-CHANGE-AC05: cases the reviews found."""

    def test_NO_BEHAVIOR_CHANGE_AC02_green_missing_lists_other_refusals(self) -> None:
        root = self.implementing(runs=[])
        two = DESIGN + f"- [x] 1.3 Add more (covers: {AC1}; new pattern: second task)\n"
        (root / spec_rel(SPEC, "design.md")).write_text(two, encoding="utf-8")
        self.task_commits(root, "1.2", "1.3")  # this build's tasks (TASK-REVIEW-SINCE)
        before = read_state(root, SPEC)
        code, payload = self.nbc(root)
        self.assertEqual(code, 1, payload)
        codes = self.codes(payload["refusals"])
        self.assertIn("green_missing", codes)
        self.assertIn("task_review_missing", codes)
        self.assertNotIn("red_green_missing", codes)
        self.assertEqual(read_state(root, SPEC), before)

    def test_NO_BEHAVIOR_CHANGE_AC01_quick_lane_to_verifying(self) -> None:
        root = self.implementing()
        state = read_state(root, SPEC)
        state["lane"] = "quick"
        (root / spec_rel(SPEC, "state.json")).write_text(json.dumps(state), encoding="utf-8")
        code, payload = self.cli(
            root, "state", "set", SPEC, "verifying", FLAG, "--note", "lint fix"
        )
        self.assertEqual(code, 0, payload)
        self.assertIs(read_state(root, SPEC)["history"][-1]["no_behavior_change"], True)

    def test_NO_BEHAVIOR_CHANGE_AC03_nothing_written_and_no_config(self) -> None:
        root = self.implementing(runs=[])
        before = read_state(root, SPEC)
        self.nbc(root)
        self.assertEqual(read_state(root, SPEC), before)
        # No configured test command: no green run can count.
        bare = self.project(config="", extra={"tests/test_demo.py": f"# {AC1} {AC2}\n"})
        (bare / spec_rel(SPEC, "design.md")).write_text(DESIGN, encoding="utf-8")
        history = path_to("implementing")
        write_state(
            bare,
            SPEC,
            state="implementing",
            history=history,
            runs=[run("green", matched=True, move_index=len(history))],
        )
        code, payload = self.nbc(bare)
        self.assertEqual(code, 1, payload)
        self.assertIn("green_missing", self.codes(payload["refusals"]))

    def test_NO_BEHAVIOR_CHANGE_AC03_dirty_green_run_does_not_count(self) -> None:
        history = path_to("implementing")
        dirty = run("green", matched=True, move_index=len(history))
        dirty["dirty"] = True
        root = self.implementing(runs=[dirty])
        code, payload = self.nbc(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("green_missing", self.codes(payload["refusals"]))

    def test_NO_BEHAVIOR_CHANGE_AC04_messages_blank_note_nothing_written(self) -> None:
        from tests.support import run_cli

        root = self.implementing()
        before = read_state(root, SPEC)
        cases = {
            "--note": ["state", "set", SPEC, "reviewing", FLAG, "--note", "  "],
            "--force": ["state", "set", SPEC, "reviewing", FLAG, "--force", "--note", "x"],
            "implementing": ["state", "set", SPEC, "cancelled", FLAG, "--note", "x"],
        }
        for word, argv in cases.items():
            with self.subTest(case=word):
                code, out, err = run_cli(["--root", str(root), *argv])
                self.assertEqual(code, 2, out + err)
                self.assertIn(word, out + err)
                self.assertEqual(read_state(root, SPEC), before)
        write_state(root, SPEC, state="reviewing", history=path_to("reviewing"))
        moved = read_state(root, SPEC)
        code, _payload = self.cli(root, "state", "set", SPEC, "verifying", FLAG, "--note", "x")
        self.assertEqual(code, 2)
        self.assertEqual(read_state(root, SPEC), moved)


class SkillStepsAC05Test(SkillsAC05Test):
    """NO-BEHAVIOR-CHANGE-AC05: the step order and the actor; the spec skill too."""

    def test_NO_BEHAVIOR_CHANGE_AC05_green_run_then_move_by_specone(self) -> None:
        for name, text in self.texts().items():
            if "review" in name:
                continue
            with self.subTest(skill=name):
                flat = " ".join(text.split())
                move = flat.index(f"--by specone {FLAG} --note")
                self.assertIn("green", flat[max(0, move - 600) : move])

    def test_NO_BEHAVIOR_CHANGE_AC05_spec_skill_and_wording(self) -> None:
        for path in (
            REPO / "plugin/skills/spec/SKILL.md",
            REPO / "plugin/cli/src/specone/templates/skills/specone-spec/SKILL.md",
            REPO / "plugin/skills/verify/SKILL.md",
        ):
            text = with_parts(path)
            with self.subTest(path=path.name):
                for line in text.splitlines():
                    if "--force" in line:
                        self.assertIn("Never", line, line)
                self.assertNotIn("forced fixes", text)


class CommitFirstAC05Test(SkillsAC05Test):
    """NO-BEHAVIOR-CHANGE-AC05: the fix is committed before its green run counts."""

    def test_NO_BEHAVIOR_CHANGE_AC05_commit_before_green(self) -> None:
        for name, text in self.texts().items():
            if "review" in name:
                continue
            with self.subTest(skill=name):
                flat = " ".join(text.split())
                move = flat.index(f"--by specone {FLAG} --note")
                step = flat[max(0, move - 700) : move]
                self.assertIn("commit", step)
                self.assertLess(step.rindex("commit"), step.rindex("green"))


class SpecScopedGreenAC03Test(FlagCase):
    """NO-BEHAVIOR-CHANGE-AC03: a spec-scoped green run counts (RUN-SCOPE)."""

    def scoped(self, **fields: Any) -> list[dict[str, Any]]:
        green = run("green", matched=True, move_index=len(path_to("implementing")))
        green.update(command="make test-spec SPEC=DEMO", **fields)
        return [green]

    def test_NO_BEHAVIOR_CHANGE_AC03_scope_spec_green_counts(self) -> None:
        root = self.implementing(runs=self.scoped(scope="spec"))
        code, payload = self.nbc(root)
        self.assertEqual(code, 0, payload)

    def test_NO_BEHAVIOR_CHANGE_AC03_test_spec_hash_green_counts(self) -> None:
        from specone.workflow import command_sha256

        sha = command_sha256("make test-spec SPEC=DEMO")
        root = self.implementing(runs=self.scoped(command_sha256=sha))
        config = APP_TEST_CONFIG + 'test_spec = "make test-spec SPEC={id}"\n'
        (root / ".specone/config.toml").write_text(config, encoding="utf-8")
        code, payload = self.nbc(root)
        self.assertEqual(code, 0, payload)

    def test_NO_BEHAVIOR_CHANGE_AC03_refusal_names_spec_scoped_command(self) -> None:
        root = self.implementing(runs=[])
        _code, payload = self.nbc(root)
        refusal = next(r for r in payload["refusals"] if r["code"] == "green_missing")
        self.assertIn(f"specone testrun {SPEC} --phase green", refusal["message"])
