"""Tests for AUDIT-NO-FIX: clear next steps for advisories with no fixed version.

Every test name carries the AC it covers. The change is skill wording only
(`plugin/skills/security/SKILL.md` steps 6, 8 and 9 and "## Finish", and its
portable copy `specone-security`), so these tests read both copies with line
endings and wrapping normalized and match the meaning of each rule, case
ignored, never the layout.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from specone.tools import render_portable
from tests.flow_support import portable_skill_text, with_linked_parts
from tests.test_skill_wording import copies as skill_copies

SKILLS = Path(__file__).resolve().parents[2] / "skills"
# The fix command as each copy names it: the plugin form or the rendered skill.
FIX = r"(?:/specone:fix|specone-fix)"


def norm(text: str) -> str:
    """Joins all whitespace (CRLF and LF line ends included) into single spaces."""
    return " ".join(text.split())


def texts(crlf: bool = False) -> dict[str, str]:
    """Both copies of the security skill, whitespace joined.

    Step 6 reads the part `upgrades.md` for these rows, so its text is read
    as part of step 6 (`with_linked_parts`).

    Args:
        crlf: Read each copy as a Windows checkout would (CRLF line ends).
    """
    out = {}
    for label, path in skill_copies("security").items():
        raw = with_linked_parts(Path(path))
        if crlf:
            raw = raw.replace("\r\n", "\n").replace("\n", "\r\n")
        out[label] = norm(raw)
    return out


def step(text: str, number: int) -> str:
    """One numbered bold step (`<n>. **`) of a normalized skill copy."""
    match = re.search(rf"(?:^| ){number}\. \*\*(.*?)(?= {number + 1}\. \*\*|## |\Z)", text)
    assert match is not None, f"no step {number}"
    return match.group(1)


def finish(text: str) -> str:
    """The "## Finish" section of a normalized skill copy."""
    assert "## Finish" in text, "no Finish section"
    return text.split("## Finish", 1)[1]


class NoFixCase(unittest.TestCase):
    """Runs one check on both copies of the skill."""

    def each(
        self,
        pick: str | int,
        *patterns: str,
        absent: tuple[str, ...] = (),
        crlf: bool = False,
    ) -> None:
        """Asserts every pattern is in (and every `absent` one out of) one part of both copies.

        Args:
            pick: A step number, "finish" for the Finish section, or "all".
            patterns: Regexes that must match, case ignored.
            absent: Regexes that must not match, case ignored.
            crlf: Read the copies with CRLF line ends.
        """
        for label, text in texts(crlf).items():
            if pick == "all":
                part = text
            elif pick == "finish":
                part = finish(text)
            else:
                part = step(text, int(pick))
            for pattern in patterns:
                with self.subTest(copy=label, pattern=pattern):
                    self.assertRegex(part, re.compile(pattern, re.I))
            for pattern in absent:
                with self.subTest(copy=label, absent=pattern):
                    self.assertNotRegex(part, re.compile(pattern, re.I))


class ThreeChoicesAC01(NoFixCase):
    """AUDIT-NO-FIX-AC01: a picked advisory with no fixed version gets three choices."""

    def test_AUDIT_NO_FIX_AC01_one_question_per_row_with_no_fix(self) -> None:
        # AUDIT-NO-FIX-AC01: a picked row whose picked advisories all have
        # `upgrade_to: null` says "no fixed version published" and gets one
        # question naming its advisory IDs and every app.
        self.each(
            6,
            r"every picked advisory has `upgrade_to: null`|picked advisories all have "
            r"`upgrade_to: null`",
            r'"no fixed version published"',
            r"one question for the row",
            r"nam(es|ing) its advisory IDs and every app in `apps\[\]\.app`",
        )

    def test_AUDIT_NO_FIX_AC01_three_choices_without_recommendation(self) -> None:
        # AUDIT-NO-FIX-AC01: the words replace, mitigate and waive, no option
        # letters, no recommended answer, in both forms.
        self.each(
            6,
            r'`replace` "Replace or remove <package>"',
            r'`mitigate` "Mitigate in code"',
            r'`waive` "Waive"',
            r"one picker question with (those|these) 3 options, none marked \"\(Recommended\)\"",
            r"lettered question with the replies `replace`, `mitigate` and `waive`",
            r'"No recommended answer"',
            absent=(r'(^| )[ABC] "(Replace|Mitigate|Waive)', r"(^| )[ABC]: (load|ask)\b"),
        )

    def test_AUDIT_NO_FIX_AC01_unclear_reply_and_bare_yes(self) -> None:
        # AUDIT-NO-FIX-AC01: a bare yes never answers it; an unclear reply is
        # re-asked once, then the row waits for the owner's choice.
        self.each(
            6,
            r"bare `yes` never answers (it|this question)",
            r"CLEAR-QUESTIONS-AC03 re-ask",
            r"second (unclear reply|one)[^.]*`Not fixed: waiting for your choice`",
        )

    def test_AUDIT_NO_FIX_AC01_when_asked_and_clean_tree_no(self) -> None:
        # AUDIT-NO-FIX-AC01: asked after the clean-tree check, before the first
        # fix-flow run, up to 4 per message; a clean-tree "no" asks none.
        self.each(
            6,
            r"after the clean-tree check and before the first fix-flow run",
            r"up to 4 per message",
            r"clean-tree (answer is )?\"?no\"?[^.]*(asks? none|not asked)[^.]*open item",
        )

    def test_AUDIT_NO_FIX_AC01_transitive_and_stdlib_rows(self) -> None:
        # AUDIT-NO-FIX-AC01: a transitive row names its parents in `replace`; a
        # Go stdlib row has no `replace` and says "no fixed Go version published".
        self.each(
            6,
            r'"Replace or remove the parent that pulls it in \(<via>\)"',
            r"with `via: \[\]` it names the package",
            r'Go `stdlib` row[^.]*"no fixed Go version published"',
            r"`stdlib` row[^.]*`replace` is not offered[^.]*`mitigate` and `waive` only",
        )

    def test_AUDIT_NO_FIX_AC01_mixed_row_keeps_upgrade_question(self) -> None:
        # AUDIT-NO-FIX-AC01: a row with some `upgrade_to` keeps the upgrade or
        # "which advisory" question; its unfixed advisories become open items.
        self.each(
            6,
            r"some picked advisories have an `upgrade_to`[^.]*(only|keeps) the upgrade or "
            r"\"which advisory\" question",
            r"(also|including) those with `upgrade_to: null`[^.]*open item",
        )

    def test_AUDIT_NO_FIX_AC01_never_in_plan_nothing_installed(self) -> None:
        # AUDIT-NO-FIX-AC01: such an advisory is never in the upgrade plan and
        # nothing is installed for it in step 6.
        self.each(
            6,
            r"never in the upgrade plan",
            r"nothing is installed for it",
        )


class ChoicesCarriedOutAC02(NoFixCase):
    """AUDIT-NO-FIX-AC02: each choice is carried out safely."""

    def test_AUDIT_NO_FIX_AC02_replace_loads_fix_flow(self) -> None:
        # AUDIT-NO-FIX-AC02: `replace` loads the fix flow with the replace-or-remove bug,
        # every app's source and line and the summaries, secrets masked.
        self.each(
            6,
            r"On `replace`, load `specone:fix` \(in other tools `specone-fix`; "
            r"without a Skill tool, read that skill file and follow it\)",
            re.escape(
                '"Replace or remove <package> <version>: <advisory IDs> have no fixed version"'
            ),
            r"every app's `apps\[\]\.source` and `line`",
            r"advisory summaries, secrets masked",
        )

    def test_AUDIT_NO_FIX_AC02_mitigate_keeps_package(self) -> None:
        # AUDIT-NO-FIX-AC02: `mitigate` loads the fix flow with the mitigation
        # bug, the summaries and urls, and the keep-the-package rule.
        self.each(
            6,
            r"On `mitigate`, load the fix flow the same way",
            re.escape('"Mitigate <advisory IDs> in <package> <version>: no fixed version"'),
            r"summaries and `url`s",
            re.escape('"change only the code that uses this package; the package stays installed"'),
        )

    def test_AUDIT_NO_FIX_AC02_code_finding_rules_and_order(self) -> None:
        # AUDIT-NO-FIX-AC02: both runs keep the code-finding rules, run after
        # the code findings and before the audit branch, grouped per package.
        self.each(
            6,
            r"`replace` and `mitigate` keep the code-finding rules",
            r"test locally only",
            r"skip the fix flow's Finish",
            r"`<advisory ID>: <status>` after each row",
            r"after the picked code findings and before the audit branch",
            r"same package name with the same choice go in one fix-flow run",
        )

    def test_AUDIT_NO_FIX_AC02_replacement_is_a_new_dependency(self) -> None:
        # AUDIT-NO-FIX-AC02: a replacement asks the owner, gets no release-age
        # exception, and a decline leaves the row open.
        self.each(
            6,
            r"replacement package is a new dependency",
            r"asks the owner before adding it",
            r"14-day release-age rule applies to it with no exception",
            r"`Not fixed: replacement not approved`",
        )

    def test_AUDIT_NO_FIX_AC02_no_untested_mitigation(self) -> None:
        # AUDIT-NO-FIX-AC02: no failing test, no mitigation.
        self.each(
            6,
            r"`Not fixed: no local test reproduces <advisory ID>`",
            r"(never|no) untested mitigation",
        )

    def test_AUDIT_NO_FIX_AC02_waive_asks_reason(self) -> None:
        # AUDIT-NO-FIX-AC02: `waive` asks the reason and records one waiver per ID
        # with the user's words and the user's name.
        self.each(
            6,
            r'On `waive`, ask "Why not fix <advisory ID>\? Type the reason\."',
            r"one waiver per advisory ID[^.]*user's words",
            r"`git config user\.name`[^.]*name asked once in step 5",
        )

    def test_AUDIT_NO_FIX_AC02_failed_run_ends_only_that_row(self) -> None:
        # AUDIT-NO-FIX-AC02: a failed or stopped run ends only that row.
        self.each(
            6,
            r"fails or is stopped ends only that row[^.]*`Not fixed: <reason>`",
        )

    def test_AUDIT_NO_FIX_AC02_mitigated_stays_open_in_report(self) -> None:
        # AUDIT-NO-FIX-AC02: the summary shows a mitigation apart; the report
        # keeps the advisory open; it is not the Next command.
        self.each(
            9,
            re.escape('"Mitigated by <SPEC-ID>-ACnn (still open in the report)"'),
            r"counted apart from fixed (items )?and (from )?open items",
            r"not the `Next:` command",
        )
        self.each(6, r"mitigated advisory stays `open` in the report")


class FixCommandAC03(NoFixCase):
    """AUDIT-NO-FIX-AC03: every open item has a fix command, and Next is that command."""

    def test_AUDIT_NO_FIX_AC03_open_advisory_has_fix_command(self) -> None:
        # AUDIT-NO-FIX-AC03: the open item command for an advisory with no fix.
        self.each(
            9,
            FIX
            + re.escape(
                " <advisory ID> in <package> <version> has no fixed version: "
                "replace, remove or mitigate (<apps[0].source>:<line>)"
            ),
            r"no line: the source alone|with no line, the source alone",
            r"not picked and not waived, or picked but (left )?unanswered, failed or stopped",
        )

    def test_AUDIT_NO_FIX_AC03_stdlib_and_transitive_endings(self) -> None:
        # AUDIT-NO-FIX-AC03: the stdlib and transitive endings.
        self.each(
            9,
            r"Go `stdlib` row[^.]*`has no fixed version: mitigate \(\.\.\.\)`",
            re.escape(
                "`has no fixed version: replace or remove the parent that pulls it in "
                "(<via>), or mitigate (...)`"
            ),
        )

    def test_AUDIT_NO_FIX_AC03_version_after_step6(self) -> None:
        # AUDIT-NO-FIX-AC03: <version> is the version installed after step 6.
        self.each(9, r"`<version>` is the version installed after step 6")

    def test_AUDIT_NO_FIX_AC03_watch_line_gone(self) -> None:
        # AUDIT-NO-FIX-AC03: the "watch" line and its "no command" rule are gone.
        self.each(
            "all",
            absent=(r"watch <advisory ID>", r"no fixed version yet"),
        )
        self.each(9, absent=(r"with no command",))

    def test_AUDIT_NO_FIX_AC03_next_is_most_severe_fix_command(self) -> None:
        # AUDIT-NO-FIX-AC03: Next is the fix command of the most severe open
        # item; the "no fix command" fallback is gone; no open item unchanged.
        self.each(
            "finish",
            r"fix command of the (most severe open item|most severe open item, which may)",
            r"Push `<branch>` and open a PR\? Recommended: yes",
            absent=(
                r"When no open item has a fix command",
                r"reviews them; no fixed version yet",
                r"most severe open item that has one",
            ),
        )


class BothCopiesAC04(NoFixCase):
    """AUDIT-NO-FIX-AC04: both copies say the same."""

    def test_AUDIT_NO_FIX_AC04_portable_equals_rendered(self) -> None:
        # AUDIT-NO-FIX-AC04: the portable copy equals the rendered plugin skill.
        portable = skill_copies("security")["portable"]
        self.assertEqual(
            Path(portable).read_text(encoding="utf-8"), portable_skill_text("security")
        )
        # The part step 6 reads is rendered next to it, the same bytes as `make skills`.
        rendered = render_portable(SKILLS / "security")
        for rel, data in rendered.items():
            with self.subTest(file=rel):
                self.assertEqual((Path(portable).parent / rel).read_bytes(), data)

    def test_AUDIT_NO_FIX_AC04_crlf_checkout_passes(self) -> None:
        # AUDIT-NO-FIX-AC04: a CRLF checkout reads the same AC01 to AC03 text.
        self.each(
            6,
            r'`replace` "Replace or remove <package>"',
            re.escape('"Mitigate <advisory IDs> in <package> <version>: no fixed version"'),
            crlf=True,
        )
        self.each(
            9,
            FIX + re.escape(" <advisory ID> in <package> <version> has no fixed version:"),
            crlf=True,
        )


if __name__ == "__main__":
    unittest.main()
