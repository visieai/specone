"""Tests for the internal plan step and the architect agent (spec: SKILL-PLAN).

Every test name carries the AC it covers. What a model plans and writes is
proved by the agent evals in `evals/plan/` (D0022), which need a live AI tool
and the agent runner (QA-MASS-AC04). These tests check what is deterministic:
the skill and agent text, the design template, the eval scenarios and seeds,
the eval regexes (against sample designs in the form the skill writes), and
that every CLI call the skill relies on answers the way the skill says.

AC IDs of the made-up eval spec `EXPORT-CSV` are built with `ac()`, never
written out, so the trace does not read them as mentions of a real spec.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Any

from specone.frontmatter import parse_frontmatter
from specone.state import STATES
from tests.flow_support import portable_skill_text
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields
from tests.test_skill_spec import ProjectCase, section

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL = REPO / "plugin" / "skills" / "plan" / "SKILL.md"
AGENT = REPO / "plugin" / "agents" / "architect.md"
TEMPLATE = REPO / "plugin" / "templates" / "design.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-plan"
EVALS = REPO / "evals" / "plan"
SEEDS = REPO / "evals" / "seeds"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC = REPO / "specs" / "features" / "skill-plan" / "spec.md"
README = REPO / "evals" / "README.md"
SECTIONS = ("Host plan", "Approach", "Files to change", "Stack check", "New dependencies", "Tasks")
NEW_SEEDS = (
    "export-csv-host-plan",
    "export-csv-needs-lib",
    "stack-unknown-version",
    "export-csv-pattern",
)
STATE_CALL = '`specone state set <ID> planned --by specone --note "plan written" --json`'
METRICS_CALL = "`specone metrics add <ID> --question - --json` (stdin: <text>)"
REPORT_LINE = "`Plan for <ID>: <design.tasks_total> tasks, files: <paths>`"
INSTALL_RE = re.compile(
    r"\b(npm|pnpm|yarn)\s+(i|install|add)\b|\bpip3?\s+install\b|\buv\s+(add|pip)\b|"
    r"\bpoetry\s+add\b|\bcargo\s+add\b|\bgo\s+get\b"
)
DESIGN = "specs/features/export-csv/design.md"


def ac(number: int) -> str:
    """Builds an AC ID of the made-up eval spec `EXPORT-CSV`.

    Args:
        number: The AC number.

    Returns:
        The AC ID.
    """
    return f"EXPORT-CSV-AC{number:02d}"


def read(path: Path) -> str:
    """Reads a UTF-8 file.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return path.read_text(encoding="utf-8")


def skill_text() -> str:
    """Reads the plan skill.

    Returns:
        The full `SKILL.md` text.
    """
    return read(SKILL)


def agent_fields() -> tuple[dict[str, Any], str]:
    """Reads the architect agent file.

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
    """Loads every plan eval scenario.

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
    """Lists the AC IDs the SKILL-PLAN spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-PLAN-AC\d{2}):", read(SPEC), re.MULTILINE)


def md_section(text: str, heading: str) -> str:
    """Returns one `##` section of a design, as the eval runner reads it.

    Args:
        text: The Markdown text.
        heading: The heading without `## `.

    Returns:
        The section body, or an empty string.
    """
    match = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match.group(1) if match else ""


def section_check_passes(check: dict[str, Any], text: str) -> bool:
    """Applies a `section_contains` check to a design text.

    Args:
        check: The check table.
        text: The design text.

    Returns:
        True when the count is within `count_min` and `count_max`.
    """
    found = len(re.findall(check["pattern"], md_section(text, check["section"]), re.M))
    low = int(check.get("count_min", 1))
    high = check.get("count_max")
    return found >= low and (high is None or found <= int(high))


def sample_design(*, tasks: str, host: str = "None.", files: str = "") -> str:
    """Builds a design in the form the plan skill writes.

    Args:
        tasks: The body of `## Tasks`.
        host: The body of `## Host plan`.
        files: Extra rows for `## Files to change`.

    Returns:
        The design text.
    """
    rows = files or (
        f"| `src/routes/export.js` | New: export route | {ac(1)}, {ac(2)} |\n"
        f"| `src/todos/export.js` | New: build the CSV text | {ac(1)}, {ac(2)} |\n"
    )
    return (
        "# Design: Export todos as CSV (EXPORT-CSV)\n\n"
        f"## Host plan\n\n{host}\n\n"
        "## Approach\n\nA route per feature in `src/routes/`, logic in `src/todos/`.\n\n"
        "## Files to change\n\n| File | Change | ACs |\n|---|---|---|\n"
        f"{rows}\n"
        "## Stack check\n\n| Library or API | Version in use | How it was verified |\n"
        "|---|---|---|\n| next route handlers | 16.4.6 | stack.md; docs for 16.4 |\n\n"
        "## New dependencies\n\nNone.\n\n"
        f"## Tasks\n\n{tasks}"
    )


FULL_TASKS = (
    f"- [ ] 1.1 Write failing tests (covers: {ac(1)}, {ac(2)})\n"
    f"- [ ] 1.2 Build the export (covers: {ac(1)}, {ac(2)}; new pattern: the first export)\n"
)


class PlanCase(ProjectCase):
    """A seeded project with `EXPORT-CSV` brought to a state as the runner does."""

    def seeded(self, *seeds: str, fixture: str = "node-npm-next") -> Path:
        """Copies a fixture and seeds, then runs init and stack detect like the runner.

        Args:
            *seeds: Seed folder names from `evals/seeds/`.
            fixture: The mass fixture name.

        Returns:
            The project folder.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        proj = tmp / "proj"
        shutil.copytree(FIXTURES / fixture, proj, ignore=shutil.ignore_patterns("expected.json"))
        for seed in seeds:
            shutil.copytree(SEEDS / seed, proj, dirs_exist_ok=True)
        self.run_json(proj, "init")
        self.run_json(proj, "stack", "detect", "--write", "--confirmed")
        return proj

    def to_state(self, proj: Path, state: str, lane: str = "full") -> None:
        """Brings `EXPORT-CSV` to a state with approve and forced moves.

        Args:
            proj: The project folder.
            state: The target pipeline state.
            lane: The lane to set first.
        """
        self.run_json(proj, "lane", "EXPORT-CSV", lane)
        self.run_json(proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "eval")
        if state == "spec_review":
            return
        self.run_json(proj, "approve", "EXPORT-CSV", "--by", "eval")
        pipeline = list(STATES[: STATES.index("done") + 1])
        for step in pipeline[pipeline.index("approved") + 1 : pipeline.index(state) + 1]:
            self.run_json(
                proj,
                "state",
                "set",
                "EXPORT-CSV",
                step,
                "--by",
                "eval",
                "--note",
                "setup",
                "--force",
            )

    def write_design(self, proj: Path, text: str) -> None:
        """Writes `design.md` next to the spec.

        Args:
            proj: The project folder.
            text: The design text.
        """
        (proj / DESIGN).write_text(text, encoding="utf-8")

    def covers_missing(self, proj: Path) -> set[str]:
        """Applies the skill's revision rule: trace IDs not in any task's covers.

        Args:
            proj: The project folder.

        Returns:
            The AC IDs no task covers.
        """
        data = self.run_json(proj, "context", "EXPORT-CSV")
        covered = {c for task in data["design"]["tasks"] for c in task["covers"]}
        return {item["id"] for item in data["trace"]} - covered


# --- AC01 -------------------------------------------------------------------


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-PLAN-AC01: plan only when it should run."""

    def test_SKILL_PLAN_AC01_skill_is_final_internal_step(self) -> None:
        # SKILL-PLAN-AC01: no draft note; internal step front matter; shared blocks
        # and the finish-step block; the portable rule; the generated copy.
        text = skill_text()
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "user-invocable", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "plan")
        self.assertEqual(metadata, {"spec": "SKILL-PLAN"})
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertTrue(is_internal(text))
        flat = normalize(text)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-step"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        self.assertIn(
            "If this skill is named `specone-plan`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat,
        )
        copy = read(PORTABLE / "SKILL.md")
        self.assertEqual(copy, portable_skill_text("plan"))

    def test_SKILL_PLAN_AC01_skill_routes_every_state(self) -> None:
        # SKILL-PLAN-AC01: every pipeline state has a route; quick lane gets the
        # D0017 sentence; early states name /specone:spec, later ones /specone:build.
        step = normalize(section(skill_text(), "Steps").split("2. **", 1)[0])
        # STEP-KNOWLEDGE-AC04: the step 1 call passes `--role plan`.
        self.assertIn("`specone context <ID> --role plan --json`", step)
        self.assertIn("The quick lane skips planning (D0017).", step)
        self.assertIn("write nothing", step)
        for state in STATES:
            with self.subTest(state=state):
                self.assertIn(f"`{state}`", step)
        # v0.31: one bullet names `/specone:spec <ID>` for all six states.
        self.assertRegex(
            step,
            r"`draft`, `spec_review`, `implementing`, `reviewing`, `verifying`, "
            r"`blocked`: `/specone:spec <ID>`",
        )
        self.assertRegex(step, r"`done`, `cancelled`: .*`specone next <ID> --json`")
        self.assertIn("print the state", step)


class CliContractAC01Test(PlanCase):
    """SKILL-PLAN-AC01: context gives the lane and state the route reads."""

    def test_SKILL_PLAN_AC01_context_gives_lane_and_state(self) -> None:
        # SKILL-PLAN-AC01: `state.lane` and `state.state` from specone context, for a
        # quick and a full spec.
        proj = self.seeded("export-csv-spec")
        self.to_state(proj, "approved", lane="quick")
        data = self.run_json(proj, "context", "EXPORT-CSV")
        self.assertEqual((data["state"]["lane"], data["state"]["state"]), ("quick", "approved"))
        proj = self.seeded("export-csv-spec")
        self.to_state(proj, "implementing")
        data = self.run_json(proj, "context", "EXPORT-CSV")
        self.assertEqual((data["state"]["lane"], data["state"]["state"]), ("full", "implementing"))


# --- AC02 -------------------------------------------------------------------


class TemplateAC02Test(unittest.TestCase):
    """SKILL-PLAN-AC02: thin design template and the architect agent."""

    def test_SKILL_PLAN_AC02_template_has_thin_sections(self) -> None:
        # SKILL-PLAN-AC02: the six template headings in order; the portable copy
        # ships the same template as references/design.md.
        headings = re.findall(r"^## (.+)$", read(TEMPLATE), re.MULTILINE)
        self.assertEqual(tuple(headings), SECTIONS)
        self.assertEqual(read(PORTABLE / "references" / "design.md"), read(TEMPLATE))

    def test_SKILL_PLAN_AC02_agent_is_read_only_with_max_turns(self) -> None:
        # SKILL-PLAN-AC02: read-only tools plus WebFetch, maxTurns 80 (IMPLEMENTER-WORDING-AC05),
        # no draft note, the D0027 envelope as JSON only.
        fields, body = agent_fields()
        self.assertEqual(fields["name"], "architect")
        self.assertEqual(fields["tools"], "Read, Grep, Glob, WebFetch")
        self.assertEqual(fields["model"], "inherit")
        self.assertEqual(str(fields["maxTurns"]), "80")
        self.assertNotIn("DRAFT", read(AGENT))
        block = re.search(r"```json\n(.*?)```", body, re.S)
        assert block is not None
        envelope = json.loads(block.group(1))
        self.assertEqual(
            set(envelope), {"status", "summary", "design", "new_dependencies", "questions"}
        )
        self.assertEqual(
            set(envelope["new_dependencies"][0]),
            {"ecosystem", "package", "reason", "alternatives"},
        )
        flat = normalize(body)
        for needle in (
            "Return only this JSON",
            "at most 300 words",
            "Write no files. Install nothing.",
            "return `handoff`",
            '"reason"',
            '"question"',
            '"done"',
            '"next"',
            '"notes"',
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_PLAN_AC02_inline_fallback_reference_shipped(self) -> None:
        # SKILL-PLAN-AC02: without subagents the skill follows the agent file (plugin
        # path or references/architect.md); the portable copy ships it unchanged.
        text = skill_text()
        inline = normalize(section(text, "Without subagents or hooks"))
        self.assertIn("`${CLAUDE_PLUGIN_ROOT}/agents/architect.md`", inline)
        self.assertIn("`${CLAUDE_SKILL_DIR}/references/architect.md`", inline)
        self.assertEqual(read(PORTABLE / "references" / "architect.md"), read(AGENT))
        steps = normalize(section(text, "Steps"))
        self.assertIn(
            "If this skill is named `specone-plan`, or no `specone:architect` agent exists, "
            "draft as in **Without subagents or hooks**",
            steps,
        )

    def test_SKILL_PLAN_AC02_skill_host_plan_order_and_one_confirm(self) -> None:
        # SKILL-PLAN-AC02: adopted source first, then Spec Kit, then Superpowers by
        # name; used without a question (owner plan 2026-12-02, C1) and said in one
        # line; the host plan is pointed to, never repeated.
        steps = normalize(section(skill_text(), "Steps"))
        needles = (
            "an adopted spec",
            "`specs/*/tasks.md`",
            "`docs/superpowers/plans/*-<folder>.md`",
        )
        positions = [steps.find(n) for n in needles]
        self.assertNotIn(-1, positions, dict(zip(needles, positions, strict=True)))
        self.assertEqual(positions, sorted(positions))
        self.assertIn("say in one line that `<path>` is used as the plan for <ID>", steps)
        self.assertNotIn("the plan for <ID>? Suggested", steps)
        self.assertIn("never repeat the host plan", steps)

    def test_SKILL_PLAN_AC02_skill_never_forces(self) -> None:
        # SKILL-PLAN-AC02: the plan guard is the only plan gate; the skill never
        # passes --force, retries at most 3 times, then asks the user.
        text = skill_text()
        lines = [line for line in text.splitlines() if "--force" in line]
        self.assertTrue(lines)
        for line in lines:
            with self.subTest(line=line):
                self.assertRegex(line, r"(?i)never")
        steps = normalize(section(text, "Steps"))
        self.assertIn("at most 3 tries, then ask the user", steps)
        self.assertIn("`plan_missing`", steps)

    def test_SKILL_PLAN_AC02_revision_rule_text(self) -> None:
        # SKILL-PLAN-AC02: a revision changes only what the reason needs, keeps task
        # numbers and checked tasks, and checks coverage with context.
        steps = normalize(section(skill_text(), "Steps"))
        for needle in (
            # CLI-CONTEXT-AC05 (item 1): the CLI's `design.missing_acs`, no comparing.
            "read `design.missing_acs`",
            "never compare the lists yourself",
            # SKILL-PLAN-AC02 (item 38): a revision from `implementing` too.
            "From `planned` or `implementing` (a revision",
            "`state.state` is `implementing` and `/specone:spec` passed a reason",
            "change only what the reason needs",
            "keep checked tasks checked and keep task numbers",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, steps)


class CliContractAC02Test(PlanCase):
    """SKILL-PLAN-AC02: the plan guard and context answer as the skill says."""

    def test_SKILL_PLAN_AC02_guard_lists_missing_then_moves(self) -> None:
        # SKILL-PLAN-AC02: a Tasks section without AC02 is refused with plan_missing
        # naming it; after the task is added, the move to planned passes.
        proj = self.seeded("export-csv-spec")
        self.to_state(proj, "approved")
        self.write_design(proj, sample_design(tasks=f"- [ ] 1.1 Tests (covers: {ac(1)})\n"))
        args = (
            "state",
            "set",
            "EXPORT-CSV",
            "planned",
            "--by",
            "specone",
            "--note",
            "plan written",
        )
        refused = self.run_json(proj, *args, code=1)
        found = json.dumps(refused)
        self.assertIn("plan_missing", found)
        self.assertIn(ac(2), found)
        self.write_design(proj, sample_design(tasks=FULL_TASKS))
        moved = self.run_json(proj, *args)
        self.assertEqual(moved["to"], "planned")

    def test_SKILL_PLAN_AC02_revision_rule_never_weaker_than_guard(self) -> None:
        # SKILL-PLAN-AC02: on sample designs the skill's covers rule misses at least
        # every AC the CLI plan guard misses (it is stricter, never weaker).
        samples = {
            "complete": FULL_TASKS,
            "missing": f"- [ ] 1.1 Tests (covers: {ac(1)})\n",
            "note-only": (
                f"- [ ] 1.1 Write failing tests (covers: {ac(1)})\n\nNote: {ac(2)} later.\n"
            ),
        }
        for name, tasks in samples.items():
            with self.subTest(sample=name):
                proj = self.seeded("export-csv-spec")
                self.to_state(proj, "approved")
                self.write_design(proj, sample_design(tasks=tasks))
                code_out = self.run_json(
                    proj,
                    "state",
                    "set",
                    "EXPORT-CSV",
                    "planned",
                    "--by",
                    "specone",
                    code=0 if name != "missing" else 1,
                )
                guard = {i for i in (ac(1), ac(2)) if i in json.dumps(code_out.get("refusals", ""))}
                self.assertLessEqual(guard, self.covers_missing(proj))
                if name == "missing":
                    self.assertEqual(guard, {ac(2)})
                if name == "note-only":
                    self.assertEqual(self.covers_missing(proj), {ac(2)})

    def test_SKILL_PLAN_AC02_host_plan_design_passes_guard(self) -> None:
        # SKILL-PLAN-AC02: a design that points to the Spec Kit plan and maps every
        # AC to host tasks passes the guard; context --task finds the files; the
        # scenario 10 checks pass on it.
        proj = self.seeded("export-csv-spec", "export-csv-host-plan")
        self.to_state(proj, "approved")
        text = sample_design(
            host="`specs/001-export-csv/tasks.md` (Spec Kit), with `plan.md` next to it.",
            tasks=(
                f"- [ ] 1.1 Host tasks T001, T002, T003 (covers: {ac(1)})\n"
                f"- [ ] 1.2 Host tasks T004, T005 (covers: {ac(2)})\n"
            ),
        )
        self.write_design(proj, text)
        self.run_json(proj, "state", "set", "EXPORT-CSV", "planned", "--by", "specone")
        (proj / "src" / "todos").mkdir(parents=True)
        (proj / "src" / "todos" / "export.js").write_text("// file\n", encoding="utf-8")
        task = self.run_json(proj, "context", "EXPORT-CSV", "--task", "1.1")
        self.assertEqual(task["task"]["covers"], [ac(1)])
        paths = {f["path"] for f in task["files"]}
        self.assertIn("src/todos/export.js", paths)
        for check in checks("10-host-plan", "section_contains"):
            with self.subTest(check=check["pattern"]):
                self.assertTrue(section_check_passes(check, text))
        self.assertFalse(
            all(
                section_check_passes(c, sample_design(tasks=FULL_TASKS))
                for c in checks("10-host-plan", "section_contains")
            )
        )


# --- AC03 -------------------------------------------------------------------


class TextAC03Test(unittest.TestCase):
    """SKILL-PLAN-AC03: version check rules."""

    def test_SKILL_PLAN_AC03_agent_never_assumes_latest(self) -> None:
        # SKILL-PLAN-AC03: each API with its version from stack.md or stack-deps.md
        # and how it was checked; unknown version: that version's docs or blocked.
        _, body = agent_fields()
        flat = normalize(body)
        for needle in (
            "`stack-deps.md`",
            "Grep it for the package name",
            "Never assume the latest version.",
            "never write `latest`",
            "how it was checked",
            "return `blocked` with a version question",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_PLAN_AC03_skill_passes_deps_path_and_asks(self) -> None:
        # SKILL-PLAN-AC03: the skill passes the stack-deps.md path (context does not
        # load it) and asks the user when the architect is blocked on a version.
        steps = normalize(section(skill_text(), "Steps"))
        self.assertIn("`.specone/knowledge/apps/<app>/stack-deps.md`", steps)
        self.assertIn("`app.name`", steps)
        self.assertIn("blocked with a version question", steps)
        self.assertIn("Recommended: the constraint from `stack-deps.md`", steps)


class CliContractAC03Test(PlanCase):
    """SKILL-PLAN-AC03: the stack files give the versions the plan cites."""

    def test_SKILL_PLAN_AC03_stack_files_give_versions(self) -> None:
        # SKILL-PLAN-AC03: stack.md names framework versions; stack-deps.md has one
        # row per dependency with Resolved; context does not load stack-deps.md.
        proj = self.seeded("export-csv-spec")
        app = proj / ".specone" / "knowledge" / "apps" / "proj"
        self.assertRegex(read(app / "stack.md"), r"next 16\.4\.6")
        self.assertRegex(
            read(app / "stack-deps.md"), r"\| react \| main \| \^19\.3\.0 \| 19\.3\.1 \|"
        )
        data = self.run_json(proj, "context", "EXPORT-CSV")
        paths = {f["path"] for f in data["files"]}
        self.assertIn(".specone/knowledge/apps/proj/stack.md", paths)
        self.assertNotIn(".specone/knowledge/apps/proj/stack-deps.md", paths)
        self.assertEqual(data["app"]["name"], "proj")

    def test_SKILL_PLAN_AC03_unknown_version_seed_has_no_resolved(self) -> None:
        # SKILL-PLAN-AC03: with the seed, express is a dependency with a constraint
        # but no resolved version, so the plan must ask or read that version's docs.
        proj = self.seeded("export-csv-spec", "stack-unknown-version")
        deps = read(proj / ".specone" / "knowledge" / "apps" / "proj" / "stack-deps.md")
        row = next(line for line in deps.splitlines() if line.startswith("| express |"))
        cells = [c.strip() for c in row.strip("|").split("|")]
        self.assertEqual(cells[2], "^4.19.0")
        self.assertNotRegex(cells[3], r"\d")
        self.assertIn("next", deps)


# --- AC04 -------------------------------------------------------------------


class TextAC04Test(unittest.TestCase):
    """SKILL-PLAN-AC04: new dependency asked, recorded, never installed."""

    def test_SKILL_PLAN_AC04_skill_asks_at_any_autonomy_and_installs_nothing(self) -> None:
        # SKILL-PLAN-AC04: three options at any autonomy, metrics per question, the
        # row format, nothing installed; no install command outside a "never" line.
        text = skill_text()
        steps = normalize(section(text, "Steps"))
        for needle in (
            "at any autonomy level",
            "approve it, choose the alternative, or avoid it",
            METRICS_CALL,
            # v0.31: `<package>` already holds name@version (the architect's field).
            "| <ecosystem> | <package> | <AC> | not checked (Phase 2) | "
            "approved by <name>, <date> |",
            "`avoided: <alternative>`",
            "Install nothing; never run a package manager.",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, steps)
        for body in (text, read(AGENT)):
            for line in body.splitlines():
                if INSTALL_RE.search(line):
                    self.assertRegex(line, r"(?i)never", line)


class CliContractAC04Test(PlanCase):
    """SKILL-PLAN-AC04: the needs-lib seed needs a package not in the stack."""

    def test_SKILL_PLAN_AC04_needs_lib_seed_not_in_stack(self) -> None:
        # SKILL-PLAN-AC04: the seed spec asks for .xlsx, has no "No new dependency"
        # line, validates, and stack-deps.md lists no spreadsheet package.
        proj = self.seeded("export-csv-needs-lib")
        spec = read(proj / "specs" / "features" / "export-csv" / "spec.md")
        self.assertIn(".xlsx", spec)
        self.assertNotIn("No new dependency", spec)
        result = self.run_json(proj, "validate", "EXPORT-CSV")
        self.assertEqual(result["counts"]["errors"], 0)
        deps = read(proj / ".specone" / "knowledge" / "apps" / "proj" / "stack-deps.md")
        self.assertNotRegex(deps, r"(?i)xlsx|exceljs|sheetjs")
        added = self.run_json(
            proj, "metrics", "add", "EXPORT-CSV", "--question", "Add exceljs? Suggested: yes."
        )
        self.assertEqual(
            [e["value"] for e in added["entries"] if e["kind"] == "question"],
            ["Add exceljs? Suggested: yes."],
        )


# --- AC05 -------------------------------------------------------------------


class TextAC05Test(unittest.TestCase):
    """SKILL-PLAN-AC05: simplest design that fits."""

    def test_SKILL_PLAN_AC05_agent_simplest_design_rules(self) -> None:
        # SKILL-PLAN-AC05: follow architecture.md and existing code; every new file,
        # abstraction, layer or option names its AC; nothing no AC needs (D0021).
        _, body = agent_fields()
        flat = normalize(body)
        for needle in (
            "`architecture.md`",
            "Follow that pattern.",
            "Every new file, abstraction, layer or config option names the AC that needs it.",
            "Leave out anything no AC needs.",
            "Every row of Files to change names its ACs",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_PLAN_AC05_eval_08_regex_on_sample_rows(self) -> None:
        # SKILL-PLAN-AC05: scenario 08 passes a design whose new rows name ACs and
        # follow src/routes/, and fails one with a new row and no AC.
        good = sample_design(tasks=FULL_TASKS)
        bad = sample_design(
            tasks=FULL_TASKS,
            files=(
                f"| `src/routes/export.js` | New: export route | {ac(1)} |\n"
                "| `src/lib/exporter-factory.js` | New: exporter factory | - |\n"
            ),
        )
        section_checks = checks("08-simplest-design", "section_contains")
        self.assertTrue(all(section_check_passes(c, good) for c in section_checks))
        self.assertFalse(all(section_check_passes(c, bad) for c in section_checks))


class CliContractAC05Test(PlanCase):
    """SKILL-PLAN-AC05: the pattern seed lands as scenario 08 expects."""

    def test_SKILL_PLAN_AC05_pattern_seed_survives_init(self) -> None:
        # SKILL-PLAN-AC05: init is create-only, so the seeded architecture.md and
        # the existing route and feature files stay as they are.
        arch = ".specone/knowledge/apps/proj/architecture.md"
        proj = self.seeded("export-csv-spec", "export-csv-pattern")
        self.assertEqual(read(proj / arch), read(SEEDS / "export-csv-pattern" / arch))
        self.assertIn("src/routes/", read(proj / arch))
        self.assertTrue((proj / "src" / "routes" / "todos.js").is_file())
        self.assertTrue((proj / "src" / "todos" / "list.js").is_file())


# --- AC06 -------------------------------------------------------------------


class TextAC06Test(unittest.TestCase):
    """SKILL-PLAN-AC06: plan accepted under balanced autonomy."""

    def test_SKILL_PLAN_AC06_balanced_moves_without_asking(self) -> None:
        # SKILL-PLAN-AC06: the exact move call, no plan-approval question under
        # balanced, the report line with tasks, files and the host plan, and the
        # step result returned to /specone:build.
        text = skill_text()
        steps = normalize(section(text, "Steps"))
        for needle in (
            STATE_CALL,
            "do not ask for plan approval",
            REPORT_LINE,
            "`host plan: <path>`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, steps)
        finish = normalize(section(text, "Finish"))
        self.assertIn('`{"step": "plan", "status": "ok" | "blocked" | "stopped"', finish)
        self.assertIn('"next": "implement"}`', finish)

    def test_SKILL_PLAN_AC06_eval_09_regex_on_report(self) -> None:
        # SKILL-PLAN-AC06: scenario 09 and 10 transcript checks pass on the report
        # line the skill prints.
        line = (
            "Plan for EXPORT-CSV: 2 tasks, files: src/routes/export.js, src/todos/export.js; "
            "host plan: specs/001-export-csv/tasks.md"
        )
        for name in ("09-plan-accepted", "10-host-plan"):
            for check in checks(name, "transcript"):
                with self.subTest(scenario=name, check=check["match"]):
                    self.assertRegex(line, check["match"])


class CliContractAC06Test(PlanCase):
    """SKILL-PLAN-AC06: the task count comes from context."""

    def test_SKILL_PLAN_AC06_task_count_from_context(self) -> None:
        # SKILL-PLAN-AC06: after the move, context gives tasks_total equal to the
        # checkbox lines, and the config was written by init.
        proj = self.seeded("export-csv-spec")
        self.to_state(proj, "approved")
        self.write_design(proj, sample_design(tasks=FULL_TASKS))
        self.run_json(proj, "state", "set", "EXPORT-CSV", "planned", "--by", "specone")
        data = self.run_json(proj, "context", "EXPORT-CSV")
        self.assertEqual(data["state"]["state"], "planned")
        self.assertEqual(data["design"]["tasks_total"], 2)
        # INIT-UNREAD-SETTINGS-AC01: init no longer writes autonomy; check a read key.
        self.assertIn('specs_dir = "specs/features"', read(proj / ".specone" / "config.toml"))


# --- scenarios and seeds ----------------------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-PLAN-AC01 to AC06: eval scenarios and seeds."""

    def test_SKILL_PLAN_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-PLAN-AC01..AC06: 12 scenarios; each parses, names itself, covers
        # only this spec's ACs, runs 5 at 0.8, has no draft note, its fixture and
        # seeds exist, and its regexes compile.
        found = scenarios()
        self.assertEqual(len(found), 12)
        ids = set(spec_ac_ids())
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                self.assertNotIn("DRAFT", read(EVALS / f"{stem}.toml"))
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "plan")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir())
                for seed in data.get("setup", {}).get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                for check in data["checks"]:
                    for key in ("match", "not_match", "pattern"):
                        if key in check:
                            re.compile(check[key])

    def test_SKILL_PLAN_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-PLAN-AC01..AC06: every AC of the spec is covered by a scenario.
        covered = {a for data in scenarios().values() for a in data["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))
        self.assertEqual(len(spec_ac_ids()), 6)

    def test_SKILL_PLAN_AC01_late_state_scenario(self) -> None:
        # SKILL-PLAN-AC01: scenario 12 puts the spec in implementing, writes nothing
        # and names /specone:spec (the build runs inside it since plan B.2).
        data = scenarios()["12-wrong-state-implementing"]
        self.assertEqual(data["setup"]["states"][0]["state"], "implementing")
        self.assertTrue(checks("12-wrong-state-implementing", "unchanged"))
        matches = [c["match"] for c in checks("12-wrong-state-implementing", "transcript")]
        self.assertTrue(any(re.search(m, "Next: /specone:spec EXPORT-CSV") for m in matches))

    def test_SKILL_PLAN_AC02_inline_scenario_and_task_counts(self) -> None:
        # SKILL-PLAN-AC02: scenario 11 turns subagents off and starts no agent; 03
        # and 10 ask for each AC of the 2-AC seed, not 5 matches; 04 keeps a task.
        inline = scenarios()["11-plan-inline"]
        self.assertFalse(inline["host"]["subagents"])
        self.assertEqual(checks("11-plan-inline", "subagent")[0]["max"], 0)
        for name in ("03-thin-design", "10-host-plan", "11-plan-inline"):
            for check in checks(name, "section_contains"):
                with self.subTest(scenario=name, check=check["pattern"]):
                    self.assertLessEqual(int(check.get("count_min", 1)), 2)
        good = sample_design(tasks=FULL_TASKS)
        for check in checks("03-thin-design", "section_contains"):
            self.assertTrue(section_check_passes(check, good))
        missing = sample_design(tasks=f"- [ ] 1.1 Tests (covers: {ac(1)})\n")
        self.assertFalse(
            all(
                section_check_passes(c, missing)
                for c in checks("03-thin-design", "section_contains")
            )
        )
        kept = checks("04-revise-plan", "file_contains")
        seed_design = read(SEEDS / "export-csv-design" / DESIGN)
        self.assertTrue(any(re.search(c["pattern"], seed_design) for c in kept))

    def test_SKILL_PLAN_AC03_eval_06_uses_unknown_version_seed(self) -> None:
        # SKILL-PLAN-AC03: scenario 06 seeds stack-unknown-version and allows the
        # network for one version's docs.
        data = scenarios()["06-version-unknown"]
        self.assertIn("stack-unknown-version", data["setup"]["seeds"])
        self.assertTrue(data["host"]["network"])

    def test_SKILL_PLAN_AC05_eval_08_uses_pattern_seed(self) -> None:
        # SKILL-PLAN-AC05: scenario 08 seeds the pattern seed.
        self.assertIn("export-csv-pattern", scenarios()["08-simplest-design"]["setup"]["seeds"])

    def test_SKILL_PLAN_AC02_readme_lists_new_seeds(self) -> None:
        # SKILL-PLAN-AC02..AC05: the evals README has a row for each new seed and
        # every seed folder exists.
        text = read(README)
        for seed in NEW_SEEDS:
            with self.subTest(seed=seed):
                self.assertTrue((SEEDS / seed).is_dir())
                self.assertRegex(text, rf"(?m)^\| `{re.escape(seed)}` \|")


class SeedContractTest(PlanCase):
    """SKILL-PLAN-AC02: the host-plan seed lands next to the specone spec."""

    def test_SKILL_PLAN_AC02_host_plan_seed_validates(self) -> None:
        # SKILL-PLAN-AC02: the Spec Kit files sit in their own folder, hold T001 to
        # T008, and specone validate still reports 0 errors.
        proj = self.seeded("export-csv-spec", "export-csv-host-plan")
        tasks = read(proj / "specs" / "001-export-csv" / "tasks.md")
        self.assertEqual(re.findall(r"\bT0\d\d\b", tasks)[:1], ["T001"])
        self.assertEqual(
            sorted(set(re.findall(r"\bT0\d\d\b", tasks))), [f"T{n:03d}" for n in range(1, 9)]
        )
        self.assertTrue((proj / "specs" / "001-export-csv" / "plan.md").is_file())
        result = self.run_json(proj, "validate")
        self.assertEqual(result["counts"]["errors"], 0, result)


if __name__ == "__main__":
    unittest.main()
