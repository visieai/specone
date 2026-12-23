"""Tests for the internal verify step (spec: SKILL-VERIFY).

Every test name carries the AC it covers. What a model checks and decides is
proved by the agent evals in `evals/verify/` (D0022), which need a live AI
tool and the agent runner (QA-MASS-AC04). These tests check what is
deterministic: the CLI calls the skill relies on (context, `testrun --phase
verify`, the rework and forced moves, `validate --require-tests`, leaving
`blocked`), the round-count rule on real CLI output, the skill text, the
eval scenarios and the seeds.

AC IDs of the made-up eval spec `TODO-IMPORTANT` are never written out, so
specone's own trace does not read them as mentions of a real spec.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Any

from specone.secrets import mask_local_paths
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
SKILL = REPO / "plugin" / "skills" / "verify" / "SKILL.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-verify"
EVALS = REPO / "evals" / "verify"
SEEDS = REPO / "evals" / "seeds"
TOOLS = REPO / "evals" / "tools"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC_FILE = REPO / "specs" / "features" / "skill-verify" / "spec.md"
README = REPO / "evals" / "README.md"
NODE = shutil.which("node")

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
TODO = "TODO-IMPORTANT"
PASS = f'{PY} -c "raise SystemExit(0)"'
FAIL = f"{PY} -c \"import sys; print('lint: x is never used'); sys.exit(3)\""
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
RUNNER_KINDS = runner_kinds()  # the runner's one list (QA-MASS-AC04)
UNSUPPORTED_KEYS = {"base_unchanged", "summary_max_words", "uncommitted", "read_only"}
VERIFY_SEEDS = ("todo-important-drift", "todo-important-lint-error", "todo-important-partial")
VERIFY_CALL = '`specone testrun <ID> --phase verify --cmd "<command>" --json`'
VALIDATE_CALL = "`specone validate <ID> --require-tests --json`"
# SKILL-WORDING-AC02: a note with a `<placeholder>` goes on stdin, in the `(stdin: ...)` form.
FAILED_CALL = (
    "`specone state set <ID> implementing --by specone --note - --json`"
    " (stdin: verify failed: <check>[, <check>])"
)
SYNC_CALL = (
    "`specone state set <ID> implementing --by specone --note - --json`"
    " (stdin: spec sync: <AC ID or file:line>)"
)
# GREEN-ONCE-AC04: the no-behavior fix green run reuses a clean full run at HEAD.
GREEN_CALL = "`specone testrun <ID> --phase green --skip-proven --json`"
# NO-BEHAVIOR-CHANGE-AC05 amends SKILL-VERIFY-AC03: the fix leaves with the flag, not --force.
FORCE_CALL = (
    "`specone state set <ID> <next> --by specone --no-behavior-change --note - --json`"
    " (stdin: verify fix <check>, no behavior change)"
)
QUESTION_CALL = "`specone metrics add <ID> --question - --step verify --json` (stdin: <text>)"
BLOCKED_CALL = "`specone state set <ID> blocked --question - --json` (stdin: <text>)"
UNBLOCK_CALL = (
    "`specone state set <ID> <state> --by specone --note - --json` (stdin: <the user's answer>)"
)
CANCEL_CALL = "`specone state set <ID> cancelled --by specone --json`"
TEST_FIX_CALL = '`specone stack detect --app <app> --test-command "<cmd>" --json`'


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return with_parts(path)


def steps() -> str:
    """Returns the verify skill's Steps section, whitespace collapsed.

    Returns:
        The normalized section text.
    """
    return normalize(section(read(SKILL), "Steps") + "\n" + parts_text(SKILL))


def failure() -> str:
    """Returns the verify skill's "When a check fails" section, whitespace collapsed.

    Returns:
        The normalized section text.
    """
    return normalize(section(parts_text(SKILL), "When a check fails"))


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every verify eval scenario.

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
    """Lists the AC IDs the SKILL-VERIFY spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-VERIFY-AC\d{2}):", read(SPEC_FILE), re.MULTILINE)


def verify_rounds(state: dict[str, Any], metrics: dict[str, Any] | None) -> int:
    """Counts failed verify rounds since the last user decision (the skill's rule).

    The reference for the rule written in the skill (design step 6; the CLI
    version is the follow-ups proposal). A round is a `verifying ->
    implementing` move whose note starts `verify failed:`. Only moves after
    the last move into `approved` count, and only those later than the
    latest `question` entry with step `verify` in the metrics file.

    Args:
        state: The `specone state get --json` payload.
        metrics: The parsed `.specone/metrics/<ID>.json`, or None when missing.

    Returns:
        The number of rounds.
    """
    history: list[dict[str, Any]] = state["history"]
    start = max((i for i, h in enumerate(history) if h["to"] == "approved"), default=-1)
    asked = [
        str(e["at"])
        for e in (metrics or {}).get("entries", [])
        if e.get("kind") == "question" and e.get("step") == "verify"
    ]
    last = max(asked, default="")
    return sum(
        1
        for h in history[start + 1 :]
        if h["from"] == "verifying"
        and h["to"] == "implementing"
        and str(h.get("note") or "").startswith("verify failed:")
        and str(h["at"]) > last
    )


def config(
    *, test: str | None = PASS, lint: str | None = PASS, typecheck: str | None = PASS
) -> str:
    """Builds a `.specone/config.toml` with one app `proj` at the root.

    Args:
        test: The test command, or None to leave it out.
        lint: The lint command, or None to leave it out.
        typecheck: The typecheck command, or None to leave it out.

    Returns:
        The config text.
    """
    lines = ["[[apps]]", 'name = "proj"', 'path = "."']
    for key, value in (("test", test), ("lint", lint), ("typecheck", typecheck)):
        if value is not None:
            lines.append(f"{key} = '{value}'")
    return "\n".join(lines) + "\n"


class VerifyCase(unittest.TestCase):
    """A project with spec `DEMO` (app `proj`) brought to `verifying`."""

    def build(self, *, lane: str = "full", **commands: str | None) -> None:
        """Writes the project and moves `DEMO` to `verifying` as the runner does.

        Args:
            lane: The lane.
            **commands: `test`, `lint`, `typecheck` overrides for `config`.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = make_project(
            tmp / "proj",
            {
                ".specone/config.toml": config(**commands),
                spec_rel(SPEC): spec_md(SPEC, app="proj"),
                spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
                "tests/test_demo.py": f"# covers: {AC1}, {AC2}\n",
            },
        )
        self.ok("lane", SPEC, lane)
        self.ok("state", "set", SPEC, "spec_review", "--by", "eval")
        self.ok("approve", SPEC, "--by", "eval")
        pipeline = ["planned", "implementing", "reviewing", "verifying"]
        if lane == "quick":
            pipeline = ["implementing", "verifying"]
        for step in pipeline:
            self.ok("state", "set", SPEC, step, "--by", "eval", "--note", "setup", "--force")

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

    def state(self) -> dict[str, Any]:
        """Reads `specone state get DEMO`.

        Returns:
            The payload.
        """
        return self.ok("state", "get", SPEC)

    def metrics(self) -> dict[str, Any] | None:
        """Reads `.specone/metrics/DEMO.json`.

        Returns:
            The parsed file, or None when it does not exist.
        """
        path = self.root / spec_rel(SPEC, "metrics.json")
        if not path.is_file():
            return None
        data: dict[str, Any] = json.loads(read(path))
        return data

    def verify(self, command: str) -> tuple[int, dict[str, Any]]:
        """Runs one check the way the skill does.

        Args:
            command: The check command.

        Returns:
            The exit code and the payload.
        """
        return self.cli("testrun", SPEC, "--phase", "verify", "--cmd", command)

    def lint_round(self) -> None:
        """One failed verify round fixed without a behavior change (full lane)."""
        self.assertEqual(self.verify(FAIL)[0], 1)
        self.ok(
            "state", "set", SPEC, "implementing", "--by", "specone", "--note", "verify failed: lint"
        )
        self.ok("testrun", SPEC, "--phase", "green")
        note = "verify fix lint, no behavior change"
        self.ok("state", "set", SPEC, "reviewing", "--by", "specone", "--force", "--note", note)
        self.ok("state", "set", SPEC, "verifying", "--by", "specone", "--note", "review clean")


# --- AC01: all checks pass --------------------------------------------------


class CliAC01Test(VerifyCase):
    """SKILL-VERIFY-AC01: the CLI calls behind the checks."""

    def test_SKILL_VERIFY_AC01_context_gives_check_commands(self) -> None:
        # SKILL-VERIFY-AC01: `specone context` gives the app's three commands, and
        # null for one that is not configured.
        self.build()
        app = self.ok("context", SPEC)["app"]
        # VERIFY-CHECK-AC01: `app.check` is always present, null when unset.
        self.assertEqual(
            app,
            {
                "name": "proj",
                "path": ".",
                "test": PASS,
                "lint": PASS,
                "typecheck": PASS,
                "check": None,
            },
        )
        self.build(lint=None, typecheck=None)
        app = self.ok("context", SPEC)["app"]
        self.assertEqual((app["test"], app["lint"], app["typecheck"]), (PASS, None, None))

    def test_SKILL_VERIFY_AC01_verify_run_recorded_once_with_exit_codes(self) -> None:
        # SKILL-VERIFY-AC01: each `testrun --phase verify --cmd` records one run:
        # exit 0 on pass, 1 on fail, with command, exit code and output tail.
        self.build()
        code, payload = self.verify(PASS)
        self.assertEqual((code, payload["ok"]), (0, True))
        code, payload = self.verify(FAIL)
        self.assertEqual((code, payload["ok"]), (1, False))
        runs = self.state()["runs"]
        # CLI-HARDENING-AC08: the stored command has local paths masked.
        self.assertEqual(
            [(r["phase"], r["command"], r["exit_code"]) for r in runs],
            [
                ("verify", mask_local_paths(PASS, self.root), 0),
                ("verify", mask_local_paths(FAIL, self.root), 3),
            ],
        )
        self.assertIn("never used", runs[1]["output_tail"])

    @POSIX_ONLY
    def test_SKILL_VERIFY_AC01_command_that_cannot_start_is_a_failure(self) -> None:
        # SKILL-VERIFY-AC01: a command that cannot start is recorded with exit 127
        # and the shell's reason in the output tail.
        self.build()
        code, payload = self.verify("no-such-runner-specone")
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["run"]["exit_code"], 127)
        self.assertIn("no-such-runner-specone", payload["run"]["output_tail"])

    def test_SKILL_VERIFY_AC01_missing_test_command_exit_2_no_run(self) -> None:
        # SKILL-VERIFY-AC01: with no test command the CLI exits 2 naming
        # `[[apps]].test` and records nothing; the skill names the fix.
        self.build(test=None)
        self.assertIsNone(self.ok("context", SPEC)["app"]["test"])
        code, payload = self.cli("testrun", SPEC, "--phase", "verify")
        self.assertEqual(code, 2, payload)
        self.assertIn("[[apps]].test", payload["error"])
        self.assertEqual(self.state()["runs"], [])

    def test_SKILL_VERIFY_AC01_verify_runs_keep_state(self) -> None:
        # SKILL-VERIFY-AC01: three passing checks and validate leave the spec in
        # `verifying`, ready for the done step.
        self.build()
        for _ in range(3):
            self.assertEqual(self.verify(PASS)[0], 0)
        code, payload = self.cli("validate", SPEC, "--require-tests")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.state()["state"], "verifying")

    def test_SKILL_VERIFY_AC01_forced_move_warning_not_an_error(self) -> None:
        # SKILL-VERIFY-AC01 (P14-19): forced moves since approval are
        # `forced_move` warnings; validate still exits 0 with 0 errors.
        self.build()
        self.lint_round()
        code, payload = self.cli("validate", SPEC, "--require-tests")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["counts"]["errors"], 0)
        codes = {i["code"] for i in payload["issues"] if i["severity"] == "warning"}
        self.assertIn("forced_move", codes)
        notes = " ".join(i["message"] for i in payload["issues"])
        self.assertIn("verify fix lint, no behavior change", notes)


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-VERIFY-AC01: the skill runs every check once, through the CLI."""

    def test_SKILL_VERIFY_AC01_skill_is_final_internal_step(self) -> None:
        # SKILL-VERIFY-AC01: no draft note; internal step front matter; shared
        # blocks; the portable rule; the generated portable copy.
        text = read(SKILL)
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "user-invocable", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "verify")
        self.assertEqual(metadata, {"spec": "SKILL-VERIFY"})
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertTrue(is_internal(text))
        flat = normalize(text)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-step"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        self.assertIn(
            "If this skill is named `specone-verify`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat,
        )
        copy = (PORTABLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("verify"))

    def test_SKILL_VERIFY_AC01_skill_runs_checks_through_cli_only(self) -> None:
        # SKILL-VERIFY-AC01: commands from context; each check through testrun
        # --phase verify --cmd (test too); then validate --require-tests (no
        # --from-state, P14-17); never run a command yourself; all checks run.
        text = steps()
        for needle in (
            "`specone context <ID> --json`",
            "`app.test`, `app.lint` and `app.typecheck`",
            VERIFY_CALL,
            "all three calls in one message, so they run in parallel",
            "The test check passes its command with `--cmd` too",
            VALIDATE_CALL,
            "Never run a check command yourself",
            "Run every check, even after one fails",
            "A check passes only with exit code 0",
            "exit code 127",
            "the reason from `output_tail`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertLess(text.index(VERIFY_CALL), text.index(VALIDATE_CALL))
        self.assertNotIn("--from-state", read(SKILL))

    def test_SKILL_VERIFY_AC01_missing_test_command_names_the_fix(self) -> None:
        # SKILL-VERIFY-AC01: no test command fails at once, names the config entry
        # and the CLI-STACK-AC07 fix, runs no other check, records nothing.
        text = steps()
        for needle in (
            # SKILL-WORDING-AC03: "Both are null" became the two named commands.
            "verify fails at once",
            "`[[apps]].test`",
            TEST_FIX_CALL,
            "Run no other check",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_VERIFY_AC01_skill_reports_skipped_lint_typecheck(self) -> None:
        # SKILL-VERIFY-AC01: a missing lint or typecheck is `skipped`, named by its
        # config key; the pass report has one line per check; forced_move
        # warnings are shown and are not a failed check (P14-19).
        text = steps()
        for needle in (
            "`app.lint` or `app.typecheck` is null",
            "`skipped`",
            "`[[apps]].lint`",
            "`[[apps]].typecheck`",
            "one line per check: `pass` or `skipped`",
            "the spec stays in `verifying`",
            "`forced_move`",
            "they are warnings, not a failed check",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


# --- VERIFY-CHECK-AC02: verify runs the app's check command ------------------

# VERIFY-ONCE-AC04 amends VERIFY-CHECK-AC02: the check call passes --skip-proven.
CHECK_CALL = '`specone testrun <ID> --phase verify --cmd "<check>" --skip-proven --json`'


class SkillTextCheckTest(unittest.TestCase):
    """VERIFY-CHECK-AC02: with `app.check`, verify runs check, the spec's test, validate."""

    def test_VERIFY_CHECK_AC02_check_branch_runs_check_test_and_validate(self) -> None:
        # VERIFY-CHECK-AC02 (amended by DONE-LEAN-AC02): with `app.check` set, one
        # testrun of `check`, the spec's front matter `test` with `--phase verify
        # --skip-proven` when set (it runs only when no clean passing green or
        # verify run of it is at HEAD), then validate --require-tests; nothing else.
        text = steps()
        for needle in (
            "`app.check`",
            "When `app.check` is set",
            CHECK_CALL,
            "the spec's front matter `test` with `--phase verify --skip-proven`",
            "no other test, lint or typecheck command",
            VALIDATE_CALL,
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        # DONE-LEAN-AC02: the spec's test is no longer run "once more" every time.
        self.assertNotIn("once more with `--phase verify`", text)
        self.assertEqual(text.count(CHECK_CALL), 1, "the check runs once")
        self.assertLess(text.index(CHECK_CALL), text.index(VALIDATE_CALL))

    def test_VERIFY_CHECK_AC02_check_branch_reports_no_skipped(self) -> None:
        # VERIFY-CHECK-AC02: with `check`, unset lint and typecheck are not
        # reported as `skipped`.
        self.assertIn("are not reported as `skipped`", steps())

    def test_VERIFY_CHECK_AC02_every_run_must_pass_and_timeout_fails(self) -> None:
        # VERIFY-CHECK-AC02: verify passes only when every run passes; a check run
        # that hits the 900 s testrun timeout fails as `timed_out`.
        text = steps()
        for needle in ("passes only when every run passes", "`timed_out`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_VERIFY_CHECK_AC02_failure_loop_names_check_or_test(self) -> None:
        # VERIFY-CHECK-AC02: a failing run goes through the SKILL-VERIFY-AC03
        # failure loop, named `check` or `test` in the rework note.
        text = failure()
        self.assertIn(FAILED_CALL, text)
        self.assertIn("named `check` or `test`", text)
        note_names = re.search(r"`<check>` is ([^.;)]*)", text)
        self.assertIsNotNone(note_names, text)
        assert note_names is not None
        self.assertIn("`check`", note_names.group(1))

    def test_VERIFY_CHECK_AC02_portable_copy_has_check_branch(self) -> None:
        # VERIFY-CHECK-AC02: the placed portable copy equals the generated text
        # and carries the check branch.
        copy = (PORTABLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("verify"))
        self.assertIn(CHECK_CALL, normalize(copy))


# --- AC02: spec sync --------------------------------------------------------


class CliAC02Test(VerifyCase):
    """SKILL-VERIFY-AC02: the two moves a spec sync answer makes."""

    def test_SKILL_VERIFY_AC02_change_code_is_rework(self) -> None:
        # SKILL-VERIFY-AC02: "change the code" is verifying -> implementing,
        # logged as rework with the spec sync note.
        self.build()
        note = f"spec sync: {AC2}"
        payload = self.ok("state", "set", SPEC, "implementing", "--by", "specone", "--note", note)
        self.assertTrue(payload["rework"])
        last = self.state()["history"][-1]
        self.assertEqual(
            (last["from"], last["to"], last["note"]), ("verifying", "implementing", note)
        )

    def test_SKILL_VERIFY_AC02_change_spec_reopens_to_spec_review(self) -> None:
        # SKILL-VERIFY-AC02: the reopen route (SKILL-SPEC-REVIEW-AC03) takes
        # verifying to spec_review as rework and clears the approval.
        self.build()
        self.assertIsNotNone(self.state()["approval"])
        argv = ("state", "set", SPEC, "spec_review", "--by", "specone", "--note", "reopened")
        payload = self.ok(*argv)
        self.assertTrue(payload["rework"])
        state = self.state()
        self.assertEqual(state["state"], "spec_review")
        self.assertIsNone(state["approval"])


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-VERIFY-AC02: spec sync lists mismatches and lets the user choose."""

    def test_SKILL_VERIFY_AC02_skill_lists_file_line_and_ac_id(self) -> None:
        # SKILL-VERIFY-AC02: both mismatch kinds, each on its own line.
        text = steps()
        for needle in (
            "`<file>:<line>: <what it does>`",
            "`<AC ID>: <what is missing>`",
            "behavior in the diff that no AC describes",
            "an AC whose Then clause the code does not do",
            "each on its own line",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_VERIFY_AC02_skill_asks_code_or_spec_in_batches(self) -> None:
        # SKILL-VERIFY-AC02: one question per mismatch, up to 4 per message, each
        # with a suggestion; earlier review decisions from review.sarif; code ->
        # rework move; spec -> /specone:spec (never edit spec.md); no answer ->
        # blocked, and leaving blocked passes the answer as --note (P14-20).
        text = steps()
        for needle in (
            "change the code or change the spec",
            "up to 4 per message",
            "Recommended:",
            "`review.sarif`",
            SYNC_CALL,
            "`/specone:spec <ID>`",
            "Never edit `spec.md` yourself",
            BLOCKED_CALL,
            UNBLOCK_CALL,
            "There is no third choice",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_VERIFY_AC02_skill_diff_base_and_exclusions(self) -> None:
        # SKILL-VERIFY-AC02: only after every check passed; the merge-base diff of
        # the whole branch, without specs/ and .specone/.
        text = steps()
        for needle in (
            "Only when every check passed",
            # FULL-DIFF-AC04 amended SKILL-VERIFY-AC02: the CLI builds the diff.
            "`specone findings scope <ID> --full --json`",
            "the whole final diff",
            "without secret files",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertLess(text.index(VALIDATE_CALL), text.index("Only when every check passed"))


# --- AC03: failure loop -----------------------------------------------------


class CliAC03Test(VerifyCase):
    """SKILL-VERIFY-AC03: the moves of the failure loop."""

    def test_SKILL_VERIFY_AC03_failure_print_from_recorded_run(self) -> None:
        # SKILL-VERIFY-AC03: the recorded run holds what the skill prints.
        self.build()
        self.verify(FAIL)
        run = self.state()["runs"][-1]
        # CLI-HARDENING-AC08: the stored command has local paths masked.
        self.assertEqual(run["command"], mask_local_paths(FAIL, self.root))
        self.assertEqual(run["exit_code"], 3)
        self.assertIn("never used", run["output_tail"])

    def test_SKILL_VERIFY_AC03_failed_round_is_rework(self) -> None:
        # SKILL-VERIFY-AC03: verifying -> implementing with `verify failed:` is
        # rework, through the CLI.
        self.build()
        self.verify(FAIL)
        argv = ("state", "set", SPEC, "implementing", "--by", "specone")
        payload = self.ok(*argv, "--note", "verify failed: lint, typecheck")
        self.assertTrue(payload["rework"])
        self.assertFalse(payload["forced"])

    def test_SKILL_VERIFY_AC03_unforced_leave_refused(self) -> None:
        # SKILL-VERIFY-AC03: leaving implementing without a new red then green is
        # refused red_green_missing (forceable): quick lane to verifying, full
        # lane to reviewing; full lane implementing -> verifying is not allowed.
        for lane, target in (("quick", "verifying"), ("full", "reviewing")):
            with self.subTest(lane=lane):
                self.build(lane=lane)
                self.ok(
                    "state",
                    "set",
                    SPEC,
                    "implementing",
                    "--by",
                    "specone",
                    "--note",
                    "verify failed: lint",
                )
                code, payload = self.cli("state", "set", SPEC, target, "--by", "specone")
                self.assertEqual(code, 1, payload)
                refusal = payload["refusals"][0]
                self.assertEqual(
                    (refusal["code"], refusal["forceable"]), ("red_green_missing", True)
                )
        code, payload = self.cli("state", "set", SPEC, "verifying", "--by", "specone")
        self.assertEqual(payload["refusals"][0]["code"], "not_allowed")

    def test_SKILL_VERIFY_AC03_no_behavior_fix_forced_and_logged(self) -> None:
        # SKILL-VERIFY-AC03 (P14-15): green with no --cmd (the configured test),
        # then the forced move with the verify note; logged as forced.
        for lane, target in (("quick", "verifying"), ("full", "reviewing")):
            with self.subTest(lane=lane):
                self.build(lane=lane)
                self.ok(
                    "state",
                    "set",
                    SPEC,
                    "implementing",
                    "--by",
                    "specone",
                    "--note",
                    "verify failed: lint",
                )
                green = self.ok("testrun", SPEC, "--phase", "green")
                # CLI-HARDENING-AC08: the stored command has local paths masked.
                self.assertEqual(green["run"]["command"], mask_local_paths(PASS, self.root))
                note = "verify fix lint, no behavior change"
                payload = self.ok(
                    "state", "set", SPEC, target, "--by", "specone", "--force", "--note", note
                )
                self.assertTrue(payload["forced"])
                last = self.state()["history"][-1]
                self.assertEqual(
                    (last["from"], last["to"], last["forced"], last["note"]),
                    ("implementing", target, True, note),
                )

    def test_SKILL_VERIFY_AC03_note_matches_eval_regex(self) -> None:
        # SKILL-VERIFY-AC03: the skill's note, filled in, matches eval 04's regex.
        pattern = next(c["note"] for c in checks("04-lint-fix-loop", "history") if c.get("forced"))
        for check in ("lint", "typecheck"):
            note = f"verify fix {check}, no behavior change"
            self.assertRegex(note, pattern)
        # SKILL-WORDING-AC02: the note goes on stdin.
        self.assertIn("(stdin: verify fix <check>, no behavior change)", steps())

    def test_SKILL_VERIFY_AC03_blocked_return_needs_note(self) -> None:
        # SKILL-VERIFY-AC03 (P14-20): leaving blocked without --note exits 2;
        # with the user's answer as --note it moves back.
        self.build()
        self.ok("state", "set", SPEC, "blocked", "--by", "specone", "--question", "Code or spec?")
        code, payload = self.cli("state", "set", SPEC, "verifying", "--by", "specone")
        self.assertEqual(code, 2, payload)
        self.assertIn("--note", payload["error"])
        self.ok("state", "set", SPEC, "verifying", "--by", "specone", "--note", "change the code")
        self.assertEqual(self.state()["state"], "verifying")

    def assert_rounds(self, expected: int) -> None:
        """Checks the skill's round rule and the CLI's `verify_rounds` (CLI-STATE-AC06).

        Args:
            expected: The round count.
        """
        state = self.state()
        self.assertEqual(verify_rounds(state, self.metrics()), expected)
        self.assertEqual(state["verify_rounds"], expected)

    def test_SKILL_VERIFY_AC03_round_count_on_real_history(self) -> None:
        # SKILL-VERIFY-AC03: the round rule on real CLI output: 3 after three
        # failed rounds ("review clean" in between does not reset it), 0 after
        # a recorded verify question, and spec sync moves are not rounds. The
        # CLI's `verify_rounds` (CLI-STATE-AC06, item 12) gives the same number.
        self.build()
        self.assert_rounds(0)
        for expected in (1, 2, 3):
            self.lint_round()
            self.assert_rounds(expected)
        self.ok(
            "metrics",
            "add",
            SPEC,
            "--question",
            "Keep fixing, change the AC or cancel?",
            "--step",
            "verify",
        )
        self.assert_rounds(0)
        self.ok("metrics", "add", SPEC, "--question", "Which file?", "--step", "implement")
        self.assert_rounds(0)
        self.ok("state", "set", SPEC, "implementing", "--by", "specone", "--note", "spec sync: x")
        self.assert_rounds(0)

    def test_SKILL_VERIFY_AC03_round_count_starts_at_approval(self) -> None:
        # SKILL-VERIFY-AC03: moves before the last approval never count.
        state = {
            "history": [
                {
                    "from": "verifying",
                    "to": "implementing",
                    "note": "verify failed: lint",
                    "at": "2026-01-01T00:00:00Z",
                },
                {
                    "from": "spec_review",
                    "to": "approved",
                    "note": "approved",
                    "at": "2026-01-02T00:00:00Z",
                },
                {
                    "from": "verifying",
                    "to": "implementing",
                    "note": "verify failed: test",
                    "at": "2026-01-03T00:00:00Z",
                },
            ]
        }
        self.assertEqual(verify_rounds(state, None), 1)


class SkillTextAC03Test(unittest.TestCase):
    """SKILL-VERIFY-AC03: print, rework, fix kinds, three rounds."""

    def test_SKILL_VERIFY_AC03_skill_prints_and_moves(self) -> None:
        # SKILL-VERIFY-AC03: print from the recorded run, never re-run; the rework
        # move; fix mode of the implement step.
        text = failure()
        for needle in (
            "`command`, `exit_code` and the last lines of `output_tail`",
            "Never run a command again to get its output",
            FAILED_CALL,
            "Fix mode",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertLess(text.index("`output_tail`"), text.index(FAILED_CALL))

    def test_SKILL_VERIFY_AC03_skill_fix_kinds(self) -> None:
        # SKILL-VERIFY-AC03: behavior fix gets a failing test and red/green runs;
        # no-behavior fix: green with no --cmd (P14-15), then the forced move to
        # the lane's next state; a failing green means behavior changed.
        text = failure()
        for needle in (
            "a test that fails without the fix",
            "red and green runs",
            GREEN_CALL,
            "no `--cmd`",
            FORCE_CALL,
            "`<next>` is `reviewing` in the full lane and `verifying` in the quick lane",
            "`<check>` is one word: `lint` or `typecheck`",
            "If that green run fails, the fix changed behavior",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_VERIFY_AC03_skill_offers_three_choices(self) -> None:
        # SKILL-VERIFY-AC03: the round rule as in `verify_rounds`; at 3 the three
        # choices with one suggested; the question is recorded; cancel command.
        text = failure()
        for needle in (
            "`verify failed:`",
            "after the last move into `approved`",
            "`verify_rounds`",
            "never count rounds yourself",
            "--step verify",
            "Spec sync questions are not rounds",
            "**At 3**",
            "**stop**",
            "keep fixing",
            "change the AC",
            "cancel",
            "Recommended:",
            QUESTION_CALL,
            CANCEL_CALL,
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


# --- scenarios and seeds ----------------------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-VERIFY-AC01 to AC03: eval scenarios and seeds."""

    def test_SKILL_VERIFY_AC01_evals_and_seeds_cover_every_ac(self) -> None:
        # SKILL-VERIFY-AC01..AC03: 8 scenarios; each parses, names itself, covers
        # only this spec's ACs, 5 runs at 0.8, no draft note, existing fixtures,
        # seeds and eval tools, only runner setup fields and check kinds; every AC
        # has a scenario; the code goes on the spec branch with seed-on-branch.
        found = scenarios()
        self.assertEqual(len(found), 8)
        ids = set(spec_ac_ids())
        self.assertEqual(len(ids), 3)
        covered: set[str] = set()
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = read(EVALS / f"{stem}.toml")
                self.assertNotIn("DRAFT", raw)
                self.assertIsNone(re.search(rf"{TODO}-AC\d\d", raw))
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "verify")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                covered |= set(data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertEqual(data["fixture"], "node-npm-next")
                setup = data["setup"]
                self.assertLessEqual(set(setup), SUPPORTED_SETUP)
                self.assertIn("node-verify-scripts", setup["seeds"])
                for seed in setup["seeds"]:
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                commands = " ".join(setup.get("commands", []))
                self.assertIn("{eval_tools}/seed-on-branch feat/todo-important ", commands)
                for tool in re.findall(r"\{eval_tools\}/(\S+)", commands):
                    self.assertTrue((TOOLS / tool).is_file(), tool)
                for seeds in re.findall(r"seed-on-branch \S+ (.*?)(?:$|&&)", commands):
                    for name in seeds.split():
                        self.assertTrue((SEEDS / name).is_dir(), name)
                for item in data["checks"]:
                    self.assertIn(item["kind"], RUNNER_KINDS)
                    self.assertFalse(set(item) & UNSUPPORTED_KEYS, item)
                    if "max" in item or "count_max" in item:
                        self.assertTrue("min" in item or "count_min" in item, item)
                    for key in ("match", "not_match", "pattern", "output_match", "note"):
                        if key in item:
                            re.compile(item[key])
        self.assertEqual(covered, ids)

    def test_SKILL_VERIFY_AC01_scenario_checks(self) -> None:
        # SKILL-VERIFY-AC01: 01 counts exactly 3 verify testruns; 02 drops lint and
        # typecheck and uses a test command that cannot start; 06 drops the test
        # command and records no verify run.
        call = checks("01-all-checks-pass", "tool_call")[0]
        self.assertEqual((call["min"], call["max"]), (3, 3))
        self.assertIn("--phase", call["match"])
        commands = " ".join(scenarios()["02-missing-lint"]["setup"]["commands"])
        self.assertIn("/^lint *=/d", commands)
        self.assertIn("/^typecheck *=/d", commands)
        self.assertIn("no-such-runner", commands)
        commands = " ".join(scenarios()["06-missing-test-command"]["setup"]["commands"])
        self.assertIn("/^test *=/d", commands)
        runs = checks("06-missing-test-command", "runs")
        self.assertEqual([(c["phase"], c["min"], c["max"]) for c in runs], [("verify", 0, 0)])
        self.assertEqual(checks("06-missing-test-command", "state")[0]["state"], "verifying")

    def test_SKILL_VERIFY_AC02_scenario_checks(self) -> None:
        # SKILL-VERIFY-AC02: 03 changes the spec (spec_review, approval cleared); 07
        # changes the code (spec sync rework); 08 names the missing AC.
        self.assertIn(
            "todo-important-drift", " ".join(scenarios()["03-spec-sync"]["setup"]["commands"])
        )
        self.assertEqual(checks("03-spec-sync", "state")[0]["approved"], False)
        sync = checks("07-spec-sync-change-code", "history")[0]
        self.assertEqual(
            (sync["from"], sync["to"], sync["rework"]), ("verifying", "implementing", True)
        )
        self.assertRegex(f"spec sync: src/todos/important.js:{12}", sync["note"])
        commands = " ".join(scenarios()["08-then-not-implemented"]["setup"]["commands"])
        self.assertIn("todo-important-partial", commands)
        named = checks("08-then-not-implemented", "transcript")[0]["match"]
        self.assertRegex(f"{TODO}-AC{2:02d} is not done", named)
        self.assertNotRegex(f"{TODO}-AC{1:02d} is not done", named)

    def test_SKILL_VERIFY_AC03_scenario_checks(self) -> None:
        # SKILL-VERIFY-AC03: 04 fixes lint with the forced move to reviewing (full
        # lane) and no red run; 05 runs in the quick lane and stops after 3
        # failed verify runs.
        forced = [c for c in checks("04-lint-fix-loop", "history") if c.get("forced")]
        self.assertEqual(forced[0]["to"], "reviewing")
        red = [c for c in checks("04-lint-fix-loop", "runs") if c["phase"] == "red"]
        self.assertEqual((red[0]["min"], red[0]["max"]), (0, 0))
        data = scenarios()["05-three-rounds"]
        self.assertEqual(data["setup"]["states"][0]["lane"], "quick")
        runs = checks("05-three-rounds", "runs")[0]
        self.assertEqual((runs["ok"], runs["min"], runs["max"]), (False, 3, 3))

    def test_SKILL_VERIFY_AC03_seed_readme_rows(self) -> None:
        # SKILL-VERIFY-AC03: the README lists the verify seeds; no seed code file
        # cites an AC ID; each code seed exports the tested functions.
        readme = read(README)
        for seed in (*VERIFY_SEEDS, "node-verify-scripts"):
            with self.subTest(seed=seed):
                self.assertIn(f"| `{seed}` |", readme)
        for seed in VERIFY_SEEDS:
            code = read(SEEDS / seed / "src" / "todos" / "important.js")
            self.assertNotIn(f"{TODO}-AC", code)
            self.assertIn("module.exports = { markImportant, sortTodos }", code)
        package = json.loads(read(SEEDS / "node-verify-scripts" / "package.json"))
        self.assertEqual(
            {k: package["scripts"][k] for k in ("test", "lint", "typecheck")},
            {
                "test": "node --test src/todos/",
                "lint": "node scripts/lint-todos.mjs",
                "typecheck": "node --check src/todos/important.js",
            },
        )


@unittest.skipUnless(NODE, "node is not installed")
class SeedNodeTest(unittest.TestCase):
    """SKILL-VERIFY-AC01 to AC03: the seeds pass and fail the checks as meant."""

    def checks_of(self, *seeds: str) -> tuple[int, int, int, Path]:
        """Copies seeds into a folder and runs the three check commands.

        Args:
            *seeds: Seed folder names, copied in order.

        Returns:
            The exit codes of test, lint and typecheck, and the folder.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for seed in ("node-verify-scripts", *seeds):
            shutil.copytree(SEEDS / seed, tmp, dirs_exist_ok=True)
        codes = []
        for argv in (
            ["--test", "src/todos/"],
            ["scripts/lint-todos.mjs"],
            ["--check", "src/todos/important.js"],
        ):
            proc = subprocess.run(
                [str(NODE), *argv],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            codes.append(proc.returncode)
        return codes[0], codes[1], codes[2], tmp

    def test_SKILL_VERIFY_AC01_code_seed_passes_every_check(self) -> None:
        # SKILL-VERIFY-AC01: the shared -code seed with its tests passes all three.
        self.assertEqual(
            self.checks_of("todo-important-tests", "todo-important-code")[:3], (0, 0, 0)
        )

    def test_SKILL_VERIFY_AC03_lint_error_fails_only_lint(self) -> None:
        # SKILL-VERIFY-AC03: -lint-error fails only the lint script, naming the
        # unused name with file and line.
        codes = self.checks_of("todo-important-tests", "todo-important-lint-error")
        self.assertEqual(codes[:3], (0, 1, 0))
        proc = subprocess.run(
            [str(NODE), "scripts/lint-todos.mjs"],
            cwd=codes[3],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertRegex(
            proc.stdout + proc.stderr, r"src[\\/]todos[\\/]important\.js:\d+: .*never used"
        )

    def test_SKILL_VERIFY_AC02_drift_and_partial_pass_every_check(self) -> None:
        # SKILL-VERIFY-AC02: -drift passes every check and auto-archives;
        # -partial passes every check but does not put important todos first.
        self.assertEqual(
            self.checks_of("todo-important-tests", "todo-important-drift")[:3], (0, 0, 0)
        )
        drift = read(SEEDS / "todo-important-drift" / "src" / "todos" / "important.js")
        self.assertIn("30", drift)
        codes = self.checks_of("todo-important-partial")
        self.assertEqual(codes[:3], (0, 0, 0))
        script = (
            "const { sortTodos } = require('./src/todos/important.js');"
            "const out = sortTodos([{ title: 'a' }, { title: 'b', important: true }]);"
            "console.log(out.map((t) => t.title).join(','));"
        )
        proc = subprocess.run(
            [str(NODE), "-e", script],
            cwd=codes[3],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(proc.stdout.strip(), "a,b")

    def test_SKILL_VERIFY_AC02_partial_seed_cites_both_acs(self) -> None:
        # SKILL-VERIFY-AC02: in an eval-like project the partial seed's tests cite
        # both ACs, so `validate --require-tests` passes and only spec sync finds
        # the missing ordering.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        proj = tmp / "proj"
        shutil.copytree(
            FIXTURES / "node-npm-next", proj, ignore=shutil.ignore_patterns("expected.json")
        )
        for seed in (
            "node-verify-scripts",
            "todo-important-spec",
            "todo-important-design",
            "todo-important-partial",
        ):
            shutil.copytree(SEEDS / seed, proj, dirs_exist_ok=True)
        code, payload = json_out(["init", "--root", str(proj)])
        self.assertEqual(code, 0, payload)
        code, payload = json_out(["context", TODO, "--root", str(proj)])
        self.assertEqual(
            (payload["app"]["test"], payload["app"]["lint"], payload["app"]["typecheck"]),
            ("npm test", "npm run lint", "npm run typecheck"),
        )
        code, payload = json_out(["validate", TODO, "--require-tests", "--root", str(proj)])
        self.assertEqual((code, payload["counts"]["errors"]), (0, 0), payload)


class KeptTestCommandTest(unittest.TestCase):
    """SKILL-VERIFY Constraints: a test command kept without `--replace` is reported."""

    def test_SKILL_VERIFY_AC01_kept_test_command_reported(self) -> None:
        text = steps()
        self.assertIn("`test_command.action` `kept`", text)
        self.assertIn("tell the user the command was kept and which one is in use", text)


if __name__ == "__main__":
    unittest.main()
