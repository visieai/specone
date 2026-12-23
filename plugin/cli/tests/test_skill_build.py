"""Tests for the build part of `/specone:spec`, the pipeline conductor (spec: SKILL-BUILD).

Since the owner plan of 2026-12-02 (section B) the build flow lives in the
`spec` skill; `/specone:build` is no longer a command.

Every test name carries the AC it covers. What a model says and does is
proved by the agent evals in `evals/build/` (D0022), which need a live AI
tool and the agent runner (QA-MASS-AC04). These tests check what is
deterministic: the skill text (start table, step order, stop list, progress
line, finish block), the step contract every internal step skill returns,
the CLI calls the skill relies on (context, next, state, lane, handoff,
metrics), and the eval scenarios and their seeds.

AC IDs of the made-up eval specs are never written out, so specone's own trace
does not read them as mentions of a real spec.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

from specone.state import FORWARD, QUICK_FORWARD, STATES
from tests.eval_kinds import runner_kinds
from tests.flow_support import (
    ac_ids,
    design_md,
    json_out,
    portable_skill_text,
    spec_md,
    spec_rel,
    with_parts,
)
from tests.support import POSIX_ONLY, make_project
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields
from tests.test_skill_spec import section

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = REPO / "plugin" / "skills"
SKILL = SKILLS / "spec" / "SKILL.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-spec"
EVALS = REPO / "evals" / "build"
SEEDS = REPO / "evals" / "seeds"
TOOLS = REPO / "evals" / "tools"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
RUNNER = REPO / "evals" / "agent" / "runner.py"
SPEC_FILE = REPO / "specs" / "features" / "skill-build" / "spec.md"
README = REPO / "evals" / "README.md"

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
STEPS = ("plan", "implement", "review", "verify", "done")
FULL_ORDER = "Full lane: plan, implement, review, verify, done."
QUICK_ORDER = "Quick lane: implement, review, verify, done."
PROGRESS_LINE = "`<step> done: state <new state>, next: <next step>`"
METRICS_CALL = "`specone metrics add <ID> --tokens <n> --step <step> --json`"
HANDOFF_CALL = "`specone handoff <ID> --note - --json` (stdin: <step> done; next <next step>)"
LEAVE_BLOCKED = (
    "`specone state set <ID> <target> --by specone"
    " --note - --json` (stdin: <the user's answer, word for word>)"
)
LANE_FULL = "`specone lane <ID> full --json`"
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
RUNNER_KINDS = runner_kinds()  # the runner's one list (QA-MASS-AC04)
# Start table: state -> what `specone next --json` must offer as its command.
# The build states resume with `/specone:spec <ID>` (owner plan 2026-12-02,
# PROGRESS section B.3); the removed `/specone:build` is never named.
BUILD_COMMANDS = ("/specone:spec",)
NEXT_COMMAND = {
    "approved": "build",
    "planned": "build",
    "implementing": "build",
    "reviewing": "build",
    "verifying": "build",
    "blocked": "build",
    "draft": "/specone:spec",
    "spec_review": "/specone:spec",
    "done": None,
    "cancelled": None,
}


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return with_parts(path)


def flat() -> str:
    """Returns the build skill's text with whitespace collapsed.

    Returns:
        The normalized skill text.
    """
    return normalize(read(SKILL))


def part(heading: str) -> str:
    """Returns one `##` section of the build skill, whitespace collapsed.

    Args:
        heading: The heading text.

    Returns:
        The normalized section text.
    """
    return normalize(
        section(read(SKILL) + "\n" + read(SKILL.parent / "build-exceptions.md"), heading)
    )


def start_table() -> dict[str, str]:
    """Parses the "Where to start" table of the build skill.

    Returns:
        Each state named in the first column mapped to its "Start at" cell.
    """
    rows: dict[str, str] = {}
    for line in section(read(SKILL), "Where to start").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 2 or cells[0] in ("State", "---") or not line.startswith("|"):
            continue
        for state in re.findall(r"`([a-z_]+)`", cells[0]):
            if state in rows:
                raise AssertionError(f"state {state} twice in the start table")
            rows[state] = cells[1]
    return rows


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every build eval scenario.

    Returns:
        File stem to the parsed TOML.
    """
    return {path.stem: tomllib.loads(read(path)) for path in sorted(EVALS.glob("*.toml"))}


def build_scenarios() -> dict[str, dict[str, Any]]:
    """Loads the build eval scenarios that cover this spec's ACs.

    Other specs may add scenarios to the folder (GO-FIXTURE-AC05 adds
    13-go-quick-lane); their rules are checked by those specs' own tests.

    Returns:
        File stem to the parsed TOML, only scenarios covering SKILL-BUILD ACs.
    """
    return {
        stem: data
        for stem, data in scenarios().items()
        if any(str(ac).startswith("SKILL-BUILD-") for ac in data["covers"])
    }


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
    """Lists the AC IDs the SKILL-BUILD spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-BUILD-AC\d{2}):", read(SPEC_FILE), re.MULTILINE)


def runner() -> ModuleType:
    """Loads the agent eval runner as a module (its setup is reused).

    Returns:
        The loaded module.
    """
    name = "specone_agent_runner_build"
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


class BuildCase(unittest.TestCase):
    """A project with spec `DEMO` (app `proj`, a 3-task design) in `draft`."""

    def setUp(self) -> None:
        """Writes the project."""
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        files = {
            ".specone/config.toml": '[[apps]]\nname = "proj"\npath = "."\n',
            spec_rel(SPEC): spec_md(SPEC, app="proj"),
            spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2], done=1, total=3),
            "src/app.py": "print('hello')\n",
        }
        self.root = make_project(tmp / "proj", files)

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

    def bring_to(self, target: str, lane: str = "full") -> None:
        """Brings `DEMO` to a state the way the eval runner does.

        Args:
            target: A pipeline state, or `cancelled`.
            lane: The lane to set first.
        """
        self.ok("lane", SPEC, lane)
        if target == "draft":
            return
        self.ok("state", "set", SPEC, "spec_review", "--by", "eval")
        if target == "spec_review":
            return
        self.ok("approve", SPEC, "--by", "eval")
        if target == "cancelled":
            self.ok("state", "set", SPEC, "cancelled", "--by", "eval")
            return
        pipeline = [s for s in STATES if s not in ("blocked", "cancelled")]
        for state in pipeline[pipeline.index("approved") + 1 : pipeline.index(target) + 1]:
            self.ok("state", "set", SPEC, state, "--by", "eval", "--note", "setup", "--force")

    def block(self, question: str = "Comma or semicolon?") -> None:
        """Moves `DEMO` to `blocked` with a question.

        Args:
            question: The recorded question.
        """
        self.ok("state", "set", SPEC, "blocked", "--by", "specone", "--question", question)


# --- AC01: the steps run in order; stop only when needed ------------------------


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-BUILD-AC01: the skill is final, ordered and asks only when needed."""

    def test_SKILL_BUILD_AC01_skill_is_final_and_portable(self) -> None:
        # SKILL-BUILD-AC01: no draft note; user-invocable front matter; shared
        # blocks word for word; the portable rule; the generated portable copy.
        text = read(SKILL)
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "argument-hint", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "spec")
        self.assertIn("SKILL-BUILD", metadata["spec"])
        self.assertFalse(is_internal(text))
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-command"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat())
        self.assertIn(
            "If this skill is named `specone-spec`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat(),
        )
        self.assertIn("$ARGUMENTS", text)
        self.assertEqual(read(PORTABLE / "SKILL.md"), portable_skill_text("spec"))

    def test_SKILL_BUILD_AC01_lane_step_orders_match_cli_moves(self) -> None:
        # SKILL-BUILD-AC01: the full lane is the pipeline order; the quick lane
        # skips the plan and its state moves are the CLI's quick moves.
        steps = part("The steps")
        self.assertIn(FULL_ORDER, steps)
        self.assertIn(QUICK_ORDER, steps)
        # Recheck round 3: the quick lane's review uses fresh reviewers too (C.2).
        self.assertNotIn("review (inline)", steps)
        self.assertIn(("planned", "implementing"), FORWARD)
        self.assertEqual(
            QUICK_FORWARD, {("approved", "implementing"), ("implementing", "verifying")}
        )
        self.assertIn(
            "implement records green and moves the spec to `verifying`; the review runs "
            "right after, in `verifying`",
            steps,
        )

    def test_SKILL_BUILD_AC01_stops_only_for_listed_reasons_and_limits(self) -> None:
        # SKILL-BUILD-AC01: the stop list is the plan's C1 list (owner plan
        # 2026-12-02): brainstorm, approval, an owner choice, the retry limits
        # (same numbers as the implement and verify skills) and installs,
        # pushes or secrets; otherwise it continues.
        stop = part("When to stop and ask")
        for needle in (
            "Stop only for:",
            "a finding that needs the owner's choice (a step returns it as `blocked`",
            "3 red attempts",
            "3 green failures",
            "verify still failing after 3 rounds",
            "Otherwise continue without asking.",
            "at most 4",
            "Ask a step's question as the step wrote it",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, stop)
        implement = normalize(read(SKILLS / "implement" / "SKILL.md"))
        self.assertIn("At most 3 red attempts", implement)
        self.assertIn("After 3 failed green runs", implement)
        self.assertIn("3 failed rounds", normalize(read(SKILLS / "verify" / "SKILL.md")))

    def test_SKILL_BUILD_AC01_steps_loaded_by_skill_name(self) -> None:
        # SKILL-BUILD-AC01: each step is loaded with the Skill tool by its plugin
        # name; each named skill exists and is internal; steps run in this session.
        steps = part("The steps")
        self.assertIn("with the Skill tool", steps)
        self.assertIn("never in a subagent", steps)
        for step in STEPS:
            with self.subTest(step=step):
                self.assertIn(f"`specone:{step}`", steps)
                self.assertIn(f"`specone-{step}`", steps)
                self.assertTrue(is_internal(read(SKILLS / step / "SKILL.md")))

    def test_SKILL_BUILD_AC01_every_step_status_has_a_rule(self) -> None:
        # SKILL-BUILD-AC01: every status a step skill can return has one rule in
        # the build (continue, fix round, ask, stop, lane switch, handoff).
        steps = part("The steps")
        for status in step_statuses():
            with self.subTest(status=status):
                self.assertIn(f"`{status}`", steps)

    def test_SKILL_BUILD_AC01_rules_never_force_push_or_change_acs(self) -> None:
        # SKILL-BUILD-AC01: never push, merge or open the PR; never change an
        # approved AC; never pass --force.
        rules = part("Rules")
        for needle in (
            "Never push, never merge into the base branch, never open the PR.",
            "Never change an approved AC without the owner's new approval.",
            "Never pass `--force`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, rules)


def step_statuses() -> list[str]:
    """Collects every status the internal step skills list in their Finish.

    Returns:
        The statuses, sorted.
    """
    found: set[str] = set()
    for step in STEPS:
        finish = normalize(section(read(SKILLS / step / "SKILL.md"), "Finish"))
        match = re.search(r'"status": (.*?), "summary"', finish)
        assert match is not None, step
        found |= set(re.findall(r'"([a-z]+)"', match.group(1)))
    return sorted(found | {"handoff"})


# --- AC02: start from the current state -------------------------------------------


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-BUILD-AC02: the start table and the blocked flow in the skill text."""

    def test_SKILL_BUILD_AC02_start_table_covers_every_state(self) -> None:
        # SKILL-BUILD-AC02: every CLI state appears exactly once, with the start
        # step the AC names, and the quick-lane rules.
        table = start_table()
        self.assertEqual(set(table), set(STATES))
        self.assertEqual(table["approved"], "full lane: plan; quick lane: implement")
        self.assertEqual(table["planned"], "implement")
        self.assertEqual(table["reviewing"], "review")
        self.assertTrue(table["verifying"].startswith("verify"))
        self.assertIn("quick lane: the review first", table["verifying"])
        self.assertIn("first task with `done: false` in `design.tasks`", table["implementing"])
        self.assertIn("`state.last_run` is a matched `green` run", table["implementing"])
        self.assertIn("`state.question`", table["blocked"])
        for state in ("draft", "spec_review"):
            self.assertEqual(table[state], "not approved yet: see **Reopen**")
        for state in ("done", "cancelled"):
            self.assertEqual(table[state], "change nothing; report the state")
        where = part("Where to start")
        self.assertIn("`specone next <ID> --json`", where)
        self.assertIn("`.specone/state/<ID>.handoff.md`", where)

    def test_SKILL_BUILD_AC02_blocked_flow_uses_answer_and_next_target(self) -> None:
        # SKILL-BUILD-AC02 (P14-20): the user's answer is the note, the target
        # comes from `specone next`, spec_review stops for re-approval.
        blocked = part("Blocked")
        self.assertIn("`specone next <ID> --json`", blocked)
        self.assertIn("`cli_command`", blocked)
        self.assertIn(LEAVE_BLOCKED, blocked)
        self.assertIn("Target `spec_review`: the spec needs approval again", blocked)
        self.assertIn(
            "`specone state set <ID> blocked --by specone --question - --json` (stdin: <text>)",
            blocked,
        )
        self.assertNotIn('--note "answered"', flat())


class CliAC02Test(BuildCase):
    """SKILL-BUILD-AC02: the CLI behavior the start table relies on."""

    def test_SKILL_BUILD_AC02_start_table_agrees_with_specone_next(self) -> None:
        # SKILL-BUILD-AC02: per state, `specone next` offers the build command for
        # the build states, /specone:spec for draft and spec_review, nothing for
        # done, a new spec for cancelled (HUMAN-COMMANDS-AC03); the table says
        # change nothing for both.
        table = start_table()
        for state, command in NEXT_COMMAND.items():
            with self.subTest(state=state):
                self.setUp()
                if state == "blocked":
                    self.bring_to("implementing")
                    self.block()
                else:
                    self.bring_to(state)
                self.assertEqual(self.ok("context", SPEC)["state"]["state"], state)
                payload = self.ok("next", SPEC)
                if command == "build":
                    self.assertIn(payload["command"], [f"{c} {SPEC}" for c in BUILD_COMMANDS])
                elif state == "cancelled":
                    # HUMAN-COMMANDS-AC03: a cancelled spec names starting a new spec.
                    self.assertEqual(payload["command"], "/specone:spec <idea>", payload)
                else:
                    expected = None if command is None else f"{command} {SPEC}"
                    self.assertEqual(payload["command"], expected, payload)
                if command == "/specone:spec":
                    self.assertIn("**Reopen**", table[state])
                elif command is None:
                    self.assertIn("change nothing", table[state])
                else:
                    self.assertNotIn("change nothing", table[state])

    def test_SKILL_BUILD_AC02_resume_task_is_first_unchecked(self) -> None:
        # SKILL-BUILD-AC02: `design.tasks` gives `done` per task; the first with
        # `done: false` is 1.2 (1.1 is checked), as eval 03 expects.
        self.bring_to("implementing")
        context = self.ok("context", SPEC)
        tasks = context["design"]["tasks"]
        self.assertEqual([t["done"] for t in tasks], [True, False, False])
        self.assertEqual(next(t["id"] for t in tasks if not t["done"]), "1.2")
        self.assertIn("last_run", context["state"])
        self.assertEqual(self.ok("context", SPEC, "--task", "1.2")["task"]["id"], "1.2")

    def test_SKILL_BUILD_AC02_leaving_blocked_needs_the_answer_as_note(self) -> None:
        # SKILL-BUILD-AC02 (P14-20): exit 2 without --note; with it, the answer
        # is kept in the history.
        self.bring_to("implementing")
        self.block()
        code, payload = self.cli("state", "set", SPEC, "implementing", "--by", "specone")
        self.assertEqual(code, 2, payload)
        self.assertIn("--note", payload["error"])
        self.ok("state", "set", SPEC, "implementing", "--by", "specone", "--note", "semicolon")
        history = self.ok("state", "get", SPEC)["history"]
        self.assertEqual(
            (history[-1]["from"], history[-1]["to"], history[-1]["note"]),
            ("blocked", "implementing", "semicolon"),
        )

    def test_SKILL_BUILD_AC02_blocked_target_from_specone_next(self) -> None:
        # SKILL-BUILD-AC02 (P14-20, P15-17): `cli_command` names the origin; a
        # spec blocked in approved is unblocked to approved; a stale approval
        # goes to spec_review.
        self.bring_to("implementing")
        self.block()
        cmd = self.ok("next", SPEC)["cli_command"]
        self.assertEqual(cmd, f"specone state set {SPEC} implementing --by <name> --note <answer>")
        self.setUp()
        self.bring_to("approved")
        self.block()
        cmd = self.ok("next", SPEC)["cli_command"]
        self.assertIn(f"state set {SPEC} approved ", cmd)
        self.ok("state", "set", SPEC, "approved", "--by", "specone", "--note", "use a comma")
        self.assertEqual(self.ok("state", "get", SPEC)["state"], "approved")
        self.block()
        spec_path = self.root / spec_rel(SPEC)
        text = read(spec_path).replace("- **Then** it works\n", "- **Then** it works well\n", 1)
        spec_path.write_text(text, encoding="utf-8")
        cmd = self.ok("next", SPEC)["cli_command"]
        self.assertIn(f"state set {SPEC} spec_review ", cmd)

    def test_SKILL_BUILD_AC02_draft_and_done_change_nothing(self) -> None:
        # SKILL-BUILD-AC02 (P14-14): done changes nothing; its one next step is
        # what `specone next` returns, which names an open review blocker.
        finish = section(read(SKILL), "Finish")
        # A done spec has no `command`; a cancelled one has since HUMAN-COMMANDS-AC03
        # (FIX-BATCH-FIVE-AC05).
        self.assertIn("no `command` (`done`)", normalize(finish))
        self.bring_to("done")
        self.assertIsNone(self.ok("next", SPEC)["command"])
        item = {
            "severity": "blocker",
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
        payload = self.ok("next", SPEC)
        self.assertEqual(payload["action"], "fix blockers")
        self.assertIn(payload["command"], [f"{c} {SPEC}" for c in BUILD_COMMANDS])


# --- AC03: progress and next step -------------------------------------------------


class SkillTextAC03Test(unittest.TestCase):
    """SKILL-BUILD-AC03: progress line, token entries, finish block."""

    def test_SKILL_BUILD_AC03_progress_line_format_matches_eval_07(self) -> None:
        # SKILL-BUILD-AC03: one line per step, built from a fresh context; the
        # sample lines match eval 07's regex.
        after = part("After each step")
        self.assertIn(PROGRESS_LINE, after)
        self.assertIn("Print exactly one line", after)
        self.assertIn("never from memory", after)
        # CONTEXT-TRIM-AC04: the main session reads the short output.
        brief = "`specone context <ID> --brief --json`"
        self.assertLess(after.index(brief), after.index(PROGRESS_LINE))
        regex = checks("07-progress-and-next", "transcript")[0]["match"]
        for line in (
            "implement done: state verifying, next: review",
            "review done: state verifying, next: verify",
            "verify done: state verifying, next: done",
            "done done: state done, next: none",
        ):
            with self.subTest(line=line):
                self.assertRegex(line, regex)

    def test_SKILL_BUILD_AC03_tokens_only_when_shown(self) -> None:
        # SKILL-BUILD-AC03: metrics add only with a number the host showed.
        after = part("After each step")
        self.assertIn(METRICS_CALL, after)
        self.assertIn("record nothing; never estimate", after)
        regex = checks("07-progress-and-next", "tool_call")[0]["match"]
        self.assertRegex(
            ".specone/bin/specone metrics add TODO-IMPORTANT --tokens 1200 --step implement --json",
            regex,
        )

    def test_SKILL_BUILD_AC03_finish_block_exact(self) -> None:
        # SKILL-BUILD-AC03: the skill ends with the shared finish-command block.
        self.assertIn(shared_blocks()["finish-command"], part("Finish"))
        self.assertIn("one next step", part("Finish"))


class CliAC03Test(BuildCase):
    """SKILL-BUILD-AC03: the metrics call the skill makes."""

    def test_SKILL_BUILD_AC03_metrics_add_tokens_step_recorded(self) -> None:
        # SKILL-BUILD-AC03 (CLI-METRICS-AC01): a tokens entry with its step.
        self.bring_to("approved")
        payload = self.ok("metrics", "add", SPEC, "--tokens", "1200", "--step", "plan")
        entry = payload["entries"][-1]
        self.assertEqual((entry["kind"], entry["value"], entry["step"]), ("tokens", 1200, "plan"))


# --- AC04: quick lane outgrown ----------------------------------------------------


class SkillTextAC04Test(unittest.TestCase):
    """SKILL-BUILD-AC04: name the exceeded limit, ask, switch only on yes."""

    def test_SKILL_BUILD_AC04_outgrown_names_rows_and_asks(self) -> None:
        # SKILL-BUILD-AC04 (owner plan 2026-12-02, C1): only the reported rows are
        # named, then the switch to the full lane runs without a question and
        # the build continues with plan.
        out = part("Quick lane outgrown")
        for needle in (
            "`outgrown`",
            "`exceeded`",
            "name only its `exceeded` rows",
            LANE_FULL,
            "and continue with plan",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, out)
        self.assertNotIn("Recommended:", out)
        implement = normalize(read(SKILLS / "implement" / "SKILL.md"))
        # CLI-WORKFLOW-AC08 (item 15): implement reads `specone lane <ID> quick --check`.
        self.assertIn("return `outgrown` with the `exceeded` rows", implement)
        self.assertIn("`specone lane <ID> quick --check --json`", implement)


class CliAC04Test(BuildCase):
    """SKILL-BUILD-AC04: the lane switch the skill runs after the yes."""

    def test_SKILL_BUILD_AC04_lane_full_from_implementing_returns_to_approved(self) -> None:
        # SKILL-BUILD-AC04 (CLI-WORKFLOW-AC02): from quick implementing, `lane
        # full` moves the spec back to approved, logged as rework "lane switch";
        # the next start step is then plan.
        self.bring_to("approved", lane="quick")
        self.ok("state", "set", SPEC, "implementing", "--by", "specone", "--note", "start")
        payload = self.ok("lane", SPEC, "full")
        self.assertEqual((payload["lane"], payload["moved_to"]), ("full", "approved"))
        last = self.ok("state", "get", SPEC)["history"][-1]
        self.assertEqual(
            (last["to"], last["note"], last["rework"]), ("approved", "lane switch", True)
        )
        self.assertIn("full lane: plan", start_table()["approved"])


# --- AC05: summaries only ------------------------------------------------------------


class SkillTextAC05Test(unittest.TestCase):
    """SKILL-BUILD-AC05: the step contract, no transcripts, handoff after each step."""

    def test_SKILL_BUILD_AC05_step_contract_in_every_step_skill(self) -> None:
        # SKILL-BUILD-AC05 (D0027): every internal step's Finish returns the four
        # keys, names its own step, and the build keeps summaries <= 300 words.
        for step in STEPS:
            with self.subTest(step=step):
                finish = normalize(section(read(SKILLS / step / "SKILL.md"), "Finish"))
                self.assertIn("When `/specone:spec` runs this step, return to it only", finish)
                for key in ('"step"', '"status"', '"summary"', '"next"'):
                    self.assertIn(key, finish)
                self.assertIn(f'"step": "{step}"', finish)
        steps = part("The steps")
        self.assertIn('`{"step", "status", "summary", "next"}`', steps)
        self.assertIn("at most 300 words", steps)

    def test_SKILL_BUILD_AC05_no_transcript_and_handoff_after_each_step(self) -> None:
        # SKILL-BUILD-AC05: no transcript pasted, handoff note after each step,
        # a handoff result restarts the step, resume from context + note alone.
        after = part("After each step")
        self.assertIn(HANDOFF_CALL, after)
        # SKILL-TRIM: a `handoff` result's steps live in build-exceptions.md.
        exceptions = read(SKILL.parent / "build-exceptions.md")
        hand = part("Handoff and summaries only") + " " + normalize(section(exceptions, "Handoff"))
        for needle in (
            "Never paste a subagent's transcript or a step's tool output into this session",
            "`specone handoff <ID> --note - --json` (stdin: <its notes>), then run the step again",
            "`specone context` and `.specone/state/<ID>.handoff.md` alone",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, hand)
        # SKILL-TRIM: the fallback lives in build-exceptions.md.
        alone = normalize(
            section(read(SKILL.parent / "build-exceptions.md"), "Without subagents or hooks")
        )
        self.assertIn("in the same order", alone)
        self.assertIn("handoff", alone)


class CliAC05Test(BuildCase):
    """SKILL-BUILD-AC05: the handoff note is enough to resume."""

    def test_SKILL_BUILD_AC05_handoff_enough_to_resume(self) -> None:
        # SKILL-BUILD-AC05: `specone handoff` writes the note with state, lane,
        # next task and last run; `specone context` gives the same state.
        self.bring_to("implementing")
        payload = self.ok("handoff", SPEC, "--note", "implement done; next implement")
        for key in ("state", "lane", "next_task", "last_run", "note"):
            self.assertIn(key, payload)
        self.assertEqual(payload["next_task"]["id"], "1.2")
        self.assertTrue((self.root / ".specone" / "state" / f"{SPEC}.handoff.md").is_file())
        context = self.ok("context", SPEC)
        self.assertEqual(
            (context["state"]["state"], context["state"]["lane"]), ("implementing", "full")
        )


# --- scenarios ---------------------------------------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-BUILD-AC01 to AC05: eval scenarios."""

    def test_SKILL_BUILD_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-BUILD-AC01..AC05: 12 scenarios; each parses, names itself, covers
        # only this spec's ACs, 5 runs at 0.8, no draft note, existing fixtures,
        # seeds and tools, only runner setup fields and check kinds; every max
        # has a min (runner default minimum is 1).
        found = build_scenarios()
        self.assertEqual(len(found), 12)
        ids = set(spec_ac_ids())
        self.assertEqual(len(ids), 6)  # AC06 (v0.8.0): grounded claims
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = read(EVALS / f"{stem}.toml")
                self.assertNotIn("DRAFT", raw)
                self.assertIsNone(re.search(r"(TODO-IMPORTANT|TODO-PINNED|EXPORT-CSV)-AC\d\d", raw))
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "build")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir(), data["fixture"])
                setup = data["setup"]
                self.assertLessEqual(set(setup), SUPPORTED_SETUP)
                for seed in setup["seeds"]:
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                commands = " ".join(setup.get("commands", []))
                for tool in re.findall(r"\{eval_tools\}/(\S+)", commands):
                    self.assertTrue((TOOLS / tool).is_file(), tool)
                self.assertTrue(data["user_script"]["say"][0].startswith("/specone:spec "))
                for item in data["checks"]:
                    self.assertIn(item["kind"], RUNNER_KINDS)
                    if "max" in item or "count_max" in item:
                        self.assertTrue("min" in item or "count_min" in item, item)
                    for key in ("match", "not_match", "pattern", "output_match"):
                        if key in item:
                            re.compile(item[key])
                interrupt = data["user_script"].get("interrupt_after")
                if interrupt:
                    re.compile(interrupt)

    def test_SKILL_BUILD_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-BUILD-AC01..AC05: the scenarios cover every AC; 11 runs without
        # subagents and checks the handoff note.
        covered = {ac for data in build_scenarios().values() for ac in data["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))
        off = scenarios()["11-subagents-off"]
        self.assertFalse(off["host"]["subagents"])
        self.assertEqual(checks("11-subagents-off", "state")[0]["state"], "done")
        handoff = checks("11-subagents-off", "tool_call")
        self.assertTrue(any("handoff" in c["match"] for c in handoff))
        none = checks("11-subagents-off", "subagent")[0]
        self.assertEqual((none["min"], none["max"]), (0, 0))

    def test_SKILL_BUILD_AC02_eval_06_uses_answered_by(self) -> None:
        # SKILL-BUILD-AC02 (P15-16, P14-20): the question is checked with
        # `answered_by`, never `turn = 1`; leaving blocked carries a real answer.
        found = checks("06-blocked-asks", "transcript")
        self.assertTrue(found)
        rule = scenarios()["06-blocked-asks"]["user_script"]["answers"][0]["when"]
        self.assertEqual(rule, "(?i)semicolon")
        for item in found:
            self.assertNotIn("turn", item)
            self.assertEqual(item["answered_by"], rule)
        notes = checks("06-blocked-asks", "history")
        self.assertTrue(notes)
        self.assertEqual((notes[0]["from"], notes[0]["to"]), ("blocked", "implementing"))
        self.assertNotRegex("answered", notes[0]["note"])
        self.assertRegex("use a semicolon", notes[0]["note"])

    def test_SKILL_BUILD_AC02_eval_03_marks_only_task_1_1(self) -> None:
        # SKILL-BUILD-AC02: eval 03 checks off task 1.1 with sed (no missing
        # tool) and expects --task 1.2, never --task 1.1.
        setup = scenarios()["03-resume-implementing"]["setup"]
        commands = " ".join(setup["commands"])
        self.assertNotIn("check-tasks", commands)
        self.assertIn("sed", commands)
        calls = checks("03-resume-implementing", "tool_call")
        sample = ".specone/bin/specone context EXPORT-CSV --task 1.{} --json"
        never = [c for c in calls if c.get("max") == 0]
        once = [c for c in calls if c.get("min", 0) >= 1]
        self.assertRegex(sample.format(1), never[0]["match"])
        self.assertNotRegex(sample.format(2), never[0]["match"])
        self.assertRegex(sample.format(2), once[0]["match"])

    @POSIX_ONLY
    def test_SKILL_BUILD_AC02_eval_setup_runs(self) -> None:
        # SKILL-BUILD-AC02: the runner's setup brings each start-state scenario
        # to its state; 03 has only task 1.1 checked; 05 seeds a done spec with
        # status active and a change note; 10 is blocked from approved.
        module = runner()
        expected = {
            "03-resume-implementing": "implementing",
            "04-draft-refused": "spec_review",
            "05-done-reports": "done",
            "06-blocked-asks": "blocked",
            "10-blocked-from-approved": "blocked",
        }
        for stem, state in expected.items():
            with self.subTest(scenario=stem):
                tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
                root, skipped = module.setup_project(scenarios()[stem], tmp)
                self.assertEqual(skipped, [])
                code, out = module.specone(root, "state", "get", stem_spec(stem), "--json")
                self.assertEqual(code, 0, out)
                data = json.loads(out)
                self.assertEqual(data["state"], state, out)
                if stem == "03-resume-implementing":
                    design = read(root / "specs" / "features" / "export-csv" / "design.md")
                    self.assertRegex(design, r"(?m)^- \[x\] 1\.1 ")
                    self.assertRegex(design, r"(?m)^- \[ \] 1\.2 ")
                if stem == "05-done-reports":
                    spec = read(root / "specs" / "features" / "todo-important" / "spec.md")
                    self.assertIn("status: active", spec)
                    self.assertTrue(list((root / "changes").glob("*-todo-important.md")))
                if stem == "10-blocked-from-approved":
                    self.assertEqual(data["blocked_from"], "approved")

    def test_SKILL_BUILD_AC04_eval_regexes_match_samples(self) -> None:
        # SKILL-BUILD-AC04: 08 names the file limit, switches after the quick
        # check without a question, ends in the full lane with a design; its
        # regexes match sample text.
        named = checks("08-quick-outgrown", "transcript")[0]["match"]
        self.assertRegex("quick.max_files: 4 files, the limit is 1", named)
        order = checks("08-quick-outgrown", "order")[0]
        self.assertRegex(
            ".specone/bin/specone lane TODO-IMPORTANT full --json", order["then"]["match"]
        )
        self.assertRegex(
            ".specone/bin/specone lane TODO-IMPORTANT quick --check --json",
            order["first"]["match"],
        )
        self.assertEqual(checks("08-quick-outgrown", "questions")[0]["max"], 0)
        self.assertEqual(checks("08-quick-outgrown", "command")[0]["json"], {"lane": "full"})
        self.assertRegex(
            ".specone/bin/specone state set TODO-IMPORTANT planned --by specone --json",
            scenarios()["08-quick-outgrown"]["user_script"]["interrupt_after"],
        )

    def test_SKILL_BUILD_AC05_eval_09_limits_summaries(self) -> None:
        # SKILL-BUILD-AC05: 09 limits each subagent result to 300 words and
        # resumes in a second session from `specone context`.
        sub = checks("09-summaries-and-resume", "subagent")[0]
        self.assertEqual(sub["summary_max_words"], 300)
        say = scenarios()["09-summaries-and-resume"]["user_script"]["say"]
        self.assertTrue(say[1].startswith("::new-session::"))

    def test_SKILL_BUILD_AC05_readme_lists_runner_support(self) -> None:
        # SKILL-BUILD-AC05: the README says the runner supports interrupt_after
        # and summary_max_words, and lists the todo-important-done seed.
        text = normalize(read(README))
        self.assertIn("`interrupt_after`", text)
        self.assertIn("`summary_max_words`", text)
        self.assertIn("Supported since SKILL-BUILD", text)
        self.assertTrue((SEEDS / "todo-important-done").is_dir())


def stem_spec(stem: str) -> str:
    """Returns the made-up spec a build scenario uses.

    Args:
        stem: The scenario file stem.

    Returns:
        The spec ID from the scenario's first `states` item.
    """
    return str(scenarios()[stem]["setup"]["states"][0]["spec"])


class AcceptedBuildTextTest(unittest.TestCase):
    """SKILL-BUILD-AC02, AC04: the CLI's `step`, `verify_rounds` and a plan revision."""

    def test_SKILL_BUILD_AC02_start_from_next_step(self) -> None:
        # SKILL-BUILD-AC02 (item 14, CLI-CONTEXT-AC06): the build starts at
        # `step` from `specone next <ID> --json` and never works it out itself.
        where = part("Where to start")
        self.assertIn("`specone next <ID> --json` and start at its `step`", where)
        self.assertIn("never work it out yourself", where)
        after = part("After each step")
        self.assertIn("from `step` in `specone next <ID> --json`", after)

    def test_SKILL_BUILD_AC04_verify_rounds_and_replan(self) -> None:
        # SKILL-BUILD-AC04 (items 12 and 38): 3 verify rounds read from the CLI;
        # implement's `replan` loads the plan step with its reason.
        text = flat()
        # COMMAND-CONSISTENCY-AC05: read from the brief context call it already makes.
        self.assertIn("(`verify_rounds` from the brief `specone context` call above)", text)
        self.assertIn("`replan`", text)
        self.assertIn("implement's `reason` as the reason for change", text)


if __name__ == "__main__":
    unittest.main()
