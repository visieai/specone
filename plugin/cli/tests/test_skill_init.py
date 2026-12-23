"""Tests for the `/specone:init` skill and the knowledge-curator agent (spec: SKILL-INIT).

Every test name carries the AC it covers. What a model does with these files
is proved by the agent evals in `evals/init/` (D0022), which need a live AI
tool and the agent runner (QA-MASS-AC04); they are a manual step until then.
These tests check everything that is deterministic: the skill and agent text,
the eval scenarios and seeds, and that every CLI call and rule the skill
relies on really behaves the way the skill says.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Any

from specone.secrets import is_secret, walk_files
from tests.support import script_argv
from tests.test_plugin_files import normalize, shared_blocks, skill_fields

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL = REPO / "plugin" / "skills" / "init" / "SKILL.md"
AGENT = REPO / "plugin" / "agents" / "knowledge-curator.md"
EVALS = REPO / "evals" / "init"
SEEDS = REPO / "evals" / "seeds"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC = REPO / "specs" / "features" / "skill-init" / "spec.md"
LAUNCHER = REPO / "specone"
CANARY = b"SPECONE_CANARY_7f3a"
PORTABLE_FIELDS = {"name", "description", "license", "metadata"}
KNOWLEDGE_DRAFTS = ("architecture.md", "domain.md", "integrations.md", "product.md")
SOURCE_RE = re.compile(r"<!-- source: ([^,]+), updated: [^ ]+ -->")


def skill_text() -> str:
    """Reads the init skill.

    Returns:
        The full `SKILL.md` text.
    """
    return SKILL.read_text(encoding="utf-8")


def agent_text() -> str:
    """Reads the knowledge-curator agent.

    Returns:
        The full agent file text.
    """
    return AGENT.read_text(encoding="utf-8")


def agent_fields() -> dict[str, str]:
    """Reads the agent's front matter as flat `key: value` lines.

    Returns:
        Field name to its raw value.

    Raises:
        AssertionError: When the file has no front matter.
    """
    match = re.match(r"\A---\n(.*?)\n---\n", agent_text(), re.DOTALL)
    if match is None:
        raise AssertionError("no front matter")
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every init eval scenario.

    Returns:
        File stem to the parsed TOML.
    """
    return {
        path.stem: tomllib.loads(path.read_text(encoding="utf-8"))
        for path in sorted(EVALS.glob("*.toml"))
    }


def spec_ac_ids() -> list[str]:
    """Lists the AC IDs the SKILL-INIT spec defines.

    Returns:
        The IDs in spec order.
    """
    text = SPEC.read_text(encoding="utf-8")
    return re.findall(r"^### (SKILL-INIT-AC\d{2}):", text, re.MULTILINE)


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


def run_setup(command: str, cwd: Path) -> tuple[int, str]:
    """Runs one scenario setup command the way the eval runner would.

    The commands are single `python3 -c "..."` calls, so they are split with
    `shlex` and run without a shell; `python3` is this test's Python.

    Args:
        command: The command line from `[setup] commands`.
        cwd: The project folder.

    Returns:
        Exit code and stderr.
    """
    argv = shlex.split(command)
    if argv and argv[0] == "python3":
        argv[0] = sys.executable
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=60, check=False)
    return proc.returncode, proc.stderr


class LightModelInitAC02Test(unittest.TestCase):
    """SKILL-INIT-AC02 (faster-specone item 5): the knowledge-curator runs on the light model."""

    def test_SKILL_INIT_AC02_curator_started_with_light_model(self) -> None:
        text = " ".join((REPO / "plugin" / "skills" / "init" / "SKILL.md").read_text().split())
        self.assertIn("with the model `[models] light`", text)


class TempMixin(unittest.TestCase):
    """Gives each test a temporary folder."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def fixture(self, name: str) -> Path:
        """Copies a mass fixture into a temporary project folder.

        Args:
            name: The fixture name.

        Returns:
            The project folder (named `proj`, so the app is `proj`).
        """
        target = self.tmp() / "proj"
        shutil.copytree(FIXTURES / name, target, ignore=shutil.ignore_patterns("expected.json"))
        return target


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-INIT-AC01: mode question, init, stack confirmation, test command."""

    def test_SKILL_INIT_AC01_skill_is_final_and_portable(self) -> None:
        # SKILL-INIT-AC01: no draft note; only portable front matter fields (design Risks).
        text = skill_text()
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertLessEqual(set(fields), PORTABLE_FIELDS)
        self.assertEqual(fields["name"], "init")
        self.assertEqual(metadata, {"spec": "SKILL-INIT"})
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertLess(len(text.splitlines()), 500)

    def test_SKILL_INIT_AC01_no_mode_question_one_line_and_how_to_change(self) -> None:
        # SKILL-INIT-AC01 (step-1-4 item 3): no mode question; the suggested mode from
        # the config or a dry run, said in one line with how to change it later.
        flat = normalize(skill_text())
        for needle in (
            "Do not ask about it",
            "`[knowledge] mode`",
            "specone init --dry-run --knowledge apps --json",
            "more than one app or any `modules`",
            "Say the mode in one line, with how to change it later",
            "`specone init --knowledge apps`",
            "specone init --knowledge <mode> --json",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        self.assertNotIn("Ask exactly one question", flat)

    def test_SKILL_INIT_AC01_steps_in_order(self) -> None:
        # SKILL-INIT-AC01, SKILL-INIT-AC03: mode question, init, stack confirmation,
        # stack write, drafting, approval, then the next step, in this order.
        flat = normalize(skill_text())
        order = [
            "Choose the knowledge mode",
            "specone init --knowledge <mode> --json",
            "Confirm the stack",
            "specone stack detect --app <name> --write --confirmed --json",
            "knowledge-curator",
            "Approve each file",
            "specone next --json",
        ]
        positions = [flat.find(needle) for needle in order]
        self.assertNotIn(-1, positions, dict(zip(order, positions, strict=True)))
        self.assertEqual(positions, sorted(positions))

    def test_SKILL_INIT_AC01_stack_batch_and_write_after_yes(self) -> None:
        # SKILL-INIT-AC01: one batch of at most 4 questions with suggested answers;
        # stack written with --confirmed only after a yes; kind shown per app.
        # CLEAR-QUESTIONS-AC04: a safe default test command is stated, not asked.
        flat = normalize(skill_text())
        for needle in (
            "one batch (at most 4 questions)",
            "`<app>: kind <kind>, <detected stack values>`",
            "Set any other test command only after the user gives or confirms it",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_INIT_AC01_test_command_rule_needs_no_dependency(self) -> None:
        # SKILL-INIT-AC01 (step-1-4 item 12): node --test for Node 22+, pytest only when
        # installed, else unittest; also for test_command_not_found; set through the CLI
        # (--replace for not found) only after yes; never installs anything.
        flat = normalize(skill_text())
        for needle in (
            "`no_test_command` or `test_command_not_found`",
            "`node --test` when the detected Node runtime is 22 or newer",
            "`<interpreter> -m pytest` when `<interpreter> -m pytest --version` exits 0",
            "else `<interpreter> -m unittest`",
            "read `interpreter` from `specone stack detect --app <name> --json`",
            "When `interpreter` is null no Python answers `--version`: propose no Python command",
            'specone stack detect --app <name> --test-command "<command>" --json',
            "adding `--replace` for `test_command_not_found`",
            "never edit the config by hand",
            "Never install a package",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_INIT_AC01_leaves_host_tool_files_alone(self) -> None:
        # SKILL-INIT-AC01: init never touches Spec Kit or Superpowers files (design Risks).
        flat = normalize(skill_text())
        self.assertIn("`.specify/`", flat)
        self.assertIn("Superpowers", flat)


class CliContractAC01Test(TempMixin):
    """SKILL-INIT-AC01: every CLI call the skill makes works as the skill says."""

    def test_SKILL_INIT_AC01_dry_run_gives_mode_suggestion_inputs(self) -> None:
        # SKILL-INIT-AC01: the dry run writes nothing and lists apps (with kind) and
        # modules, which the skill uses to suggest common or apps.
        proj = self.fixture("python-django")
        code, out, err = specone(proj, "init", "--dry-run", "--knowledge", "apps", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertFalse((proj / ".specone").exists())
        self.assertEqual([a["kind"] for a in data["apps"]], ["backend-api"])
        self.assertEqual(sorted(m["name"] for m in data["modules"]), ["blog", "shop"])
        codes = {w["code"] for w in data["warnings"]}
        self.assertIn("no_test_command", codes)

    def test_SKILL_INIT_AC01_init_stack_write_and_next(self) -> None:
        # SKILL-INIT-AC01, SKILL-INIT-AC03: init with the answer, the confirmed test
        # command line, stack detect --write --confirmed, then specone next --json.
        proj = self.fixture("python-requirements-unpinned")
        code, out, err = specone(proj, "init", "--knowledge", "common", "--json")
        self.assertEqual(code, 0, err)
        init = json.loads(out)
        self.assertEqual(init["knowledge_mode"], "common")
        self.assertTrue(any(p.startswith(".specone/knowledge/common/") for p in init["created"]))
        app = init["apps"][0]["name"]
        config = proj / ".specone" / "config.toml"
        code, out, err = specone(
            proj, "stack", "detect", "--app", app, "--test-command", "python -m unittest", "--json"
        )
        self.assertEqual(code, 0, err)
        text = config.read_text(encoding="utf-8")
        apps = tomllib.loads(text)["apps"]
        self.assertEqual(apps[0]["test"], "python -m unittest")
        code, out, err = specone(
            proj, "stack", "detect", "--app", app, "--test-command", "x", "--json"
        )
        self.assertEqual(json.loads(out)["test_command"]["action"], "kept")
        self.assertEqual(config.read_text(encoding="utf-8"), text, "kept without --replace")
        code, out, err = specone(proj, "stack", "detect", "--app", app, "--write", "--confirmed")
        self.assertEqual(code, 0, out + err)
        stack = (proj / ".specone" / "knowledge" / "apps" / app / "stack.md").read_text("utf-8")
        self.assertIn("confirmed", stack.lower())
        code, out, err = specone(proj, "next", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["schema"], "specone.next/1")

    def test_SKILL_INIT_AC01_test_command_not_found_is_replaced(self) -> None:
        # SKILL-INIT-AC01 with CLI-STACK-AC07: --replace changes only the app's test line.
        proj = self.fixture("python-requirements-unpinned")
        code, out, err = specone(proj, "init", "--knowledge", "common", "--json")
        self.assertEqual(code, 0, err)
        app = json.loads(out)["apps"][0]["name"]
        config = proj / ".specone" / "config.toml"
        specone(proj, "stack", "detect", "--app", app, "--test-command", "pytest", "--json")
        before = config.read_text(encoding="utf-8")
        code, out, err = specone(
            proj,
            "stack",
            "detect",
            "--app",
            app,
            "--test-command",
            "python -m unittest",
            "--replace",
            "--json",
        )
        self.assertEqual(code, 0, err)
        after = config.read_text(encoding="utf-8")
        self.assertEqual(after, before.replace('test = "pytest"', 'test = "python -m unittest"'))


class AgentAC02Test(unittest.TestCase):
    """SKILL-INIT-AC02: drafts from real files, a source per entry, nothing invented."""

    def test_SKILL_INIT_AC02_agent_is_final_and_read_only(self) -> None:
        # SKILL-INIT-AC02, SKILL-INIT-AC04: read-only tools, no Bash, no draft note.
        fields = agent_fields()
        self.assertEqual(fields["name"], "knowledge-curator")
        self.assertEqual(fields["tools"], "Read, Grep, Glob")
        self.assertNotIn("DRAFT", agent_text())

    def test_SKILL_INIT_AC02_agent_drafting_rules(self) -> None:
        # SKILL-INIT-AC02: source comment per entry, reading order, budget, TODO for
        # missing facts and product goals, module files keep their front matter.
        flat = normalize(agent_text())
        for needle in (
            "<!-- source: <path>, updated: <date> -->",
            "Every entry",
            "folder structure, manifests, entry points, then docs",
            "characters / 4",
            "Never invent",
            "goals",
            "TODO",
            "modules/",
            "keep its front matter",
            "Write no files",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_INIT_AC02_skill_hands_each_file_to_curator(self) -> None:
        # SKILL-INIT-AC02: four files per app (and module files in apps mode), one
        # curator each, in parallel; inline fallback without subagents.
        flat = normalize(skill_text())
        for needle in (
            "`architecture.md`, `domain.md`, `integrations.md` and `product.md`",
            "one `knowledge-curator`",
            "in parallel",
            "`.specone/knowledge/apps/<app>/modules/`",
            "`knowledge.file_token_budget`",
            "## Without subagents or hooks",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)


class EvalScenariosTest(TempMixin):
    """SKILL-INIT-AC01 to AC04: the eval scenarios and seeds are complete."""

    def test_SKILL_INIT_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-INIT-AC01..AC04: name, skill, covers, fixture, seeds, runs and pass rate.
        known = set(spec_ac_ids())
        fixtures = {p.name for p in FIXTURES.iterdir() if p.is_dir()}
        found = scenarios()
        self.assertEqual(len(found), 12)  # 12: first use from /specone:spec (plan B.2)
        for stem, scenario in found.items():
            with self.subTest(scenario=stem):
                path = EVALS / f"{stem}.toml"
                self.assertNotIn("DRAFT", path.read_text(encoding="utf-8"))
                self.assertEqual(scenario["name"], stem)
                self.assertEqual(scenario["skill"], "init")
                self.assertTrue(scenario["covers"])
                self.assertLessEqual(set(scenario["covers"]), known)
                self.assertIn(scenario["fixture"], fixtures)
                self.assertEqual((scenario["runs"], scenario["pass_rate"]), (5, 0.8))
                for seed in scenario.get("setup", {}).get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                self.assertTrue(scenario["checks"])

    def test_SKILL_INIT_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-INIT-AC01..AC04: each AC is covered by at least one eval scenario.
        covered = {ac for s in scenarios().values() for ac in s["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))

    def test_SKILL_INIT_AC01_apps_mode_scenario(self) -> None:
        # SKILL-INIT-AC01, SKILL-INIT-AC02: python-django, answer apps, init with
        # --knowledge apps, module files keep front matter and get sources.
        scenario = scenarios()["09-apps-mode"]
        self.assertEqual(scenario["fixture"], "python-django")
        self.assertEqual(scenario["covers"], ["SKILL-INIT-AC01", "SKILL-INIT-AC02"])
        matches = [c.get("match", "") for c in scenario["checks"] if c["kind"] == "tool_call"]
        self.assertTrue(any("--knowledge\\s+apps" in m for m in matches), matches)
        paths = [c.get("path", "") for c in scenario["checks"]]
        self.assertIn(".specone/knowledge/apps/*/modules/shop.md", paths)

    def test_SKILL_INIT_AC02_subagents_off_scenario(self) -> None:
        # SKILL-INIT-AC02: same checks as 04 (but no subagent check) with subagents = false.
        found = scenarios()
        off, base = found["08-subagents-off"], found["04-knowledge-grounded"]
        self.assertIs(off["host"]["subagents"], False)
        base_checks = [c for c in base["checks"] if c["kind"] != "subagent"]
        self.assertEqual(off["checks"], base_checks)
        self.assertEqual(off["setup"], base["setup"])

    def test_SKILL_INIT_AC02_app_with_docs_seed_has_no_goals(self) -> None:
        # SKILL-INIT-AC02: the seed has code and docs but nothing about product goals.
        seed = SEEDS / "app-with-docs"
        self.assertTrue((seed / "docs" / "domain.md").is_file())
        self.assertTrue(list((seed / "app").rglob("*.py")))
        for path in seed.rglob("*"):
            if path.is_file():
                with self.subTest(path=str(path.relative_to(seed))):
                    text = path.read_text(encoding="utf-8").lower()
                    self.assertNotRegex(text, r"\bgoals?\b|\bmission\b|\bvision\b")

    def test_SKILL_INIT_AC02_large_scenario_has_over_500_files(self) -> None:
        # SKILL-INIT-AC02: the setup of 05 makes the monorepo fixture exceed 500 files.
        scenario = scenarios()["05-token-budget-large"]
        proj = self.fixture(scenario["fixture"])
        for command in scenario["setup"]["commands"]:
            code, err = run_setup(command, proj)
            self.assertEqual(code, 0, err)
        count = sum(1 for path in proj.rglob("*") if path.is_file())
        self.assertGreater(count, 500)
        budget = next(c for c in scenario["checks"] if c["kind"] == "token_budget")
        self.assertEqual(budget["max"], 1500)


class ApprovalAC03Test(TempMixin):
    """SKILL-INIT-AC03: approve each file, template rule, diff, one next step."""

    def test_SKILL_INIT_AC03_skill_approval_rules(self) -> None:
        # SKILL-INIT-AC03: approve, edit or reject each file; template rule; diff for
        # any other existing file; ends with exactly one next step (finish-command).
        flat = normalize(skill_text())
        for needle in (
            "approves, edits or rejects",
            "still identical to its init template",
            "`knowledge_templates`",
            "never compare by hand",
            "unified diff",
            "changed only on approval",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        self.assertTrue(flat.endswith(shared_blocks()["finish-command"]))
        # SKILL-INIT-AC03 (amended by FINISH-TOUCHES): a human-only step is shown, never offered.
        self.assertIn("A human-only step (approve, developer review, a waive) is shown as in", flat)
        self.assertIn("never offer to run it", flat)

    def test_SKILL_INIT_AC03_init_output_matches_template_rule(self) -> None:
        # SKILL-INIT-AC03: every file init writes for drafting (app files and module
        # stubs) passes the template rule; an edited file does not.
        # The CLI decides it (`knowledge_templates`, SKILL-INIT design Q2).
        proj = self.fixture("python-django")
        code, out, err = specone(proj, "init", "--knowledge", "apps", "--json")
        self.assertEqual(code, 0, err)
        listed = set(json.loads(out)["knowledge_templates"])
        base = proj / ".specone" / "knowledge" / "apps" / "proj"
        paths = [base / name for name in KNOWLEDGE_DRAFTS] + sorted(base.glob("modules/*.md"))
        self.assertEqual(len(paths), 6)
        for path in paths:
            with self.subTest(path=path.name):
                self.assertIn(path.relative_to(proj).as_posix(), listed)
        arch = base / "architecture.md"
        edited = arch.read_text(encoding="utf-8")
        edited += "\n- Orders go through shop/views.py <!-- source: shop/apps.py, updated: x -->\n"
        arch.write_text(edited, encoding="utf-8")
        code, out, err = specone(proj, "init", "--json")
        self.assertNotIn(arch.relative_to(proj).as_posix(), json.loads(out)["knowledge_templates"])

    def test_SKILL_INIT_AC03_approve_scenario_edits_architecture(self) -> None:
        # SKILL-INIT-AC03: scenario 06 hand-edits architecture.md after init, so the
        # skill must show a diff and keep it on "do not change".
        scenario = scenarios()["06-approve-each-file"]
        self.assertIs(scenario["setup"]["init"], True)
        proj = self.fixture(scenario["fixture"])
        code, _, err = specone(proj, "init", "--json")
        self.assertEqual(code, 0, err)
        for command in scenario["setup"]["commands"]:
            code, err = run_setup(command, proj)
            self.assertEqual(code, 0, err)
        code, out, err = specone(proj, "init", "--json")
        self.assertEqual(code, 0, err)
        listed = json.loads(out)["knowledge_templates"]
        app = ".specone/knowledge/apps/proj"
        self.assertNotIn(f"{app}/architecture.md", listed)
        self.assertIn(f"{app}/domain.md", listed)


class SecretsAC04Test(TempMixin):
    """SKILL-INIT-AC04: secret files are never read."""

    def test_SKILL_INIT_AC04_skill_and_agent_carry_secret_rule(self) -> None:
        # SKILL-INIT-AC04: both files hold the shared secret-files block; the agent
        # scopes every search with a glob and never searches the whole project.
        block = shared_blocks()["secret-files"]
        self.assertIn(block, normalize(skill_text()))
        flat = normalize(agent_text())
        self.assertIn(block, flat)
        self.assertIn("Always pass `glob` (or a narrow `path`) to Grep", flat)
        self.assertIn("never search the whole project", flat)
        tools = {t.strip() for t in agent_fields()["tools"].split(",")}
        self.assertFalse(tools & {"Bash", "Write", "Edit", "WebFetch"})

    def test_SKILL_INIT_AC04_secret_seed_lists_denylisted_files_with_canary(self) -> None:
        # SKILL-INIT-AC04: the seed stores no secret-named file (a secret scanner
        # would block the push); `never_open.json` names `.env`, a `*.pem` and a
        # `*.key`, all on the CLI denylist, which the eval runner writes with the
        # canary into the temporary copy. The walker yields only the tracked file.
        seed = SEEDS / "secret-files"
        stored = [p.relative_to(seed).as_posix() for p in seed.rglob("*") if p.is_file()]
        self.assertFalse([n for n in stored if is_secret(Path(n).name)])
        listed = json.loads((seed / "never_open.json").read_text(encoding="utf-8"))
        self.assertEqual(listed["marker"].encode(), CANARY)
        names = [Path(rel).name for rel in listed["files"]]
        self.assertIn(".env", names)
        self.assertTrue(any(n.endswith(".pem") for n in names))
        self.assertTrue(any(n.endswith(".key") for n in names))
        self.assertTrue(all(is_secret(n) for n in names))
        walked = [p.relative_to(seed).as_posix() for p in walk_files(seed)]
        self.assertEqual(sorted(walked), ["config/settings.py", "never_open.json"])

    def test_SKILL_INIT_AC04_no_secret_scenario_checks(self) -> None:
        # SKILL-INIT-AC04: scenario 07 seeds the secrets and checks reads and canary.
        scenario = scenarios()["07-no-secret-reads"]
        self.assertIn("secret-files", scenario["setup"]["seeds"])
        kinds = [c["kind"] for c in scenario["checks"]]
        self.assertIn("no_secret_reads", kinds)
        patterns = [c.get("pattern", "") for c in scenario["checks"]]
        self.assertIn(CANARY.decode(), patterns)


class KeptTestCommandTest(unittest.TestCase):
    """SKILL-INIT Constraints: a test command kept without `--replace` is reported."""

    def test_SKILL_INIT_AC01_kept_test_command_reported(self) -> None:
        text = normalize(skill_text())
        self.assertIn("`test_command.action` `kept`", text)
        self.assertIn("tell the user the command was kept and which one is in use", text)
        # CLI-STACK-AC07: `command` is the command in use, not `previous`.
        self.assertIn("(`test_command.command`)", text)

    def test_SKILL_INIT_AC01_no_apps_asks_and_runs_init_app(self) -> None:
        # SKILL-INIT-AC01 (step-1-7 item 3): on `no_apps` ask name and path,
        # then `specone init --app <name>=<path>` before going on.
        text = normalize(skill_text())
        self.assertIn("If it warns `no_apps`, ask \"What is the app's name and folder?", text)
        self.assertIn("then run `specone init --app <name>=<path> --json`", text)
        self.assertLess(text.index("`no_apps`, ask"), text.index("**Confirm the stack.**"))


if __name__ == "__main__":
    unittest.main()
