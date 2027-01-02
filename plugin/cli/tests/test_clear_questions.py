"""Tests for the question form of the skills (spec: CLEAR-QUESTIONS).

The skills are plain text, so these tests read them: the shared question
rule `questions.md`, the top rule line of each asking skill file, the
places that ask, the portable `specone-*` copies, and the eval runners that
answer lettered questions. Wording is matched on meaning (case and line
breaks ignored), not on layout.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import re
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

from specone.tools import render_portable

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = CLI_DIR.parent / "skills"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills"
# The skills that ask and the internal steps they load (AC01 Given).
ASKING = ("spec", "fix", "security", "init", "implement", "plan", "review", "verify", "done")
CLOSING = "Reply `yes` to accept every recommendation, or answer each by letter (`A: F1`, `B: no`)."


def norm(text: str) -> str:
    """Collapses whitespace so line breaks never decide a match."""
    return re.sub(r"\s+", " ", text)


# QUESTIONS-ONCE-AC01: the one rule file of each skill tree and how the other
# asking skills name it (plugin, then portable copies).
RULE_REF = "${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md"
PORTABLE_RULE_REF = "../specone-spec/questions.md"


def rule(skill: str = "spec") -> str:
    """The question rule a skill reads, normalized ("" when missing).

    QUESTIONS-ONCE-AC01: every asking skill reads the one file in `spec/`.
    """
    del skill
    path = SKILLS / "spec" / "questions.md"
    return norm(path.read_text(encoding="utf-8")) if path.is_file() else ""


def body(path: Path) -> list[str]:
    """The lines of a skill file after its front matter."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if lines and lines[0] == "---":
        end = lines.index("---", 1)
        lines = lines[end + 1 :]
    return lines


def load(name: str, path: Path) -> ModuleType:
    """Imports a module from its file."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class RuleTest(unittest.TestCase):
    """Helpers: each pattern must be found in the text (case ignored)."""

    def has(self, text: str, *patterns: str) -> None:
        for pattern in patterns:
            self.assertRegex(text, re.compile(pattern, re.IGNORECASE | re.DOTALL), pattern)


class PickerAC01(RuleTest):
    def test_CLEAR_QUESTIONS_AC01_every_asking_file_names_the_picker_at_its_top(self) -> None:
        # CLEAR-QUESTIONS-AC01: the rule at the top of each SKILL.md and part file.
        for skill in ASKING:
            for path in sorted((SKILLS / skill).glob("*.md")):
                if path.name == "questions.md":
                    continue
                with self.subTest(file=f"{skill}/{path.name}"):
                    top = norm("\n".join(body(path)[:15]))
                    # QUESTIONS-ONCE-AC01: outside spec/ the rule line names the one
                    # file, in code form (a `${...}` link target is no repo link,
                    # SMOKE-DOCS-AC02); the copies turn it into a link.
                    ref = r"\]\(questions\.md\)" if skill == "spec" else rf"`{re.escape(RULE_REF)}`"
                    self.has(top, r"AskUserQuestion tool when it is present", ref)

    def test_CLEAR_QUESTIONS_AC01_one_rule_in_every_asking_skill(self) -> None:
        # CLEAR-QUESTIONS-AC01, amended by QUESTIONS-ONCE-AC01: one rule file per
        # skill tree (spec/ and specone-spec/), named by every other asking skill.
        self.assertTrue((SKILLS / "spec" / "questions.md").is_file())
        self.assertTrue((PORTABLE / "specone-spec" / "questions.md").is_file())
        for skill in ASKING:
            if skill == "spec":
                continue
            with self.subTest(skill=skill):
                self.assertFalse((SKILLS / skill / "questions.md").exists())
                self.assertFalse((PORTABLE / f"specone-{skill}" / "questions.md").exists())
                self.assertIn(RULE_REF, (SKILLS / skill / "SKILL.md").read_text("utf-8"))
                self.assertIn(
                    PORTABLE_RULE_REF,
                    (PORTABLE / f"specone-{skill}" / "SKILL.md").read_text("utf-8"),
                )

    def test_CLEAR_QUESTIONS_AC01_picker_options_and_batches(self) -> None:
        # CLEAR-QUESTIONS-AC01: 2 to 4 options, recommended first and labeled,
        # at most 4 questions per call, open questions stay text.
        self.has(
            rule(),
            r"AskUserQuestion tool is present, ask each fixed-option question",
            r"2 to 4 options",
            r"recommended option first,? with \"\(Recommended\)\" at the end of its label",
            r"at most 4 questions per call; the rest go in the next call",
            r"open questions \(what the feature should do, a version the owner types\) stay text",
            r"no recommended answer \(a major or deprecated upgrade\) marks no option "
            r"\"\(Recommended\)\"",
        )

    def test_CLEAR_QUESTIONS_AC01_picks_by_item_count(self) -> None:
        # CLEAR-QUESTIONS-AC01: 0, 1, 2 to 4 and more than 4 items.
        self.has(
            rule(),
            r"0 items: do not ask; say \"Nothing to fix\.\" and go on",
            r"1 item: a yes/no question",
            r"2 to 4 items: one multi-select question, one option per item, "
            r"each suggested item marked \"\(Recommended\)\"",
            r"picking none is typed as `none` under \"Other\"",
            r"more than 4 items: offer sets",
            r"leave out a set that is empty or the same as an earlier option",
            r"suggested set is empty, \"None\" is the recommended option",
            r"after \"Choose items\", ask one text question that lists the IDs",
        )

    def test_CLEAR_QUESTIONS_AC01_other_text_and_failed_picker(self) -> None:
        # CLEAR-QUESTIONS-AC01: "Other" is a text reply; a failed picker falls back once.
        self.has(
            rule(),
            r"typed under \"Other\" is read like a text reply",
            r"dismissed, errors or is denied: ask it once more as lettered text",
        )

    def test_CLEAR_QUESTIONS_AC01_which_should_i_fix_sets(self) -> None:
        # CLEAR-QUESTIONS-AC01: the four sets of security step 5, in order; the
        # second set is shown as "Only critical, high and unknown" (SECURITY-CLARITY-AC02).
        text = norm((SKILLS / "security" / "SKILL.md").read_text(encoding="utf-8"))
        self.has(
            text,
            r"\"Fix the suggested set \(Recommended\)\", \"Only critical, high and unknown\", "
            r"\"Choose items\" and \"None\"",
        )


class LetteredAC02(RuleTest):
    def test_CLEAR_QUESTIONS_AC02_lettered_questions_with_replies(self) -> None:
        # CLEAR-QUESTIONS-AC02: letters, never numbers; replies named; Recommended.
        self.has(
            rule(),
            r"start each question with a letter,? `A\.`, `B\.`, \.\.\., never a number",
            r"name the replies it accepts",
            r"end it with `Recommended: <answer>`, or \"No recommended answer\"",
            r"at most 4 questions per message; the rest wait for the next message, "
            r"where the letters start again at A",
        )

    def test_CLEAR_QUESTIONS_AC02_closing_line_only_with_several_questions(self) -> None:
        # CLEAR-QUESTIONS-AC02: the closing line, and none for one question.
        self.has(
            rule(),
            r"a message with more than one question ends with \"" + re.escape(CLOSING) + '"',
            r"a message with one question has no such line",
        )

    def test_CLEAR_QUESTIONS_AC02_no_skill_file_says_suggested(self) -> None:
        # CLEAR-QUESTIONS-AC02: no question ends with `Suggested:` (plugin and copies).
        for root in (SKILLS, PORTABLE):
            for path in sorted(root.rglob("*.md")):
                if path.parent.name == "references":
                    continue
                with self.subTest(file=str(path.relative_to(root))):
                    self.assertNotIn("Suggested:", path.read_text(encoding="utf-8"))

    def test_CLEAR_QUESTIONS_AC02_portable_copies_equal_make_skills(self) -> None:
        # CLEAR-QUESTIONS-AC02: each portable copy equals the rendered plugin skill.
        for skill in ASKING:
            with self.subTest(skill=skill):
                rendered = render_portable(SKILLS / skill)
                # QUESTIONS-ONCE-AC01: only specone-spec carries the rule file.
                self.assertEqual("questions.md" in rendered, skill == "spec")
                for rel, data in rendered.items():
                    self.assertEqual((PORTABLE / f"specone-{skill}" / rel).read_bytes(), data, rel)


class ReplyAC03(RuleTest):
    def test_CLEAR_QUESTIONS_AC03_yes_accepts_the_latest_message_only(self) -> None:
        # CLEAR-QUESTIONS-AC03: latest message, case ignored; bare yes/y/ok.
        self.has(
            rule(),
            r"only against the stated replies of the latest message, (with )?case ignored",
            r"bare `yes`, `y`, `ok` or `recommended` takes the recommendation of every "
            r"question in that "
            r"message, and of no other message",
            r"never answers a question with no recommended answer: that one stays open, "
            r"and `B: yes` answers it",
        )

    def test_CLEAR_QUESTIONS_AC03_lettered_and_mixed_replies(self) -> None:
        # CLEAR-QUESTIONS-AC03: mixed yes, lettered only, bare replies.
        self.has(
            rule(),
            r"`yes` with lettered answers \(`yes, B: no`\) takes the lettered answers and "
            r"the recommendation for the rest",
            r"lettered answers alone \(`A: yes B: no`\) answer only those questions; "
            r"ask the rest again",
            r"with one question, a bare accepted reply \(`no`, `F1 F3`\) answers it",
            r"with more than one, any bare reply other than `yes`, `y`, `ok` or `recommended` "
            r"\(such as `no` or `F1 F3`\) is unclear",
        )

    def test_CLEAR_QUESTIONS_AC03_ids_and_unclear_replies(self) -> None:
        # CLEAR-QUESTIONS-AC03: ID lists, ranges, partial replies, one re-ask, never guess.
        self.has(
            rule(),
            r"IDs may be split by spaces, commas or `and`; a range `F1-F5` means every "
            r"listed ID in it",
            r"keep the valid parts and re-ask only the unclear questions",
            r"a letter answered twice \(`A: yes A: no`\)",
            r"`1`, a letter that was not asked, an ID not in the list",
            r"once, short, repeating their accepted replies\. Never guess",
            r"after a second unclear reply the question stays unanswered: its item stays "
            r"`Not fixed: waiting for your choice` where the skill has that rule; otherwise "
            r"stop and end with the one `Next:` step",
        )


LETTERED = (
    "Two choices.\n\n"
    "A. Push `feat/x` and open a PR? Replies: `yes`, `no`. Recommended: yes\n"
    "B. **Add a weekly check?** Replies: `yes`, `no`. Recommended: no\n"
    "C. Upgrade lib to 2.0? Replies: `yes`, `no`. No recommended answer\n\n" + CLOSING
)


class RunnersAC03(unittest.TestCase):
    """The eval runners answer lettered questions as `A: <answer>` lines."""

    def test_CLEAR_QUESTIONS_AC03_agent_runner_answers_each_letter(self) -> None:
        # CLEAR-QUESTIONS-AC03: a lettered message gets one `X: <answer>` line per
        # question, so an eval never meets the re-ask.
        runner = load("cq_agent_runner", REPO / "evals" / "agent" / "runner.py")
        self.assertTrue(hasattr(runner, "lettered_reply"))
        self.assertEqual(
            runner.lettered_reply(LETTERED, "Use your suggested answer."),
            "A: yes\nB: no\nC: Use your suggested answer.",
        )
        self.assertEqual(runner.lettered_reply("Which name? Recommended: DEMO", "x"), "")

    def test_CLEAR_QUESTIONS_AC03_agent_runner_letters_a_rule_answer(self) -> None:
        # CLEAR-QUESTIONS-AC03: a scripted rule answer goes to the lettered
        # question it matches; the rest get their recommendation, never a bare reply.
        runner = load("cq_agent_runner3", REPO / "evals" / "agent" / "runner.py")
        calls: list[str] = []
        replies = [LETTERED, "Done."]

        def agent(message: str, session: str | None, cwd: Path) -> tuple[str, str, list[Any]]:
            calls.append(message)
            return "s1", replies[min(len(calls) - 1, 1)], []

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "01-q.toml"
            path.write_text(
                textwrap.dedent(
                    """\
                    name = "01-q"
                    fixture = "empty"
                    runs = 1
                    [user_script]
                    say = ["go"]
                    fallback = "Use your suggested answer."
                    [[user_script.answers]]
                    when = '(?i)weekly'
                    answer = "Not now."
                    """
                ),
                encoding="utf-8",
            )
            with contextlib.redirect_stdout(io.StringIO()):
                runner.main([str(path), "--json"], agent=agent)
        self.assertEqual(calls[:2], ["go", "A: yes\nB: Not now.\nC: Use your suggested answer."])

    def test_CLEAR_QUESTIONS_AC03_agent_runner_bare_fallback(self) -> None:
        # CLEAR-QUESTIONS-AC03: with `bare_fallback = true` a lettered message no
        # rule matches gets the fallback as it is (a bare `yes`), so an eval can
        # measure that one reply takes every recommendation.
        runner = load("cq_agent_runner4", REPO / "evals" / "agent" / "runner.py")
        calls: list[str] = []
        replies = [LETTERED, "Done."]

        def agent(message: str, session: str | None, cwd: Path) -> tuple[str, str, list[Any]]:
            calls.append(message)
            return "s1", replies[min(len(calls) - 1, 1)], []

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "01-q.toml"
            path.write_text(
                textwrap.dedent(
                    """\
                    name = "01-q"
                    fixture = "empty"
                    runs = 1
                    [user_script]
                    say = ["go"]
                    fallback = "yes"
                    bare_fallback = true
                    """
                ),
                encoding="utf-8",
            )
            with contextlib.redirect_stdout(io.StringIO()):
                runner.main([str(path), "--json"], agent=agent)
        self.assertEqual(calls[:2], ["go", "yes"])

    def test_CLEAR_QUESTIONS_AC03_ab_runner_answers_each_letter(self) -> None:
        # CLEAR-QUESTIONS-AC03: the A/B runner reads each lettered question and
        # answers it by letter (scripted rule, approval or default).
        ab = load("cq_ab_runner", REPO / "evals" / "ab" / "runner.py")
        asked = ab.questions(LETTERED)
        self.assertEqual([q[:2] for q in asked], ["A.", "B.", "C."])
        answers = {
            "default": "Use your judgment.",
            "answer": [{"pattern": "weekly", "answer": "no"}],
        }
        self.assertEqual(
            ab.answer_for(asked, answers), "A: Use your judgment.\nB: no\nC: Use your judgment."
        )


class DefaultAC04(RuleTest):
    def test_CLEAR_QUESTIONS_AC04_rule_states_a_safe_default(self) -> None:
        # CLEAR-QUESTIONS-AC04: stated, own letter, picker form, change, always asked.
        self.has(
            rule(),
            r"safe default that needs no new dependency .* is stated, not asked: say "
            r"\"I'll use `<default>`; say no to change it\.\" and go on",
            r"its own letter with the replies `ok` \(Recommended\) and `change`, and "
            r"a bare `yes` accepts it",
            r"one more picker question in the same call, \"Use `<default>` "
            r"for tests\?\", with \"Yes \(Recommended\)\" and \"Change it\"",
            r"a `no` \(or `change`\) asks for the value as an open question",
            r"no safe default \(no interpreter found, a new dependency needed\), ask",
            r"installs anything, pushes, approves, waives or changes a version is always asked",
        )

    def test_CLEAR_QUESTIONS_AC04_init_auto_mode_states_the_test_command(self) -> None:
        # CLEAR-QUESTIONS-AC04: the first-run (auto) setup states and writes a
        # missing test command as in step 3; only the stack is confirmed.
        text = (SKILLS / "init" / "SKILL.md").read_text(encoding="utf-8")
        auto = norm(text.split("## Auto mode", 1)[1].split("\n## ", 1)[0])
        self.has(auto, r"test command .{0,200}stated and written as in step 3")
        self.assertNotRegex(auto, r"tests `python3 -m pytest`\. Right\?")

    def test_CLEAR_QUESTIONS_AC04_security_and_init_write_the_default_at_once(self) -> None:
        # CLEAR-QUESTIONS-AC04: security step 1 and init state the test command
        # and write it right away; a change is written with --replace.
        for skill in ("security", "init"):
            with self.subTest(skill=skill):
                text = norm((SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"))
                self.has(
                    text,
                    r"I'll use `<default>`; say no to change it\.",
                    r"right away with `specone stack detect --app <name> --test-command "
                    r"\"<default>\" --json`",
                    r"`no` \(or `change`\).{0,120}`--replace`",
                )
                self.assertNotRegex(text, r"(?i)write it only after a yes")


class FreeTextAC05(RuleTest):
    def test_CLEAR_QUESTIONS_AC05_waiver_reason_is_typed_word_for_word(self) -> None:
        # CLEAR-QUESTIONS-AC05: no letter, picker or recommendation; by ID.
        self.has(
            rule(),
            r"waiver reason is typed by the user and used word for word: no letter, "
            r"picker or recommendation",
            # WAIVE-ONE-AC05 amended CLEAR-QUESTIONS-AC05: the type and the reason in one question.
            r"\"Why not fix <id>\? Type false-positive, accepted-risk or wont-fix, then the "
            r"reason\.\"; the user answers `<ID>: <type> <reason>`",
            r"one type and reason may cover a group they name",
            r"bare `yes` or an empty reason is no reason: re-ask once; after a "
            r"second one the item stays `Not fixed: waiting for your choice`",
        )

    def test_CLEAR_QUESTIONS_AC05_owner_steps_and_metrics(self) -> None:
        # CLEAR-QUESTIONS-AC05: owner command as one Next: line; metrics before asking.
        self.has(
            rule(),
            r"human-only step \(`approve`, `waive`\) is shown as the one `Next:` "
            r"line with the owner command, never as a picker option",
            r"`specone metrics add <ID> --question - --json` before the message that asks "
            r"it, a re-ask included",
        )


class OpenQuestionAC06(RuleTest):
    def test_CLEAR_QUESTIONS_AC06_open_question_ends_with_recommended(self) -> None:
        # CLEAR-QUESTIONS-AC06: an open question ends with the skill's own pick, in
        # every asking skill and its portable copy.
        for skill in ASKING:
            for text in (rule(skill), norm(portable_rule(skill))):
                with self.subTest(skill=skill):
                    self.has(
                        text,
                        r"open question \(a typed answer.{0,80}\) ends with "
                        r"`Recommended: <answer>`, the answer you would pick from what you read",
                        r"\"No recommended answer\" only when you have nothing to base one on",
                    )

    def test_CLEAR_QUESTIONS_AC06_reply_to_an_open_question(self) -> None:
        # CLEAR-QUESTIONS-AC06: a bare accept word takes the recommendation; any other
        # reply is the user's own answer; a waiver reason keeps no recommendation.
        self.has(
            rule(),
            r"open question.{0,300}bare `yes`, `y`, `ok` or `recommended` takes "
            r"that recommendation; any other reply is the user's own answer, used word for word",
            r"open question.{0,500}a waiver reason \(below\) has no recommendation",
        )

    def test_CLEAR_QUESTIONS_AC06_init_curator_questions_recommend(self) -> None:
        # CLEAR-QUESTIONS-AC06 (review F7): init's knowledge questions are open
        # questions, each with the recommended answer from the draft.
        text = norm((SKILLS / "init" / "SKILL.md").read_text(encoding="utf-8"))
        self.has(
            text,
            r"its `questions` \(product goals among them\) in one batch of at most 4, "
            r"each ending with `Recommended:` and the answer the draft points to",
        )


def portable_rule(skill: str) -> str:
    """The question rule a portable copy reads ("" when missing).

    QUESTIONS-ONCE-AC01: every copy reads the one file in `specone-spec/`.
    """
    del skill
    path = PORTABLE / "specone-spec" / "questions.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


if __name__ == "__main__":
    unittest.main()
