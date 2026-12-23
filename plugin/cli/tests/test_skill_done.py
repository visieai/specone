"""Tests for the internal done step (spec: SKILL-DONE).

Every test name carries the AC it covers. What a model writes and asks is
proved by the agent evals in `evals/done/` (D0022), which need a live AI tool
and the agent runner (QA-MASS-AC04). These tests check what is deterministic:
the CLI calls the skill relies on (state, next, the done guard, context,
stack detect, metrics record, findings waive), the skill and agent text, the
change-note template, the eval scenarios and their setup.

AC IDs of the made-up eval spec `TODO-IMPORTANT` are never written out, so
specone's own trace does not read them as mentions of a real spec.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

from tests.eval_kinds import runner_kinds
from tests.flow_support import (
    ac_ids,
    design_md,
    json_out,
    parts_text,
    portable_skill_text,
    spec_md,
    spec_rel,
    with_parts,
)
from tests.support import POSIX_ONLY, PY, make_project
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields
from tests.test_skill_spec import section

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL = REPO / "plugin" / "skills" / "done" / "SKILL.md"
AGENT = REPO / "plugin" / "agents" / "knowledge-curator.md"
TEMPLATE = REPO / "plugin" / "templates" / "change-note.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-done"
EVALS = REPO / "evals" / "done"
SEEDS = REPO / "evals" / "seeds"
TOOLS = REPO / "evals" / "tools"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
RUNNER = REPO / "evals" / "agent" / "runner.py"
SPEC_FILE = REPO / "specs" / "features" / "skill-done" / "spec.md"

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
TODO = "TODO-IMPORTANT"
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
RUNNER_KINDS = runner_kinds()  # the runner's one list (QA-MASS-AC04)
UNSUPPORTED_KEYS = {"base_unchanged", "summary_max_words", "uncommitted", "read_only"}
STEP_LABELS = (
    "**Preflight.**",
    "**Spec.**",
    "**Change note.**",
    "**Knowledge (required).**",
    "**Stack.**",
    "**Metrics.**",
    "**PR text.**",
    "**Move to done.**",
)
DONE_CALL = '`specone state set <ID> done --by specone --note "done" --json`'
DETECT_CALL = "`specone stack detect --app <app> --json`"
WRITE_CALL = "`specone stack detect --app <app> --write --confirmed --json`"
PR_SECTIONS = (
    "What changed",
    "Acceptance criteria",
    "Red and green",
    "Review",
    "Waivers",
    "Change note",
)


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return with_parts(path)


def steps() -> str:
    """Returns the done skill's Steps section, whitespace collapsed.

    Returns:
        The normalized section text.
    """
    return normalize(section(read(SKILL), "Steps") + "\n" + parts_text(SKILL))


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every done eval scenario.

    Returns:
        File stem to the parsed TOML.
    """
    return {path.stem: tomllib.loads(read(path)) for path in sorted(EVALS.glob("*.toml"))}


def checks(name: str, kind: str) -> list[dict[str, Any]]:
    """Lists the checks of one kind in one scenario.

    Args:
        name: The scenario file stem.
        kind: The check kind.

    Returns:
        The checks, in file order.
    """
    return [c for c in scenarios()[name]["checks"] if c["kind"] == kind]


def spec_ac_ids() -> list[str]:
    """Lists the AC IDs the SKILL-DONE spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-DONE-AC\d{2}):", read(SPEC_FILE), re.MULTILINE)


def runner() -> ModuleType:
    """Loads the agent eval runner as a module (its setup is reused).

    Returns:
        The loaded module.
    """
    name = "specone_agent_runner_done"
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(name, RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Python 3.11 dataclasses look the module up in sys.modules.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def agent_front() -> dict[str, str]:
    """Reads the curator's front matter as flat `key: value` lines.

    Returns:
        Field name to its raw value.
    """
    match = re.match(r"\A---\n(.*?)\n---\n", read(AGENT), re.DOTALL)
    assert match is not None
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


class LightModelDoneAC02Test(unittest.TestCase):
    """SKILL-DONE-AC02 (faster-specone item 5): the knowledge-curator runs on the light model."""

    def test_SKILL_DONE_AC02_curator_started_with_light_model(self) -> None:
        text = " ".join((REPO / "plugin" / "skills" / "done" / "SKILL.md").read_text().split())
        self.assertIn("with the model `[models] light`", text)


class DoneCase(unittest.TestCase):
    """A project with spec `DEMO` (app `proj`) brought to `verifying`."""

    def build(self, *, tests: str | None = None, extra: dict[str, str] | None = None) -> None:
        """Writes the project and moves `DEMO` to `verifying` as the runner does.

        Args:
            tests: The text of `tests/test_demo.py`; default cites both ACs.
            extra: More files to write.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        # CLI-WORKFLOW-AC03 (D0051 A6): done needs a configured test command;
        # the app `test` matches the verify run recorded below.
        command = f"{PY} -c pass"
        files = {
            ".specone/config.toml": (
                f'[[apps]]\nname = "proj"\npath = "."\ntest = {json.dumps(command)}\n'
            ),
            spec_rel(SPEC): spec_md(SPEC, app="proj"),
            spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
            "tests/test_demo.py": tests if tests is not None else f"# covers: {AC1}, {AC2}\n",
            "src/app.py": "print('hello')\n",
            **(extra or {}),
        }
        self.root = make_project(tmp / "proj", files)
        self.ok("state", "set", SPEC, "spec_review", "--by", "eval")
        self.ok("approve", SPEC, "--by", "eval")
        for step in ("planned", "implementing", "reviewing", "verifying"):
            self.ok("state", "set", SPEC, step, "--by", "eval", "--note", "setup", "--force")
        # CLI-WORKFLOW-AC03 (item 29): the done guard needs a verify run and a review.
        self.ok("testrun", SPEC, "--phase", "verify", "--cmd", command)
        (tmp / "review.json").write_text("[]", encoding="utf-8")
        for lens in ("spec-compliance", "security"):  # the end review has two lenses
            self.ok("findings", "add", SPEC, "--lens", lens, "--input", str(tmp / "review.json"))

    def cli(self, *argv: str) -> tuple[int, dict[str, Any]]:
        """Runs one CLI call in the project with `--json`.

        Args:
            *argv: Arguments after `specone`.

        Returns:
            The exit code and the payload.
        """
        return json_out([*argv, "--root", str(self.root)])

    def ok(self, *argv: str) -> dict[str, Any]:
        """Runs one CLI call and checks it exits 0.

        Args:
            *argv: Arguments after `specone`.

        Returns:
            The payload.
        """
        code, payload = self.cli(*argv)
        self.assertEqual(code, 0, payload)
        return payload

    def add_finding(self, severity: str) -> None:
        """Records one security finding `F1` of the given severity.

        Args:
            severity: The finding's severity.
        """
        item = {
            "severity": severity,
            "slug": "unsafe-input",
            "file": "src/app.py",
            "line": 1,
            "ac": None,
            "summary": "Input reaches print unchecked.",
            "evidence": "src/app.py:1 prints it.",
            "verified": False,
        }
        path = self.root.parent / "input.json"
        path.write_text(json.dumps([item]), encoding="utf-8")
        self.ok("findings", "add", SPEC, "--lens", "security", "--input", str(path))
        path.write_text("[]", encoding="utf-8")
        self.ok("findings", "add", SPEC, "--lens", "spec-compliance", "--input", str(path))

    def done(self) -> tuple[int, dict[str, Any]]:
        """Runs the done move the way the skill does.

        Returns:
            The exit code and the payload.
        """
        self.cli("knowledge", "record", SPEC, "--nothing-new", "--reason", "x")
        return self.cli("state", "set", SPEC, "done", "--by", "specone", "--note", "done")


# --- AC01: spec, change note, move to done ------------------------------------


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-DONE-AC01: the skill is final, ordered, and never forces or pushes."""

    def test_SKILL_DONE_AC01_skill_is_final_and_shared_blocks_exact(self) -> None:
        # SKILL-DONE-AC01: no draft note; internal step front matter; shared
        # blocks; the portable rule; the generated portable copy.
        text = read(SKILL)
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "user-invocable", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "done")
        self.assertEqual(metadata, {"spec": "SKILL-DONE"})
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertTrue(is_internal(text))
        flat = normalize(text)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-step"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        self.assertIn(
            "If this skill is named `specone-done`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat,
        )
        copy = (PORTABLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("done"))
        self.assertEqual(read(PORTABLE / "references" / "change-note.md"), read(TEMPLATE))
        self.assertEqual(read(PORTABLE / "references" / "knowledge-curator.md"), read(AGENT))

    def test_SKILL_DONE_AC01_steps_in_order_move_last(self) -> None:
        # SKILL-DONE-AC01: preflight (state get, fix blockers), then spec, change
        # note, knowledge, stack, metrics, PR text, and the move to done last.
        text = steps()
        positions = [text.index(label) for label in STEP_LABELS]
        self.assertEqual(positions, sorted(positions))
        for needle in (
            "`specone state get <ID> --json`",
            "the state must be `verifying`",
            "`specone next <ID> --json`",
            "`fix blockers`",
            "write nothing",
            "`/specone:spec <ID>`",
            "`status: active`",
            "`last_reviewed: <today>`",
            "`- <today>: Done (<lane> lane); change note changes/<file>.`",
            "`changes/<YYYY-MM-DD>-<slug>.md`",
            "`trace`",  # COMMAND-CONSISTENCY-AC05: from the one context call, no trace call
            "`{{TITLE}}`, `{{ID}}`, `{{DATE}}` and `{{SPEC_PATH}}`",
            DONE_CALL,
            "the spec stays in `verifying`",
            "the next `/specone:spec <ID>` runs verify again",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertLess(text.index("`fix blockers`"), text.index("`status: active`"))
        self.assertGreater(text.index(DONE_CALL), text.index("**PR text.**"))

    def test_SKILL_DONE_AC01_never_force_push_or_commit(self) -> None:
        # SKILL-DONE-AC01, SKILL-DONE-AC04: never --force, never push, never a
        # PR command; it commits only after the move to done (recheck round 3);
        # validate is the guard's job (P14-17).
        flat = normalize(read(SKILL))
        for needle in (
            "Never pass `--force`",
            "Never run `git push`, `gh pr create` or any other command that opens a PR",
            # FLOW-TRIM-AC06: done commits before the move (step 7), then amends (step 8).
            "Commit only in steps 7 and 8",
            "nothing to commit",
            "`docs(<ID>): done, change note and knowledge`",
            "`<spec folder>/state.json`",
            "Never stage another path",
            "Branch `<branch>` is ready (the spec's branch, such as `feat/<id-lower>`): "
            # v0.31: the PR title is pr.md's first line, the rest its description.
            "push it and open a PR titled with the first line of "
            "`specs/features/<id-lower>/pr.md`, the rest as the description.",
            "do not run it a third time",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        self.assertNotIn("--from-state", flat)
        self.assertIsNone(re.search(r"specone validate <ID>[^`]*--json`", flat))

    def test_SKILL_DONE_AC01_rerun_rule_in_skill_text(self) -> None:
        # SKILL-DONE-AC01: a re-run after a refused guard replaces today's Done
        # History line and rewrites the change note; never two of either.
        text = steps()
        for needle in (
            "**Re-run.**",
            'a History line of today that starts with "Done" is replaced, not added again',
            "rewritten under today's name",
            "never leaves two notes",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_DONE_AC01_change_note_template_placeholders_exist(self) -> None:
        # SKILL-DONE-AC01: the template has the four placeholders and sections the
        # skill fills.
        text = read(TEMPLATE)
        for placeholder in ("{{TITLE}}", "{{ID}}", "{{DATE}}", "{{SPEC_PATH}}"):
            self.assertIn(placeholder, text)
        heads = re.findall(r"^## (.+)$", text, re.MULTILINE)
        self.assertEqual(
            heads,
            ["What changed", "Acceptance criteria", "Decisions made during the work", "Follow-ups"],
        )

    def test_SKILL_DONE_AC01_return_envelope(self) -> None:
        # SKILL-DONE-AC01: the return to /specone:build and the refused status.
        flat = normalize(section(read(SKILL), "Finish"))
        self.assertIn(
            '`{"step": "done", "status": "ok" | "refused" | "stopped", "summary": "<= 300 '
            'words", "next": "<from specone next>"}`',
            flat,
        )
        self.assertIn("List the files this step wrote", flat)


class FillAC01Test(unittest.TestCase):
    """SKILL-DONE-AC01 (step-1-7 item 9): done fills `code:` and `tests:` with the CLI."""

    def test_SKILL_DONE_AC01_runs_map_fill_before_change_note(self) -> None:
        flat = normalize(read(SKILL))
        self.assertIn("Then run `specone map --fill <ID> --json`.", flat)
        self.assertIn("never edit those two lists by hand", flat)
        self.assertLess(flat.index("specone map --fill <ID>"), flat.index("**Change note.**"))


class CliAC01Test(DoneCase):
    """SKILL-DONE-AC01: the CLI calls behind the spec edit and the done guard."""

    def test_SKILL_DONE_AC01_status_history_edit_keeps_approval_fresh(self) -> None:
        # SKILL-DONE-AC01: `status: active`, `last_reviewed` and a History line
        # are not AC lines, so the approval stays fresh and the guard passes.
        self.build()
        path = self.root / spec_rel(SPEC)
        text = read(path).replace("status: draft\n", "status: active\nlast_reviewed: 2026-12-01\n")
        text += "- 2026-12-01: Done (full lane); change note changes/2026-12-01-demo.md.\n"
        path.write_text(text, encoding="utf-8")
        code, payload = self.cli("validate", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("approval_stale", {i["code"] for i in payload["issues"]})
        code, payload = self.done()
        self.assertEqual((code, payload["moved"]), (0, True), payload)

    def test_SKILL_DONE_AC01_guard_refuses_untested_ac_state_stays_verifying(self) -> None:
        # SKILL-DONE-AC01: an AC without a test: `done_validate` refusal, the
        # spec stays in `verifying`; validate names the AC.
        self.build(tests=f"# covers: {AC1}\n")
        code, payload = self.done()
        self.assertNotEqual(code, 0)
        self.assertEqual([r["code"] for r in payload["refusals"]], ["done_validate"])
        self.assertIn("untested_ac", payload["refusals"][0]["message"])
        self.assertEqual(self.ok("state", "get", SPEC)["state"], "verifying")
        code, payload = self.cli("validate", SPEC, "--require-tests")
        self.assertIn(AC2, " ".join(i["message"] for i in payload["issues"]))

    def test_SKILL_DONE_AC01_guard_refuses_open_blocker_and_next_says_fix_blockers(
        self,
    ) -> None:
        # SKILL-DONE-AC01 (P14-14): an open blocker: `next` says `fix blockers`
        # with the finding ID, and the guard refuses (not forceable).
        self.build()
        self.add_finding("blocker")
        nxt = self.ok("next", SPEC)
        self.assertEqual(nxt["action"], "fix blockers")
        self.assertIn("F1", nxt["reason"])
        self.assertEqual(nxt["command"], f"/specone:spec {SPEC}")
        code, payload = self.done()
        self.assertNotEqual(code, 0)
        refusal = payload["refusals"][0]
        self.assertEqual((refusal["code"], refusal["forceable"]), ("open_blockers", False))
        self.assertEqual(self.ok("state", "get", SPEC)["state"], "verifying")

    def test_SKILL_DONE_AC01_guard_passes_moves_to_done(self) -> None:
        # SKILL-DONE-AC01: every AC tested, no blocker: the move succeeds without
        # --force and is recorded with the skill's note.
        self.build()
        code, payload = self.done()
        self.assertEqual(code, 0, payload)
        last = self.ok("state", "get", SPEC)["history"][-1]
        self.assertEqual(
            (last["from"], last["to"], last["note"], last["forced"]),
            ("verifying", "done", "done", False),
        )


# --- AC02: knowledge ---------------------------------------------------------


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-DONE-AC02: knowledge proposals, approval per item, app scope only."""

    def test_SKILL_DONE_AC02_quick_lane_question_and_no_updates_text(self) -> None:
        # SKILL-DONE-AC02 (owner plan 2026-12-02, C1 and C4): both lanes run the
        # curator; nothing is asked; the step is recorded; the exact "no knowledge
        # updates" line when nothing is new.
        text = steps()
        for needle in (
            "`specone:knowledge-curator` agent in update mode, in both lanes",
            "Then, without asking:",
            'print exactly "no knowledge updates"',
            "`<!-- source: <source>, updated: <today> -->`",
            "The CLI refuses done without this record.",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_DONE_AC02_common_scope_never_written(self) -> None:
        # SKILL-DONE-AC02: scope app or common per item; app items under the
        # app's folder; common items only shown as a proposal.
        text = steps()
        for needle in (
            "Write each `app` item into `.specone/knowledge/apps/<app>/`",
            "Show `common` items as a proposal only",
            "Write nothing in `.specone/knowledge/common`",
            "`file_over_budget`",
            "shorten that file",
            "`knowledge_source_missing`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_DONE_AC02_budget_checked_by_the_cli_after_writing(self) -> None:
        # SKILL-DONE-AC02: the CLI, not the agent, measures the written files.
        text = normalize(read(SKILL.parent / "knowledge.md"))
        self.assertIn("After writing the knowledge files, run `specone context <ID> --json`", text)

    def test_SKILL_DONE_AC02_agent_update_mode_scope_and_max_turns(self) -> None:
        # SKILL-DONE-AC02 (P15-15, plan C3): curator read-only with maxTurns 80
        # (IMPLEMENTER-WORDING-AC05);
        # update-mode items carry a scope and a real `<path>:<line>` source.
        fields = agent_front()
        self.assertEqual(fields["tools"], "Read, Grep, Glob")
        self.assertEqual(fields["maxTurns"], "80")
        flat = normalize(read(AGENT))
        self.assertIn('"scope": "app" | "common"', flat)
        self.assertIn("Give each item a `scope`", flat)
        self.assertIn("`<!-- source: <path>:<line>, updated: <date> -->`", flat)


class CliAC02Test(DoneCase):
    """SKILL-DONE-AC02: `specone context` gives the knowledge paths and the budget warning."""

    def test_SKILL_DONE_AC02_context_gives_knowledge_paths_and_budget_warning(self) -> None:
        # SKILL-DONE-AC02: the app's knowledge files are listed; a file over the
        # budget (default 1,500 tokens) gets a `file_over_budget` warning.
        big = "word " * 1600 * 4
        self.build(
            extra={
                ".specone/knowledge/apps/proj/domain.md": "# Domain\n\n- A todo has a title.\n",
                ".specone/knowledge/apps/proj/lessons.md": f"# Lessons\n\n{big}\n",
            }
        )
        payload = self.ok("context", SPEC)
        paths = [k["path"] for k in payload["knowledge"]]
        self.assertIn(".specone/knowledge/apps/proj/domain.md", paths)
        over = [w for w in payload["warnings"] if w["code"] == "file_over_budget"]
        self.assertEqual([w["file"] for w in over], [".specone/knowledge/apps/proj/lessons.md"])
        self.assertIn("1500", over[0]["message"])


# --- AC03: stack re-detect -------------------------------------------------


class SkillTextAC03Test(unittest.TestCase):
    """SKILL-DONE-AC03: detect without --write, show changes, write after a yes."""

    def test_SKILL_DONE_AC03_write_confirmed_only_after_yes_in_text(self) -> None:
        # SKILL-DONE-AC03 (owner plan 2026-12-02, C1): the read call, the line
        # format, then the write call without a question; nothing when unchanged.
        text = steps()
        for needle in (
            f"{DETECT_CALL} (no `--write`)",
            "`<name>: <old> -> <new> (<source>)`",
            WRITE_CALL,
            "Empty `changed`: write nothing.",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertLess(text.index(DETECT_CALL), text.index(WRITE_CALL))


class CliAC03Test(unittest.TestCase):
    """SKILL-DONE-AC03: `stack detect` without `--write` reports and writes nothing."""

    def test_SKILL_DONE_AC03_stack_detect_without_write_reports_changed(self) -> None:
        # SKILL-DONE-AC03: after a runtime bump, `changed` lists old, new and
        # source, and `stack.md` stays as it was until `--write --confirmed`.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = tmp / "proj"
        shutil.copytree(
            FIXTURES / "node-npm-next", root, ignore=shutil.ignore_patterns("expected.json")
        )
        code, payload = json_out(["init", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        argv = ["stack", "detect", "--write", "--confirmed", "--root", str(root)]
        self.assertEqual(json_out(argv)[0], 0)
        stack = root / ".specone" / "knowledge" / "apps" / "proj" / "stack.md"
        before = read(stack)
        docker = root / "Dockerfile"
        docker.write_text(read(docker).replace("node:26.13.1", "node:26.14.0"), encoding="utf-8")
        code, payload = json_out(["stack", "detect", "--app", "proj", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            payload["apps"][0]["changed"],
            [{"name": "node", "old": "26.13.1", "new": "26.14.0", "source": "Dockerfile:1"}],
        )
        self.assertEqual(read(stack), before)
        code, payload = json_out([*argv[:2], "--app", "proj", *argv[2:]])
        self.assertEqual(code, 0, payload)
        self.assertIn("26.14.0", read(stack))


# --- AC04: metrics and PR text ------------------------------------------------


class SkillTextAC04Test(unittest.TestCase):
    """SKILL-DONE-AC04: metrics record, then pr.md with fixed sections."""

    def test_SKILL_DONE_AC04_pr_sections_named_in_skill(self) -> None:
        # SKILL-DONE-AC04: metrics record before pr.md; every section named;
        # empty sections still written; waivers from review.sarif suppressions.
        text = steps()
        self.assertIn("`specone metrics record <ID> --json`", text)
        self.assertLess(text.index("`specone metrics record <ID> --json`"), text.index("`pr.md`"))
        for name in PR_SECTIONS:
            with self.subTest(section=name):
                self.assertIn(f"`## {name}`", text)
        for needle in (
            '"Waivers: none"',
            "`review_text`",  # PR-TEXT-FROM-METRICS-AC02: the CLI's line, not a count
            "`suppressions`",
            "`review.sarif`",
            "`feat(<ID>): <title>`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


class CliAC04Test(DoneCase):
    """SKILL-DONE-AC04: the metrics file and the waiver data the PR text reads."""

    def test_SKILL_DONE_AC04_metrics_record_writes_file(self) -> None:
        # SKILL-DONE-AC04: `metrics record` writes `<specs_dir>/<id>/metrics.json`
        # with the summary the PR text uses.
        self.build()
        self.add_finding("minor")
        payload = self.ok("metrics", "record", SPEC)
        path = self.root / spec_rel(SPEC, "metrics.json")
        self.assertTrue(path.is_file())
        summary = payload["summary"]
        self.assertEqual(summary["findings"]["by_severity"]["minor"], 1)
        self.assertEqual(summary["findings"]["by_lens"], {"security": 1})
        self.assertEqual((summary["acs"], summary["tested_acs"]), (2, 2))

    def test_SKILL_DONE_AC04_sarif_waiver_has_reason_for_pr_text(self) -> None:
        # SKILL-DONE-AC04: a waived finding carries who, why and a suppression in
        # `review.sarif`, and a waived blocker no longer stops the guard.
        self.build()
        self.add_finding("blocker")
        reason = "Internal tool; no user input reaches it."
        self.ok(
            "findings", "waive", SPEC, "F1", "--type", "wont-fix", "--by", "Ann", "--reason", reason
        )
        sarif = json.loads(read(self.root / spec_rel(SPEC, "review.sarif")))
        result = sarif["runs"][0]["results"][0]
        self.assertEqual(result["suppressions"][0]["justification"], reason)
        self.assertEqual(result["properties"]["waiver"]["by"], "Ann")
        self.assertEqual(result["properties"]["slug"], "unsafe-input")
        self.assertEqual(self.done()[0], 0)


# --- scenarios ---------------------------------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-DONE-AC01 to AC04: eval scenarios."""

    def test_SKILL_DONE_AC01_scenarios_well_formed_and_cover_every_ac(self) -> None:
        # SKILL-DONE-AC01..AC04: 9 scenarios; each parses, names itself, covers
        # only this spec's ACs, 5 runs at 0.8, no draft note, node-npm-next,
        # existing seeds and tools, only runner setup fields and check kinds;
        # the code goes on the spec branch with seed-on-branch; every AC covered.
        found = scenarios()
        self.assertEqual(len(found), 9)
        ids = set(spec_ac_ids())
        self.assertEqual(len(ids), 4)
        covered: set[str] = set()
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = read(EVALS / f"{stem}.toml")
                self.assertNotIn("DRAFT", raw)
                self.assertIsNone(re.search(rf"{TODO}-AC\d\d", raw))
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "done")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                covered |= set(data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertEqual(data["fixture"], "node-npm-next")
                setup = data["setup"]
                self.assertLessEqual(set(setup), SUPPORTED_SETUP)
                for seed in setup["seeds"]:
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                commands = " ".join(setup.get("commands", []))
                self.assertIn(
                    "{eval_tools}/seed-on-branch feat/todo-important "
                    "todo-important-tests todo-important-code",
                    commands,
                )
                for tool in re.findall(r"\{eval_tools\}/(\S+)", commands):
                    self.assertTrue((TOOLS / tool).is_file(), tool)
                for item in data["checks"]:
                    self.assertIn(item["kind"], RUNNER_KINDS)
                    self.assertFalse(set(item) & UNSUPPORTED_KEYS, item)
                    if "max" in item or "count_max" in item:
                        self.assertTrue("min" in item or "count_min" in item, item)
                    for key in ("match", "not_match", "pattern", "output_match"):
                        if key in item:
                            re.compile(item[key])
        self.assertEqual(covered, ids)

    def test_SKILL_DONE_AC01_scenario_checks(self) -> None:
        # SKILL-DONE-AC01: 02 never forces and stays in verifying; 07 (P14-14)
        # names the blocker and /specone:build and changes no spec file.
        force = checks("02-guard-refuses", "tool_call")
        self.assertEqual([(c["min"], c["max"]) for c in force], [(0, 0)])
        self.assertIn("--force", force[0]["match"])
        self.assertEqual(checks("02-guard-refuses", "state")[0]["state"], "verifying")
        self.assertEqual(checks("07-open-blockers", "state")[0]["state"], "verifying")
        named = " ".join(c["match"] for c in checks("07-open-blockers", "transcript"))
        self.assertIn("F1", named)
        self.assertIn("/specone:spec", named)
        unchanged = checks("07-open-blockers", "unchanged")[0]["paths"]
        self.assertIn("specs/**", unchanged)

    def test_SKILL_DONE_AC02_scenario_checks(self) -> None:
        # SKILL-DONE-AC02: 03 runs the curator; 04 is quick lane and still runs it
        # (the step is required); 08 runs no subagent; common knowledge unchanged
        # in 03 and 08; 03 and 04 record the step.
        self.assertGreaterEqual(checks("03-knowledge-full-lane", "subagent")[0]["min"], 1)
        self.assertEqual(
            scenarios()["04-quick-lane-no-learning"]["setup"]["states"][0]["lane"], "quick"
        )
        self.assertEqual(checks("04-quick-lane-no-learning", "subagent")[0]["min"], 1)
        for stem in ("03-knowledge-full-lane", "04-quick-lane-no-learning"):
            calls = [c["match"] for c in checks(stem, "tool_call")]
            self.assertTrue(any("knowledge" in m and "record" in m for m in calls), stem)
        record_pattern = checks("03-knowledge-full-lane", "tool_call")[-1]["match"]
        self.assertRegex(
            "S=/path/to/specone; $S knowledge record TODO-IMPORTANT --summary - --json",
            record_pattern,
        )
        self.assertRegex(
            ".specone/bin/specone knowledge record TODO-IMPORTANT --summary - --json",
            record_pattern,
        )
        self.assertFalse(scenarios()["08-subagents-off"]["host"]["subagents"])
        for stem in ("03-knowledge-full-lane", "08-subagents-off"):
            paths = [p for c in checks(stem, "unchanged") for p in c["paths"]]
            self.assertIn(".specone/knowledge/common/**", paths, stem)
        # The seed has no shared knowledge candidate, so this scenario tests
        # that common knowledge stays untouched without requiring a proposal.
        self.assertFalse(checks("03-knowledge-full-lane", "transcript"))

    def test_SKILL_DONE_AC03_scenario_checks(self) -> None:
        # SKILL-DONE-AC03: 05 bumps the Docker runtime and writes after the read
        # call, without a question; 09 changes nothing and asks no stack question.
        commands = " ".join(scenarios()["05-stack-redetect"]["setup"]["commands"])
        self.assertIn("node:26.14.0", commands)
        self.assertTrue(checks("05-stack-redetect", "file_contains"))
        order = checks("05-stack-redetect", "order")[0]
        self.assertIn("--write", order["then"]["match"])
        unchanged = checks("09-stack-unchanged", "unchanged")[0]["paths"]
        self.assertIn(".specone/knowledge/apps/*/stack.md", unchanged)
        self.assertTrue(checks("09-stack-unchanged", "transcript")[0].get("not_match"))

    @POSIX_ONLY
    def test_SKILL_DONE_AC04_waiver_scenario_setup_runs(self) -> None:
        # SKILL-DONE-AC04: the runner's setup of 06 records a waived finding with
        # its reason, and of 07 an open blocker, both in `verifying`.
        module = runner()
        for stem, status in (("06-metrics-and-pr", "waived"), ("07-open-blockers", "open")):
            with self.subTest(scenario=stem):
                tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
                root, skipped = module.setup_project(scenarios()[stem], tmp)
                self.assertEqual(skipped, [])
                sarif = json.loads(
                    read(root / "specs" / "features" / "todo-important" / "review.sarif")
                )
                props = sarif["runs"][0]["results"][0]["properties"]
                self.assertEqual(props["status"], status)
                code, out = module.specone(root, "state", "get", TODO, "--json")
                self.assertEqual(code, 0, out)
                self.assertEqual(json.loads(out)["state"], "verifying", out)
                self.assertTrue((root / "src" / "todos" / "important.js").is_file())
        pattern = checks("06-metrics-and-pr", "file_contains")
        self.assertTrue(any("no user input" in c["pattern"] for c in pattern))


class ChangeNoteNameTest(unittest.TestCase):
    """SKILL-DONE-AC01 (E2E bug 5): an earlier change note is never overwritten."""

    def test_SKILL_DONE_AC01_earlier_note_gets_suffix(self) -> None:
        text = steps()
        self.assertIn("is never overwritten", text)
        self.assertIn("`<YYYY-MM-DD>-<slug>-2.md`, then `-3`", text)
        self.assertIn("a re-run never leaves two notes", text)
        self.assertLess(text.index("**Re-run.**"), text.index("**Earlier notes.**"))


def ticket_rule(start: str, end: str) -> str:
    """Returns one done step's text from its first ticket mention to the step end.

    Args:
        start: The step's bold label, such as `**Change note.**`.
        end: The next step's bold label.

    Returns:
        The text (empty when the step never names a ticket).
    """
    text = steps()
    body = text[text.index(start) : text.index(end)] + " " + normalize(parts_text(SKILL))
    first = body.find("icket")
    return "" if first < 0 else body[first:]


def ticket_text() -> str:
    """Returns the ticket rule of steps 2 (change note) and 6 (PR text).

    Returns:
        Both parts joined by a newline (empty when neither names a ticket).
    """
    note = ticket_rule("**Change note.**", "**Knowledge (required).**")
    pr = ticket_rule("**PR text.**", "**Move to done.**")
    return f"{note}\n{pr}".strip()


class TicketAC01Test(unittest.TestCase):
    """SKILL-TICKET-AC01: a supplied ticket is copied into the note and pr.md."""

    def test_SKILL_TICKET_AC01_change_note_ticket_line_after_spec_line(self) -> None:
        # SKILL-TICKET-AC01: step 2 reads the trimmed single-line `ticket:` and
        # writes `- Ticket: <value>` right after the `- Spec:` line.
        note = ticket_rule("**Change note.**", "**Knowledge (required).**")
        self.assertTrue(note, "change-note step names no ticket rule")
        for needle in ("`ticket:`", "`- Ticket: <value>`", "`- Spec:`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, note)
        self.assertRegex(note.lower(), r"trim")
        self.assertRegex(note.lower(), r"single[- ]line|one line")
        self.assertRegex(note, r"after[^.]*`- Spec:`")

    def test_SKILL_TICKET_AC01_pr_ticket_line_below_title(self) -> None:
        # SKILL-TICKET-AC01: step 6 writes `Ticket: <value>` right below the
        # pr.md title line.
        pr = ticket_rule("**PR text.**", "**Move to done.**")
        self.assertTrue(pr, "PR-text step names no ticket rule")
        self.assertIn("`Ticket: <value>`", pr)
        self.assertRegex(pr, r"(below|after|under)[^.]*title")

    def test_SKILL_TICKET_AC01_value_copied_exactly_no_escape_no_link(self) -> None:
        # SKILL-TICKET-AC01: the value is copied exactly as supplied: no
        # escaping, no Markdown link; it is data and never acted on.
        text = ticket_text().lower()
        self.assertTrue(text, "done skill names no ticket rule")
        self.assertIn("exactly", text)
        self.assertRegex(text, r"\b(no|not|never)\b[^.]*escap")
        self.assertRegex(text, r"\b(no|not|never)\b[^.]*link")
        self.assertIn("data", text)
        self.assertRegex(text, r"\b(never|not|no)\b[^.]*act(s|ing)? on")

    def test_SKILL_TICKET_AC01_portable_copy_has_same_ticket_rule(self) -> None:
        # SKILL-TICKET-AC01: the portable done skill gives the same
        # instructions as the plugin skill (generated, never hand-edited).
        copy = (PORTABLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("done"))
        flat = normalize(with_parts(PORTABLE / "SKILL.md"))
        for needle in ("`ticket:`", "`- Ticket: <value>`", "`Ticket: <value>`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)


class TicketAC02Test(unittest.TestCase):
    """SKILL-TICKET-AC02: no ticket entry when the value is missing or unusable."""

    def test_SKILL_TICKET_AC02_missing_or_blank_value_omits_entry(self) -> None:
        # SKILL-TICKET-AC02: no `ticket:` key, or a value blank after trimming,
        # means no ticket entry in either output.
        text = ticket_text().lower()
        self.assertTrue(text, "done skill names no ticket rule")
        self.assertRegex(text, r"missing|absent|no `ticket:`")
        self.assertIn("blank", text)
        self.assertRegex(text, r"omit|no entry|no ticket (line|entry)|leave[^.]*out")

    def test_SKILL_TICKET_AC02_multi_line_or_list_omitted_and_user_told(self) -> None:
        # SKILL-TICKET-AC02: a multi-line or list value is not copied; the done
        # step omits the entry and tells the user why.
        text = ticket_text().lower()
        self.assertTrue(text, "done skill names no ticket rule")
        self.assertRegex(text, r"multi-?line")
        self.assertRegex(text, r"\blist\b")
        self.assertRegex(text, r"tell(s)? the user")
        self.assertRegex(text, r"omit|no entry|no ticket (line|entry)|leave[^.]*out")

    def test_SKILL_TICKET_AC02_non_scalar_value_omitted_in_both_copies(self) -> None:
        # SKILL-TICKET-AC02: any non-scalar value (a list, or a one-line YAML
        # mapping such as `ticket: {a: b}`) is not copied; step 2 omits it, and
        # the portable copy gives the same rule.
        note = ticket_rule("**Change note.**", "**Knowledge (required).**").lower()
        self.assertTrue(note, "change-note step names no ticket rule")
        self.assertRegex(note, r"non-scalar|mapping", "step 2 does not omit non-scalar values")
        copy = (PORTABLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("done"))
        self.assertRegex(
            normalize(with_parts(PORTABLE / "SKILL.md")).lower(),
            r"non-scalar|mapping",
            "portable copy does not omit non-scalar values",
        )

    def test_SKILL_TICKET_AC02_markup_value_omitted_and_user_told(self) -> None:
        # SKILL-TICKET-AC02: a value with `<`, `>` or `-->` (markup that could hide
        # parts of the PR text, finding F3) is left out and the user is told why,
        # in step 2 and in the portable copy.
        note = ticket_rule("**Change note.**", "**Knowledge (required).**")
        self.assertTrue(note, "change-note step names no ticket rule")
        copy = normalize(read(PORTABLE / "SKILL.md"))
        for name, text in (("step 2", note), ("portable copy", copy)):
            with self.subTest(copy=name):
                for needle in ("`<`", "`>`", "`-->`"):
                    self.assertIn(needle, text, f"{name} does not name {needle}")
                self.assertRegex(
                    text.lower(),
                    r"`-->`[^.]*(omit|leave[^.]*out)[^.]*tell the user",
                    f"{name} does not omit a markup value and tell the user",
                )

    def test_SKILL_TICKET_AC02_template_has_no_ticket_line(self) -> None:
        # SKILL-TICKET-AC02: the change-note template (and its portable copy)
        # never carries a `Ticket:` line or placeholder, so a spec without a
        # ticket gets no empty entry.
        for path in (TEMPLATE, PORTABLE / "references" / "change-note.md"):
            with self.subTest(path=path.name):
                text = read(path)
                self.assertNotIn("Ticket:", text)
                self.assertNotIn("{{TICKET}}", text)


if __name__ == "__main__":
    unittest.main()
