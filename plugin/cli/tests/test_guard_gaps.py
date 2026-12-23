"""Tests for the --force and human-only guard gaps of the FIX-BATCH-FOUR review (spec: GUARD-GAPS).

Every test name carries the AC it covers. The guard is reached through the
`specone guard` hook (or imported inside the test), so a missing function
fails an assertion, not the load of this file. Failure messages name the
command, never the hook's captured output.
"""

from __future__ import annotations

import time
import unittest

from tests.test_fix_batch_four import FORCE_ALLOWED, FORCE_REFUSED, flat
from tests.test_human_only import (
    MAX_RATIO,
    MAX_SECONDS,
    PORTABLE,
    SKILLS,
    bash,
    denied,
    short_command_seconds,
    silent,
)
from tests.test_plugin_files import skill_fields

# --- GUARD-GAPS-AC01: --force behind any prefix is refused --------------------

PREFIX_REFUSED = [
    "eval specone state set A done --force",
    "eval specone --root . state set A done --force",
    "stdbuf -oL specone state set A done --force",
    "flock x specone state set A done --force",
    "uv --directory x run specone state set A done --force",
    "eval specone state set A done --force=1",
    "eval specone --json state set A done --force",
]
PREFIX_ALLOWED = [
    "specone --help --force",
    "eval specone state set --help --force",
    "stdbuf -oL specone state set -h --force",
    "git -C ../specone push --force",
    "rm -rf build/specone --force",
    "echo specone --force",
]
QUOTED_ALLOWED = [  # GUARD-GAPS constraints: text inside one quoted word (best effort)
    "sh -c 'specone state set A done --force'",
    'echo "specone state set A done --force"',
]
AC07_JOINED_REFUSED = [
    "python3 -Im specone state set A done --force",
    "python3 -Imspecone state set A done --force",
    "python -E -sm specone state set A done --force",
    "python3 -X utf8 -Im specone state set A done --force",
]
AC07_JOINED_ALLOWED = ["python3 -Im other --force", "python3 -c 'print(1)' specone --force"]
AC07_RAW_REFUSED = [
    "specone state set A done --force --note 'x",
    "specone state set A done --note 'x --force",
]
AC07_HUMAN_ONLY_REFUSED = [
    "specone approve A --by me",
    "cd x && specone approve A --by me",
    "env -u specone specone approve A --by me",
    "echo ok | specone findings waive A F1 --by me --reason -",
    "python3 -X utf8 -m specone findings accept A F1 --by me",
    "uv run specone approve A --by me",
]


class AnyPrefixAC01Test(unittest.TestCase):
    """GUARD-GAPS-AC01: `specone <command> ... --force` is refused after any prefix."""

    longMessage = False

    def test_GUARD_GAPS_AC01_force_after_any_prefix_refused(self) -> None:
        for command in PREFIX_REFUSED:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, f"not refused: {command}")
                self.assertIn("`--force`", reason, f"reason does not name --force: {command}")

    def test_GUARD_GAPS_AC01_help_forms_and_other_commands_allowed(self) -> None:
        for command in PREFIX_ALLOWED + QUOTED_ALLOWED:
            with self.subTest(command=command):
                self.assertTrue(silent(bash(command)), f"refused: {command}")

    def test_GUARD_GAPS_AC01_fix_batch_four_ac07_examples_keep_result(self) -> None:
        # GUARD-GAPS-AC01: every FIX-BATCH-FOUR-AC07 example keeps its result.
        for command in FORCE_ALLOWED + AC07_JOINED_ALLOWED:
            with self.subTest(command=command):
                self.assertFalse(denied(bash(command))[0], f"refused: {command}")
        for command in FORCE_REFUSED:
            with self.subTest(command=command):
                refused, reason = denied(bash(command))
                self.assertTrue(refused, f"not refused: {command}")
                self.assertIn("`--force`", reason, f"reason does not name --force: {command}")
        for command in AC07_JOINED_REFUSED + AC07_RAW_REFUSED + AC07_HUMAN_ONLY_REFUSED:
            with self.subTest(command=command):
                self.assertTrue(denied(bash(command))[0], f"not refused: {command}")

    def test_GUARD_GAPS_AC01_command_names_match_parser(self) -> None:
        # GUARD-GAPS-AC01 (glossary "Command name"): the guard's list is the parser's list.
        from specone import cli, guard

        names = getattr(guard, "_command_names", None)
        if names is None:
            self.fail("specone.guard._command_names is missing")
        self.assertEqual(sorted(set(names())), cli.command_names(), "names differ from parser")

    def test_GUARD_GAPS_AC01_long_eval_command_refused_in_time(self) -> None:
        # GUARD-GAPS-AC01 (constraint, SECRET-GUARD-AC03): 64,000 characters of repeated
        # `eval specone state ` words with `--force` at the end are decided in time.
        unit = "eval specone state "
        command = unit * ((64_000 - len("--force")) // len(unit)) + "--force"
        self.assertLessEqual(len(command), 64_000)
        self.assertGreater(len(command), 63_900)
        short = short_command_seconds()
        started = time.perf_counter()
        refused, reason = denied(bash(command))
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, MAX_SECONDS, f"took {elapsed:.2f} s")
        self.assertLessEqual(elapsed, MAX_RATIO * short, f"{elapsed:.3f} s, short {short:.3f} s")
        self.assertTrue(refused, "long eval command not refused")
        self.assertIn("`--force`", reason, "reason does not name --force")

    def test_GUARD_GAPS_AC01_many_global_flags_still_refused(self) -> None:
        # GUARD-GAPS-AC01 (review F1): any number of global flags before the
        # command name is skipped; the command is still read and refused.
        pad = "--json " * 12 + "--root . " * 6
        for command in (
            f"eval specone {pad}state set A done --force",
            f"specone {pad}approve A",
            f"eval specone {pad}approve A",
        ):
            with self.subTest(command=command[:40]):
                refused, _reason = denied(bash(command))
                self.assertTrue(refused, "padded command not refused")

    def test_GUARD_GAPS_AC01_long_flag_command_refused_in_time(self) -> None:
        # GUARD-GAPS-AC01 (review F1, SECRET-GUARD-AC03): a 64,000-character run of
        # `specone --json` words with a command at the end stays linear.
        unit = "specone --json --json "
        command = unit * ((64_000 - 40) // len(unit)) + "specone state set A done --force"
        short = short_command_seconds()
        started = time.perf_counter()
        refused, _reason = denied(bash(command))
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, MAX_SECONDS, f"took {elapsed:.2f} s")
        self.assertLessEqual(elapsed, MAX_RATIO * short, f"{elapsed:.3f} s, short {short:.3f} s")
        self.assertTrue(refused, "long flag command not refused")

    def test_GUARD_GAPS_AC01_ansi_c_quoted_words_read(self) -> None:
        # GUARD-GAPS-AC01 (review F2): bash reads `$'--force'` and `$"approve"` as
        # the plain word, so the guard does too.
        for command in (
            "eval specone state set A done $'--force'",
            'eval specone state set A done $"--force"',
            "specone $'approve' A",
        ):
            with self.subTest(command=command):
                refused, _reason = denied(bash(command))
                self.assertTrue(refused, f"not refused: {command}")


# --- GUARD-GAPS-AC02: joined Python flags before -m are read ------------------

JOINED = [
    ("python3 -Imspecone approve A", "specone approve A"),
    ("python3 -Im specone approve A", "specone approve A"),
    ("python3 -Rmspecone state set A done --force", "specone state set A done --force"),
    (
        "python3 -IRm specone findings waive A F1 --reason -",
        "specone findings waive A F1 --reason -",
    ),
    ("python3 -Rm specone state set A done --force", "specone state set A done --force"),
    ("python3 -bBdEiOPqsSuvxmspecone approve A", "specone approve A"),
]


class JoinedFlagsAC02Test(unittest.TestCase):
    """GUARD-GAPS-AC02: `python -<flags>m[specone]` is read as `python -m specone`."""

    longMessage = False

    def test_GUARD_GAPS_AC02_joined_flags_refused_with_plain_reason(self) -> None:
        for command, plain in JOINED:
            with self.subTest(command=command):
                plain_refused, plain_reason = denied(bash(plain))
                self.assertTrue(plain_refused, f"plain form not refused: {plain}")
                refused, reason = denied(bash(command))
                self.assertTrue(refused, f"not refused: {command}")
                expected = plain_reason.replace(plain, command)
                self.assertEqual(reason, expected, f"reason differs from plain form: {command}")

    def test_GUARD_GAPS_AC02_other_module_allowed(self) -> None:
        for command in ("python3 -Rm other --force", "python3 -Imother approve A"):
            with self.subTest(command=command):
                self.assertTrue(silent(bash(command)), f"refused: {command}")


# --- GUARD-GAPS-AC03: the help description names no other tool ---------------

# GUARD-GAPS-AC03 (amended by WAIVE-ONE-AC06): help lists commands only.
HELP_DESCRIPTION = (
    "List Specone's main commands. Use when the user asks what Specone can do or asks to "
    "see all CLI commands."
)
HELP_COPIES = {
    "plugin": SKILLS / "help" / "SKILL.md",
    "portable": PORTABLE / "specone-help" / "SKILL.md",
}
CODEX_ALL = "In Codex, when the user asks for all commands, show the full CLI inventory"


class HelpDescriptionAC03Test(unittest.TestCase):
    """GUARD-GAPS-AC03: both help copies have the new description; the Codex body stays."""

    longMessage = False

    def test_GUARD_GAPS_AC03_description_exact_in_both_copies(self) -> None:
        for name, path in HELP_COPIES.items():
            with self.subTest(copy=name):
                values = skill_fields(path.read_text(encoding="utf-8"))[0]
                description = flat(str(values.get("description", "")))
                self.assertEqual(description, HELP_DESCRIPTION, f"{name}: description differs")
                self.assertNotIn("Codex", description, f"{name}: description names Codex")

    def test_GUARD_GAPS_AC03_body_keeps_codex_all_commands(self) -> None:
        # GUARD-GAPS-AC03: CODEX-COMMAND-DISCOVERY-AC01 and AC02 are unchanged.
        for name, path in HELP_COPIES.items():
            with self.subTest(copy=name):
                body = flat(path.read_text(encoding="utf-8").split("---", 2)[2])
                self.assertIn(CODEX_ALL, body, f"{name}: Codex all-commands text missing")
                self.assertIn("All commands", body, f"{name}: All commands step missing")


if __name__ == "__main__":
    unittest.main()
