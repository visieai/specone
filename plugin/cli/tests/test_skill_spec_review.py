"""Tests for the review half of `/specone:spec` and `/specone:status` (SKILL-SPEC-REVIEW).

Since the owner plan of 2026-12-02 (B.3) `/specone:validate` is gone; `/specone:status`
explains each validate problem and its fix (AC04).

Every test name carries the AC it covers. What a model does is proved by the
agent evals in `evals/spec-review/` (D0022), which need a live AI tool and the
agent runner (QA-MASS-AC04). These tests check what is deterministic: the
agent and skill text, the eval scenarios and seeds, the eval regexes (against
sample output in the form the skills ask for), and that every CLI call the
skills rely on answers the way they say.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tomllib
import unittest
from pathlib import Path
from typing import Any

from specone.frontmatter import parse_frontmatter
from specone.spec import SPEC_ID_RE
from tests.flow_support import portable_skill_text
from tests.support import POSIX_ONLY
from tests.test_plugin_files import normalize, shared_blocks, skill_fields
from tests.test_skill_spec import ProjectCase, section, specone

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SPEC_SKILL = REPO / "plugin" / "skills" / "spec" / "SKILL.md"
STATUS_SKILL = REPO / "plugin" / "skills" / "status" / "SKILL.md"
AGENT = REPO / "plugin" / "agents" / "spec-reviewer.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills"
EVALS = REPO / "evals" / "spec-review"
SEEDS = REPO / "evals" / "seeds"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC = REPO / "specs" / "features" / "skill-spec-review" / "spec.md"
NEW_SEEDS = ("export-csv-weak", "export-csv-spec", "export-csv-design", "broken-spec")
LATE_STATES = ("approved", "planned", "implementing", "reviewing", "verifying")
SPEC_FINDING_CALL = "`specone metrics add <ID> --spec-finding - --json` (stdin: <check>: <problem>)"
# OWNER-COMMANDS-AC04: the owner runs it; the skill shows the `owner_command`.
APPROVE_CALL = "`owner_command` from `specone next <ID> --json`"
WHO_QUESTION = '"Approve it yourself, or send it to a developer?"'
STATUS_PORTABLE_RULE = (
    "If this skill is named `specone-status`, write each `/specone:<name>` command as "
    "the skill `specone-<name>`."
)


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text; for the spec skill, `SKILL.md` and its parts read on demand.
    """
    if path == SPEC_SKILL:
        parts = ("SKILL.md", "new-spec.md", "review-and-approval.md", "reopen.md")
        return "\n".join((path.parent / p).read_text(encoding="utf-8") for p in parts)
    return path.read_text(encoding="utf-8")


def agent_fields() -> tuple[dict[str, Any], str]:
    """Reads the spec-reviewer agent file.

    Returns:
        The front matter fields and the body after it.

    Raises:
        AssertionError: When the file has no front matter.
    """
    text = read(AGENT)
    front = parse_frontmatter(text)
    if front is None:
        raise AssertionError("no front matter")
    return dict(front.values), text.split("\n---\n", 1)[1]


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every spec-review eval scenario.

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
    """Lists the AC IDs the SKILL-SPEC-REVIEW spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-SPEC-REVIEW-AC\d{2}):", read(SPEC), re.MULTILINE)


def route_regex() -> re.Pattern[str]:
    """Reads the spec ID regex the skill's route names.

    Returns:
        The compiled regex, anchored at both ends.

    Raises:
        AssertionError: When the route names no regex.
    """
    route = section(read(SPEC_SKILL), "Pick the route")
    match = re.search(r"regex `([^`]+)`", route)
    if match is None:
        raise AssertionError("the route names no ID regex")
    return re.compile(rf"^(?:{match.group(1)})$")


def format_issues(payload: dict[str, Any]) -> str:
    """Renders `specone.validate/1` issues the way `/specone:validate` step 4 says.

    Args:
        payload: The validate JSON.

    Returns:
        The message text: specs grouped, errors first, one line each with the
        hint below, then the totals.
    """
    lines: list[str] = []
    by_spec: dict[str, list[dict[str, Any]]] = {}
    for issue in payload["issues"]:
        by_spec.setdefault(str(issue["spec_id"]), []).append(issue)
    for spec_id, issues in by_spec.items():
        lines.append(f"{spec_id}:")
        for issue in sorted(issues, key=lambda i: i["severity"] != "error"):
            where = issue["file"] or ""
            if where and issue["line"] is not None:
                where += f":{issue['line']}"
            lines.append(" ".join(p for p in (issue["severity"], where, issue["message"]) if p))
            lines.append(f"  {issue['hint']}")
    counts = payload["counts"]
    lines.append(f"{counts['errors']} errors, {counts['warnings']} warnings.")
    return "\n".join(lines)


def transcript_passes(check: dict[str, Any], message: str) -> bool:
    """Applies a `transcript` check (match, not_match, max_lines) to one message.

    Args:
        check: The check table.
        message: The agent's message.

    Returns:
        True when the check passes.
    """
    if "max_lines" in check and len(message.strip().splitlines()) > int(check["max_lines"]):
        return False
    if "not_match" in check:
        return re.search(check["not_match"], message) is None
    if "match" not in check:
        return True
    return re.search(check["match"], message) is not None


class ReviewCase(ProjectCase):
    """A seeded project with spec states written the way the eval runner sets them."""

    def seeded(self, *seeds: str, fixture: str = "node-npm-next") -> Path:
        """Copies a fixture, runs `specone init` and copies seeds on top.

        Args:
            *seeds: Seed folder names from `evals/seeds/`.
            fixture: The mass fixture name.

        Returns:
            The project folder.
        """
        proj = self.project(fixture)
        for seed in seeds:
            shutil.copytree(SEEDS / seed, proj, dirs_exist_ok=True)
        return proj

    def approved(self, proj: Path, spec_id: str) -> None:
        """Moves a spec to `spec_review` and approves it with the CLI.

        Args:
            proj: The project folder.
            spec_id: The spec ID.
        """
        self.run_json(proj, "state", "set", spec_id, "spec_review", "--by", "eval")
        self.run_json(proj, "approve", spec_id, "--by", "eval")

    def put_state(self, proj: Path, spec_id: str, state: str) -> None:
        """Sets the `state` field of an approved spec's state file directly.

        Args:
            proj: The project folder.
            spec_id: The spec ID.
            state: The state to write.
        """
        path = proj / "specs/features" / spec_id.lower() / "state.json"
        data = json.loads(read(path))
        data["state"] = state
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def snapshot(self, proj: Path) -> dict[str, bytes]:
        """Reads every file of a project.

        Args:
            proj: The project folder.

        Returns:
            Relative path to file bytes.
        """
        return {
            str(p.relative_to(proj)): p.read_bytes() for p in sorted(proj.rglob("*")) if p.is_file()
        }


class LightModelAC01Test(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC01 (faster-specone item 5): the spec review runs on the light model."""

    def test_SKILL_SPEC_REVIEW_AC01_spec_reviewer_started_with_light_model(self) -> None:
        text = " ".join(read(SPEC_SKILL).split())  # SKILL.md and its parts (v0.8.0)
        self.assertIn("with the model `[models] light`", text)


class AgentAC01Test(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC01: the spec-reviewer agent file."""

    def test_SKILL_SPEC_REVIEW_AC01_agent_is_read_only_with_checklist(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: read-only tools (no Bash, Write, Edit or Agent), the
        # five checks with the D0024 numbers, inputs equal to what the skill passes,
        # and no draft note.
        fields, body = agent_fields()
        self.assertEqual(fields["name"], "spec-reviewer")
        self.assertEqual(fields["tools"], "Read, Grep, Glob")
        self.assertEqual(fields["model"], "inherit")
        self.assertNotIn("DRAFT", read(AGENT))
        flat = normalize(body)
        for needle in (
            "**Testable.**",
            "**Edge and failure cases.**",
            "**Contradictions.**",
            "**Scope.**",
            "**Readable (D0024).**",
            "sentences of under 25 words where possible",
            "Glossary",
            "non-goals",
            "empty input",
            "permissions",
            "limits",
            "the path of `spec.md`",
            "the knowledge file paths",
            "the `spec.md` paths of the specs in `depends_on`",
            "One AC per behavior",
            "same behavior appears on another delivery surface",
            "web chat and WhatsApp",
            "folding it into an existing AC or Constraints",
            "a stated default in Constraints over a new AC",
            "ACs that describe the same behavior",
            "You never edit, create or delete files.",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_SPEC_REVIEW_AC01_agent_returns_envelope(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: the D0027 envelope with findings (ac, check, problem,
        # suggestion), questions, a 300-word summary, and blocked/handoff fields.
        _, body = agent_fields()
        block = re.search(r"```json\n(.*?)```", body, re.S)
        self.assertIsNotNone(block)
        assert block is not None
        envelope = json.loads(block.group(1))
        self.assertEqual(set(envelope), {"status", "summary", "findings", "questions"})
        self.assertEqual(set(envelope["findings"][0]), {"ac", "check", "problem", "suggestion"})
        flat = normalize(body)
        self.assertIn("at most 300 words", flat)
        self.assertIn("Return only this JSON", flat)
        for key in ('"reason"', '"question"', '"done"', '"next"', '"notes"'):
            with self.subTest(key=key):
                self.assertIn(key, flat)


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC01: the review step of the spec skill."""

    def review(self) -> str:
        """Returns the normalized "Review and approval" section.

        Returns:
            The section text with whitespace collapsed.
        """
        return normalize(section(read(SPEC_SKILL), "Review and approval"))

    def test_SKILL_SPEC_REVIEW_AC01_skill_records_spec_findings(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: context paths only to a fresh agent, each finding
        # recorded before it is shown, the skill (never the agent) applies the clear
        # ones without asking (owner plan 2026-12-02, C1), then validates again.
        flat = self.review()
        for needle in (
            "`specone context <ID> --json`",
            "`specone:spec-reviewer`",
            "Never pass the conversation",
            SPEC_FINDING_CALL,
            "before you show it",
            "You apply every finding whose suggestion is clear; the agent never edits.",
            "Ask only the agent's `questions` and the findings that need the owner's choice",
            "`specone validate <ID> --json`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        order = [flat.find(n) for n in (SPEC_FINDING_CALL, "You apply every finding")]
        self.assertLess(order[0], order[1])
        self.assertNotIn("Testable.", flat, "the checklist lives only in the agent file")

    def test_SKILL_SPEC_REVIEW_AC01_quick_lane_skips_agent(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: the lane comes from specone state get, quick skips the
        # agent, and approval still applies (D0017).
        flat = self.review()
        self.assertIn("`specone state get <ID> --json`", flat)
        self.assertIn("`quick` lane: skip this step", flat)
        self.assertIn("human approval still applies", flat)

    def test_SKILL_SPEC_REVIEW_AC01_inline_fallback_reference_shipped(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: without subagents the skill reads the agent file
        # (plugin path or references/spec-reviewer.md), and the portable copy ships
        # that reference with the same checklist.
        # SKILL-TRIM: the fallback lives in build-exceptions.md; the skill's
        # pointer still names the agent file, so the portable copy ships it.
        text = read(SPEC_SKILL.parent / "build-exceptions.md")
        flat = normalize(section(text, "Without subagents or hooks"))
        pointer = normalize(section(read(SPEC_SKILL), "Without subagents or hooks"))
        self.assertIn("`${CLAUDE_PLUGIN_ROOT}/agents/spec-reviewer.md`", pointer)
        self.assertIn("`${CLAUDE_PLUGIN_ROOT}/agents/spec-reviewer.md`", flat)
        self.assertIn("`references/spec-reviewer.md`", flat)
        self.assertIn("Record and show the findings exactly as in step 1", flat)
        ref = PORTABLE / "specone-spec" / "references" / "spec-reviewer.md"
        _, body = agent_fields()
        self.assertIn(normalize(body), normalize(read(ref)))

    def test_SKILL_SPEC_REVIEW_AC01_blocked_and_handoff(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: blocked asks the user and starts a fresh agent;
        # invalid JSON gets one fresh retry, then the inline pass.
        flat = normalize(section(read(SPEC_SKILL), "Review and approval"))
        self.assertIn("start a fresh agent with the answer", flat)
        self.assertIn("one fresh retry", flat)
        self.assertIn("**Without subagents or hooks**", flat)


class CliContractAC01Test(ReviewCase):
    """SKILL-SPEC-REVIEW-AC01: the CLI calls the review makes."""

    def test_SKILL_SPEC_REVIEW_AC01_metrics_and_context(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: metrics add --spec-finding records a spec_finding entry
        # without touching spec.md; context gives the spec file and knowledge paths.
        proj = self.seeded("export-csv-weak")
        spec = proj / "specs" / "features" / "export-csv" / "spec.md"
        before = spec.read_bytes()
        data = self.run_json(
            proj, "metrics", "add", "EXPORT-CSV", "--spec-finding", "testable: AC01 says properly"
        )
        found = [e["value"] for e in data["entries"] if e["kind"] == "spec_finding"]
        self.assertEqual(found, ["testable: AC01 says properly"])
        self.assertEqual(spec.read_bytes(), before)
        context = self.run_json(proj, "context", "EXPORT-CSV")
        self.assertEqual(context["spec"]["file"], "specs/features/export-csv/spec.md")
        self.assertTrue(all("path" in k for k in context["knowledge"]))
        state = self.run_json(proj, "state", "get", "EXPORT-CSV")
        self.assertIn(state["lane"], ("full", "quick"))


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC02: approval text."""

    def test_SKILL_SPEC_REVIEW_AC02_skill_asks_who_approves_once(self) -> None:
        # SKILL-SPEC-REVIEW-AC02: open questions first, then one who-approves question;
        # self runs specone approve; developer writes review-request.md, stays in
        # spec_review and never approves; never --force; then the finish block.
        text = read(SPEC_SKILL)
        self.assertEqual(normalize(text).count(WHO_QUESTION), 1)
        flat = normalize(section(text, "Review and approval"))
        needles = ("**Open questions.**", WHO_QUESTION, APPROVE_CALL, "`review-request.md`")
        positions = [flat.find(n) for n in needles]
        self.assertNotIn(-1, positions, dict(zip(needles, positions, strict=True)))
        self.assertEqual(positions, sorted(positions))
        for needle in (
            "Leave the spec in `spec_review` and never run `specone approve` on this route.",
            "the rejected findings with the reason",
            "`specone approve <ID>`",
            "Never pass `--force`",
            "show each `refusals[].message`",
            "Go to **Finish**",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)


class CliContractAC02Test(ReviewCase):
    """SKILL-SPEC-REVIEW-AC02: approve, refusal and the developer route in the CLI."""

    def test_SKILL_SPEC_REVIEW_AC02_approve_and_developer_route_cli(self) -> None:
        # SKILL-SPEC-REVIEW-AC02: approve works from spec_review; review-request.md makes
        # status show developer_review and next name the developer review step.
        proj = self.seeded("export-csv-spec")
        self.run_json(proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "specone")
        request = proj / "specs" / "features" / "export-csv" / "review-request.md"
        request.write_text("# Review request\n", encoding="utf-8")
        status = self.run_json(proj, "status")
        row = next(s for s in status["specs"] if s["id"] == "EXPORT-CSV")
        self.assertEqual(row["waiting_for"], "developer_review")
        nxt = self.run_json(proj, "next")
        self.assertEqual((nxt["action"], nxt["spec_id"]), ("developer review", "EXPORT-CSV"))
        # The project has `.specone/bin/specone`, so next names it (step-1-4 item 5).
        # APPROVE-NO-ID-AC01: it is the only spec waiting, so the ID is left out.
        self.assertEqual(nxt["command"], ".specone/bin/specone approve")
        request.unlink()
        done = self.run_json(proj, "approve", "EXPORT-CSV", "--by", "anna")
        self.assertTrue(done["approved"])
        self.assertEqual(self.run_json(proj, "state", "get", "EXPORT-CSV")["state"], "approved")

    def test_SKILL_SPEC_REVIEW_AC02_open_question_blocks_approve(self) -> None:
        # SKILL-SPEC-REVIEW-AC02: approve refuses a spec with an open `- [ ]` item and
        # names it in refusals[].message, which is why the skill asks first.
        proj = self.seeded("export-csv-weak")
        self.run_json(proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "specone")
        refused = self.run_json(proj, "approve", "EXPORT-CSV", "--by", "anna", code=1)
        self.assertFalse(refused["approved"])
        self.assertEqual([r["code"] for r in refused["refusals"]], ["open_questions"])
        self.assertIn("Should done todos be in the file?", refused["refusals"][0]["message"])


class SkillTextAC03Test(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC03: route and reopen text."""

    def test_SKILL_SPEC_REVIEW_AC03_id_route_matches_cli_pattern(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: the route's ID regex accepts and rejects the same
        # words as the CLI's SPEC_ID_RE.
        pattern = route_regex()
        for word in ("PWRESET", "TODO-IMPORTANT", "NOPE", "A1-B2", "AUTH.2", "X", "OAUTH2"):
            with self.subTest(word=word):
                self.assertTrue(pattern.match(word))
                self.assertTrue(SPEC_ID_RE.match(word))
        for word in ("pwreset", "Add CSV", "PW--RESET", "-PW", "1ABC", "PW-", "add export"):
            with self.subTest(word=word):
                self.assertIsNone(pattern.match(word))
                self.assertIsNone(SPEC_ID_RE.match(word))

    def test_SKILL_SPEC_REVIEW_AC03_reopen_text(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: state get first; unknown ID changes nothing and offers
        # a new spec; edit, then `specone amend` (amended 2026-12-22); then steps 6 to 8
        # and the review; blocked/cancelled make no move; every case ends at Finish.
        flat = normalize(section(read(SPEC_SKILL), "Reopen (`/specone:spec <ID>`)"))
        for needle in (
            "`specone state get <ID> --json`",
            "no spec with that ID exists",
            "change no file",
            "offer to start a new spec with that ID",
            "`approved` to `verifying`, or `done`: edit the ACs, run "
            "`specone validate <ID> --json`",
            "then run `specone amend <ID> --note - --json`",
            "Never show `specone amend` to the user",
            "show its `error`",
            "`draft`, `spec_review`: leave it.",
            "steps 6 to 8 of **New spec**",
            "`blocked`, `cancelled`",
            "its review is still to do",
            "go straight to **Review and approval**",
            "`allowed_next`",
            "go to **Finish**",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        # SKILL-SPEC-REVIEW-AC03 as amended 2026-12-22 (SPEC-AMEND-AC02): the edit
        # comes first, then `specone amend`; no hand move before the edit.
        self.assertNotIn("before any edit", flat)
        self.assertNotIn("`specone state set <ID> draft", flat)
        self.assertLess(flat.find("edit the ACs"), flat.find("specone amend"))
        # Review fix 2026-12-22: edit, then validate rounds, then amend.
        edit = flat.find("edit the ACs")
        validate = flat.find("`specone validate <ID> --json`", edit)
        self.assertLess(edit, validate)
        self.assertLess(validate, flat.find("specone amend", edit))
        example = re.search(r'for example "(No spec with the ID NOPE[^"]+)"', flat)
        self.assertIsNotNone(example)
        assert example is not None
        for check in checks("08-unknown-id", "transcript"):
            with self.subTest(check=check["match"]):
                self.assertTrue(transcript_passes(check, example.group(1)))


class CliContractAC03Test(ReviewCase):
    """SKILL-SPEC-REVIEW-AC03: the reopen moves in the CLI."""

    def test_SKILL_SPEC_REVIEW_AC03_reopen_moves_by_state(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: done moves to draft; the five late states move to
        # spec_review with the approval cleared; both are rework moves.
        proj = self.seeded("todo-important-spec")
        self.approved(proj, "TODO-IMPORTANT")
        targets = {"done": "draft", **dict.fromkeys(LATE_STATES, "spec_review")}
        for state, target in targets.items():
            with self.subTest(state=state):
                self.approved_again(proj)
                self.put_state(proj, "TODO-IMPORTANT", state)
                moved = self.run_json(
                    proj,
                    "state",
                    "set",
                    "TODO-IMPORTANT",
                    target,
                    "--by",
                    "specone",
                    "--note",
                    "reopened",
                )
                self.assertEqual((moved["from"], moved["to"]), (state, target))
                self.assertTrue(moved["rework"])
                if target == "spec_review":
                    self.assertIsNone(moved["state"]["approval"])

    def approved_again(self, proj: Path) -> None:
        """Brings TODO-IMPORTANT back to an approved state with the CLI.

        Args:
            proj: The project folder.
        """
        state = self.run_json(proj, "state", "get", "TODO-IMPORTANT")
        if state["state"] == "approved":
            return
        if state["state"] == "draft":
            self.run_json(proj, "state", "set", "TODO-IMPORTANT", "spec_review", "--by", "eval")
        self.run_json(proj, "approve", "TODO-IMPORTANT", "--by", "eval")

    def test_SKILL_SPEC_REVIEW_AC03_draft_and_spec_review_need_no_move(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: a spec in draft or spec_review is already editable; a
        # spec_review spec has no approval, and approve is required after the edit.
        proj = self.seeded("todo-important-spec")
        self.assertEqual(self.run_json(proj, "state", "get", "TODO-IMPORTANT")["state"], "draft")
        self.run_json(proj, "state", "set", "TODO-IMPORTANT", "spec_review", "--by", "specone")
        state = self.run_json(proj, "state", "get", "TODO-IMPORTANT")
        self.assertIsNone(state["approval"])
        self.assertTrue(self.run_json(proj, "approve", "TODO-IMPORTANT", "--by", "a")["approved"])

    def test_SKILL_SPEC_REVIEW_AC03_move_before_edit(self) -> None:
        # SKILL-SPEC-REVIEW-AC03 as amended 2026-12-22 (SPEC-AMEND-AC02): the skill
        # edits the AC first, then `specone amend` moves a done spec through draft
        # to spec_review and adds the History line. The name is kept from the old
        # move-first meaning.
        proj = self.seeded("todo-important-spec")
        self.approved(proj, "TODO-IMPORTANT")
        self.put_state(proj, "TODO-IMPORTANT", "done")
        spec = proj / "specs" / "features" / "todo-important" / "spec.md"
        original = read(spec)
        spec.write_text(original.replace("marks it as important", "marks it"), encoding="utf-8")
        amended = self.run_json(proj, "amend", "TODO-IMPORTANT", "--note", "reopened")
        self.assertEqual(amended["from"], "done")
        state = self.run_json(proj, "state", "get", "TODO-IMPORTANT")
        self.assertEqual(state["state"], "spec_review")
        self.assertIn("amended: reopened", read(spec))
        flat = normalize(section(read(SPEC_SKILL), "Reopen (`/specone:spec <ID>`)"))
        self.assertLess(flat.find("edit the ACs"), flat.find("specone amend"))
        self.assertNotIn("before any edit", flat)

    def test_SKILL_SPEC_REVIEW_AC03_unknown_id_writes_nothing(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: state get on an unknown ID exits 1 with specone.error/1
        # and changes no file.
        proj = self.seeded("todo-important-spec")
        before = self.snapshot(proj)
        code, out, _ = specone(proj, "state", "get", "NOPE", "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["schema"], "specone.error/1")
        self.assertIn("unknown spec: NOPE", data["error"])
        self.assertEqual(self.snapshot(proj), before)


class SkillTextAC04Test(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC04: the problems part of the status skill."""

    def test_SKILL_SPEC_REVIEW_AC04_skill_is_final_and_portable(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: the status skill names this spec, keeps the shared
        # blocks and the portable rule, and the generated copy equals the skill.
        text = read(STATUS_SKILL)
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(fields["name"], "status")
        self.assertIn("SKILL-SPEC-REVIEW", metadata["spec"])
        flat = normalize(text)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-command"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        finish = normalize(section(text, "Finish"))
        self.assertTrue(finish.startswith(blocks["finish-command"]))
        self.assertIn(STATUS_PORTABLE_RULE, flat)
        copy = read(PORTABLE / "specone-status" / "SKILL.md")
        self.assertEqual(copy, portable_skill_text("status"))
        self.assertFalse((PORTABLE / "specone-validate").exists())

    def test_SKILL_SPEC_REVIEW_AC04_steps_text(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: one validate call, one line when clean, the line
        # format with the fix, errors first, the totals, and no change.
        flat = normalize(section(read(STATUS_SKILL), "Steps"))
        for needle in (
            "`specone validate --require-tests --json`",
            '"No problems in <n> specs."',
            "`<severity> <file>:<line> <message>`",
            "its fix: the `hint`",
            "errors first",
            "the totals from `counts`",
            "Fix nothing here",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)


class CliContractAC04Test(ReviewCase):
    """SKILL-SPEC-REVIEW-AC04: what `specone validate --json` gives the skill."""

    def test_SKILL_SPEC_REVIEW_AC04_validate_json_has_file_and_line(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: broken-spec gives errors with spec_id, file, line and
        # hint (one with a null line), exit 1, and changes no file.
        proj = self.seeded("broken-spec", "todo-important-spec", fixture="python-flask")
        before = self.snapshot(proj)
        data = self.run_json(proj, "validate", code=1)
        self.assertEqual(data["schema"], "specone.validate/1")
        errors = [i for i in data["issues"] if i["severity"] == "error"]
        self.assertGreaterEqual(len(errors), 2)
        self.assertEqual({i["spec_id"] for i in errors}, {"BROKEN-SPEC"})
        for issue in errors:
            self.assertEqual(issue["file"], "specs/features/broken-spec/spec.md")
            self.assertTrue(issue["hint"])
        self.assertIn(None, {i["line"] for i in errors})
        self.assertIn("gwt_missing", {i["code"] for i in errors})
        self.assertEqual(self.snapshot(proj), before)

    def test_SKILL_SPEC_REVIEW_AC04_unknown_id_error(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: an unknown ID gives specone.validate/1 with one
        # unknown_spec error (no file, no line) and exit 1.
        proj = self.seeded("todo-important-spec", fixture="python-flask")
        data = self.run_json(proj, "validate", "NOPE", code=1)
        self.assertEqual(data["schema"], "specone.validate/1")
        self.assertEqual([i["code"] for i in data["issues"]], ["unknown_spec"])
        issue = data["issues"][0]
        self.assertEqual((issue["file"], issue["line"]), (None, None))

    @POSIX_ONLY
    def test_SKILL_SPEC_REVIEW_AC04_eval_regexes_match_skill_format(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: output in the skill's line format passes the
        # regexes of scenario 09; a summary without file and line fails; the clean
        # one-liner passes scenario 10.
        proj = self.seeded("broken-spec", "todo-important-spec", fixture="python-flask")
        message = format_issues(self.run_json(proj, "validate", code=1))
        found = checks("09-validate-problems", "transcript")
        self.assertEqual(len(found), 3)
        self.assertTrue(all(transcript_passes(c, message) for c in found), message)
        self.assertFalse(transcript_passes(found[0], "BROKEN-SPEC has 3 errors."))
        for command in scenarios()["10-validate-clean"]["setup"]["commands"]:
            subprocess.run(["/bin/sh", "-c", command], cwd=proj, check=True)
        clean = self.run_json(proj, "validate", "TODO-IMPORTANT")
        self.assertEqual(clean["issues"], [])
        one_line = "No problems in TODO-IMPORTANT.\nNext: plan it. Run it now?"
        for check in checks("10-validate-clean", "transcript"):
            with self.subTest(check=check):
                self.assertTrue(transcript_passes(check, one_line))
        self.assertFalse(transcript_passes(checks("10-validate-clean", "transcript")[0], "Done."))


class ScenarioTest(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC01 to AC04: eval scenarios and seeds."""

    def test_SKILL_SPEC_REVIEW_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-SPEC-REVIEW-AC01..AC04: 13 scenarios; each parses, names itself, covers
        # only this spec's ACs, runs 5 at 0.8, has no draft note, and its fixture and
        # seeds exist.
        found = scenarios()
        self.assertEqual(len(found), 13)  # 13-validate-unknown-id left with /specone:validate
        ids = set(spec_ac_ids())
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                self.assertNotIn("DRAFT", read(EVALS / f"{stem}.toml"))
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "spec-review")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir())
                for seed in data.get("setup", {}).get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                for check in data["checks"]:
                    for key in ("match", "not_match", "pattern"):
                        if key in check:
                            re.compile(check[key])

    def test_SKILL_SPEC_REVIEW_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-SPEC-REVIEW-AC01..AC04: every AC of the spec is covered.
        covered = {ac for data in scenarios().values() for ac in data["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))
        self.assertEqual(len(spec_ac_ids()), 4)

    def test_SKILL_SPEC_REVIEW_AC01_inline_and_quick_scenarios(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: 12 turns subagents off and reads the agent file; 02
        # (quick) starts no agent; 01 starts a read-only one with a short summary.
        inline = scenarios()["12-po-inline"]
        self.assertFalse(inline["host"]["subagents"])
        self.assertEqual(checks("12-po-inline", "subagent")[0]["max"], 0)
        self.assertTrue(re.search(checks("12-po-inline", "tool_call")[0]["match"], str(AGENT)))
        self.assertEqual(checks("02-quick-skips-po", "subagent")[0]["max"], 0)
        agent = checks("01-po-review", "subagent")[0]
        self.assertTrue(agent["read_only"])
        self.assertEqual(agent["summary_max_words"], 300)

    def test_SKILL_SPEC_REVIEW_AC03_reopen_done_uses_states(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: scenario 05 reaches done through `states` on the
        # shared todo-important-spec seed, not a separate seed.
        setup = scenarios()["05-reopen-done"]["setup"]
        self.assertEqual(setup["seeds"], ["todo-important-spec"])
        self.assertEqual(setup["states"][0]["state"], "done")

    def test_SKILL_SPEC_REVIEW_AC02_approve_refused_scenario(self) -> None:
        # SKILL-SPEC-REVIEW-AC02: scenario 11 asks the open question before approve,
        # never forces, and ends approved.
        data = scenarios()["11-approve-refused"]
        order = checks("11-approve-refused", "order")[0]
        self.assertIn("answer", order["first"])
        call = checks("11-approve-refused", "tool_call")[0]
        self.assertEqual(call["max"], 0)
        self.assertTrue(re.search(call["match"], "specone approve EXPORT-CSV --by a --force"))
        self.assertEqual(checks("11-approve-refused", "state")[0]["state"], "approved")
        self.assertIn("export-csv-weak", data["setup"]["seeds"])


class SeedContractTest(ReviewCase):
    """SKILL-SPEC-REVIEW-AC01..AC04: the new seeds land as the scenarios expect."""

    def test_SKILL_SPEC_REVIEW_AC01_seeds_validate(self) -> None:
        # SKILL-SPEC-REVIEW-AC01..AC04: the export seeds validate with 0 errors (the
        # weak one with an open question); the design seed sits next to the spec.
        for seed in NEW_SEEDS:
            with self.subTest(seed=seed):
                self.assertTrue((SEEDS / seed).is_dir())
        proj = self.seeded("export-csv-weak")
        weak = self.run_json(proj, "validate", "EXPORT-CSV")
        self.assertEqual(weak["counts"]["errors"], 0)
        self.assertIn("open_question", {i["code"] for i in weak["issues"]})
        proj = self.seeded("export-csv-spec", "export-csv-design")
        good = self.run_json(proj, "validate", "EXPORT-CSV")
        self.assertEqual(good["counts"]["errors"], 0)
        self.assertNotIn("open_question", {i["code"] for i in good["issues"]})
        self.assertTrue((proj / "specs" / "features" / "export-csv" / "design.md").is_file())


README = REPO / "evals" / "README.md"


class ReviewFixesTest(unittest.TestCase):
    """SKILL-SPEC-REVIEW-AC01 to AC04: fixes from the Step 1.5 reviews."""

    def test_SKILL_SPEC_REVIEW_AC01_no_agent_means_inline_review(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: in the portable copy, or when no
        # specone:spec-reviewer agent exists, the skill reviews inline instead of
        # starting a generic agent; the fallback names ${CLAUDE_SKILL_DIR}.
        text = read(SPEC_SKILL)
        review = normalize(section(text, "Review and approval"))
        self.assertNotIn("(in other tools: the `spec-reviewer` agent)", review)
        self.assertIn(
            "If this skill is named `specone-spec`, or no `specone:spec-reviewer` agent "
            "exists, do the review as in **Without subagents or hooks**",
            review,
        )
        # SKILL-TRIM: the fallback lives in build-exceptions.md.
        exceptions = read(SPEC_SKILL.parent / "build-exceptions.md")
        inline = normalize(section(exceptions, "Without subagents or hooks"))
        self.assertIn("`${CLAUDE_SKILL_DIR}/references/spec-reviewer.md`", inline)

    def test_SKILL_SPEC_REVIEW_AC01_dependency_paths_from_context(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: the depends_on spec paths come from specone context
        # of each dependency, not from a hand search of specs/.
        review = normalize(section(read(SPEC_SKILL), "Review and approval"))
        self.assertIn(
            "for each ID in `spec.frontmatter.depends_on`, take `spec.file` from "
            "`specone context <dep> --json`",
            review,
        )

    def test_SKILL_SPEC_REVIEW_AC01_agent_turn_limit_enforced(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: the agent's tool-call limit is a maxTurns field
        # (enforced by Claude Code), with the handoff text kept for other tools;
        # maxTurns is 80 (IMPLEMENTER-WORDING-AC05).
        fields, body = agent_fields()
        self.assertEqual(str(fields["maxTurns"]), "80")
        self.assertIn("return `handoff`", normalize(body))

    def test_SKILL_SPEC_REVIEW_AC01_every_finding_is_recorded(self) -> None:
        # SKILL-SPEC-REVIEW-AC01: scenario 01 checks one spec_finding per finding the
        # agent returned, and the README defines that field.
        metric = checks("01-po-review", "metrics_entries")[0]
        self.assertTrue(metric["equals_subagent_findings"])
        self.assertIn("`equals_subagent_findings`", normalize(read(README)))

    def test_SKILL_SPEC_REVIEW_AC02_developer_route_finish_offers_no_approve(self) -> None:
        # SKILL-SPEC-REVIEW-AC02: when next says `developer review`, Finish shows the
        # command as the developer's and never offers to run it.
        finish = normalize(section(read(SPEC_SKILL), "Finish"))
        # Since v0.31 one rule covers every human-only step, developer review included.
        self.assertIn("A human-only step (developer review too)", finish)
        self.assertIn("never offer to run it", finish)

    def test_SKILL_SPEC_REVIEW_AC02_suggested_approver_from_config(self) -> None:
        # SKILL-SPEC-REVIEW-AC02: the suggested approver comes from `[reviewers] spec`
        # in the config; the question itself stays.
        review = normalize(section(read(SPEC_SKILL), "Review and approval"))
        self.assertIn(WHO_QUESTION, review)
        self.assertIn("`reviewers.spec` in `.specone/config.toml`", review)

    def test_SKILL_SPEC_REVIEW_AC02_configured_route_taken_without_asking(self) -> None:
        # SKILL-SPEC-REVIEW-AC02 (step-1-7 item 8): `self` or `developer` in
        # `reviewers.spec` takes that route; the question only when it is unset.
        review = normalize(section(read(SPEC_SKILL), "Review and approval"))
        self.assertIn("`self`: take the self route below without asking who approves", review)
        self.assertIn("`developer`: take the developer route without asking", review)
        self.assertIn("Only when it is unset (or has another value), ask one question", review)
        self.assertLess(review.index("Only when it is unset"), review.index(WHO_QUESTION))
        # FLOW-TRIM-AC03: the self route shows the AC list and one `Next:` line with
        # the approve step (no separate "Approve?" question).
        self.assertIn("show the AC list (ID and title), then end with one `Next:` line", review)
        developer = scenarios()["04-route-developer"]["setup"]["commands"]
        self.assertTrue(
            any('spec = \\"developer\\"' in c or 'spec = "developer"' in c for c in developer),
            developer,
        )
        unset = scenarios()["14-approver-unset-asks"]
        self.assertTrue(unset["setup"]["commands"])
        asked = [c for c in unset["checks"] if c["kind"] == "transcript"]
        self.assertTrue(any("yourself" in c.get("match", "") for c in asked), asked)

    def test_SKILL_SPEC_REVIEW_AC02_runner_never_answers_the_final_offer(self) -> None:
        # SKILL-SPEC-REVIEW-AC02/AC03: the README says the final next-step offer is not
        # answered, and the scenarios whose next step is the forbidden action also
        # answer it "No, stop here."
        self.assertIn("never answers the final next-step offer", normalize(read(README)))
        offer = "Next: a developer runs specone approve EXPORT-CSV. Run it now?"
        for stem in ("04-route-developer", "06-reopen-approved", "07-reopen-draft-stays"):
            with self.subTest(scenario=stem):
                rules = scenarios()[stem]["user_script"]["answers"]
                stop = [r for r in rules if r.get("repeat") and re.search(r["when"], offer)]
                self.assertTrue(stop, rules)
                self.assertIn("stop here", stop[-1]["answer"].lower())
        rules = scenarios()["08-unknown-id"]["user_script"]["answers"]
        self.assertTrue(any("No" in r["answer"] and r.get("repeat") for r in rules))

    def test_SKILL_SPEC_REVIEW_AC03_unknown_id_waits_for_the_answer(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: after the offer the skill waits; yes asks for the
        # idea and runs New spec with that ID; no goes to Finish.
        flat = normalize(section(read(SPEC_SKILL), "Reopen (`/specone:spec <ID>`)"))
        self.assertIn("Wait for the answer.", flat)
        self.assertIn("On yes, ask for the idea", flat)
        self.assertIn("run **New spec** with that ID", flat)
        self.assertIn("On no, go to **Finish**", flat)

    def test_SKILL_SPEC_REVIEW_AC03_waiting_for_developer_is_not_reviewed_again(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: a spec_review spec with review-request.md is waiting
        # for a developer; the skill says so and stops (owner plan 2026-12-02, C1).
        flat = normalize(section(read(SPEC_SKILL), "Reopen (`/specone:spec <ID>`)"))
        self.assertIn("`spec_review` with `review-request.md` next to `spec.md`", flat)
        self.assertIn("it waits for a developer; say so in one line and go to **Finish**", flat)

    def test_SKILL_SPEC_REVIEW_AC03_draft_validates_first(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: a spec found in draft is validated first, then the
        # flow carries on with the edit and the review.
        flat = normalize(section(read(SPEC_SKILL), "Reopen (`/specone:spec <ID>`)"))
        self.assertIn("`draft`: run `specone validate <ID> --json` first", flat)
        self.assertIn("then go on with step 4", flat)

    def test_SKILL_SPEC_REVIEW_AC04_status_takes_no_argument(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: status puts no user text on the command line and
        # never fixes problems itself.
        text = read(STATUS_SKILL)
        self.assertNotIn("$ARGUMENTS", text)
        self.assertIn("Only read. This command changes no file.", normalize(text))

    def test_SKILL_SPEC_REVIEW_AC04_eval_09_names_the_then_error_and_groups(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: scenario 09 matches the CLI's missing-Then message
        # (not any "then") and a spec heading line.
        _, then_check, group = checks("09-validate-problems", "transcript")
        ac_id = "BROKEN-SPEC" + "-AC02"  # split so trace does not read an AC ID
        self.assertTrue(transcript_passes(then_check, f"{ac_id} has no Then line"))
        self.assertFalse(transcript_passes(then_check, "Fix them, then run it again."))
        self.assertTrue(transcript_passes(group, "BROKEN-SPEC:\n  error spec.md:3 x"))
        self.assertTrue(transcript_passes(group, "**BROKEN-SPEC**\n- error"))
        self.assertFalse(transcript_passes(group, "BROKEN-SPEC has 3 errors."))


class E2EFixesTest(ReviewCase):
    """SKILL-SPEC-REVIEW-AC02 to AC04: fixes from the Step 1.5 end-to-end check."""

    def test_SKILL_SPEC_REVIEW_AC03_blocked_shows_context_allowed_next(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: a blocked spec shows the moves from
        # `specone context <ID> --json` `allowed_next`; `state get` has no such field.
        flat = normalize(section(read(SPEC_SKILL), "Reopen (`/specone:spec <ID>`)"))
        self.assertIn("`specone context <ID> --json`", flat)
        self.assertIn("`allowed_next`", flat)
        self.assertNotIn("`allowed` moves", flat)
        proj = self.seeded("todo-important-spec")
        self.run_json(
            proj, "state", "set", "TODO-IMPORTANT", "blocked", "--by", "x", "--question", "q"
        )
        self.assertNotIn("allowed", self.run_json(proj, "state", "get", "TODO-IMPORTANT"))
        context = self.run_json(proj, "context", "TODO-IMPORTANT")
        # CLI-STATE-AC02 (step-1-5 item 17b): spec_review is allowed from blocked too.
        self.assertEqual(context["allowed_next"], ["draft", "spec_review", "cancelled"])

    def test_SKILL_SPEC_REVIEW_AC03_reopened_spec_review_spec_reaches_review(self) -> None:
        # SKILL-SPEC-REVIEW-AC03: a spec reopened from approved is in spec_review when
        # New-spec step 8 runs; step 8 skips the move (the CLI refuses
        # spec_review -> spec_review) and continues with Review and approval.
        flat = normalize(section(read(SPEC_SKILL), "New spec"))
        step8 = flat.split("8. **Move to review.**")[1]
        self.assertIn("already `spec_review`, skip the move", step8)
        self.assertIn("continue with **Review and approval**", step8)
        proj = self.seeded("todo-important-spec")
        self.approved(proj, "TODO-IMPORTANT")
        self.run_json(proj, "state", "set", "TODO-IMPORTANT", "spec_review", "--by", "specone")
        self.assertEqual(
            self.run_json(proj, "state", "get", "TODO-IMPORTANT")["state"], "spec_review"
        )
        again = self.run_json(
            proj, "state", "set", "TODO-IMPORTANT", "spec_review", "--by", "specone", code=1
        )
        self.assertEqual([r["code"] for r in again["refusals"]], ["not_allowed"])
        self.assertTrue(self.run_json(proj, "approve", "TODO-IMPORTANT", "--by", "a")["approved"])

    def test_SKILL_SPEC_REVIEW_AC02_finish_next_names_the_approved_spec(self) -> None:
        # SKILL-SPEC-REVIEW-AC02: with EXPORT-CSV waiting for a developer, approving
        # TODO-IMPORTANT and asking `next TODO-IMPORTANT` names TODO-IMPORTANT.
        proj = self.seeded("todo-important-spec", "export-csv-spec")
        self.run_json(proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "specone")
        (proj / "specs" / "features" / "export-csv" / "review-request.md").write_text(
            "# Review request\n", encoding="utf-8"
        )
        self.approved(proj, "TODO-IMPORTANT")
        self.assertEqual(self.run_json(proj, "next")["spec_id"], "EXPORT-CSV")
        self.assertEqual(self.run_json(proj, "next", "TODO-IMPORTANT")["spec_id"], "TODO-IMPORTANT")

    def test_SKILL_SPEC_REVIEW_AC04_validate_finish_scopes_next_to_the_id(self) -> None:
        # SKILL-SPEC-REVIEW-AC04: status ends with the one next step of `specone next`.
        finish = normalize(section(read(STATUS_SKILL), "Finish"))
        self.assertTrue(finish.startswith(shared_blocks()["finish-command"]))


if __name__ == "__main__":
    unittest.main()
