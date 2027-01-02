"""Skill and doc text tests for OWNER-INPUT (AC01, AC02, AC04, AC05, AC07).

The owner always knows what to type next: copied skills show owner commands
as `! <cli_command>`, every waiting reply ends with what to type, multi-item
security triage is one visible plan with one scoped yes, and no skill offers
to run an owner-only command. Each check reads the plugin skill and its
portable copy, with whitespace collapsed, so line breaks never decide a match.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"

COPIED = ("spec", "fix", "security", "status", "init")
ASKING = ("spec", "fix", "security", "init", "implement", "plan", "review", "verify", "done")
# BANG-SPACE-AC01 amends OWNER-INPUT-AC01: the line says no space goes before the `!`.
AC01_LINE = (
    "Copy only the command starting with `!` in the local Codex CLI or another tool "
    "with shell mode. Put no space before the `!`. In a terminal, drop the `!`."
)
OLD_HINT_LINE = (
    "Copy only the command starting with `!` in the local Codex CLI or another tool "
    "with shell mode. In a terminal, drop the `!`."
)
# BANG-SPACE-AC01: the files that hold the hint line, plugin and portable copy.
HINT_FILES = (("spec", "questions.md"), ("status", "SKILL.md"))


def norm(text: str) -> str:
    """Collapses every run of whitespace into one space."""
    return " ".join(text.split())


def folders(skill: str) -> dict[str, Path]:
    """The plugin skill folder and its portable copy."""
    return {f"plugin/{skill}": SKILLS / skill, f"portable/{skill}": PORTABLE / f"specone-{skill}"}


def rules(folder: Path) -> Path:
    """The one question-rules file a skill folder reads (QUESTIONS-ONCE-AC01).

    The plugin keeps it in `spec/`, the portable copies in `specone-spec/`.
    """
    return folder.parent / ("spec" if folder.parent == SKILLS else "specone-spec") / "questions.md"


def folder_text(folder: Path) -> str:
    """Every Markdown file of a skill folder (SKILL.md first, then its parts), normalized.

    QUESTIONS-ONCE-AC01: a folder that names the shared `questions.md` gets its
    text too, as when each skill held its own copy.
    """
    files = [folder / "SKILL.md", *sorted(p for p in folder.glob("*.md") if p.name != "SKILL.md")]
    text = "\n".join(p.read_text("utf-8") for p in files if p.is_file())
    if "questions.md" in text and not (folder / "questions.md").is_file():
        text += "\n" + rules(folder).read_text("utf-8")
    return norm(text)


def file_text(folder: Path, name: str) -> str:
    return norm((folder / name).read_text("utf-8"))


def section(text: str, heading: str) -> str:
    """The body of a `## heading` section of raw Markdown, normalized."""
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return norm(match.group(1)) if match else ""


def blocks(text: str) -> list[str]:
    """Top-level Markdown blocks, normalized.

    A block is a heading, a paragraph, or a list item starting at column 0 with
    its indented lines (nested items and paragraphs).
    """
    out: list[list[str]] = []
    blank = True
    for line in text.splitlines():
        if not line.strip():
            blank = True
            continue
        starts = re.match(r"(#+ |\d+\. |[-*] )", line) is not None
        if not out or starts or (blank and not line[0].isspace()):
            out.append([])
        out[-1].append(line)
        blank = False
    return [norm("\n".join(b)) for b in out]


def step5(folder: Path) -> str:
    """Step 5 of the security skill, normalized."""
    text = norm((folder / "SKILL.md").read_text("utf-8"))
    match = re.search(r"5\. \*\*One list, user picks\.\*\*(.*?)6\. \*\*Fix\*\*", text)
    assert match, folder
    return match.group(1)


class Base(unittest.TestCase):
    def has(self, text: str, *patterns: str) -> None:
        for pattern in patterns:
            self.assertRegex(text, re.compile(pattern, re.I | re.S), pattern)


class CopiedOwnerCommandAC01(Base):
    def test_OWNER_INPUT_AC01_each_copied_skill_shows_bang_and_the_line(self) -> None:
        # OWNER-INPUT-AC01: each copied skill shows `! ` + `cli_command` and the line above Next.
        for skill in COPIED:
            copy = PORTABLE / f"specone-{skill}"
            with self.subTest(skill=skill):
                text = folder_text(copy)
                self.assertIn(AC01_LINE, text)
                self.has(text, r"`! ` followed by (the exact |its |that )?`cli_command`")
                self.has(text, r"right above the `Next:` line")

    def test_OWNER_INPUT_AC01_claude_code_keeps_owner_command(self) -> None:
        # OWNER-INPUT-AC01: the plugin (Claude Code) still shows `owner_command`.
        for skill in COPIED:
            for name, folder in folders(skill).items():
                with self.subTest(copy=name):
                    self.assertIn("`owner_command`", folder_text(folder))

    def test_OWNER_INPUT_AC01_rule_applies_only_to_copied_skills(self) -> None:
        # OWNER-INPUT-AC01: the `!` form is for a skill named `specone-*`, never the plugin.
        for skill in ASKING:
            for name, folder in folders(skill).items():
                with self.subTest(copy=name):
                    owner = section(rules(folder).read_text("utf-8"), "Owner steps")
                    self.has(owner, r"named `specone-<name>`.{0,80}`! ` followed by")
                    self.has(owner, r"Claude Code plugin.{0,40}`owner_command`")

    def test_OWNER_INPUT_AC01_fix_step5_old_terminal_text_is_gone(self) -> None:
        # OWNER-INPUT-AC01: fix step 5's "show instead its cli_command ... in a terminal"
        # text becomes the `!` rule.
        for name, folder in folders("fix").items():
            with self.subTest(copy=name):
                text = file_text(folder, "SKILL.md")
                self.assertNotIn("show instead its `cli_command`, `specone approve <ID>`", text)
                self.has(
                    text, r"named `specone-fix`, show instead `! ` followed by its `cli_command`"
                )

    def test_OWNER_INPUT_AC01_spec_approval_and_review_waive_use_bang(self) -> None:
        # OWNER-INPUT-AC01: the approve step and the waive line in copied skills.
        for name, folder in folders("spec").items():
            with self.subTest(copy=name):
                text = file_text(folder, "review-and-approval.md")
                self.has(text, r"named `specone-spec`, show `! ` followed by its `cli_command`")
        for name, folder in folders("review").items():
            with self.subTest(copy=name):
                text = file_text(folder, "findings.md")
                self.has(text, r"named `specone-review`, show instead `! ` followed by")
                self.has(text, r"only once the owner chooses to waive")
                self.has(text, r"never with `<` or `>`")

    def test_OWNER_INPUT_AC01_tell_section_points_copies_to_bang(self) -> None:
        # OWNER-INPUT-AC01: the Next rule names the `!` form for copied skills.
        for skill in COPIED:
            for name, folder in folders(skill).items():
                with self.subTest(copy=name):
                    tell = section(
                        (folder / "SKILL.md").read_text("utf-8"), "Tell the human the next step"
                    )
                    self.has(tell, r"copied `specone-\*` skill.{0,40}`! `")


class LastLineAC02(Base):
    def test_OWNER_INPUT_AC02_shared_rule_in_every_asking_skill(self) -> None:
        # OWNER-INPUT-AC02: the shared rule, in each asking skill and its copy.
        for skill in ASKING:
            for name, folder in folders(skill).items():
                with self.subTest(copy=name):
                    rule = section(rules(folder).read_text("utf-8"), "The last line")
                    self.has(
                        rule,
                        r"ends with `` Next: `<text>` ``",
                        r"exactly what the owner types",
                        r"recommended answer \(such as `yes` or `F1 F3`\)",
                        r"single unfinished field at the end "
                        r"\(`F2: ` or `(/specone:fix|specone-fix) `\)",
                        r"never a `<placeholder>`",
                        r"what to append before submitting",
                        r"unfilled template never confirms a choice",
                        r"picker \(the picker is the input\)",
                        r"only for this skill's own running agents",
                        r"instructions.{0,120}above",
                    )

    def test_OWNER_INPUT_AC02_tell_sections_point_to_the_rule(self) -> None:
        # OWNER-INPUT-AC02: **Tell the human the next step** names the rule.
        for skill in ("spec", "fix", "security", "init"):
            for name, folder in folders(skill).items():
                with self.subTest(copy=name):
                    tell = section(
                        (folder / "SKILL.md").read_text("utf-8"), "Tell the human the next step"
                    )
                    self.has(tell, r"waits for the owner's answer.{0,80}\*\*The last line\*\*")

    def test_OWNER_INPUT_AC02_every_recommended_question_reaches_the_rule(self) -> None:
        # OWNER-INPUT-AC02: in every skill file and its copy, each block that asks a
        # question ending with `Recommended:` holds a `Next:` example or a pointer to the
        # shared rule (questions.md, which has "The last line"; one file per tree,
        # QUESTIONS-ONCE-AC01).
        for skill in ASKING:
            for name, folder in folders(skill).items():
                self.assertIn("## The last line", rules(folder).read_text("utf-8"))
                for path in sorted(folder.glob("*.md")):
                    if path.name == "questions.md":
                        continue
                    for block in blocks(path.read_text("utf-8")):
                        if "Recommended:" not in block:
                            continue
                        with self.subTest(file=f"{name}/{path.name}", block=block[:70]):
                            self.assertRegex(block, r"Next:|questions\.md|The last line")

    def test_OWNER_INPUT_AC02_security_plan_and_partial_forms(self) -> None:
        # OWNER-INPUT-AC02: the security plan ends with Next: `yes`; partial forms named.
        for name, folder in folders("security").items():
            with self.subTest(copy=name):
                text = file_text(folder, "triage.md")
                self.assertIn("Next: `yes`", text)
                self.assertIn("`yes, but fix F2`", text)
                self.assertIn("`F2: fix`", text)

    def test_OWNER_INPUT_AC02_status_names_the_last_line(self) -> None:
        # OWNER-INPUT-AC02: status (no questions.md) carries the rule inline.
        for name, folder in folders("status").items():
            with self.subTest(copy=name):
                tell = section(
                    (folder / "SKILL.md").read_text("utf-8"), "Tell the human the next step"
                )
                self.has(tell, r"exactly what the owner types", r"never a `<placeholder>`")


class TriagePlanAC04(Base):
    def triage(self) -> dict[str, str]:
        return {
            name: file_text(folder, "triage.md") for name, folder in folders("security").items()
        }

    def test_OWNER_INPUT_AC04_step5_points_to_one_plan(self) -> None:
        # OWNER-INPUT-AC04: step 5 sends several eligible items to the plan, keeps
        # zero and one item as before, and drops the per-item reason batch.
        for name, folder in folders("security").items():
            with self.subTest(copy=name):
                five = step5(folder)
                self.has(five, r"2 or more eligible items.{0,200}\[triage\.md\]\(triage\.md\)")
                self.has(five, r"one eligible item.{0,80}\"Which should I fix\?\"")
                self.assertNotIn("for each item not picked", five)
                self.assertNotIn("in one batch (at most 4 per message)", five)

    def test_OWNER_INPUT_AC04_plan_rows_question_and_next(self) -> None:
        # OWNER-INPUT-AC04: one numbered text plan, each eligible ID once, one question.
        for name, text in self.triage().items():
            with self.subTest(copy=name):
                self.has(
                    text,
                    r"stored waivers.{0,60}outside the scan scope",
                    r"one numbered plan",
                    r"each eligible ID (is on )?exactly once",
                    r"shown severity",
                    r"\*\*Fix\*\*, with how",
                    r"\*\*Later\*\*.{0,40}stays open",
                    r"report-only waiver.{0,200}reason.{0,200}effect",
                    r"names every advisory ID",
                    r"exactly the recommended set of step 5",
                    r"prerequisites",
                    r"\"Go ahead with this plan\?\"",
                    r"text, also when the AskUserQuestion tool is present",
                    r"zero or one eligible item keeps step 5",
                )

    def test_OWNER_INPUT_AC04_only_the_latest_complete_plan(self) -> None:
        # OWNER-INPUT-AC04: stale, partial or unseen plans are never acted on.
        for name, text in self.triage().items():
            with self.subTest(copy=name):
                self.has(
                    text,
                    r"latest complete plan.{0,80}same scan.{0,40}same IDs.{0,40}same item details",
                    r"compare the IDs on its rows with the eligible set",
                    r"omitted.{0,20}repeated ID.{0,60}cut off.{0,80}question"
                    r".{0,80}changed.{0,60}new scan",
                    r"fresh complete plan",
                    r"never act on an item the owner did not see",
                    r"disjoint batches",
                    r"only to that batch's IDs",
                )

    def test_OWNER_INPUT_AC04_reading_the_reply(self) -> None:
        # OWNER-INPUT-AC04: yes, yes-but, row changes alone, no and unclear replies.
        for name, text in self.triage().items():
            with self.subTest(copy=name):
                self.has(
                    text,
                    r"`yes`.{0,80}accepts the plan as shown",
                    r"`yes, but fix F2`.{0,80}changes the named rows.{0,40}accepts the rest",
                    r"without a yes \(`F2: fix`\).{0,60}change only those rows"
                    r".{0,120}revised complete plan",
                    r"act on nothing yet",
                    r"`no`: run nothing",
                    r"CLEAR-QUESTIONS-AC03",
                    r"never guess an ID",
                )

    def test_OWNER_INPUT_AC04_waivers_from_the_plan(self) -> None:
        # OWNER-INPUT-AC04: Later is no waiver, labels and justification, verbatim
        # reasons, report only, high risk needs an explicit ID and reason.
        for name, text in self.triage().items():
            with self.subTest(copy=name):
                self.has(
                    text,
                    r"Later creates no waiver",
                    r"\"Accepted risk\" or \"Not used or not reachable\"",
                    r"short justification",
                    r"word for word",
                    r"only waivers in a confirmed plan go into this run's report",
                    r"never stores a waiver",
                    r"step 9 shows the owner's separate command.{0,40}30 days",
                    r"always recommend Fix for critical, high and unknown",
                    r"critical, high or unknown item is waived only when the owner names its ID "
                    r"and a waiver reason",
                    r"`yes, but F2: accepted risk`",
                    r"plain `yes`, leaving it out or a failed fix never waives it",
                )

    def test_OWNER_INPUT_AC04_dirty_tree_and_separate_questions(self) -> None:
        # OWNER-INPUT-AC04: clean-tree recheck and what a yes never approves.
        for name, folder in folders("security").items():
            with self.subTest(copy=name):
                # SECURITY-SKILL-SPLIT-AC02: the fix step's details are in `fix.md`.
                skill = file_text(folder, "SKILL.md")
                if (folder / "fix.md").is_file():
                    skill += " " + file_text(folder, "fix.md")
                self.has(
                    skill,
                    r"run `git status --porcelain` again",
                    r"never take a reply as proof the tree is clean",
                    r"plan is stale.{0,80}fresh complete plan",
                )
                text = file_text(folder, "triage.md")
                self.has(
                    text,
                    r"never approves installing a package, a major or transitive upgrade, "
                    r"a no-fix choice.{0,60}an owner command or a push",
                    r"own typed reason on `waive`",
                )
                upgrades = file_text(folder, "upgrades.md")
                self.assertIn(
                    'On `waive`, ask "Why not fix <advisory ID>? Type the reason."', upgrades
                )

    def test_OWNER_INPUT_AC04_report_sends_only_confirmed_waivers(self) -> None:
        # OWNER-INPUT-AC04: step 8 sends confirmed waivers; Later items get none.
        for name, folder in folders("security").items():
            with self.subTest(copy=name):
                skill = file_text(folder, "SKILL.md")
                self.has(
                    skill,
                    r"Send every waiver confirmed in this run",
                    r"A Later item gets no waiver",
                )


class NeverRunAC05(Base):
    def test_OWNER_INPUT_AC05_show_again_never_offer_and_reread(self) -> None:
        # OWNER-INPUT-AC05: fix, spec, security and status (both copies) never offer to
        # run an owner-only command, show the Next line again and re-read the target.
        for skill in ("fix", "spec", "security", "status"):
            for name, folder in folders(skill).items():
                with self.subTest(copy=name):
                    owner = section(rules(folder).read_text("utf-8"), "Owner steps")
                    self.has(
                        owner,
                        r"anything other than its result.{0,120}run it for me",
                        r"show the `Next:` line again.{0,80}line about `!` "
                        r"when the command starts with `!`",
                        r"never offer, agree or ask to run `specone approve`, "
                        r"`specone findings waive` or `specone audit waive`",
                        r"re-read the target",
                        r"same ID and revision",
                        r"pasted command, a claim of success or `done` alone is not enough",
                        r"fresh next step.{0,60}not the old command",
                    )
                    self.assertIn(
                        "**Owner steps**",
                        folder_text(folder).replace(
                            section(rules(folder).read_text("utf-8"), "Owner steps"), ""
                        ),
                    )


class DocsAC07(Base):
    def test_OWNER_INPUT_AC07_install_owner_steps_column(self) -> None:
        # OWNER-INPUT-AC07, amended by DOCS-SITE-TIDY-AC11: the "Owner steps" column is a
        # per-tool list under "Owner steps and the guard hook", with the same words.
        text = (REPO / "docs" / "install.md").read_text("utf-8")
        header = next(line for line in text.splitlines() if line.startswith("| Tool | `--tools`"))
        self.assertNotIn("Owner steps", header)
        owner = text.split("### Owner steps and the guard hook", 1)[1].split("\n### ", 1)[0]
        items = norm(" ".join(re.findall(r"(?m)^- .*(?:\n[ \t]+\S.*)*", owner)))
        self.has(
            items,
            r"Claude Code.{0,40}slash command or `!`, suggested; guarded",
            r"Codex.{0,80}paste the code span starting with `!`",
            r"Copilot.{0,80}paste the code span starting with `!`",
            r"run the command in a terminal without `!`",
            r"not guarded",
        )
        flat = norm(text)
        self.has(
            flat,
            r"installed.{0,80}active",
            r"/hooks",
            r"trust.{0,80}again.{0,80}change",
            r"linked worktree",
            r"not.{0,40}every file edit",
        )

    def test_OWNER_INPUT_AC07_troubleshooting_section(self) -> None:
        # OWNER-INPUT-AC07: "My approve command went to the chat".
        text = (REPO / "docs" / "troubleshooting.md").read_text("utf-8")
        body = section(text, "My approve command went to the chat")
        self.assertTrue(body)
        self.has(body, r"start the line with `!`", r"terminal", r"because|why")

    def test_OWNER_INPUT_AC07_contributing_live_check(self) -> None:
        # OWNER-INPUT-AC07: the owner's live Codex check in the release steps.
        flat = norm((REPO / "CONTRIBUTING.md").read_text("utf-8"))
        self.has(
            flat,
            r"`\$specone-fix` to approval.{0,120}code span once.{0,40}approves",
            r"\"approve it for me\" is refused",
            r"disposable project.{0,120}trusted hook blocks.{0,80}agent.{0,80}`!` command succeeds",
        )

    def test_OWNER_INPUT_AC05_agents_md_keeps_owner_steps_human(self) -> None:
        # OWNER-INPUT-AC05 (amended): the AGENTS.md init writes says the same.
        flat = norm((REPO / "plugin/cli/src/specone/templates/AGENTS.md").read_text("utf-8"))
        self.has(
            flat,
            r"only a human approves",
            r"never run `specone approve`, `specone findings waive`, `specone audit waive`"
            r" or `specone owner` for the owner",
            r"even after a chat confirmation",
            r"never approve a pull request with `gh`",
        )


class BangSpace(Base):
    def test_BANG_SPACE_AC01_every_hint_copy_says_no_space_before_bang(self) -> None:
        # BANG-SPACE-AC01: each file with the hint line holds the new line, none the old one.
        for skill, name in HINT_FILES:
            for label, folder in folders(skill).items():
                with self.subTest(copy=f"{label}/{name}"):
                    text = file_text(folder, name)
                    self.assertIn(AC01_LINE, text)
                    self.assertNotIn(OLD_HINT_LINE, text)

    def test_BANG_SPACE_AC02_troubleshooting_names_the_leading_space(self) -> None:
        # BANG-SPACE-AC02: `!` must be the very first character, no space, or it goes to chat.
        text = (REPO / "docs" / "troubleshooting.md").read_text("utf-8")
        body = section(text, "My approve command went to the chat")
        self.has(
            body,
            r"Claude Code.{0,40}local Codex CLI.{0,20}Copilot CLI",
            r"`!` must be the (very )?first character",
            r"no space before",
            r"(goes|go|sent) to the chat",
        )


if __name__ == "__main__":
    unittest.main()
