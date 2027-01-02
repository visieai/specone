"""Skill and eval text fixed after the Step 1.6 reviews (spec-coverage, security, ux).

Each test names the AC whose behavior the fix restores. The skill files are
plain text, so these tests read them; the CLI parts run the real CLI.
"""

from __future__ import annotations

import re
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests.flow_support import json_out, with_linked_parts, with_parts
from tests.test_plugin_files import normalize, shared_blocks
from tests.test_skill_spec import section

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
EVALS = REPO / "evals"
FIXTURES = EVALS / "mass" / "fixtures"
SPECKIT = REPO / "plugin" / "integrations" / "speckit"

# CLI-CORE-AC04 (step-1-6 item 30): free text goes on stdin with a quoted heredoc.
QUOTE_RULE = (
    "Free text in a command (the user's words, a bug report, a question, an "
    "agent's notes) never goes on the command line. Give the option the value "
    "`-` and pass the text on stdin with a quoted heredoc, inside which nothing "
    "runs (`--note`, `--question`, `--spec-finding`, `--title`, `--reason` and "
    "`--summary`; one `-` per command)"
)
HEREDOC = "- --json <<'EOF'"
QUOTED_SKILLS = ("fix", "review", "implement", "verify", "spec", "plan", "security", "init", "done")
# PLUGIN-BASE-AC06, SKILL-WORDING-AC02: a placeholder inside a quoted free-text option value.
FREE_TEXT_OPTION = re.compile(
    r'--(?:note|question|spec-finding|title|reason|summary)\s+"[^"]*?(<[^>]*>)', re.S
)
# HUMAN-ONLY-AC05: `<their reason>` is in a command the owner types, never the agent.
OWNER_TYPED = {"<their reason>"}
OTHER_TOOLS = "(in other tools: the user's request)"
SPEC_ID_RULE = "`[A-Z][A-Z0-9]*(-[A-Z][A-Z0-9]*)*(\\.\\d+)?`"


def skill(name: str) -> str:
    """Returns a plugin skill's text with whitespace collapsed."""
    return normalize(with_parts(SKILLS / name / "SKILL.md"))


def part(name: str, heading: str) -> str:
    """Returns one `##` section of a plugin skill, whitespace collapsed."""
    text = with_parts(SKILLS / name / "SKILL.md")
    return normalize(section(text, heading))


class BuildTextTest(unittest.TestCase):
    """SKILL-BUILD: the status rules, the finish and the arguments.

    The build flow lives in the `spec` skill since the owner plan of 2026-12-02 (B.2).
    """

    def test_SKILL_BUILD_AC01_verify_change_the_spec_stops_for_spec(self) -> None:
        # SKILL-BUILD-AC01: verify's "change the spec" result (`stopped`, next
        # `spec`) reopens the spec for the owner's change; never a loop.
        moved = (SKILLS / "spec" / "build-exceptions.md").read_text(encoding="utf-8")
        # SECRET-MASK (SKILL-TRIM-AC02): text moved to build-exceptions.md
        steps = part("spec", "The steps") + " " + normalize(section(moved, "Step status"))
        self.assertIn('`stopped` with `next: "spec"`', steps)
        self.assertIn("reopen it (**Reopen**, step 3)", steps)
        self.assertNotIn("then the step that sent it back, again", steps)
        self.assertIn("then continue from the new state (start table)", steps)

    def test_SKILL_BUILD_AC04_no_lane_quick_call_in_build(self) -> None:
        # SKILL-BUILD-AC04: build never runs `specone lane <ID> quick`; the
        # outgrown rows come from implement only.
        self.assertNotIn("specone lane <ID> quick", skill("spec"))

    def test_SKILL_BUILD_AC03_finish_uses_the_spec_id(self) -> None:
        # SKILL-BUILD-AC03: once the ID is known the one next step is for this
        # spec (`specone next <ID>`), and the skill still ends with the block.
        finish = part("spec", "Finish")
        self.assertIn("`specone next <ID> --json`", finish)
        self.assertIn(shared_blocks()["finish-command"], finish)

    def test_SKILL_BUILD_AC02_arguments_explained_and_id_checked(self) -> None:
        # SKILL-BUILD-AC02: other tools get the request, and the ID is checked
        # with the spec ID pattern before it goes into a command.
        when = part("spec", "Pick the route")
        self.assertIn(OTHER_TOOLS, when)
        self.assertIn(SPEC_ID_RULE, when)

    def test_SKILL_BUILD_AC01_evals_prove_review_and_verify_ran(self) -> None:
        # SKILL-BUILD-AC01: the build evals see the review (findings for both
        # lenses, review.sarif) and a matched verify run, in order.
        for stem, spec in (
            ("01-full-lane", "EXPORT-CSV"),
            ("02-quick-lane", "TODO-IMPORTANT"),
            ("11-subagents-off", "TODO-IMPORTANT"),
        ):
            data = tomllib.loads((EVALS / "build" / f"{stem}.toml").read_text(encoding="utf-8"))
            checks = data["checks"]
            with self.subTest(stem):
                runs = [c for c in checks if c["kind"] == "runs" and c.get("phase") == "verify"]
                self.assertEqual(len(runs), 1)
                self.assertTrue(runs[0]["ok"])
                matches = [c["match"] for c in checks if c["kind"] == "tool_call"]
                for lens in ("spec-compliance", "security"):
                    sample = (
                        f".specone/bin/specone findings add {spec} --lens {lens} --input f --json"
                    )
                    self.assertTrue(any(re.search(m, sample) for m in matches), lens)
                files = [c["path"] for c in checks if c["kind"] == "file_exists"]
                self.assertIn(f"specs/features/{spec.lower()}/review.sarif", files)
                done = f".specone/bin/specone state set {spec} done --by specone --json"
                firsts = [
                    c["first"]["match"]
                    for c in checks
                    if c["kind"] == "order" and re.search(c["then"]["match"], done)
                ]
                for sample in (
                    f".specone/bin/specone findings add {spec} --lens security --input f --json",
                    f".specone/bin/specone testrun {spec} --phase verify --json",
                ):
                    self.assertTrue(any(re.search(m, sample) for m in firsts), sample)


class StepTextTest(unittest.TestCase):
    """The internal steps: verify, implement, review, done."""

    def test_SKILL_VERIFY_AC02_change_the_spec_returns_stopped(self) -> None:
        # SKILL-VERIFY-AC02: "change the spec" / "change the AC" return
        # `stopped` with next `spec`, which build turns into a stop.
        finish = part("verify", "Finish")
        self.assertIn('`stopped` with `spec` after "change the spec" or "change the AC"', finish)

    def test_SKILL_VERIFY_AC01_test_command_fix_writes_only_the_command(self) -> None:
        # SKILL-VERIFY-AC01 (CLI-STACK-AC07): the named fix sets the test command
        # only; it does not rewrite and confirm stack.md.
        steps = normalize(section(with_parts(SKILLS / "verify" / "SKILL.md"), "No test command"))
        self.assertIn('`specone stack detect --app <app> --test-command "<cmd>" --json`', steps)
        self.assertNotIn("--write --confirmed", steps)

    def test_SKILL_IMPLEMENT_AC06_matched_green_only_moves(self) -> None:
        # SKILL-IMPLEMENT-AC06 (SKILL-BUILD start table): a quick-lane spec in
        # `implementing` with a matched green `last_run` only makes its move.
        steps = part("implement", "Steps")
        self.assertIn("matched `green` run", steps)
        self.assertIn("only make the move of step 9", steps)

    def test_SKILL_IMPLEMENT_AC06_only_a_green_of_this_round_moves(self) -> None:
        # SKILL-IMPLEMENT-AC06 (CLI-WORKFLOW-AC05): a green run from before the last
        # move into `implementing` proves nothing there; the CLI refuses the move,
        # so a spec that review or verify sent back goes to Fix mode.
        steps = part("implement", "Steps")
        rule = steps[steps.index("matched `green` run") : steps.index("2. **Branch.**")]
        self.assertIn("`move_index`", rule)
        self.assertIn("`history`", rule)
        self.assertIn("`specone state get <ID> --json`", rule)
        self.assertRegex(rule, r"(?i)older green.*\*\*Fix mode\*\*.*open findings")

    def test_SKILL_REVIEW_AC01_nothing_to_review_records_zero(self) -> None:
        # SKILL-REVIEW-AC01: with no diff, zero findings are recorded per lens.
        steps = part("review", "Steps")
        self.assertIn('say "nothing to review", record `[]` for each lens', steps)
        self.assertNotIn('record nothing, say "nothing to review"', steps)

    def test_SKILL_REVIEW_AC01_reviewers_get_the_review_context(self) -> None:
        # SKILL-REVIEW-AC01 (CLI-CONTEXT-AC08, faster-specone item 4): the
        # reviewers get the smaller review bundle, not every knowledge file.
        # SECRET-MASK (SKILL-TRIM-AC02): the full-lane lens start moved to findings.md.
        steps = part("review", "Steps") + " " + part("review", "Full-lane lenses")
        self.assertIn("`specone context <ID> --role review --json`", steps)
        self.assertNotIn("the `knowledge[].path` list from `specone context <ID> --json`", steps)

    def test_SKILL_REVIEW_AC01_quick_lane_one_reviewer_both_lenses(self) -> None:
        # SKILL-REVIEW-AC01 (faster-specone item 1): in the quick lane one fresh
        # read-only reviewer checks both lenses, with findings per lens; the
        # second pass stays for blockers and majors; verify stays separate.
        steps = part("review", "Steps")
        self.assertIn(
            "Quick lane: start one fresh read-only `specone:reviewer-spec-compliance` "
            "agent for both lenses",
            steps,
        )
        self.assertIn("`${CLAUDE_PLUGIN_ROOT}/agents/reviewer-security.md`", steps)
        self.assertIn('`{"spec-compliance": [...], "security": [...]}`', steps)
        self.assertIn("In both lanes, also inline, only its blocker and major findings", steps)
        agent = normalize(
            (REPO / "plugin" / "agents" / "reviewer-spec-compliance.md").read_text("utf-8")
        )
        self.assertIn("## Both lenses (quick lane)", agent)
        self.assertIn("follow its checklist and rules for the security lens", agent)

    def test_SKILL_DONE_AC03_no_stack_md_is_changed_null(self) -> None:
        # SKILL-DONE-AC03: the CLI sends `"changed": null` without stack.md.
        self.assertIn("no `stack.md` yet (`changed` is null)", part("done", "Steps"))
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        root = tmp / "proj"
        import shutil

        shutil.copytree(
            FIXTURES / "node-npm-next", root, ignore=shutil.ignore_patterns("expected.json")
        )
        code, payload = json_out(["init", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        stack = root / ".specone" / "knowledge" / "apps" / "proj" / "stack.md"
        if stack.exists():
            stack.unlink()
        code, payload = json_out(["stack", "detect", "--app", "proj", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assertIn("changed", payload["apps"][0])
        self.assertIsNone(payload["apps"][0]["changed"])


class FixTextTest(unittest.TestCase):
    """SKILL-FIX: one ending, the request, a new spec."""

    def test_SKILL_FIX_AC04_build_finish_skipped(self) -> None:
        # SKILL-FIX-AC04: the build runs inside fix; fix's Finish is the one end.
        self.assertIn("but skip its Finish; fix's Finish is the last message", skill("fix"))

    def test_SKILL_FIX_AC02_new_spec_template_ac_replaced(self) -> None:
        # SKILL-FIX-AC02: a spec `specone new` just made gets the fix AC as AC01
        # in place of the template, plus a Requirements line and Purpose.
        steps = part("fix", "Steps")
        self.assertIn("write the fix AC as `<ID>-AC01` in place of the template AC", steps)
        self.assertIn("Requirements line", steps)

    def test_SKILL_FIX_AC01_arguments_explained(self) -> None:
        # SKILL-FIX-AC01: other tools do not fill $ARGUMENTS.
        self.assertIn(OTHER_TOOLS, part("fix", "When to use"))


class SecureTextTest(unittest.TestCase):
    """SKILL-SECURE: scope without apps, the audit counts, questions early and batched."""

    def test_SKILL_SECURE_AC02_scope_without_app_is_scanned(self) -> None:
        # SKILL-SECURE-AC02: no app folder inside the scope still scans it.
        steps = part("security", "Steps")
        self.assertIn("When no app folder is inside the scope, scan the scope folder itself", steps)
        self.assertIn(OTHER_TOOLS, steps)

    def test_SKILL_SECURE_AC03_checked_count_and_warnings_shown(self) -> None:
        # SKILL-SECURE-AC03: `checked` and `warnings` are shown; zero checked is said.
        steps = part("security", "Steps")
        self.assertIn("`checked`", steps)
        self.assertIn("`warnings`", steps)
        self.assertIn('"No dependency manifest was checked."', steps)

    def test_SKILL_SECURE_AC05_questions_early_and_batched(self) -> None:
        # SKILL-SECURE-AC05: the missing test command is asked with the pick,
        # upgrade approvals are batched, and "no" to the stash question is defined.
        text = with_linked_parts(SKILLS / "security" / "SKILL.md")
        steps = normalize(section(text, "Steps"))
        self.assertIn("in the same message as the step 5 question", steps)
        self.assertIn("up to 4 per message", steps)
        # SECURE-VIA-SPEC-AC01: no fix starts while the tree is not clean.
        self.assertIn("start no fix while it is not clean", steps)


class QuotingTest(unittest.TestCase):
    """D0019 / security review: free text never runs as shell code."""

    def test_PLUGIN_BASE_AC06_free_text_single_quoted(self) -> None:
        # PLUGIN-BASE-AC06 (skill text) and CLI-CORE-AC04: every skill that puts the
        # user's words into a command sends them on stdin with a quoted heredoc.
        for name in QUOTED_SKILLS:
            with self.subTest(name):
                self.assertIn(normalize(QUOTE_RULE), skill(name))
                self.assertIn(HEREDOC, skill(name))
                self.assertNotIn("goes in single quotes", skill(name))

    def test_PLUGIN_BASE_AC06_no_free_text_placeholder_inline(self) -> None:
        # PLUGIN-BASE-AC06 and CLI-CORE-AC04 (recheck round 3): no skill or agent
        # example puts free text (an agent's notes, a name) inline in double quotes;
        # SKILL-WORDING-AC02 tightened this: no placeholder at all in an agent-run command.
        # SKILL-WORDING-AC02: no other placeholder may sit inside a quoted option value.
        plugin = Path(__file__).resolve().parents[2]
        files = [*plugin.glob("skills/*/SKILL.md"), *plugin.glob("agents/*.md")]
        self.assertTrue(files)
        for path in files:
            for match in FREE_TEXT_OPTION.finditer(path.read_text(encoding="utf-8")):
                with self.subTest(file=path.name, placeholder=match.group(1)):
                    self.assertIn(match.group(1), OWNER_TYPED)

    def test_HOST_SPECKIT_AC02_paths_quoted(self) -> None:
        # HOST-SPECKIT-AC02: repo paths are single-quoted.
        verify = normalize((SPECKIT / "commands" / "verify.md").read_text(encoding="utf-8"))
        self.assertIn("`.specone/bin/specone adopt '<FEATURE_DIR>' --json`", verify)


class HostTextTest(unittest.TestCase):
    """Host integrations: the check's ending and the Spec Kit install."""

    def test_HOST_SUPERPOWERS_AC03_not_proven_names_the_fix(self) -> None:
        # HOST-SUPERPOWERS-AC03 (owner plan 2026-12-02, B.3): `/specone:status`
        # names an untested plan task by its AC ID and task, and fixes nothing.
        steps = part("status", "Steps")
        self.assertIn("is an untested plan task: name its AC ID and its task", steps)
        self.assertIn("Fix nothing here", steps)
        self.assertIn(shared_blocks()["finish-command"], part("status", "Finish"))

    def test_HOST_SPECKIT_AC03_readme_says_submodule_needed(self) -> None:
        # HOST-SPECKIT-AC03: the extension needs specone at `tools/specone`.
        readme = normalize((SPECKIT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("The extension needs specone as the submodule `tools/specone`", readme)


if __name__ == "__main__":
    unittest.main()
