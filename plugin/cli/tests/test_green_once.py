"""Tests for one full green run at a commit proving green for every spec (spec: GREEN-ONCE).

`specone testrun B --phase green --skip-proven` records a `proven_by` green
run, without running the command, when another spec has a clean passing
run of the same command in the same folder at HEAD. A failed run of it at
that commit, or a state file that cannot be read, refuses the reuse and
spoils it for `--no-behavior-change`. The red-green guard ignores reused
runs. The no-behavior fix steps of the skills pass `--skip-proven`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from tests.flow_support import json_out, read_state, spec_md, spec_rel, write_state
from tests.git_support import git
from tests.schema_check import check, load_schema
from tests.support import run_cli
from tests.test_done_lean import sha
from tests.test_plugin_files import normalize
from tests.test_verify_once import (
    APP_CONFIG,
    COPIED,
    OTHER,
    THIRD,
    SharedProofCase,
    clean_run,
    failed_run,
)
from tests.test_workflow import AC1, AC2, SPEC, path_to

SKILLS = Path(__file__).resolve().parents[2] / "skills"
TEMPLATES = Path(__file__).resolve().parents[1] / "src" / "specone" / "templates" / "skills"
IMPL_INDEX = len(path_to("implementing"))
DESIGN = (
    "# Design\n\n## Host plan\n\nNone.\n\n## Tasks\n\n"
    f"- [x] 1.1 Write failing tests (covers: {AC1}, {AC2})\n"
    f"- [x] 1.2 Add it (covers: {AC1}, {AC2}; new pattern: one task)\n"
)
FIX_STEPS = (("implement", "when-stuck.md"), ("verify", "failures.md"))
GREEN_CALL = "`specone testrun <ID> --phase green --skip-proven --json`"


class GreenCase(SharedProofCase):
    """DEMO (spec B) in implementing and other specs in one git project."""

    def project_with(
        self, config: str = APP_CONFIG, *, spec_test: str | None = None, design: str | None = None
    ) -> Path:
        """Commits DEMO (with an optional front matter `test` and design), OTHER and THIRD."""
        extra = {spec_rel(o): spec_md(o) for o in (OTHER, THIRD)}
        extra.update({"tests/test_demo.py": f"# covers {AC1} and {AC2}\n", "src.py": "x = 1\n"})
        if spec_test is not None:
            text = spec_md(SPEC).replace("\nowner: ", f"\ntest: '{spec_test}'\nowner: ", 1)
            extra[spec_rel(SPEC)] = text
        if design is not None:
            extra[spec_rel(SPEC, "design.md")] = design
        root = self.project(config=config, extra=extra)
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        return root

    def implementing(self, root: Path, runs: list[dict[str, Any]] | None = None) -> None:
        """Writes DEMO in implementing with some runs."""
        history = path_to("implementing")
        write_state(root, SPEC, state="implementing", history=history, runs=runs or [])

    def green(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        """Runs `testrun DEMO --phase green --skip-proven [extra] --json`."""
        argv = ["testrun", SPEC, "--phase", "green", "--skip-proven", *extra]
        return json_out([*argv, "--root", str(root)])

    def green_cmd(self, root: Path) -> tuple[int, dict[str, Any]]:
        """Runs the green skip with `--cmd <marker command>`."""
        return self.green(root, "--cmd", self.cmd)

    def assert_ran_green(self, root: Path, before: int, payload: dict[str, Any]) -> None:
        """Asserts the command ran and one own green run was recorded."""
        self.assert_ran(root, before, payload)
        self.assertEqual(read_state(root, SPEC)["runs"][-1]["phase"], "green")


class ReuseAC01Test(GreenCase):
    """GREEN-ONCE-AC01: a clean passing run of another spec is reused as a green run."""

    def test_GREEN_ONCE_AC01_reuse_records_proven_by_green_run(self) -> None:
        # GREEN-ONCE-AC01: not run, exit 0, one green run with B's move_index,
        # matched, clean, proven_by A, copied fields; result names A.
        for phase in ("green", "verify"):
            with self.subTest(phase=phase):
                self.marker.unlink(missing_ok=True)
                root = self.project_with()
                source = clean_run(self.cmd, self.head(root), phase=phase, move_index=3)
                self.other(root, [source])
                self.implementing(root)
                code, payload = self.green_cmd(root)
                self.assertEqual(code, 0, payload)
                self.assertFalse(self.marker.exists(), "the command ran")
                self.assertEqual(payload.get("skipped"), "proven", payload)
                self.assertEqual(payload.get("proven_by"), OTHER, payload)
                self.assertEqual(payload.get("proof"), source, payload)
                runs = read_state(root, SPEC)["runs"]
                self.assertEqual(len(runs), 1, runs)
                record = runs[0]
                self.assertEqual(payload.get("run"), record)
                self.assertEqual(record["phase"], "green")
                self.assertEqual(record["proven_by"], OTHER)
                self.assertIs(record["matched"], True)
                self.assertIs(record["dirty"], False)
                self.assertEqual(record["move_index"], IMPL_INDEX)
                for key in COPIED:
                    self.assertEqual(record[key], source[key], key)
                self.assertEqual(check(payload, load_schema("testrun-1")), [], payload)

    def test_GREEN_ONCE_AC01_text_names_source(self) -> None:
        # GREEN-ONCE-AC01: the text names A, as in VERIFY-ONCE-AC01.
        root = self.project_with()
        self.other(root, [clean_run(self.cmd, self.head(root))])
        self.implementing(root)
        argv = ["testrun", SPEC, "--phase", "green", "--skip-proven", "--cmd", self.cmd]
        code, out, _err = run_cli([*argv, "--root", str(root)])
        self.assertEqual(code, 0, out)
        self.assertIn(OTHER, out)
        self.assertIn("green run", out)

    def test_GREEN_ONCE_AC01_command_is_app_test_never_narrowed(self) -> None:
        # GREEN-ONCE-AC01 (command choice): with no --cmd the app's `test` is
        # used before the front matter `test` and never `test_spec`; the run
        # has no `scope`, and a source of that command is reused.
        config = APP_CONFIG + f"test = '''{self.cmd}'''\ntest_spec = \"false {{id}}\"\n"
        root = self.project_with(config, spec_test="false")
        self.implementing(root)
        code, payload = self.green(root)
        self.assertEqual(code, 0, payload)
        self.assert_ran_green(root, 0, payload)
        self.assertNotIn("scope", read_state(root, SPEC)["runs"][-1])
        self.marker.unlink()
        self.implementing(root)
        self.other(root, [clean_run(self.cmd, self.head(root))])
        code, payload = self.green(root)
        self.assertEqual(payload.get("proven_by"), OTHER, payload)
        self.assertFalse(self.marker.exists(), "the command ran")

    def test_GREEN_ONCE_AC01_own_green_proof_records_nothing(self) -> None:
        # GREEN-ONCE-AC01 (own proof): B's own passing green run at HEAD since
        # implementing is the proof; nothing runs or is recorded.
        root = self.project_with()
        head = self.head(root)
        self.other(root, [clean_run(self.cmd, head)])
        own = clean_run(self.cmd, head, phase="green", move_index=IMPL_INDEX)
        self.implementing(root, [own])
        code, payload = self.green_cmd(root)
        self.assertEqual(code, 0, payload)
        self.assertFalse(self.marker.exists(), "the command ran")
        self.assertEqual(payload.get("skipped"), "proven", payload)
        self.assertNotIn("proven_by", payload)
        self.assertEqual(payload.get("proof"), own)
        self.assertEqual(read_state(root, SPEC)["runs"], [own])

    def test_GREEN_ONCE_AC01_own_proof_reset_by_later_failure(self) -> None:
        # GREEN-ONCE-AC01 (own proof): a later failed run of it, or a run from
        # before implementing began, is no proof: the command runs.
        root = self.project_with()
        head = self.head(root)
        own = clean_run(self.cmd, head, phase="green", move_index=IMPL_INDEX)
        later = failed_run(self.cmd, head, phase="green", move_index=IMPL_INDEX)
        old = clean_run(self.cmd, head, phase="green", move_index=IMPL_INDEX - 1)
        for name, runs in (("later failure", [own, later]), ("old round", [old])):
            with self.subTest(case=name):
                self.marker.unlink(missing_ok=True)
                self.implementing(root, runs)
                code, payload = self.green_cmd(root)
                self.assertEqual(code, 0, payload)
                self.assert_ran_green(root, len(runs), payload)

    def test_GREEN_ONCE_AC01_red_stays_usage_error(self) -> None:
        # GREEN-ONCE-AC01: --skip-proven with --phase red is exit 2.
        root = self.project_with()
        self.implementing(root)
        argv = ["testrun", SPEC, "--phase", "red", "--skip-proven", "--cmd", self.cmd]
        code, payload = json_out([*argv, "--root", str(root)])
        self.assertEqual(code, 2, payload)
        self.assertFalse(self.marker.exists())


class RefuseAC02Test(GreenCase):
    """GREEN-ONCE-AC02: reuse is refused when the run may not cover this spec."""

    def test_GREEN_ONCE_AC02_each_refusal_runs_the_command(self) -> None:
        # GREEN-ONCE-AC02: dirty or unknown source, other commit, other cwd,
        # failed run by any spec, spec-scoped or proven_by source: B runs it.
        cases: dict[str, Any] = {
            "dirty source": lambda h: [(OTHER, [clean_run(self.cmd, h, dirty=True)])],
            "unknown dirty": lambda h: [(OTHER, [clean_run(self.cmd, h, dirty=None)])],
            "other commit": lambda h: [(OTHER, [clean_run(self.cmd, "0" * 40)])],
            "other cwd": lambda h: [(OTHER, [clean_run(self.cmd, h, cwd="sub")])],
            "failed by third": lambda h: [
                (OTHER, [clean_run(self.cmd, h)]),
                (THIRD, [failed_run(self.cmd, h, phase="green")]),
            ],
            "spec scope": lambda h: [
                (OTHER, [clean_run(self.cmd, h, phase="green", scope="spec")])
            ],
            "proven_by": lambda h: [(OTHER, [clean_run(self.cmd, h, proven_by=THIRD)])],
        }
        for name, build in cases.items():
            with self.subTest(case=name):
                self.marker.unlink(missing_ok=True)
                root = self.project_with()
                for spec_id, runs in build(self.head(root)):
                    self.other(root, runs, spec_id)
                self.implementing(root)
                code, payload = self.green_cmd(root)
                self.assertEqual(code, 0, payload)
                self.assert_ran_green(root, 0, payload)

    def test_GREEN_ONCE_AC02_dirty_spec_and_unreadable_state(self) -> None:
        # GREEN-ONCE-AC02: B with uncommitted feature files, or an unreadable
        # state file (named in the text), runs the command.
        for case in ("dirty B", "unreadable"):
            with self.subTest(case=case):
                self.marker.unlink(missing_ok=True)
                root = self.project_with()
                self.other(root, [clean_run(self.cmd, self.head(root))])
                if case == "dirty B":
                    (root / "src.py").write_text("x = 2\n", encoding="utf-8")
                else:
                    (root / spec_rel(THIRD, "state.json")).write_text("{", encoding="utf-8")
                self.implementing(root)
                argv = ["testrun", SPEC, "--phase", "green", "--skip-proven", "--cmd", self.cmd]
                code, out, _err = run_cli([*argv, "--root", str(root)])
                self.assertTrue(self.marker.exists(), out)
                self.assertNotIn("reused", out)
                if case == "unreadable":
                    self.assertIn(spec_rel(THIRD, "state.json"), out)

    def test_GREEN_ONCE_AC02_not_implementing_runs(self) -> None:
        # GREEN-ONCE-AC02: B not in implementing: nothing is reused.
        root = self.project_with()
        head = self.head(root)
        self.other(root, [clean_run(self.cmd, head)])
        own = clean_run(self.cmd, head, phase="green", move_index=IMPL_INDEX)
        self.verifying(root, [own])
        code, payload = self.green_cmd(root)
        self.assertEqual(code, 0, payload)
        self.assert_ran_green(root, 1, payload)


class MoveAC03Test(GreenCase):
    """GREEN-ONCE-AC03: the no-behavior-change move counts an unspoiled reused run."""

    def reused(self) -> Path:
        """DEMO in implementing with the app's test, a red run and a reused green run."""
        config = APP_CONFIG + f"test = '''{self.cmd}'''\n"
        root = self.project_with(config, design=DESIGN)
        head = self.head(root)
        red = clean_run(self.cmd, head, phase="red", exit_code=1, move_index=IMPL_INDEX)
        self.implementing(root, [red])
        self.other(root, [clean_run(self.cmd, head)])
        code, payload = self.green(root)
        self.assertEqual(payload.get("proven_by"), OTHER, payload)
        return root

    def nbc(self, root: Path) -> tuple[int, dict[str, Any]]:
        argv = ["state", "set", SPEC, "reviewing", "--no-behavior-change", "--note", "lint"]
        return self.cli(root, *argv)

    def test_GREEN_ONCE_AC03_reused_run_counts(self) -> None:
        # GREEN-ONCE-AC03: the reused run is B's passing green run.
        root = self.reused()
        code, payload = self.nbc(root)
        self.assertEqual(code, 0, payload)
        self.assertIs(payload["moved"], True)

    def test_GREEN_ONCE_AC03_failed_run_spoils(self) -> None:
        # GREEN-ONCE-AC03: a failed run of it at that commit, recorded after
        # the reuse, spoils it: green_missing naming that spec.
        root = self.reused()
        head = self.head(root)
        self.other(root, [failed_run(self.cmd, head, phase="green")], THIRD)
        code, payload = self.nbc(root)
        self.assertEqual(code, 1, payload)
        refusal = self.refusal(payload, "green_missing")
        self.assertIn(THIRD, refusal["message"])

    def test_GREEN_ONCE_AC03_unreadable_state_spoils(self) -> None:
        # GREEN-ONCE-AC03: an unreadable state file spoils it; the message names it.
        root = self.reused()
        (root / spec_rel(THIRD, "state.json")).write_text("{", encoding="utf-8")
        code, payload = self.nbc(root)
        self.assertEqual(code, 1, payload)
        refusal = self.refusal(payload, "green_missing")
        self.assertIn(spec_rel(THIRD, "state.json"), refusal["message"])

    def test_GREEN_ONCE_AC03_red_green_guard_ignores_reused_run(self) -> None:
        # GREEN-ONCE-AC03: a proven_by green run never satisfies the red-green
        # guard: a plain move is refused with red_green_missing.
        root = self.reused()
        code, payload = self.cli(root, "state", "set", SPEC, "reviewing", "--note", "x")
        self.assertEqual(code, 1, payload)
        self.refusal(payload, "red_green_missing")


class SkillsAC04Test(GreenCase):
    """GREEN-ONCE-AC04: the no-behavior fix steps reuse the green run."""

    def test_GREEN_ONCE_AC04_fix_steps_pass_skip_proven(self) -> None:
        # GREEN-ONCE-AC04: both fix steps (and portable copies) run the green
        # call with --skip-proven and treat skipped proven as a pass.
        from specone.tools import render_portable

        for skill, part in FIX_STEPS:
            with self.subTest(skill=skill):
                text = normalize((SKILLS / skill / part).read_text(encoding="utf-8"))
                self.assertIn(GREEN_CALL, text)
                self.assertIn('`"skipped": "proven"`', text)
                portable = TEMPLATES / f"specone-{skill}" / part
                rendered = render_portable(SKILLS / skill)[part].decode("utf-8")
                self.assertEqual(portable.read_text(encoding="utf-8"), rendered)

    def test_GREEN_ONCE_AC04_no_other_green_run_skips(self) -> None:
        # GREEN-ONCE-AC04: no other skill file runs a green run with --skip-proven.
        found = []
        pattern = re.compile(r"--phase green[^`]*--skip-proven")
        for path in sorted(SKILLS.rglob("*.md")):
            if pattern.search(normalize(path.read_text(encoding="utf-8"))):
                found.append(path.relative_to(SKILLS).as_posix())
        self.assertEqual(found, sorted(f"{s}/{p}" for s, p in FIX_STEPS))
