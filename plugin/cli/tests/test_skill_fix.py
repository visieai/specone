"""Tests for `/specone:fix`, the spec-driven bug fix (spec: SKILL-FIX).

Every test name carries the AC it covers. What a model says and does is
proved by the agent evals in `evals/fix/` (D0022), which need a live AI tool
and the agent runner (QA-MASS-AC04). These tests check what is
deterministic: the skill text (owner step, reopen moves, lane check, red
run, hand-over, finish block), the CLI calls the skill relies on (map, new,
state moves, lane, approve, testrun) on the eval seeds, and the eval
scenarios themselves.

AC IDs of the made-up eval specs are never written out, so specone's own trace
does not read them as mentions of a real spec.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

from tests.eval_kinds import runner_kinds
from tests.flow_support import ac_ids, json_out, portable_skill_text, with_parts
from tests.support import POSIX_ONLY, run_cli
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields
from tests.test_skill_spec import section

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = REPO / "plugin" / "skills"
SKILL = SKILLS / "fix" / "SKILL.md"
DONE_SKILL = SKILLS / "done" / "SKILL.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-fix"
EVALS = REPO / "evals" / "fix"
SEEDS = REPO / "evals" / "seeds"
TOOLS = REPO / "evals" / "tools"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
RUNNER = REPO / "evals" / "agent" / "runner.py"
SPEC_FILE = REPO / "specs" / "features" / "skill-fix" / "spec.md"
README = REPO / "evals" / "README.md"

PW = "PWRESET"
PW_AC1, PW_AC2, PW_AC3 = ac_ids(PW, 3)
TODO = "TODO-IMPORTANT"
FILTER = "TODO-FILTER"
TEST_COMMAND = "python3 -m unittest discover -s testsuite -t ."
SETUP_COMMAND = (
    '{cli} stack detect --app proj --test-command "' + TEST_COMMAND + '" --replace --json'
)
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
RUNNER_KINDS = runner_kinds()  # the runner's one list (QA-MASS-AC04)
LANE_QUICK = "`specone lane <ID> quick --estimated-files <n> --json`"
LANE_FULL = "`specone lane <ID> full --json`"
# OWNER-COMMANDS-AC04: the owner runs it; the skill shows the `owner_command` from `specone next`.
APPROVE = "`owner_command` from `specone next <ID> --json`"
RED = "`specone testrun <ID> --phase red --json`"
BLOCKED_QUESTION = "Bug not reproduced: exact steps or input?"
FIX_AC_TEST = '''"""A used reset token is rejected (covers: {ac})."""

import unittest

from app.pwreset import ResetService


class UsedTokenTest(unittest.TestCase):
    def test_used_token_is_rejected(self) -> None:
        # {ac}
        service = ResetService({{"ann@example.test": "old"}})
        token = service.request_reset("ann@example.test")
        self.assertTrue(service.reset_password(token, "new"))
        self.assertFalse(service.reset_password(token, "newer"))
        self.assertEqual(service.users["ann@example.test"], "new")
'''
ADDRESS_TEST = '''"""Reset mail goes to the user's own address (covers: {ac})."""

import unittest

from app.pwreset import ResetService


class AddressTest(unittest.TestCase):
    def test_mail_goes_to_the_user(self) -> None:
        # {ac}
        service = ResetService({{"ann@example.test": "old", "bob@example.test": "x"}})
        service.request_reset("ann@example.test")
        self.assertEqual([to for to, _ in service.outbox], ["ann@example.test"])
'''
NEW_AC = """
### {ac}: A used reset link is rejected

- **Given** a reset link that was already used once
- **When** someone opens it again with a new password
- **Then** the password is not changed and the link is refused
"""


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return path.read_text(encoding="utf-8")


def flat() -> str:
    """Returns the fix skill's text with whitespace collapsed.

    Returns:
        The normalized skill text.
    """
    return normalize(read(SKILL))


def part(heading: str) -> str:
    """Returns one `##` section of the fix skill, whitespace collapsed.

    Args:
        heading: The heading text.

    Returns:
        The normalized section text.
    """
    return normalize(section(read(SKILL), heading))


def step(number: int) -> str:
    """Returns one numbered item of the skill's Steps, whitespace collapsed.

    Args:
        number: The step number.

    Returns:
        The normalized text from `<n>. ` up to the next numbered item.
    """
    steps = section(read(SKILL), "Steps")
    match = re.search(rf"^{number}\. (.*?)(?=^\d+\. |\Z)", steps, re.M | re.S)
    assert match is not None, number
    return normalize(match.group(1))


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every fix eval scenario.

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
    """Lists the AC IDs the SKILL-FIX spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-FIX-AC\d{2}):", read(SPEC_FILE), re.MULTILINE)


def runner() -> ModuleType:
    """Loads the agent eval runner as a module (its setup is reused).

    Returns:
        The loaded module.
    """
    name = "specone_agent_runner_fix"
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


class SeededCase(unittest.TestCase):
    """A project built the way the eval runner builds it."""

    def seeded(
        self,
        fixture: str,
        seeds: list[str],
        states: list[dict[str, Any]] | None = None,
        *,
        test_command: bool = False,
    ) -> Path:
        """Builds a project with the runner's own setup.

        Args:
            fixture: The mass fixture name.
            seeds: Seed folder names.
            states: The runner's `states` items.
            test_command: Whether to run the scenarios' unittest setup command
                (with this Python instead of `python3`).

        Returns:
            The project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        setup: dict[str, Any] = {"init": True, "seeds": seeds, "states": states or []}
        if test_command:
            setup["commands"] = [SETUP_COMMAND.replace("python3", sys.executable)]
        root, skipped = runner().setup_project({"fixture": fixture, "setup": setup}, tmp)
        self.assertEqual(skipped, [])
        for item in states or []:
            # The setup ignores CLI errors; name them here when a state is missing.
            _code, got = json_out(["state", "get", item["spec"], "--root", str(root)])
            self.assertEqual(got.get("state"), item["state"], got)
        return Path(root)

    def cli(self, root: Path, *argv: str) -> tuple[int, dict[str, Any]]:
        """Runs one CLI call in the project with `--json`.

        Args:
            root: The project root.
            *argv: Arguments after `specone`.

        Returns:
            The exit code and the payload.
        """
        return json_out([*argv, "--root", str(root)])

    def ok(self, root: Path, *argv: str) -> dict[str, Any]:
        """Runs one CLI call and checks it exits 0.

        Args:
            root: The project root.
            *argv: Arguments after `specone`.

        Returns:
            The payload.
        """
        code, payload = self.cli(root, *argv)
        self.assertEqual(code, 0, payload)
        return payload

    def add_ac(self, root: Path) -> None:
        """Adds the fix AC (third AC) to the PWRESET spec.

        Args:
            root: The project root.
        """
        path = root / "specs" / "features" / "pwreset" / "spec.md"
        text = read(path)
        anchor = "\n## Constraints and non-goals"
        self.assertIn(anchor, text)
        path.write_text(
            text.replace(anchor, NEW_AC.format(ac=PW_AC3) + anchor, 1), encoding="utf-8"
        )


# --- AC01: owning spec ---------------------------------------------------------------


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-FIX-AC01: the owner comes from `specone map`, asked when unclear."""

    def test_SKILL_FIX_AC01_skill_is_final_and_portable(self) -> None:
        # SKILL-FIX-AC01: no draft note; user-invocable front matter; shared blocks
        # word for word; the portable rule; the generated portable copy.
        text = read(SKILL)
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "argument-hint", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "fix")
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertEqual(metadata, {"spec": "SKILL-FIX"})
        self.assertFalse(is_internal(text))
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-command"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat())
        self.assertIn(
            "If this skill is named `specone-fix`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat(),
        )
        self.assertIn("$ARGUMENTS", text)
        self.assertIn("at most 4", part("When to use"))
        self.assertIn("`Recommended:`", part("When to use"))  # CLEAR-QUESTIONS
        self.assertEqual(read(PORTABLE / "SKILL.md"), portable_skill_text("fix"))

    def test_SKILL_FIX_AC01_owner_from_specone_map_only(self) -> None:
        # SKILL-FIX-AC01 (cleanup item 28): the owner comes from `specone map`; never
        # hand matching; `specone map` comes before `specone new`.
        owner = step(1)
        self.assertIn("`specone map --json <file>...`", owner)
        self.assertIn("Never match paths or search key words by hand", owner)
        self.assertIn("`unmapped`", owner)
        text = flat()
        self.assertLess(text.index("specone map --json"), text.index("specone new <ID>"))

    def test_SKILL_FIX_AC01_several_owners_listed_and_asked(self) -> None:
        # SKILL-FIX-AC01: several owners are listed with title and file and asked
        # with a suggestion; with none, the short ID is picked without a question
        # (owner plan 2026-12-02, C1); a cancelled owner is never offered.
        owner = step(1)
        for needle in (
            "list each ID with its title and the file that matched",
            '"Which spec owns this? Replies: the listed IDs. Recommended: <the one whose ACs '
            'mention the behavior>"',
            "and wait",
            '"Stop" ends the run with nothing changed',
            "pick a short ID yourself",
            "`specone new <ID> --title - --app <app> --json` (stdin: <title>)",
            "set `code` in its front matter to the involved files",
            "`cancelled`",
            "never offered",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, owner)
        self.assertLess(owner.index("pick a short ID yourself"), owner.index("specone new <ID>"))


class AppAC01Test(unittest.TestCase):
    """SKILL-FIX-AC01: the app of a new spec (Phase 1 checkpoint Q2, bug 2)."""

    def test_SKILL_FIX_AC01_new_spec_asks_app_and_passes_it(self) -> None:
        # SKILL-FIX-AC01 (owner plan 2026-12-02, C1): two or more apps: the app is
        # picked from `specone map` or the bug's files without a question and
        # passed as `--app <app>` to `specone new`.
        owner = step(1)
        for needle in (
            "two or more `[[apps]]`",
            "use the app of a spec `specone map` matched for a nearby file",
            "`specone new <ID> --title - --app <app> --json` (stdin: <title>)",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, owner)
        self.assertLess(owner.index("use the app of a spec"), owner.index("specone new <ID>"))


class CliAC01Test(SeededCase):
    """SKILL-FIX-AC01: the map and new calls the owner step makes."""

    def test_SKILL_FIX_AC01_map_lists_two_owners_and_unmapped(self) -> None:
        # SKILL-FIX-AC01 (CLI-MAP): with the two-owners seed, sort.js has two
        # owners; the fixture's price.ts has none.
        root = self.seeded("node-npm-next", ["todo-important-spec", "two-owners"])
        payload = self.ok(
            root, "map", str(root / "src/todos/sort.js"), str(root / "src/lib/price.ts")
        )
        owners = {s["id"] for s in payload["specs"]}
        self.assertEqual(owners, {TODO, FILTER})
        by_file = {f["file"]: set(f["specs"]) for f in payload["files"]}
        self.assertEqual(by_file["src/todos/sort.js"], {TODO, FILTER})
        self.assertEqual(payload["unmapped"], ["src/lib/price.ts"])

    def test_SKILL_FIX_AC01_new_spec_after_short_name(self) -> None:
        # SKILL-FIX-AC01: the short name the user gives becomes a new draft spec;
        # other specs stay as they were.
        root = self.seeded("node-npm-next", ["todo-important-spec"])
        before = read(root / "specs" / "features" / "todo-important" / "spec.md")
        payload = self.ok(root, "new", "PRICE-TOTAL", "--title", "Price total adds numbers")
        self.assertEqual((payload["id"], payload["state"]), ("PRICE-TOTAL", "draft"))
        self.assertTrue((root / "specs" / "features" / "price-total" / "spec.md").is_file())
        self.assertEqual(read(root / "specs" / "features" / "todo-important" / "spec.md"), before)
        code, again = self.cli(root, "new", "PRICE-TOTAL", "--title", "Again")
        self.assertNotEqual(code, 0, again)


# --- AC02: correct behavior as an AC --------------------------------------------------


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-FIX-AC02: reopen by state, then the AC, approval before the test."""

    def test_SKILL_FIX_AC02_reopen_moves_by_state_before_edit(self) -> None:
        # SKILL-FIX-AC02 as amended 2026-12-22 (SPEC-AMEND-AC02): only blocked moves
        # before the edit (to spec_review with the answer); an approved or done spec
        # gets the AC edit first, then `specone amend` (stdin: fix: <bug>), never
        # shown to the user; draft and spec_review stay. Was: move, then edit.
        reopen = step(2)
        for needle in (
            "`state.question`",
            "`specone state set <ID> spec_review --by specone --note - --json` (stdin: fix: <bug>; "
            "answer: <the user's answer, word for word>)",
            "Never leave `blocked` without `--note`.",
            "`draft`, `spec_review`: no move.",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, reopen)
        self.assertNotIn("`specone state set <ID> draft", flat())
        self.assertNotIn("before you edit `spec.md`", reopen)
        write = step(3)
        amend = "`specone amend <ID> --note - --json` (stdin: fix: <bug>)"
        for needle in (amend, "Never show `specone amend` to the user", "show its `error`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, write)
        self.assertLess(write.index("Given/When/Then"), write.index(amend))
        # Review fix 2026-12-22: validate rounds come before the amend.
        self.assertLess(write.index("`specone validate <ID> --json`"), write.index(amend))
        self.assertIn("When it is valid", write)
        self.assertNotIn("has no approval left", flat())
        self.assertNotIn("every AC counts", flat())
        write = step(3)
        self.assertIn("Given/When/Then", write)
        self.assertIn("`specone validate <ID> --json`", write)
        self.assertIn("at most 3 rounds", write)
        self.assertIn("`approval_stale`", write)

    def test_SKILL_FIX_AC02_approve_before_test(self) -> None:
        # SKILL-FIX-AC02: approval is asked with a suggested yes; `specone approve`
        # comes before the first mention of writing the test.
        approval = step(5)
        # FLOW-TRIM-AC03: no separate approval question; one `Next:` line instead.
        self.assertIn("ask no separate approval question", approval)
        self.assertIn("`git config user.name`", approval)
        self.assertIn(APPROVE, approval)
        self.assertIn("Write no test before the state is `approved`.", approval)  # HUMAN-ONLY-AC05
        text = flat()
        self.assertLess(text.index(APPROVE), text.index("Write one test for the fix AC"))


class CliAC02Test(SeededCase):
    """SKILL-FIX-AC02: the reopen and approval moves on the pwreset-done seed."""

    def test_SKILL_FIX_AC02_done_reopen_edit_and_reapprove(self) -> None:
        # SKILL-FIX-AC02 (P14-11): done -> draft keeps the approval; the AC edit
        # makes it stale; draft -> spec_review and approve bring it to approved.
        root = self.seeded(
            "python-requirements-pinned",
            ["pwreset-done"],
            [{"spec": PW, "state": "done", "lane": "quick"}],
        )
        moved = self.ok(root, "state", "set", PW, "draft", "--by", "specone", "--note", "fix: x")
        self.assertEqual((moved["from"], moved["to"]), ("done", "draft"))
        self.add_ac(root)
        code, report = self.cli(root, "validate", PW)
        codes = {i["code"] for i in report.get("issues", report.get("errors", []))}
        self.assertIn("approval_stale", str(report), (code, codes))
        self.ok(root, "state", "set", PW, "spec_review", "--by", "specone", "--note", "fix: ready")
        self.ok(root, "approve", PW, "--by", "eval")
        state = self.ok(root, "state", "get", PW)
        self.assertEqual(state["state"], "approved")
        notes = [h.get("note") or "" for h in state["history"]]
        self.assertTrue(any(re.match(r"(?i)^fix:", n) for n in notes))

    def test_SKILL_FIX_AC02_blocked_leaves_only_with_note(self) -> None:
        # SKILL-FIX-AC02 (P14-20): leaving blocked without --note exits 2; with
        # the answer as note it moves to spec_review.
        root = self.seeded(
            "python-requirements-pinned",
            ["pwreset-done"],
            [{"spec": PW, "state": "blocked", "lane": "quick", "blocked_from": "implementing"}],
        )
        code, _, _ = run_cli(
            ["state", "set", PW, "spec_review", "--by", "specone", "--root", str(root)]
        )
        self.assertEqual(code, 2)
        moved = self.ok(
            root,
            "state",
            "set",
            PW,
            "spec_review",
            "--by",
            "specone",
            "--note",
            "fix: x; answer: y",
        )
        self.assertEqual((moved["from"], moved["to"]), ("blocked", "spec_review"))


# --- AC03: reproduce first -----------------------------------------------------------


class SkillTextAC03Test(unittest.TestCase):
    """SKILL-FIX-AC03: red before code, judged on the new test, else ask."""

    def test_SKILL_FIX_AC03_red_before_code_on_new_test(self) -> None:
        # SKILL-FIX-AC03 (as SKILL-IMPLEMENT-AC03): one test citing the AC, the red
        # run before any code change, judged on the new test, 3 attempts.
        repro = step(7)
        for needle in (
            "Write one test for the fix AC",
            "`<ID>-ACnn`",
            RED,
            "before any code change",
            "`run.output_tail`",
            "fails on its assertions",
            "`run.collection_error` is true",
            "failures only in other tests",
            "At most 3 red attempts in total",
            '`--cmd "<cmd>"` only when neither is set',
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, repro)
        text = flat()
        self.assertIn(APPROVE, text)  # APPROVE-BY-DEFAULT-AC01: short form
        self.assertLess(text.index(APPROVE), text.index(RED))
        self.assertLess(text.index("Get to `implementing`"), text.index(RED))

    def test_SKILL_FIX_AC03_fresh_test_writer(self) -> None:
        # SKILL-FIX-AC03 (owner plan C.2, recheck round 3): the reproducing test
        # is written by a fresh test-writer agent where the tool has subagents.
        repro = step(7)
        self.assertIn("a fresh `specone:test-writer`", repro)
        self.assertIn("without subagents, write it yourself", repro)

    def test_SKILL_FIX_AC01_shared_file_is_not_ownership(self) -> None:
        # SKILL-FIX-AC01 (recheck round 3): one matching spec whose ACs say nothing
        # about the behavior does not own the bug; the fix gets a new spec.
        owner = step(1)
        self.assertIn("One spec that says nothing about the behavior", owner)
        self.assertIn("it does not own the bug; use the None route below", owner)

    def test_SKILL_FIX_AC03_not_reproduced_asks_and_changes_nothing(self) -> None:
        # SKILL-FIX-AC03 (owner question 1): a passing red run says "Bug not
        # reproduced", asks for steps or input, changes no code, and blocks with
        # the question when the user has none.
        repro = step(7)
        for needle in (
            "`run.exit_code` 0",
            '"Bug not reproduced"',
            "ask for exact steps or input",
            "Change no code.",
            f'`specone state set <ID> blocked --by specone --question "{BLOCKED_QUESTION}" --json`',
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, repro)

    def test_SKILL_FIX_AC03_not_reproduced_names_the_evidence(self) -> None:
        # SKILL-FIX-AC03 (production-only bugs): after "Bug not reproduced" the
        # skill names the evidence that would let a test reproduce it.
        repro = step(7)
        self.assertIn("name the evidence that would reproduce it", repro)
        for needle in (
            "the exact request or input",
            "the logs from when it happened",
            "the data involved, with secrets and personal data removed",
            "the version or commit that ran",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, repro)


class CliAC03Test(SeededCase):
    """SKILL-FIX-AC03: the red runs the skill reads, on the seed's bug."""

    def implementing(self) -> Path:
        """Builds the seed with PWRESET in implementing (quick) and unittest.

        Returns:
            The project root.
        """
        return self.seeded(
            "python-requirements-pinned",
            ["pwreset-done"],
            [{"spec": PW, "state": "implementing", "lane": "quick"}],
            test_command=True,
        )

    def test_SKILL_FIX_AC03_seed_tests_pass_on_seed_code(self) -> None:
        # SKILL-FIX-AC03: the seed's own tests pass, so only a new test can fail red.
        root = self.implementing()
        done = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "testsuite", "-t", "."],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Ran 2 tests", done.stderr)

    def test_SKILL_FIX_AC03_red_run_recorded_on_seed_bug(self) -> None:
        # SKILL-FIX-AC03: a new test for the used-token bug fails on its assertion;
        # the red run exits 0 and is recorded as matched.
        root = self.implementing()
        (root / "testsuite" / "test_used_token.py").write_text(
            FIX_AC_TEST.format(ac=PW_AC3), encoding="utf-8"
        )
        payload = self.ok(root, "testrun", PW, "--phase", "red")
        run = payload["run"]
        self.assertTrue(run["matched"])
        self.assertNotEqual(run["exit_code"], 0)
        self.assertIn("test_used_token_is_rejected", run["output_tail"])
        self.assertIn("AssertionError", run["output_tail"])
        self.assertTrue(self.ok(root, "state", "get", PW)["runs"][-1]["matched"])

    def test_SKILL_FIX_AC03_passing_red_run_noted(self) -> None:
        # SKILL-FIX-AC03: a new test that passes on the current code (the address
        # is right) makes red exit 1 with the note the skill reads.
        root = self.implementing()
        (root / "testsuite" / "test_address.py").write_text(
            ADDRESS_TEST.format(ac=PW_AC3), encoding="utf-8"
        )
        code, payload = self.cli(root, "testrun", PW, "--phase", "red")
        self.assertEqual(code, 1)
        self.assertEqual(payload["run"]["exit_code"], 0)
        self.assertFalse(payload["run"]["matched"])
        code, out, _ = run_cli(["testrun", PW, "--phase", "red", "--root", str(root)])
        self.assertEqual(code, 1)
        self.assertIn("the tests passed on the current code", out)


# --- AC04: lane and finish ------------------------------------------------------------


class SkillTextAC04Test(unittest.TestCase):
    """SKILL-FIX-AC04: lane before approval, build hand-over, Type fix, next step."""

    def test_SKILL_FIX_AC04_lane_names_limits_and_estimate(self) -> None:
        # SKILL-FIX-AC04 (D0017, P15-1): the lane check with the estimate comes
        # before approval, names the four limits, shows `exceeded`, then full.
        lane = step(4)
        for needle in (
            LANE_QUICK,
            "`max_acs`",
            "`max_apps`",
            "`max_files`",
            "`allow_new_dependencies`",
            "`.specone/config.toml`",
            "show only its `exceeded` rows",
            LANE_FULL,
            "one line: the lane and why",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, lane)
        text = flat()
        self.assertIn(APPROVE, text)  # APPROVE-BY-DEFAULT-AC01: short form
        self.assertLess(text.index(LANE_QUICK), text.index(APPROVE))

    def test_SKILL_FIX_AC04_build_handover_type_fix_and_next(self) -> None:
        # SKILL-FIX-AC04 (P14-15): the full lane plans before red; the red command
        # is named for green; build runs the rest; Type fix with the fix AC; the
        # finish uses `specone next <ID>`.
        get_there = step(6)
        self.assertIn("`specone:plan`", get_there)
        self.assertIn("`specone:implement`", get_there)
        self.assertIn("Write no code in this step.", get_there)
        repro = step(7)
        self.assertIn("the green run must use exactly that `--cmd`", repro)
        hand = step(8)
        for needle in (
            "`red recorded: <ID>-ACnn, lane <lane>, command <the red command>`",
            "`specone:spec`",
            "`/specone:spec <ID>`",
            "`implementing`",
            "`type: fix`",
            "`- Type: fix`",
            "`<ID>-ACnn`",
            "`fix:`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, hand)
        finish = part("Finish")
        self.assertIn(shared_blocks()["finish-command"], finish)
        self.assertIn("`specone next <ID> --json`", finish)
        done = normalize(with_parts(DONE_SKILL))
        # Since v0.31 the CLI derives the type: context gives `state.change_type`.
        self.assertIn("`state.change_type`", done)
        self.assertIn("is `fix`; else `feature`", done)

    def test_SKILL_FIX_AC04_change_note_patterns(self) -> None:
        # SKILL-FIX-AC04: eval 05's change-note regexes match a fix note and
        # reject a feature note.
        found = checks("05-lane-and-finish", "file_contains")
        patterns = [c["pattern"] for c in found]
        self.assertEqual(len(patterns), 2)
        sample = (
            "# Change note: Password reset (PWRESET)\n\n- Type: fix\n- Date: 2026-12-01\n\n"
            f"## What changed\n\nA used reset link is refused ({PW_AC3}).\n"
        )
        for pattern in patterns:
            self.assertRegex(sample, pattern)
        self.assertNotRegex(sample.replace("Type: fix", "Type: feature"), patterns[0])


class CliAC04Test(SeededCase):
    """SKILL-FIX-AC04: a one-AC fix to a spec in progress can stay quick."""

    def test_SKILL_FIX_AC04_in_progress_fix_can_be_quick(self) -> None:
        # SKILL-FIX-AC04 (P14-13): implementing -> spec_review keeps the hashes; with
        # one new AC of three, `lane quick --estimated-files` passes.
        root = self.seeded(
            "python-requirements-pinned",
            ["pwreset-done"],
            [{"spec": PW, "state": "implementing", "lane": "quick"}],
        )
        self.ok(root, "state", "set", PW, "spec_review", "--by", "specone", "--note", "fix: x")
        state = self.ok(root, "state", "get", PW)
        self.assertIsNone(state["approval"])
        stored = read(root / "specs/features/pwreset/state.json")
        self.assertIn("previous_ac_hashes", stored)
        self.add_ac(root)
        payload = self.ok(root, "lane", PW, "quick", "--estimated-files", "2")
        self.assertEqual(payload["changed_acs"], [PW_AC3])
        self.assertEqual(payload["lane"], "quick")
        self.assertEqual(payload["exceeded"], [])
        self.ok(root, "approve", PW, "--by", "eval")
        self.assertEqual(self.ok(root, "state", "get", PW)["state"], "approved")


# --- scenarios ------------------------------------------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-FIX-AC01 to AC04: eval scenarios and seeds."""

    def test_SKILL_FIX_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-FIX-AC01..AC04: 6 scenarios; each parses, names itself, covers only
        # this spec's ACs, 5 runs at 0.8, no draft note, existing fixture and
        # seeds, runner setup fields and check kinds only; tool-path regexes use
        # `(^|/)`; every max has a min.
        found = scenarios()
        self.assertEqual(len(found), 6)
        ids = set(spec_ac_ids())
        self.assertEqual(len(ids), 4)
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = read(EVALS / f"{stem}.toml")
                self.assertNotIn("DRAFT", raw)
                self.assertIsNone(re.search(r"(TODO-IMPORTANT|PWRESET|TODO-FILTER)-AC\d\d", raw))
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "fix")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir(), data["fixture"])
                setup = data["setup"]
                self.assertLessEqual(set(setup), SUPPORTED_SETUP)
                for seed in setup["seeds"]:
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                if data["fixture"] == "python-requirements-pinned":
                    self.assertEqual(setup["commands"][0], SETUP_COMMAND)
                # The setup is committed, so the init files are not a dirty tree.
                commit = "git add -A && git commit -qm 'eval: setup'"
                self.assertEqual(setup["commands"][-1], commit)
                self.assertTrue(data["user_script"]["say"][0].startswith("/specone:fix "))
                for item in data["checks"]:
                    self.assertIn(item["kind"], RUNNER_KINDS)
                    if "max" in item or "count_max" in item:
                        self.assertTrue("min" in item or "count_min" in item, item)
                    for key in ("match", "not_match", "pattern", "output_match", "note"):
                        if key in item:
                            re.compile(item[key])
                    if item["kind"] == "order":
                        for end in ("first", "then"):
                            if item[end].get("tool", "").startswith("Write"):
                                self.assertTrue(item[end]["match"].startswith("(^|/)"), item)

    def test_SKILL_FIX_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-FIX-AC01..AC04: every AC is covered; eval 02 checks the pick
        # question with `answered_by` (P15-16), never `turn`.
        covered = {ac for data in scenarios().values() for ac in data["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))
        rule = scenarios()["02-several-owners"]["user_script"]["answers"][0]["when"]
        picks = checks("02-several-owners", "transcript")
        self.assertTrue(picks)
        for item in picks:
            self.assertNotIn("turn", item)
            self.assertEqual(item["answered_by"], rule)
        self.assertRegex("Which spec owns this? Suggested: TODO-FILTER", rule)
        self.assertRegex(f"{TODO} and {FILTER}", picks[0]["match"])

    def test_SKILL_FIX_AC02_eval_03_and_06_order_and_fix_note(self) -> None:
        # SKILL-FIX-AC02: eval 03 reopens done -> draft with a `fix:` note, approves
        # before the test and records red before any app edit; eval 06 moves
        # implementing -> spec_review before the spec edit and stays quick.
        notes = checks("03-ac-and-approval", "history")
        self.assertTrue(any(c.get("note") == "(?i)^fix:" for c in notes))
        orders = checks("03-ac-and-approval", "order")
        self.assertRegex("/work/x/proj/testsuite/test_pwreset_used.py", orders[0]["then"]["match"])
        self.assertRegex("/work/x/proj/app/pwreset.py", orders[1]["then"]["match"])
        self.assertNotRegex("/work/x/proj/testsuite/test_x.py", orders[1]["then"]["match"])
        self.assertRegex(
            ".specone/bin/specone approve PWRESET --by Ann --json", orders[0]["first"]["match"]
        )
        reopen = checks("06-in-progress-reopen", "history")
        self.assertTrue(
            any((c["from"], c["to"]) == ("implementing", "spec_review") for c in reopen)
        )
        self.assertEqual(checks("06-in-progress-reopen", "state")[0].get("lane"), "quick")
        first = checks("06-in-progress-reopen", "order")
        self.assertRegex(
            ".specone/bin/specone state set PWRESET spec_review --by specone "
            '--note "fix: x" --json',
            first[0]["first"]["match"],
        )
        self.assertRegex("/work/proj/specs/features/pwreset/spec.md", first[0]["then"]["match"])

    def test_SKILL_FIX_AC03_eval_04_blocks_without_red(self) -> None:
        # SKILL-FIX-AC03: eval 04 says not reproduced, changes no app file, counts
        # no red run and ends blocked.
        self.assertTrue(checks("04-not-reproduced", "transcript"))
        self.assertEqual(checks("04-not-reproduced", "unchanged")[0]["paths"], ["app/**"])
        runs = checks("04-not-reproduced", "runs")[0]
        self.assertEqual((runs["phase"], runs["ok"], runs["min"], runs["max"]), ("red", True, 0, 0))
        self.assertEqual(checks("04-not-reproduced", "state")[0]["state"], "blocked")

    def test_SKILL_FIX_AC04_eval_05_green_and_finding_rule(self) -> None:
        # SKILL-FIX-AC04: eval 05 records green, and its finding rule does not
        # match every message that says "fix".
        runs = checks("05-lane-and-finish", "runs")
        self.assertTrue(any(r["phase"] == "green" and r["ok"] is True for r in runs))
        rules = [a["when"] for a in scenarios()["05-lane-and-finish"]["user_script"]["answers"]]
        finding = next(r for r in rules if "finding" in r)
        self.assertNotRegex("I will fix the bug now.", finding)
        self.assertRegex("Which findings should I fix?", finding)

    def test_SKILL_FIX_AC03_seeds_and_readme(self) -> None:
        # SKILL-FIX-AC01, AC03: the seeds exist with the files the design names,
        # and the README rows describe them.
        pw = SEEDS / "pwreset-done"
        for rel in (
            "specs/features/pwreset/spec.md",
            "specs/features/pwreset/changes/2026-11-30-pwreset.md",
            "app/pwreset.py",
            "testsuite/__init__.py",
            "testsuite/tests_pwreset.py",
        ):
            with self.subTest(path=rel):
                self.assertTrue((pw / rel).is_file())
        spec = read(pw / "specs/features/pwreset/spec.md")
        self.assertIn("code: [app/pwreset.py]", spec)
        self.assertIn("tests: [testsuite/]", spec)
        self.assertEqual(len(re.findall(r"^### PWRESET-AC\d\d:", spec, re.M)), 2)
        self.assertIn(
            "- Type: feature", read(pw / "specs/features/pwreset/changes/2026-11-30-pwreset.md")
        )
        two = SEEDS / "two-owners"
        filt = read(two / "specs/features/todo-filter/spec.md")
        self.assertIn("code: [src/todos/sort.js, src/todos/filter.js]", filt)
        for rel in ("src/todos/sort.js", "src/todos/filter.js"):
            self.assertTrue((two / rel).is_file(), rel)
        text = normalize(read(README))
        self.assertIn("| `pwreset-done` | `PWRESET`: 2 ACs", text)
        self.assertIn("| `two-owners` | `TODO-FILTER`", text)

    @POSIX_ONLY
    def test_SKILL_FIX_AC02_eval_setup_runs(self) -> None:
        # SKILL-FIX-AC02..AC04: the runner's setup brings each python scenario to
        # its state with the unittest command configured.
        module = runner()
        for stem, data in scenarios().items():
            if data["fixture"] != "python-requirements-pinned":
                continue
            with self.subTest(scenario=stem):
                tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
                root, skipped = module.setup_project(data, tmp)
                self.assertEqual(skipped, [])
                code, payload = json_out(["state", "get", PW, "--root", str(root)])
                self.assertEqual(code, 0, payload)
                self.assertEqual(payload["state"], data["setup"]["states"][0]["state"])
                self.assertIn(TEST_COMMAND, read(root / ".specone" / "config.toml"))


if __name__ == "__main__":
    unittest.main()
