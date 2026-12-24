"""Tests for the `/specone:help` skill (spec: SKILL-HELP).

Every test name carries the AC it covers. What a model prints is proved by
the agent evals in `evals/help/` (D0022), which need a live AI tool and the
agent runner (QA-MASS-AC04); they are a manual step until then. These tests
check what is deterministic: the skill text, the eval scenarios and their
regexes (against sample outputs built from the skill's own lines), and that
every CLI call the skill relies on really answers the way the skill says,
including the portable copy reached through a submodule on the `dist` branch.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import portable_skill_text
from tests.git_support import commit_all, git, path_env
from tests.git_support import run as run_cmd
from tests.support import POSIX_ONLY, script_argv
from tests.test_dist import DistTestCase, run_dist
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = REPO / "plugin" / "skills"
SKILL = SKILLS / "help" / "SKILL.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-help" / "SKILL.md"
EVALS = REPO / "evals" / "help"
SEEDS = REPO / "evals" / "seeds"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC = REPO / "specs" / "features" / "skill-help" / "spec.md"
LAUNCHER = REPO / "specone"
INTERNAL = ("plan", "implement", "review", "verify", "done")
# COMMAND-CONSISTENCY-AC01: line 1 is the reason alone; the reply ends with one
# `Next:` line that holds only the step.
STATUS_LAST = "See what to do next: `/specone:status`"
NOT_SET_UP = (
    "specone is the proof layer for spec-driven development. It checks by code "
    "that every acceptance criterion has a test, that the tests failed first, "
    "and that nothing ships with open blockers.",
    # SKILL-HELP-AC01 (amended by WAIVE-ONE-AC06): no `Next:` line; it says
    # `/specone:spec <idea>` sets specone up on first use.
    "`/specone:spec <idea>` sets specone up on first use.",
)
# Owner plan 2026-12-02 (B.1): the main commands are spec, fix, status and
# security; init and the adopt line are shown only with `all`.
USE_CASES = (
    "- Add or change a feature, from idea to done: `/specone:spec <idea>` "
    "(resume with `/specone:spec <ID>`)",
    "- Fix a bug so it stays fixed: `/specone:fix <bug>`",
    "- See every spec, its problems and what waits for you: `/specone:status`",
    "- Check security, code and dependencies: `/specone:security [folder]`",
)
ADVANCED = (
    "- `/specone:init` (advanced): set up again or change settings",
    # COMMAND-CONSISTENCY-AC01: no launcher path for adopt and validate.
    "- Prove Spec Kit or Superpowers output: `specone adopt`, then "
    "`specone validate --require-tests`",
)
PORTABLE_RULE = (
    "If this skill is named `specone-help`, write each `/specone:<name>` command as "
    "the skill `specone-<name>`."
)


def skill_text() -> str:
    """Reads the help skill.

    Returns:
        The full `SKILL.md` text.
    """
    return SKILL.read_text(encoding="utf-8")


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every help eval scenario.

    Returns:
        File stem to the parsed TOML.
    """
    return {
        path.stem: tomllib.loads(path.read_text(encoding="utf-8"))
        for path in sorted(EVALS.glob("*.toml"))
    }


def spec_ac_ids() -> list[str]:
    """Lists the AC IDs the SKILL-HELP spec defines.

    Returns:
        The IDs in spec order.
    """
    text = SPEC.read_text(encoding="utf-8")
    return re.findall(r"^### (SKILL-HELP-AC\d{2}):", text, re.MULTILINE)


def first_line(result: dict[str, Any]) -> str:
    """Formats line 1 the way the skill says: the `reason`, word for word.

    Args:
        result: A parsed `specone.next/1` result.

    Returns:
        The line.
    """
    return str(result["reason"])


def next_line(result: dict[str, Any]) -> str:
    """Formats the last line: `Next:` and only the step (COMMAND-CONSISTENCY-AC01).

    Args:
        result: A parsed `specone.next/1` result.

    Returns:
        The line: `owner_command` for a human-only step (not for an open
        blocker), else `command`.
    """
    owner = result.get("owner_command") if result.get("action") != "fix blockers" else None
    return f"Next: `{owner or result['command']}`"


def portable(text: str) -> str:
    """Applies the skill's portable rule (`/specone:<name>` to `specone-<name>`).

    Args:
        text: Help output as the plugin skill writes it.

    Returns:
        The same output for the skill named `specone-help`.
    """
    return re.sub(r"/specone:([a-z-]+)", r"specone-\1", text)


def help_output(result: dict[str, Any], *, everything: bool) -> str:
    """Builds the output the skill describes, from its own lines.

    Args:
        result: A parsed `specone.next/1` result.
        everything: Whether the user asked for `all`.

    Returns:
        The help message.
    """
    # SKILL-HELP-AC01 (amended by WAIVE-ONE-AC06): the commands only, no `Next:`
    # line; not set up first explains specone; the last line points to status.
    lines: list[str] = []
    if result["action"] == "init" and "not set up" in result.get("reason", "not set up"):
        lines += [*NOT_SET_UP, ""]
    lines += USE_CASES
    if everything:
        lines += ADVANCED
    return "\n".join([*lines, "", STATUS_LAST])


def check_passes(check: dict[str, Any], message: str) -> bool:
    """Applies a `transcript` check of a scenario to one agent message.

    Only `match`, `not_match` and `max_lines` are used by the help scenarios.

    Args:
        check: The check table.
        message: The agent's message.

    Returns:
        True when the check passes.
    """
    if "match" in check and not re.search(check["match"], message):
        return False
    if "not_match" in check and re.search(check["not_match"], message):
        return False
    return "max_lines" not in check or len(message.splitlines()) <= check["max_lines"]


def transcript_checks(scenario: dict[str, Any], turn: int) -> list[dict[str, Any]]:
    """Lists a scenario's transcript checks that look at one turn.

    Args:
        scenario: The parsed scenario.
        turn: The turn number; checks without `turn` look at the final message,
            which is the last turn.

    Returns:
        The checks.
    """
    last = len(scenario["user_script"]["say"])
    return [
        c for c in scenario["checks"] if c["kind"] == "transcript" and c.get("turn", last) == turn
    ]


def specone(cwd: Path, *args: str) -> tuple[int, str, str]:
    """Runs the repo's root launcher the way a skill runs `specone`.

    Args:
        cwd: The project folder.
        *args: Arguments after `specone`.

    Returns:
        Exit code, stdout and stderr.
    """
    drop = {"SPECONE_CLI", "CLAUDE_PLUGIN_ROOT", "PYTHONPATH"}
    env = {k: v for k, v in os.environ.items() if k not in drop}
    proc = subprocess.run(
        script_argv([str(LAUNCHER), *args]),
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


class TempMixin(unittest.TestCase):
    """Gives each test a temporary copy of a fixture."""

    def fixture(self, name: str) -> Path:
        """Copies a mass fixture into a temporary project folder.

        Args:
            name: The fixture name.

        Returns:
            The project folder (named `proj`, so the app is `proj`).
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        target = tmp / "proj"
        shutil.copytree(FIXTURES / name, target, ignore=shutil.ignore_patterns("expected.json"))
        return target

    def next_json(self, proj: Path) -> dict[str, Any]:
        """Runs `specone next --json` once, with no spec ID, as the skill does.

        Args:
            proj: The project folder.

        Returns:
            The parsed result.
        """
        code, out, err = specone(proj, "next", "--json")
        self.assertEqual(code, 0, err)
        data: dict[str, Any] = json.loads(out)
        self.assertEqual(data["schema"], "specone.next/1")
        return data

    def seeded(self, fixture: str, state: str | None) -> Path:
        """Inits a fixture, adds the TODO-IMPORTANT seed and moves it to a state.

        Args:
            fixture: The fixture name.
            state: The state to reach, or None to leave the spec a draft.

        Returns:
            The project folder.
        """
        proj = self.fixture(fixture)
        code, _, err = specone(proj, "init", "--json")
        self.assertEqual(code, 0, err)
        shutil.copytree(SEEDS / "todo-important-spec", proj, dirs_exist_ok=True)
        steps = {
            "spec_review": [("spec_review", False)],
            "implementing": [
                ("spec_review", False),
                ("approve", False),
                ("planned", True),
                ("implementing", True),
            ],
        }
        for target, force in steps.get(state or "", []):
            if target == "approve":
                args = ["approve", "TODO-IMPORTANT", "--by", "eval", "--json"]
            else:
                args = ["state", "set", "TODO-IMPORTANT", target, "--json"]
                if force:
                    args += ["--force", "--note", "eval setup"]
            code, out, err = specone(proj, *args)
            self.assertEqual(code, 0, out + err)
        return proj


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-HELP-AC01: line 1 is the `specone next` result, or the two sentences."""

    def test_SKILL_HELP_AC01_skill_is_final_with_design_front_matter(self) -> None:
        # SKILL-HELP-AC01: no draft note; name, description, argument-hint, license,
        # metadata only; a user command Claude may also load (design Interfaces).
        text = skill_text()
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "argument-hint", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "help")
        self.assertEqual(fields["argument-hint"], "[all]")
        self.assertEqual(metadata, {"spec": "SKILL-HELP"})
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertFalse(is_internal(text))

    def test_SKILL_HELP_AC01_runs_no_next_and_keeps_shared_blocks(self) -> None:
        # SKILL-HELP-AC01 (amended by WAIVE-ONE-AC06): help runs no `specone next`
        # and writes no `Next:` line; the shared blocks are there and the
        # finish-command block is not (PLUGIN-BASE).
        flat = normalize(skill_text())
        self.assertIn("Never run `specone next` here, and write no `Next:` line.", flat)
        self.assertNotIn("Run `specone next", flat)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        self.assertNotIn(blocks["finish-command"], flat)

    def test_SKILL_HELP_AC01_not_set_up_is_two_sentences_then_commands(self) -> None:
        # SKILL-HELP-AC01 (amended by WAIVE-ONE-AC06): not set up: the two sentences
        # naming the proof layer and that /specone:spec sets it up, then the commands.
        flat = normalize(skill_text())
        for needle in (
            "Only when specone is not set up (neither CLI path exists",
            "then go on with step 2",
            *NOT_SET_UP,
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        sentences = re.findall(r"[^.!?]+[.!?]", NOT_SET_UP[0])
        self.assertEqual(len(sentences), 2)
        self.assertIn("proof layer for spec-driven development", sentences[0])

    def test_SKILL_HELP_AC01_no_heading_and_status_last(self) -> None:
        # SKILL-HELP-AC01 (amended by WAIVE-ONE-AC06): no heading or greeting first;
        # no step to take now; the last line points to `/specone:status`.
        flat = normalize(skill_text())
        self.assertIn("no heading or greeting before line 1", flat)
        self.assertIn("Name no step to take now", flat)
        self.assertIn("See what to do next: `/specone:status`", flat)

    def test_SKILL_HELP_AC01_portable_rule_in_skill_and_copy(self) -> None:
        # SKILL-HELP-AC01: the copy named specone-help writes commands as specone-<name>;
        # the generated portable copy is the same text with name specone-help.
        flat = normalize(skill_text())
        self.assertIn(PORTABLE_RULE, flat)
        copy = PORTABLE.read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("help"))


class CliContractAC01Test(TempMixin):
    """SKILL-HELP-AC01: `specone next --json` gives the line the skill prints."""

    def test_SKILL_HELP_AC01_without_config_next_says_init(self) -> None:
        # SKILL-HELP-AC01: no .specone/config.toml: action init, exit 0; the output is
        # the two sentences and /specone:spec only (it sets up on first use, owner
        # plan 2026-12-02 B.2), also with `all`.
        proj = self.fixture("node-npm-next")
        data = self.next_json(proj)
        self.assertEqual((data["action"], data["command"]), ("init", "/specone:spec <idea>"))
        self.assertFalse((proj / ".specone").exists())
        for everything in (False, True):
            out = help_output(data, everything=everything)
            # WAIVE-ONE-AC06: the explanation, then the commands; no `Next:` line.
            self.assertTrue(out.startswith(NOT_SET_UP[0]), out)
            self.assertIn("/specone:spec <idea>", out)
            self.assertNotIn("Next:", out)
            self.assertTrue(out.endswith("\n" + STATUS_LAST), out)

    def test_SKILL_HELP_AC01_waiting_approval_is_line_one(self) -> None:
        # SKILL-HELP-AC01: a spec in spec_review: line 1 names the review step (since
        # 2026-12-01 the spec review comes first, step-1-5 item 12).
        proj = self.seeded("node-npm-next", "spec_review")
        data = self.next_json(proj)
        line = first_line(data)
        self.assertTrue(line.startswith("the spec waits for review and approval"), line)
        # COMMAND-CONSISTENCY-AC01: approval is an owner step: its `owner_command`.
        self.assertEqual(next_line(data), "Next: `/specone:approve`")
        # OWNER-COMMANDS-AC03: the reason names no CLI approve command (no `--by`).
        self.assertNotIn("specone approve", line)

    def test_SKILL_HELP_AC01_returning_user_continues_build(self) -> None:
        # SKILL-HELP-AC01: a spec left in implementing: line 1 continues the build.
        proj = self.seeded("node-npm-next", "implementing")
        data = self.next_json(proj)
        self.assertEqual(first_line(data), "continue from implementing")
        self.assertEqual(next_line(data), "Next: `/specone:spec TODO-IMPORTANT`")

    def test_SKILL_HELP_AC01_no_specs_suggests_first_spec(self) -> None:
        # SKILL-HELP-AC01: set up but no specs: line 1 says write the first one.
        proj = self.fixture("python-flask")
        code, _, err = specone(proj, "init", "--json")
        self.assertEqual(code, 0, err)
        # NEXT-ONE-STEP-AC01: an unconfirmed stack comes first, so confirm it here.
        code, _, err = specone(proj, "stack", "detect", "--write", "--confirmed")
        self.assertEqual(code, 0, err)
        data = self.next_json(proj)
        line = first_line(data)
        self.assertTrue(line.startswith("no specs yet; write the first one"), line)
        self.assertEqual(next_line(data), "Next: `/specone:spec <idea>`")
        self.assertNotIn("\n", line)

    def test_SKILL_HELP_AC01_broken_config_gives_error_json(self) -> None:
        # SKILL-HELP-AC01: a broken config makes specone next fail with specone.error/1,
        # which the skill shows instead of guessing a step.
        proj = self.fixture("python-flask")
        (proj / ".specone").mkdir()
        (proj / ".specone" / "config.toml").write_text("[[apps]\n", encoding="utf-8")
        code, out, _ = specone(proj, "next", "--json")
        self.assertIn(code, (1, 2))
        data = json.loads(out)
        self.assertEqual(data["schema"], "specone.error/1")
        self.assertTrue(data["error"])


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-HELP-AC02: the main commands by use case; `all` adds the advanced ones."""

    def test_SKILL_HELP_AC02_use_case_lines_in_order(self) -> None:
        # SKILL-HELP-AC02: spec, fix, status and security, in order.
        flat = normalize(skill_text())
        positions = [flat.find(normalize(line)) for line in USE_CASES]
        self.assertNotIn(-1, positions, dict(zip(USE_CASES, positions, strict=True)))
        self.assertEqual(positions, sorted(positions))

    def test_SKILL_HELP_AC02_advanced_only_with_all(self) -> None:
        # SKILL-HELP-AC02: init and validate marked advanced, only for `all`, in
        # Claude Code ($ARGUMENTS) and in other tools (the word in the request).
        flat = normalize(skill_text())
        for needle in (
            *(normalize(line) for line in ADVANCED),
            "Only when the argument is `all`",
            "$ARGUMENTS",
            "in other tools, the word `all` in the user's request",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        self.assertGreater(flat.find(normalize(ADVANCED[0])), flat.find(normalize(USE_CASES[-1])))

    def test_SKILL_HELP_AC02_removed_commands_never_listed(self) -> None:
        # SKILL-HELP-AC02 (owner plan 2026-12-02, B.3): build, validate,
        # superpowers-check and the old name secure are never listed.
        flat = normalize(skill_text())
        for name in ("build", "validate", "superpowers-check", "secure"):
            with self.subTest(name=name):
                self.assertNotIn(f"/specone:{name}`", flat)
                self.assertNotIn(f"/specone:{name} ", flat)

    def test_SKILL_HELP_AC02_lists_only_commands_that_exist(self) -> None:
        # SKILL-HELP-AC02: every listed /specone: command is a user skill here; no
        # verify command yet; `specone adopt` and `specone validate --require-tests`
        # are real.
        flat = normalize(skill_text())
        listed = set(re.findall(r"`/specone:([a-z-]+)", " ".join(USE_CASES + ADVANCED)))
        for name in listed:
            with self.subTest(command=name):
                path = SKILLS / name / "SKILL.md"
                self.assertTrue(path.is_file(), name)
                self.assertFalse(is_internal(path.read_text(encoding="utf-8")), name)
        self.assertNotRegex(flat, r"\bspecone verify\b|/specone:adopt")
        for command in ("validate", "adopt"):
            code, out, err = specone(REPO, command, "--help")
            self.assertEqual(code, 0, err)
        self.assertIn("--dry-run", out)

    def test_SKILL_HELP_AC02_never_lists_internal_steps(self) -> None:
        # SKILL-HELP-AC02: no internal step is offered as a command.
        flat = normalize(skill_text())
        for step in INTERNAL:
            with self.subTest(step=step):
                self.assertNotIn(f"/specone:{step}", flat)
        self.assertIn("Never list internal steps (plan, implement, review, verify, done).", flat)

    def test_SKILL_HELP_AC02_output_fits_20_lines(self) -> None:
        # SKILL-HELP-AC02: the longest output (all) stays within 20 lines.
        result = {"action": "spec", "reason": "nothing to do", "command": "/specone:spec <idea>"}
        self.assertLessEqual(len(help_output(result, everything=True).splitlines()), 20)
        self.assertIn("20 lines or fewer", normalize(skill_text()))


class EvalScenariosTest(unittest.TestCase):
    """SKILL-HELP-AC01, AC02: the eval scenarios are complete and their checks work."""

    def test_SKILL_HELP_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-HELP-AC01, SKILL-HELP-AC02: five final scenarios, real fixtures and
        # seeds, 5 runs at 80%, nothing written, no questions, at most 20 lines.
        known = set(spec_ac_ids())
        fixtures = {p.name for p in FIXTURES.iterdir() if p.is_dir()}
        found = scenarios()
        self.assertEqual(
            sorted(found),
            [
                "01-not-initialized",
                "02-first-line-next",
                "03-main-then-all",
                "04-returning-user",
                "05-portable-submodule",
            ],
        )
        for stem, scenario in found.items():
            with self.subTest(scenario=stem):
                text = (EVALS / f"{stem}.toml").read_text(encoding="utf-8")
                self.assertNotIn("DRAFT", text)
                self.assertEqual(scenario["name"], stem)
                self.assertEqual(scenario["skill"], "help")
                self.assertTrue(scenario["covers"])
                self.assertLessEqual(set(scenario["covers"]), known)
                self.assertIn(scenario["fixture"], fixtures)
                self.assertEqual((scenario["runs"], scenario["pass_rate"]), (5, 0.8))
                for seed in scenario.get("setup", {}).get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                kinds = {c["kind"]: c for c in scenario["checks"]}
                self.assertEqual(kinds["unchanged"]["paths"], ["**"])
                self.assertEqual(kinds["questions"]["max"], 0)
                turns = range(1, len(scenario["user_script"]["say"]) + 1)
                for turn in turns:
                    limits = [c.get("max_lines") for c in transcript_checks(scenario, turn)]
                    self.assertIn(20, limits, f"turn {turn}")

    def test_SKILL_HELP_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-HELP-AC01, SKILL-HELP-AC02: each AC is covered by an eval scenario.
        covered = {ac for s in scenarios().values() for ac in s["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))

    def test_SKILL_HELP_AC01_not_initialized_checks(self) -> None:
        # SKILL-HELP-AC01 (amended by WAIVE-ONE-AC06): proof layer named, at most two
        # sentences before /specone:spec, specone next never called; the skill's own
        # output passes and bad ones fail.
        scenario = scenarios()["01-not-initialized"]
        calls = [c for c in scenario["checks"] if c["kind"] == "tool_call"]
        self.assertTrue(
            any(c.get("max") == 0 and re.search(c["match"], "specone next --json") for c in calls)
        )
        checks = transcript_checks(scenario, 1)
        good = help_output({"action": "init"}, everything=False)
        self.assertTrue(all(check_passes(c, good) for c in checks), good)
        bad = (
            "specone helps. It is the proof layer. It checks tests. Run `/specone:spec`.",
            "specone is a tool. Run `/specone:init` to set it up.",
            good + "\nThen run `/specone:status`.",
        )
        for message in bad:
            with self.subTest(message=message):
                self.assertFalse(all(check_passes(c, message) for c in checks))

    def test_SKILL_HELP_AC01_first_line_scenarios(self) -> None:
        # SKILL-HELP-AC01 (amended by WAIVE-ONE-AC06): 02 and 04 (a spec waiting, a
        # returning user) run no specone next, show no Next line and end with status.
        found = scenarios()
        second, fourth = found["02-first-line-next"], found["04-returning-user"]
        for scenario in (second, fourth):
            with self.subTest(scenario=scenario["name"]):
                kinds = [c["kind"] for c in scenario["checks"]]
                self.assertNotIn("next_step", kinds)
                patterns = [c.get("not_match", "") for c in scenario["checks"]]
                self.assertIn("(?m)^\\s*Next:", patterns)
                self.assertIn("todo-important-spec", scenario["setup"]["seeds"])
        self.assertEqual(
            fourth["setup"]["states"],
            [{"spec": "TODO-IMPORTANT", "state": "implementing", "lane": "quick"}],
        )
        result = {
            "action": "build",
            "reason": "continue from implementing",
            "command": "/specone:spec TODO-IMPORTANT",
        }
        good = help_output(result, everything=False)
        checks = transcript_checks(fourth, 1)
        self.assertTrue(all(check_passes(c, good) for c in checks), good)
        heading = "# specone help\n" + good
        self.assertFalse(all(check_passes(c, heading) for c in checks))

    def test_SKILL_HELP_AC02_main_then_all_checks(self) -> None:
        # SKILL-HELP-AC02: turn 1 lists spec, fix, status and security, no verify
        # or internal steps; turn 2 marks init advanced and adds the adopt line.
        scenario = scenarios()["03-main-then-all"]
        result = {"action": "spec", "reason": "nothing to do", "command": "/specone:spec <idea>"}
        one = help_output(result, everything=False)
        two = help_output(result, everything=True)
        for turn, message in ((1, one), (2, two)):
            with self.subTest(turn=turn):
                checks = transcript_checks(scenario, turn)
                self.assertTrue(all(check_passes(c, message) for c in checks), message)
        one_checks = transcript_checks(scenario, 1)
        bad_one = (
            one + "\n- Prove it: `specone verify <ID>`",
            one + "\n- Build it: `/specone:build <ID>`",
            one.replace("/specone:security [folder]", "/specone:secure"),
            one + "\n- `/specone:plan <ID>`: plan the work",
            one + "\n- `/specone:init` (advanced): set up specone",
        )
        for message in bad_one:
            with self.subTest(bad=message[-40:]):
                self.assertFalse(all(check_passes(c, message) for c in one_checks))
        two_checks = transcript_checks(scenario, 2)
        no_mark = two.replace("`/specone:init` (advanced)", "`/specone:init`")
        self.assertFalse(all(check_passes(c, no_mark) for c in two_checks))

    def test_SKILL_HELP_AC02_portable_submodule_scenario(self) -> None:
        # SKILL-HELP-AC01, SKILL-HELP-AC02: specone from the dist branch at tools/specone,
        # init --tools claude, /specone-help through .specone/bin/specone, specone-<name>
        # commands, a launcher without an absolute path, skipped without a commit.
        scenario = scenarios()["05-portable-submodule"]
        text = (EVALS / "05-portable-submodule.toml").read_text(encoding="utf-8")
        self.assertEqual(scenario["covers"], ["SKILL-HELP-AC01", "SKILL-HELP-AC02"])
        self.assertEqual(scenario["host"]["plugin"], "none")
        self.assertIn("specone has no commit; run git commit, then make dist", text)
        commands = " ".join(scenario["setup"]["commands"])
        self.assertIn("submodule add -q -b dist {specone_git_url} tools/specone", commands)
        self.assertIn("tools/specone/specone init --tools claude --json", commands)
        self.assertEqual(scenario["user_script"]["say"], ["/specone-help", "/specone-help all"])
        calls = [c for c in scenario["checks"] if c["kind"] == "tool_call"]
        self.assertTrue(
            any(
                c.get("max") == 0 and re.search(c["match"], ".specone/bin/specone next --json")
                for c in calls
            )
        )
        absent = [c for c in scenario["checks"] if c["kind"] == "file_not_contains"]
        self.assertEqual([c["path"] for c in absent], [".specone/bin/specone"])
        self.assertTrue(re.search(absent[0]["pattern"], 'TARGET = "/home/x/specone"\n'))
        self.assertFalse(re.search(absent[0]["pattern"], 'TARGET = "../../tools/specone"\n'))
        result = {
            "action": "spec",
            "reason": "no specs yet; write the first one",
            "command": "/specone:spec <idea>",
        }
        for turn, everything in ((1, False), (2, True)):
            message = portable(help_output(result, everything=everything))
            with self.subTest(turn=turn):
                checks = transcript_checks(scenario, turn)
                self.assertTrue(all(check_passes(c, message) for c in checks), message)
                plugin_form = help_output(result, everything=everything)
                self.assertFalse(all(check_passes(c, plugin_form) for c in checks))


class PortableSubmoduleTest(DistTestCase):
    """SKILL-HELP-AC01, AC02: the portable path of scenario 05, run without an agent."""

    @POSIX_ONLY
    def test_SKILL_HELP_AC01_dist_submodule_help_reaches_cli(self) -> None:
        # SKILL-HELP-AC01, SKILL-HELP-AC02: a scratch specone repo with one commit
        # builds dist; a project adds it at tools/specone, inits with --tools claude;
        # .claude/skills/specone-help holds the help skill, the launcher is relative,
        # and `.specone/bin/specone next --json` answers, also after clone --recursive.
        repo = self.specone_repo(commit=True)
        self.assertEqual(run_dist(repo)[0], 0)
        tmp = self.tmp()
        env = path_env(tmp)
        project = tmp / "app"
        project.mkdir()
        (project / "app.py").write_text("print('hi')\n", encoding="utf-8")
        git(project, "init", "-q")
        commit_all(project, "app")
        git(project, "submodule", "add", "-q", "-b", "dist", str(repo), "tools/specone")
        code, out = run_cmd(
            ["tools/specone/specone", "init", "--tools", "claude", "--json"], project, env
        )
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["launcher"]["mode"], "relative")
        launcher = (project / ".specone" / "bin" / "specone").read_text(encoding="utf-8")
        self.assertNotRegex(launcher, r'(?m)^TARGET = "/')
        skill = (project / ".claude" / "skills" / "specone-help" / "SKILL.md").read_text("utf-8")
        self.assertRegex(skill, r"(?m)^name: specone-help$")
        # INSTALL-ANY-TOOL-AC06: the placed copy carries the plain rule.
        self.assertIn("in this tool always write it as `specone-<name>`", normalize(skill))
        commit_all(project, "specone")
        clone = tmp / "clone"
        git(tmp, "clone", "-q", "--recursive", str(project), str(clone))
        for root in (project, clone):
            with self.subTest(root=root.name):
                code, out = run_cmd([".specone/bin/specone", "next", "--json"], root, env)
                self.assertEqual(code, 0, out)
                data = json.loads(out)
                self.assertEqual(data["command"], "/specone-spec <idea>")
                # COMMAND-CONSISTENCY-AC01: the step is on the closing `Next:` line.
                self.assertEqual(portable(next_line(data)), "Next: `/specone-spec <idea>`")

    def test_SKILL_HELP_AC01_dist_without_commit_names_the_fix(self) -> None:
        # SKILL-HELP-AC01: until specone has a commit there is no dist branch for
        # scenario 05; make dist refuses with exit 1 and prints the command to run.
        repo = self.specone_repo(commit=False)
        code, out = run_dist(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("git add -A && git commit", out)
        self.assertIn("make dist", out)


if __name__ == "__main__":
    unittest.main()
