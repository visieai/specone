"""Tests for SECURITY-CLARITY: a security result anyone can read and act on.

Every test name carries the AC it covers. The change is skill wording only
(`plugin/skills/security/SKILL.md` steps 4, 5, 6 and 9, and its portable copy
`specone-security`), so these tests read both copies with whitespace joined
and match the meaning of each rule, case ignored, never the layout.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests.flow_support import portable_skill_text
from tests.test_skill_wording import copies as skill_copies


def norm(text: str) -> str:
    """Joins all whitespace into single spaces."""
    return " ".join(text.split())


def texts() -> dict[str, str]:
    """Both copies of the security skill, whitespace joined."""
    return {
        label: norm(Path(path).read_text(encoding="utf-8"))
        for label, path in skill_copies("security").items()
    }


def step(text: str, title: str) -> str:
    """The bold step whose title starts with `title`, matched by its words, not its number."""
    match = re.search(rf"\d+\. \*\*{re.escape(title)}(.*?)(?= \d+\. \*\*|## |\Z)", text)
    assert match is not None, f"no step {title!r}"
    return match.group(1)


def advisory_bullet(text: str) -> str:
    """The "Dependency advisory" bullet of step 6, up to the next bold bullet or step."""
    match = re.search(r"\*\*Dependency advisory:\*\*(.*?)(?= - \*\*| \d+\. \*\*|\Z)", text)
    assert match is not None, "no Dependency advisory bullet"
    return match.group(1)


class ClarityCase(unittest.TestCase):
    """Runs one check on both copies of the skill."""

    def each(self, pick: str, *patterns: str, absent: tuple[str, ...] = ()) -> None:
        """Asserts every pattern is in (and every `absent` one out of) one part of both copies.

        Args:
            pick: A step title (its first words), "advisory" for the Dependency advisory bullet,
                or "all" for the whole skill.
            patterns: Regexes that must match, case ignored.
            absent: Regexes that must not match, case ignored.
        """
        for label, text in texts().items():
            if pick == "all":
                part = text
            elif pick == "advisory":
                part = advisory_bullet(text)
            else:
                part = step(text, pick)
            for pattern in patterns:
                with self.subTest(copy=label, pattern=pattern):
                    self.assertRegex(part, re.compile(pattern, re.I))
            for pattern in absent:
                with self.subTest(copy=label, absent=pattern):
                    self.assertNotRegex(part, re.compile(pattern, re.I))


class SummaryFirstAC01(ClarityCase):
    """SECURITY-CLARITY-AC01: a summary line comes first."""

    def test_SECURITY_CLARITY_AC01_step4_only_collects(self) -> None:
        # SECURITY-CLARITY-AC01: step 4 shows no advisory line; every advisory is
        # first shown in the step 5 list, after the summary line.
        self.each(
            "Dependencies.",
            r"shows? no advisory (line|yet)",
            r"first shown in the step 5 list",
            absent=(r"\bShow each item of `advisories\[\]`",),
        )

    def test_SECURITY_CLARITY_AC01_summary_line_counts_by_shown_severity(self) -> None:
        # SECURITY-CLARITY-AC01: the first line of the list counts both kinds by
        # shown severity, in the spec's form.
        self.each(
            "One list, user picks.",
            r"first line of the list",
            re.escape(
                '"3 code issues (1 critical, 2 high) and 4 vulnerable packages (2 high, 2 medium)."'
            ),
        )

    def test_SECURITY_CLARITY_AC01_package_count_is_packages_rows(self) -> None:
        # SECURITY-CLARITY-AC01: one count per `packages[]` row (package version),
        # at the highest shown severity of its advisories; zero counts left out.
        self.each(
            "One list, user picks.",
            r"vulnerable[- ]package count is the number of `packages\[\]` rows",
            r"one per package version",
            r"highest shown severity of its advisories",
            r"critical, high, unknown, medium, low",
            r"count 0 is left out of the brackets",
        )

    def test_SECURITY_CLARITY_AC01_none_and_nothing_found(self) -> None:
        # SECURITY-CLARITY-AC01: none of one kind; nothing found asks no question.
        self.each(
            "One list, user picks.",
            r'"no code issues"',
            re.escape('"no vulnerable packages (<checked> dependencies checked)"'),
            re.escape(
                '"No code issues and no vulnerable packages found '
                '(<checked> dependencies checked)."'
            ),
            r"nothing (is )?found[^.]*asks? no \"Which should I fix\?\" question",
        )

    def test_SECURITY_CLARITY_AC01_nothing_checked(self) -> None:
        # SECURITY-CLARITY-AC01: `checked` 0 never reads as safe.
        self.each(
            "One list, user picks.",
            re.escape('"No code issues found. No dependency manifest was checked."'),
            r"with code issues, \"No dependency manifest was checked\.\" "
            r"replaces the package count",
        )

    def test_SECURITY_CLARITY_AC01_not_checked_and_warnings_suffix(self) -> None:
        # SECURITY-CLARITY-AC01: unchecked dependencies and warnings end the line
        # and are listed, also when nothing was found.
        self.each(
            "One list, user picks.",
            r"`not_checkable\[\]` or `warnings` is not empty",
            re.escape('"; <k> dependencies not checked, <w> warnings (listed below)"'),
            r"also when nothing (was|is) found",
        )

    def test_SECURITY_CLARITY_AC01_check_could_not_run(self) -> None:
        # SECURITY-CLARITY-AC01: any exit 1 of `specone audit` gives the error-path
        # summary line, never "no vulnerable packages", no pick question, step 9.
        self.each(
            "Dependencies.",
            r"exits? 1 for any reason",
            r"offline",
            r"`\[audit\] public_registries`",
            r"`GOPRIVATE`",
            r"unexpected OSV answer",
            re.escape(
                '"<n> code issues (<counts>); '
                "the dependency check could not run: <the CLI's error>\""
            ),
            re.escape('"No code issues; the dependency check could not run: <the CLI\'s error>"'),
            r"never says \"no vulnerable packages\"",
            r"asks? no \"Which should I fix\?\" question",
            r"fix(es)? nothing",
            r"go(es)? to step 9",
        )


class SeverityWordsAC02(ClarityCase):
    """SECURITY-CLARITY-AC02: standard severity words in what the user sees."""

    def test_SECURITY_CLARITY_AC02_code_levels_map_to_standard_words(self) -> None:
        # SECURITY-CLARITY-AC02: blocker critical, major high, minor medium, nit low,
        # by the one mapping step 5 states (amended by SEVERITY-ONE).
        self.each(
            "One list, user picks.",
            r"critical = blocker \(SARIF error\), high and unknown = major \(error\), "
            r"medium = minor \(warning\), low = nit \(note\)",
            r"code finding shows its stored level by that mapping",
        )

    def test_SECURITY_CLARITY_AC02_advisory_keeps_own_level(self) -> None:
        # SECURITY-CLARITY-AC02: an advisory shows its own `severity.level`; a missing
        # or `unknown` one shows "unknown", next to high; no specone level beside it.
        self.each(
            "One list, user picks.",
            r"advisory shows its own `severity\.level`",
            r"missing or `unknown` level shows as \"unknown\"",
            r"next to high",
            r"specone's level is not shown next to the word on item, summary or open-item lines",
            r"ordered critical, high, unknown, medium, low",
        )

    def test_SECURITY_CLARITY_AC02_recommended_set_and_picker_label(self) -> None:
        # SECURITY-CLARITY-AC02: the recommended set and the renamed picker set.
        self.each(
            "One list, user picks.",
            r"recommended set is every critical, high and unknown item"
            r"[^.]*every advisory with an `upgrade_to`",
            r"\"Only critical, high and unknown\"",
            absent=(r"Only blockers and majors", r"all blockers and majors"),
        )

    def test_SECURITY_CLARITY_AC02_open_items_use_shown_severity(self) -> None:
        # SECURITY-CLARITY-AC02: the step 9 open-item list uses the shown words.
        self.each("Summary.", r"shown severity", r"critical, high, unknown, medium, low")

    def test_SECURITY_CLARITY_AC02_report_and_status_keep_specone_levels(self) -> None:
        # SECURITY-CLARITY-AC02: the SARIF input, SARIF levels and status or review
        # levels stay as they are: only what this skill shows changes.
        self.each(
            "One list, user picks.",
            r"report[^.]*keeps? the stored levels? (blocker, major, minor(,)? (and )?nit)",
            # The portable copy names the skill `specone-status` (INSTALL-ANY-TOOL-AC06).
            r"`(/specone:|specone-)status`[^.]*code review[^.]*specone's levels"
            r"|code review[^.]*`(/specone:|specone-)status`[^.]*specone's levels",
        )


class WhyAndFixAC03(ClarityCase):
    """SECURITY-CLARITY-AC03: each item says why it matters and what the fix does."""

    def test_SECURITY_CLARITY_AC03_first_line_kept(self) -> None:
        # SECURITY-CLARITY-AC03: the first line stays, secrets masked, `(via <names>)`.
        self.each(
            "One list, user picks.",
            re.escape("`<F-number or advisory ID> <severity> <file>:<line> <summary>`"),
            r"secrets masked",
            re.escape("`(via <names>)`"),
        )

    def test_SECURITY_CLARITY_AC03_why_and_fix_lines(self) -> None:
        # SECURITY-CLARITY-AC03: one "Why it matters" and one "Fix" line, words only
        # from the finding or advisory summary, never a secret value.
        self.each(
            "One list, user picks.",
            re.escape('"Why it matters: <plain words>"'),
            re.escape('"Fix: <what the fix changes>"'),
            r"only from the finding and the advisory summary",
            r"never a new claim",
            r"never quote a secret value",
            re.escape('"Why it matters: see <url>"'),
            r"advisory's `url`",
        )

    def test_SECURITY_CLARITY_AC03_fix_line_per_case(self) -> None:
        # SECURITY-CLARITY-AC03: the fix line for direct, multi-advisory,
        # transitive and unfixed rows.
        self.each(
            "One list, user picks.",
            re.escape('"Upgrade <package> to <upgrade_to>"'),
            r"\"\(major\)\" when `upgrade_major` is `true`",
            r"`packages\[\]\.upgrade_to`",
            re.escape('"No single version fixes all; each advisory\'s own fix is asked in step 6"'),
            re.escape(
                '"Upgrade a parent (<via>) or pin <package> to <upgrade_to> with an override"'
            ),
            re.escape('"Pin <package> to <upgrade_to> with an override"'),
            r"`via: \[\]`",
            re.escape('"No fixed version published"'),
        )

    def test_SECURITY_CLARITY_AC03_null_fix_line_wins(self) -> None:
        # SECURITY-CLARITY-AC03: an unfixed row says "No fixed version published",
        # also when transitive, so no row reads "pin <package> to null".
        self.each(
            "One list, user picks.",
            r"any row with `upgrade_to: null`[^;]*transitive or not[^;]*"
            r"\"No fixed version published\"",
        )

    def test_SECURITY_CLARITY_AC03_other_items_shown_as_today(self) -> None:
        # SECURITY-CLARITY-AC03: unchecked dependencies, warnings and the
        # project-wide note keep their form.
        self.each(
            "One list, user picks.",
            r"`not_checkable\[\]` items, `warnings` and the project-wide note"
            r"[^.]*as (before|today)",
        )
        self.each("Dependencies.", r"\"The dependency check is project-wide\.\"", r"`reason`")


class UpgradePlanAC04(ClarityCase):
    """SECURITY-CLARITY-AC04: one plan for non-major upgrades; each major alone."""

    def test_SECURITY_CLARITY_AC04_plan_table(self) -> None:
        # SECURITY-CLARITY-AC04: one table, a row per `packages[]` row per app.
        self.each(
            "advisory",
            r"one (upgrade )?plan",
            r"table with app, package, from, to and advisory IDs",
            r"one row per `packages\[\]` row \(package version\) per app",
            r"`apps\[\]\.app`",
        )

    def test_SECURITY_CLARITY_AC04_plan_holds_every_non_major(self) -> None:
        # SECURITY-CLARITY-AC04: every picked upgrade whose `upgrade_major` is not
        # `true`, the package's `upgrade_to` for several advisories, unknown like high.
        self.each(
            "advisory",
            r"every picked (direct )?upgrade whose `upgrade_major` is not `true`",
            r"`packages\[\]\.upgrade_to`",
            r"unknown[- ]severity upgrade is in (it|the plan) like a high one",
        )

    def test_SECURITY_CLARITY_AC04_release_age_said_once(self) -> None:
        # SECURITY-CLARITY-AC04: the 14-day exception is said once for the plan.
        self.each(
            "advisory",
            r"says? once[^.]*may skip the 14-day release-age rule only because they fix "
            r"the listed advisories",
        )

    def test_SECURITY_CLARITY_AC04_one_question_replies_and_picker(self) -> None:
        # SECURITY-CLARITY-AC04: one question, its replies and the picker options.
        self.each(
            "advisory",
            r"one question",
            r"`yes` \(recommended\), `no` and `yes except <package> \.\.\.`",
            r"\"Install all \(Recommended\)\", \"Skip some\"[^\"]*\"None\"",
            r"\"Skip some\" \(followed by one text question listing the packages\)",
        )

    def test_SECURITY_CLARITY_AC04_exceptions_and_no(self) -> None:
        # SECURITY-CLARITY-AC04: unknown names re-asked, all excepted is `no`; a
        # skipped row stays an open item with its fix command.
        self.each(
            "advisory",
            r"not in the plan gets the CLEAR-QUESTIONS-AC03 re-ask",
            r"excepting every row counts as `no`",
            r"nothing is installed[^.]*open item with its fix command",
        )

    def test_SECURITY_CLARITY_AC04_installs_in_order_and_failures(self) -> None:
        # SECURITY-CLARITY-AC04: one by one in table order; a failure is shown,
        # the rest still run, and its advisory stays open.
        self.each(
            "advisory",
            r"one by one in table order",
            r"(its|the) error is shown and the remaining rows still run",
            r"\"Not fixed: install failed\"",
        )

    def test_SECURITY_CLARITY_AC04_transitive_and_major_outside_plan(self) -> None:
        # SECURITY-CLARITY-AC04: transitive rows keep their own question; each
        # major comes after the plan and every transitive question, alone.
        self.each(
            "advisory",
            r"transitive row keeps its own question[^.]*not in the plan",
            r"after the plan and after (all other upgrade questions|every transitive question)",
            r"its own message",
            r"no recommended answer",
        )

    def test_SECURITY_CLARITY_AC04_edge_cases(self) -> None:
        # SECURITY-CLARITY-AC04: only majors, one row, no fixed version, no single
        # package version.
        self.each(
            "advisory",
            r"only major upgrades there is no plan question",
            r"one non-major upgrade the plan has one row",
            r"`upgrade_to: null` is not in the plan",
            r"`packages\[\]\.upgrade_to` is null is not in the plan[^.]*asked after the plan",
        )

    def test_SECURITY_CLARITY_AC04_values_and_commands_from_cli(self) -> None:
        # SECURITY-CLARITY-AC04: values only from the CLI; install commands change only by
        # the script flag (AUDIT-SAFE-INSTALL-AC04);
        # the portable copy equals the rendered plugin skill.
        self.each(
            "advisory",
            r"never a version you picked",
            r"`npm install --ignore-scripts <pkg>@<v>`",  # AUDIT-SAFE-INSTALL-AC04 amendment
            r"`go get <module>@<upgrade_to>`",
        )
        copies = skill_copies("security")
        self.assertEqual(
            Path(copies["portable"]).read_text(encoding="utf-8"), portable_skill_text("security")
        )


if __name__ == "__main__":
    unittest.main()
