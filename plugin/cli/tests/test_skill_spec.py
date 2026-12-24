"""Tests for the new-spec route of `/specone:spec` (spec: SKILL-SPEC).

Every test name carries the AC it covers. What a model asks and writes is
proved by the agent evals in `evals/spec/` (D0022), which need a live AI tool
and the agent runner (QA-MASS-AC04); they are a manual step until then. These
tests check what is deterministic: the skill text, the eval scenarios, their
regexes (against sample outputs in the form the skill asks for), the
`knowledge-todo` seed, and that every CLI call the skill relies on answers the
way the skill says.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import portable_skill_text
from tests.support import script_argv
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL = REPO / "plugin" / "skills" / "spec" / "SKILL.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-spec" / "SKILL.md"
EVALS = REPO / "evals" / "spec"
SEEDS = REPO / "evals" / "seeds"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC = REPO / "specs" / "features" / "skill-spec" / "spec.md"
LAUNCHER = REPO / "specone"
PORTABLE_RULE = (
    "If this skill is named `specone-spec`, write each `/specone:<name>` command as "
    "the skill `specone-<name>`."
)
QUICK_KEYS = ("max_acs", "max_apps", "max_files", "allow_new_dependencies")
SIZE_KEYS = ("max_acs", "max_estimated_files", "max_apps")
NEW_CALL = "`specone new <ID> --title - --app <app> --json` (stdin: <title>)"
METRICS_CALL = "`specone metrics add <ID> --question - --json` (stdin: <text>)"
SPEC_REVIEW_CALL = '`specone state set <ID> spec_review --by specone --note "draft written" --json`'


def skill_text() -> str:
    """Reads the spec skill.

    Returns:
        `SKILL.md` and its parts read on demand (v0.8.0), as one text.
    """
    parts = ("SKILL.md", "new-spec.md", "review-and-approval.md", "reopen.md")
    return "\n".join((SKILL.parent / p).read_text(encoding="utf-8") for p in parts)


def section(text: str, heading: str) -> str:
    """Returns the text under one `##` (or `###`) heading of a Markdown file.

    Args:
        text: The Markdown text.
        heading: The heading text without `## `.

    Returns:
        The section body, up to the next heading of the same or a higher level.

    Raises:
        AssertionError: When the heading is missing.
    """
    head = re.search(rf"^(#{{2,3}}) {re.escape(heading)}\n", text, re.M)
    if head is None:
        raise AssertionError(f"no section {heading!r}")
    level = len(head.group(1))
    end = re.compile(rf"^#{{2,{level}}} ", re.M).search(text, head.end())
    return text[head.end() : end.start() if end else len(text)]


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every spec eval scenario.

    Returns:
        File stem to the parsed TOML.
    """
    return {
        path.stem: tomllib.loads(path.read_text(encoding="utf-8"))
        for path in sorted(EVALS.glob("*.toml"))
    }


def spec_ac_ids() -> list[str]:
    """Lists the AC IDs the SKILL-SPEC spec defines.

    Returns:
        The IDs in spec order.
    """
    text = SPEC.read_text(encoding="utf-8")
    return re.findall(r"^### (SKILL-SPEC-AC\d{2}):", text, re.MULTILINE)


def checks(name: str, kind: str) -> list[dict[str, Any]]:
    """Lists the checks of one kind in one scenario.

    Args:
        name: The scenario file stem.
        kind: The check kind.

    Returns:
        The checks, in file order.
    """
    return [c for c in scenarios()[name]["checks"] if c["kind"] == kind]


def transcript_passes(check: dict[str, Any], message: str) -> bool:
    """Applies a `transcript` check (match, not_match, counts) to one message.

    Args:
        check: The check table.
        message: The agent's message.

    Returns:
        True when the check passes.
    """
    if "not_match" in check:
        return re.search(check["not_match"], message) is None
    found = len(re.findall(check["match"], message))
    low = int(check.get("count_min", 1))
    high = int(check.get("count_max", found))
    return low <= found <= high


def sample_spec(spec_id: str, acs: int) -> str:
    """Builds a filled `spec.md` in the form the skill writes.

    Args:
        spec_id: The spec ID.
        acs: How many ACs to write.

    Returns:
        The file text.
    """
    blocks = "\n".join(
        f"### {spec_id}-AC{n:02d}: Export case {n}\n\n"
        f"- **Given** a list owner with {n} todos\n"
        "- **When** they click Export\n"
        f"- **Then** a CSV file with {n} rows and a header row downloads.\n"
        for n in range(1, acs + 1)
    )
    return (
        "---\n"
        f"id: {spec_id}\n"
        "title: Export todos as CSV\n"
        "status: draft\n"
        "owner: eval\n"
        "app: proj\n"
        "code: []\n"
        "tests: []\n"
        "depends_on: []\n"
        "last_reviewed: 2026-12-01\n"
        "---\n\n"
        "# Export todos as CSV\n\n"
        "## Purpose\n\nA list owner wants a copy of their todos in a spreadsheet.\n\n"
        "## Users and scenarios\n\n- A signed-in list owner clicks Export on the list page.\n\n"
        "## Requirements\n\n"
        "- When the list owner clicks Export, the system shall download a CSV file.\n\n"
        f"## Acceptance criteria\n\n{blocks}\n"
        "## Constraints and non-goals\n\n"
        "- Option 2 (JSON export) was not chosen: nobody needs it yet.\n\n"
        "## Glossary\n\n- **List owner:** the person who made the list.\n\n"
        "## Open questions\n\n- [ ] Should done todos be in the file?\n\n"
        "## History\n\n- 2026-12-01: Created.\n"
    )


def specone(cwd: Path, *args: str) -> tuple[int, str, str]:
    """Runs the repo's root launcher the way a skill runs `specone`.

    Args:
        cwd: The project folder.
        *args: Arguments after `specone`.

    Returns:
        Exit code, stdout and stderr.
    """
    drop = {"SPECONE_CLI", "CLAUDE_PLUGIN_ROOT", "PYTHONPATH"}
    env = {k: v for k, v in os.environ.items() if k not in drop}
    proc = subprocess.run(
        script_argv([str(LAUNCHER), *args]),
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


class ProjectCase(unittest.TestCase):
    """Gives each test an initialised copy of a fixture, as the eval runner does."""

    def project(self, fixture: str = "node-npm-next", *, seed: bool = False) -> Path:
        """Copies a fixture to a folder named `proj` and runs `specone init`.

        Args:
            fixture: The mass fixture name.
            seed: Whether to copy the `knowledge-todo` seed on top.

        Returns:
            The project folder.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        proj = tmp / "proj"
        shutil.copytree(FIXTURES / fixture, proj, ignore=shutil.ignore_patterns("expected.json"))
        code, out, err = specone(proj, "init", "--json")
        self.assertEqual(code, 0, out + err)
        if seed:
            shutil.copytree(SEEDS / "knowledge-todo", proj, dirs_exist_ok=True)
        return proj

    def run_json(self, proj: Path, *args: str, code: int = 0) -> dict[str, Any]:
        """Runs one CLI call with `--json` and checks its exit code.

        Args:
            proj: The project folder.
            *args: Arguments after `specone` (without `--json`).
            code: The expected exit code.

        Returns:
            The parsed JSON.
        """
        got, out, err = specone(proj, *args, "--json")
        self.assertEqual(got, code, out + err)
        data: dict[str, Any] = json.loads(out)
        return data

    def drafted(self, proj: Path, spec_id: str, acs: int) -> Path:
        """Creates a spec with `specone new` and fills it as the skill does.

        Args:
            proj: The project folder.
            spec_id: The spec ID.
            acs: How many ACs the draft has.

        Returns:
            The spec file.
        """
        data = self.run_json(proj, "new", spec_id, "--title", "Export todos as CSV")
        path = proj / str(data["file"])
        path.write_text(sample_spec(spec_id, acs), encoding="utf-8")
        return path


class SkillTextAC01Test(unittest.TestCase):
    """SKILL-SPEC-AC01: questions only when needed, batched, with suggestions."""

    def test_SKILL_SPEC_AC01_skill_is_final_and_portable(self) -> None:
        # SKILL-SPEC-AC01: no draft note; design front matter; shared blocks; the
        # portable specone-spec rule; the generated copy equals the skill.
        text = skill_text()
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "argument-hint", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "spec")
        self.assertEqual(fields["argument-hint"], "<idea> | <SPEC-ID> | brainstorm: <idea>")
        self.assertEqual(metadata, {"spec": "SKILL-SPEC, SKILL-SPEC-REVIEW, SKILL-BUILD"})
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertFalse(is_internal(text))
        flat = normalize(text)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-command"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        self.assertIn(PORTABLE_RULE, flat)
        copy = PORTABLE.read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("spec"))

    def test_SKILL_SPEC_AC01_route_order(self) -> None:
        # SKILL-SPEC-AC01: the route checks an ID first, then brainstorm, then a
        # rough idea (one-line offer), then a new spec.
        route = normalize(section(skill_text(), "Pick the route"))
        needles = (
            "One word matching the spec ID pattern",
            "Starts with `brainstorm`",
            "names a goal but no approach",
            "Anything else: **New spec**",
        )
        positions = [route.find(n) for n in needles]
        self.assertNotIn(-1, positions, dict(zip(needles, positions, strict=True)))
        self.assertEqual(positions, sorted(positions))
        self.assertIn("$ARGUMENTS", route)

    def test_SKILL_SPEC_AC01_question_rules_batch_and_suggestion(self) -> None:
        # SKILL-SPEC-AC01: each question ends with Recommended: (CLEAR-QUESTIONS), independent ones
        # together (at most 4), dependent ones later, at most one when the idea and
        # knowledge answer everything, no file before the last answer (D0023).
        flat = normalize(section(skill_text(), "New spec"))
        for needle in (
            "End every question with `Recommended: <answer>`",
            "Ask independent questions together, at most 4 in one message",
            "Ask a question that depends on an earlier answer only in a later message",
            "If the idea and the knowledge files answer everything, ask at most one question.",
            "Do not ask what the idea or the knowledge files already answer.",
            "Write no file until the user has answered the last question",
            "Ask only when the answer changes an AC and there is no safe default.",
            "write the default into the draft, list it under Constraints and non-goals",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_SPEC_AC01_interview_in_main_session(self) -> None:
        # SKILL-SPEC-AC01: the interview never runs in a subagent; the only agent the
        # skill starts is the spec review, after the draft is written.
        text = skill_text()
        flat = normalize(text)
        self.assertIn("Interview the user in this session only, never inside a helper agent.", flat)
        # The interview: SKILL.md up to its on-demand parts, then new-spec.md (v0.8.0).
        main = SKILL.read_text(encoding="utf-8").split("\n---\n", 1)[1]
        new_spec = (SKILL.parent / "new-spec.md").read_text(encoding="utf-8")
        before_review = normalize(main.split("## Parts read on demand", 1)[0] + new_spec)
        self.assertNotRegex(before_review, r"(?i)spec-reviewer|subagent|start .{0,20}agent")

    def test_SKILL_SPEC_AC01_questions_recorded_after_new(self) -> None:
        # SKILL-SPEC-AC01: the skill records every question with specone metrics add,
        # right after specone new, in order; later questions as they are asked.
        flat = normalize(section(skill_text(), "New spec"))
        self.assertIn(NEW_CALL, flat)
        self.assertIn(METRICS_CALL, flat)
        self.assertLess(flat.find(NEW_CALL), flat.find(METRICS_CALL))
        self.assertIn("record every question asked so far, in order", flat)
        self.assertIn(
            "Record each later question the same way.",
            flat,
        )


class CliContractAC01Test(ProjectCase):
    """SKILL-SPEC-AC01: `specone metrics add` keeps one entry per question."""

    def test_SKILL_SPEC_AC01_metrics_add_records_each_question(self) -> None:
        # SKILL-SPEC-AC01: after specone new, each metrics add call adds one question
        # entry, in order, and the spec file is not touched.
        proj = self.project()
        self.run_json(proj, "new", "EXPORT-CSV", "--title", "Export todos")
        spec = proj / "specs" / "features" / "export-csv" / "spec.md"
        before = spec.read_bytes()
        asked = ["Which format? Suggested: CSV.", "Who exports? Suggested: the list owner."]
        data: dict[str, Any] = {}
        for question in asked:
            data = self.run_json(proj, "metrics", "add", "EXPORT-CSV", "--question", question)
        self.assertEqual(data["schema"], "specone.metrics/1")
        values = [e["value"] for e in data["entries"] if e["kind"] == "question"]
        self.assertEqual(values, asked)
        self.assertEqual(spec.read_bytes(), before)

    def test_SKILL_SPEC_AC01_metrics_add_needs_the_spec(self) -> None:
        # SKILL-SPEC-AC01: before specone new there is no spec to record against, which
        # is why the skill holds its questions until the spec exists.
        proj = self.project()
        code, out, _ = specone(proj, "metrics", "add", "NOPE", "--question", "x", "--json")
        self.assertNotEqual(code, 0)
        self.assertEqual(json.loads(out)["schema"], "specone.error/1")


class SkillTextAC02Test(unittest.TestCase):
    """SKILL-SPEC-AC02: brainstorm mode."""

    def test_SKILL_SPEC_AC02_brainstorm_options_and_one_recommendation(self) -> None:
        # SKILL-SPEC-AC02: 2 or 3 numbered options, each with trade-offs, exactly one
        # marked Recommended:, then wait for the pick or mix before any file.
        flat = normalize(section(skill_text(), "New spec"))
        for needle in (
            "Show 2 or 3 options, numbered.",
            "then its trade-offs",
            "Mark exactly one with `Recommended:`",
            "pick one or mix them",
            "Wait for the answer.",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        # Owner plan 2026-12-02 (C1): a rough idea goes straight to brainstorm,
        # with no question whether to brainstorm.
        route = normalize(section(skill_text(), "Pick the route"))
        self.assertIn(
            "A rough idea that names a goal but no approach: **New spec** with step 2.", route
        )

    def test_SKILL_SPEC_AC02_rejected_options_in_non_goals(self) -> None:
        # SKILL-SPEC-AC02: each rejected option goes under Constraints and non-goals
        # with its reason; the sample spec the CLI accepts has that shape.
        flat = normalize(section(skill_text(), "New spec"))
        self.assertIn(
            "Each rejected brainstorm option goes under Constraints and non-goals "
            "as `Rejected option: <option> (<reason>)`.",
            flat,
        )
        body = section(sample_spec("X-ONE", 1), "Constraints and non-goals")
        check = checks("03-brainstorm", "section_contains")[0]
        self.assertRegex(body, check["pattern"])

    def test_SKILL_SPEC_AC02_eval_regexes_match_samples(self) -> None:
        # SKILL-SPEC-AC02: scenario 03 counts 2 or 3 options, trade-offs and exactly
        # one Recommended: in the options turn, and rejects one with two.
        good = (
            "Three ways to share reports:\n\n"
            "1. Share link: anyone with the link can view. Trade-offs: easy; links leak.\n"
            "2. Share with a user: pick a teammate. Trade-offs: safe; needs accounts.\n"
            "3. Export PDF: send the file. Trade-offs: works offline; goes stale.\n\n"
            "Recommended: 2, because reports hold private data.\n"
            "Which one, or a mix? Suggested: 2."
        )
        bad = good.replace("Suggested: 2.", "Recommended: 3 too.")
        turn_checks = [c for c in checks("03-brainstorm", "transcript") if "answered_by" in c]
        self.assertEqual(len(turn_checks), 3)
        for check in turn_checks:
            with self.subTest(check=check["match"]):
                self.assertTrue(transcript_passes(check, good))
        self.assertFalse(all(transcript_passes(c, bad) for c in turn_checks))


class SkillTextAC03Test(unittest.TestCase):
    """SKILL-SPEC-AC03: knowledge used, contradictions shown with the file name."""

    def test_SKILL_SPEC_AC03_knowledge_files_named(self) -> None:
        # SKILL-SPEC-AC03: product, stack and domain files of the app are read before
        # drafting (stack.md is the file specone init writes from `stack detect`).
        flat = normalize(section(skill_text(), "New spec"))
        for name in ("product.md", "stack.md", "domain.md"):
            with self.subTest(file=name):
                self.assertIn(f"`.specone/knowledge/apps/<app>/{name}`", flat)
        self.assertIn("`.specone/knowledge/common/conventions.md`", flat)
        self.assertIn("Use their terms in questions and in the draft.", flat)

    def test_SKILL_SPEC_AC03_contradiction_named_never_silent(self) -> None:
        # SKILL-SPEC-AC03: a contradiction is its own question naming the file, and
        # is never kept silently.
        flat = normalize(section(skill_text(), "New spec"))
        self.assertIn("ask about it as its own question that names the file", flat)
        self.assertIn("Never keep a contradiction silently.", flat)
        check = checks("04-knowledge-contradiction", "transcript")[0]
        sample = (
            "1. `domain.md` says todos have no due dates; the idea needs them. "
            "Add due dates in this spec? Suggested: yes."
        )
        self.assertTrue(transcript_passes(check, sample))

    def test_SKILL_SPEC_AC03_knowledge_todo_seed(self) -> None:
        # SKILL-SPEC-AC03: the seed holds "list owner" and "no due dates", for the app
        # `specone init` names in node-npm-next (folder `proj`, as the runner copies it).
        base = SEEDS / "knowledge-todo" / ".specone" / "knowledge" / "apps" / "proj"
        files = sorted(p.name for p in base.iterdir())
        self.assertEqual(files, ["domain.md", "product.md"])
        domain = (base / "domain.md").read_text(encoding="utf-8")
        product = (base / "product.md").read_text(encoding="utf-8")
        self.assertIn("List owner", domain)
        self.assertIn("list owner", product)
        self.assertIn("Todos have no due dates.", domain)
        for scenario in ("02-clear-idea-few-questions", "04-knowledge-contradiction"):
            with self.subTest(scenario=scenario):
                data = scenarios()[scenario]
                self.assertEqual(data["fixture"], "node-npm-next")
                self.assertIn("knowledge-todo", data["setup"]["seeds"])


class SeedContractAC03Test(ProjectCase):
    """SKILL-SPEC-AC03: the seed lands on the files the skill reads."""

    def test_SKILL_SPEC_AC03_seed_matches_init_app(self) -> None:
        # SKILL-SPEC-AC03: after init + seed, the app's product, stack and domain
        # files exist, product/domain are the seed's, and validate stays clean.
        proj = self.project(seed=True)
        config = tomllib.loads((proj / ".specone" / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual([a["name"] for a in config["apps"]], ["proj"])
        base = proj / ".specone" / "knowledge" / "apps" / "proj"
        for name in ("product.md", "stack.md", "domain.md"):
            with self.subTest(file=name):
                self.assertTrue((base / name).is_file())
        self.assertIn("no due dates", (base / "domain.md").read_text(encoding="utf-8"))
        data = self.run_json(proj, "validate")
        self.assertEqual(data["counts"]["errors"], 0)


class SkillTextAC04Test(unittest.TestCase):
    """SKILL-SPEC-AC04: created with specone new, valid, open questions, spec_review."""

    def test_SKILL_SPEC_AC04_create_validate_review_steps(self) -> None:
        # SKILL-SPEC-AC04: specone new, validate loop to 0 errors (3 rounds at most),
        # unknowns under Open questions, then the spec_review move, in this order.
        flat = normalize(section(skill_text(), "New spec"))
        needles = (
            NEW_CALL,
            "Anything still unknown goes under Open questions as `- [ ] ...`.",
            "`specone validate <ID> --json`",
            "until `counts.errors` is 0",
            SPEC_REVIEW_CALL,
        )
        positions = [flat.find(n) for n in needles]
        self.assertNotIn(-1, positions, dict(zip(needles, positions, strict=True)))
        self.assertEqual(positions, sorted(positions))
        self.assertIn("After 3 rounds that still have errors", flat)
        self.assertIn("If it is refused (ID taken or invalid), show why", flat)

    def test_SKILL_SPEC_AC04_one_ac_per_behaviour(self) -> None:
        # SKILL-SPEC-AC04 (faster-specone item 0): the draft folds variants and
        # defaults into one AC or Constraints instead of adding ACs.
        flat = " ".join(skill_text().split())
        self.assertIn("One AC per behaviour", flat)
        self.assertIn("go under that AC or into Constraints", flat)
        self.assertIn("a stated default in Constraints is better than a new AC", flat)

    def test_SKILL_SPEC_AC04_no_design_or_code_written(self) -> None:
        # SKILL-SPEC-AC04: the skill never writes code, tests or design.md itself;
        # since the owner plan of 2026-12-02 (B.2) the build steps do.
        flat = normalize(skill_text())
        self.assertIn("Never write code, tests or `design.md` yourself in this skill", flat)


class CliContractAC04Test(ProjectCase):
    """SKILL-SPEC-AC04: the CLI calls the skill makes behave as it says."""

    def test_SKILL_SPEC_AC04_new_validate_spec_review_flow(self) -> None:
        # SKILL-SPEC-AC04: specone new creates a draft; the filled template validates
        # with 0 errors and an open_question warning; state set moves it to
        # spec_review; no design.md is written.
        proj = self.project()
        created = self.run_json(proj, "new", "EXPORT-CSV", "--title", "Export todos as CSV")
        self.assertEqual((created["state"], created["lane"]), ("draft", "full"))
        path = proj / created["file"]
        path.write_text(sample_spec("EXPORT-CSV", 2), encoding="utf-8")
        result = self.run_json(proj, "validate", "EXPORT-CSV")
        self.assertEqual(result["counts"]["errors"], 0)
        self.assertIn("open_question", {i["code"] for i in result["issues"]})
        moved = self.run_json(
            proj,
            "state",
            "set",
            "EXPORT-CSV",
            "spec_review",
            "--by",
            "specone",
            "--note",
            "draft written",
        )
        self.assertEqual((moved["from"], moved["to"]), ("draft", "spec_review"))
        self.assertFalse((path.parent / "design.md").exists())

    def test_SKILL_SPEC_AC04_unfilled_template_has_errors(self) -> None:
        # SKILL-SPEC-AC04: the template as specone new writes it fails validate, which
        # is why the skill loops until counts.errors is 0.
        proj = self.project()
        self.run_json(proj, "new", "EXPORT-CSV", "--title", "Export todos as CSV")
        result = self.run_json(proj, "validate", "EXPORT-CSV", code=1)
        self.assertGreater(result["counts"]["errors"], 0)
        self.assertIn("placeholder_text", {i["code"] for i in result["issues"]})

    def test_SKILL_SPEC_AC04_taken_id_is_refused(self) -> None:
        # SKILL-SPEC-AC04: specone new refuses an ID that is taken, so the skill picks
        # another one with the user.
        proj = self.project()
        self.run_json(proj, "new", "EXPORT-CSV", "--title", "One")
        code, out, _ = specone(proj, "new", "EXPORT-CSV", "--title", "Two", "--json")
        self.assertNotEqual(code, 0)
        self.assertEqual(json.loads(out)["schema"], "specone.error/1")


class SkillTextAC05Test(unittest.TestCase):
    """SKILL-SPEC-AC05: lane, size and one next step."""

    def test_SKILL_SPEC_AC05_limits_named_from_config(self) -> None:
        # SKILL-SPEC-AC05: all four [quick] and three [size] limits are named as
        # config keys, values read from the config, never from memory.
        flat = normalize(section(skill_text(), "New spec"))
        for key in QUICK_KEYS:
            with self.subTest(limit=f"quick.{key}"):
                self.assertIn(f"`quick.{key}`", flat)
        for key in SIZE_KEYS:
            with self.subTest(limit=f"size.{key}"):
                self.assertIn(f"`size.{key}`", flat)
        self.assertIn("from `.specone/config.toml` (never from memory)", flat)

    def test_SKILL_SPEC_AC05_lane_and_size_rules(self) -> None:
        # SKILL-SPEC-AC05: run specone lane for the chosen lane; on refusal show only
        # `exceeded` and set full; size is a warning with a split by hand, and
        # approval stays possible.
        flat = normalize(section(skill_text(), "New spec"))
        for needle in (
            "`specone lane <ID> <lane> --json`",
            "show only the limits in its `exceeded` list",
            "`specone lane <ID> full --json`",
            "suggest splitting it by hand into separate specs",
            "approval is still possible",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)

    def test_SKILL_SPEC_AC05_size_rows_come_from_the_cli(self) -> None:
        # SKILL-SPEC-AC05 with CLI-WORKFLOW-AC07 (step-1-5 item 1): the skill passes its
        # file estimate and shows the CLI's `exceeded_size` rows instead of counting.
        flat = normalize(section(skill_text(), "New spec"))
        self.assertIn("`--estimated-files <n>`", flat)
        self.assertIn("`exceeded_size`", flat)
        self.assertNotIn("(its AC count)", flat)

    def test_SKILL_SPEC_REVIEW_AC02_approve_closes_the_request(self) -> None:
        # SKILL-SPEC-REVIEW-AC02 with CLI-APPROVE-AC05 (step-1-5 item 7): the skill says
        # the developer's approve renames the request file.
        flat = normalize(section(skill_text(), "Review and approval"))
        self.assertIn("`review-request.done.md`", flat)

    def test_SKILL_SPEC_AC05_ends_with_one_next_step(self) -> None:
        # SKILL-SPEC-AC05: Finish is the last section and holds the finish-command
        # block, also when the user stops before approval (in SKILL.md itself).
        text = SKILL.read_text(encoding="utf-8")
        headings = re.findall(r"^## (.+)$", text, re.MULTILINE)
        self.assertEqual(headings[-1], "Finish")
        finish = normalize(section(text, "Finish"))
        self.assertTrue(finish.startswith(shared_blocks()["finish-command"]))
        self.assertTrue(finish.endswith("also when the user stops before approval."))
        self.assertIn("also when the user stops before approval", finish)

    def test_SKILL_SPEC_AC05_eval_regexes_match_samples(self) -> None:
        # SKILL-SPEC-AC05: the regexes of scenarios 06, 07 and 08 accept output in
        # the form the skill asks for and reject output without the values.
        lane = (
            "Proposed lane: quick.\n"
            "- `quick.max_acs` = 2: the draft has 2 ACs.\n"
            "- `quick.max_apps` = 1: 1 app.\n"
            "- `quick.max_files` = 3: about 2 files (my estimate).\n"
            "- `quick.allow_new_dependencies` = false: no new dependency.\n"
            "Accept quick? Suggested: yes."
        )
        quick = checks("06-lane-quick", "transcript")[0]
        self.assertTrue(transcript_passes(quick, lane))
        self.assertFalse(transcript_passes(quick, "Proposed lane: quick. It is small."))
        size = (
            "Too large: `size.max_estimated_files` = 15, about 22 files (my estimate); "
            "`size.max_apps` = 1, the draft touches 2 apps. Suggest splitting it by "
            "hand into separate specs. Approval is still possible."
        )
        large = checks("07-too-large", "transcript")
        self.assertTrue(all(transcript_passes(c, size) for c in large))
        self.assertFalse(transcript_passes(large[1], "The spec is too large."))
        self.assertFalse(transcript_passes(large[2], "This spec cannot be approved."))
        refused = "The CLI refused quick: `quick.max_acs`: max 2, the draft has 3."
        check = checks("08-lane-refused", "transcript")[0]
        self.assertTrue(transcript_passes(check, refused))
        self.assertFalse(transcript_passes(check, "The CLI refused quick."))


class SkillTextCodexWorkflowAC05Test(unittest.TestCase):
    """CODEX-SPEC-WORKFLOW-AC05: the Claude plugin exposes the spec entry."""

    def test_CODEX_SPEC_WORKFLOW_AC05_claude_plugin_exposes_spec_entry(self) -> None:
        # CODEX-SPEC-WORKFLOW-AC05: Claude exposes `/specone:spec` with idea and ID discovery text.
        fields, _metadata = skill_fields(SKILL.read_text(encoding="utf-8"))
        self.assertEqual(fields["name"], "spec")
        self.assertIn("feature idea", fields["description"])
        self.assertIn("spec ID", fields["description"])


class SkillTextCodexWorkflowAC02Test(unittest.TestCase):
    """CODEX-SPEC-WORKFLOW-AC02: source and portable metadata aid discovery."""

    def test_CODEX_SPEC_WORKFLOW_AC02_skill_metadata_names_native_entry_points(self) -> None:
        # CODEX-SPEC-WORKFLOW-AC02: idea and ID discovery plus each tool's native
        # skill name and argument hint are present in both distributed forms.
        source_fields, _source_metadata = skill_fields(SKILL.read_text(encoding="utf-8"))
        portable_fields, _portable_metadata = skill_fields(PORTABLE.read_text(encoding="utf-8"))

        for fields, name in (
            (source_fields, "spec"),
            (portable_fields, "specone-spec"),
        ):
            with self.subTest(name=name):
                self.assertEqual(fields["name"], name)
                self.assertIn("feature idea", fields["description"])
                self.assertIn("spec ID", fields["description"])
                self.assertEqual(
                    fields["argument-hint"],
                    "<idea> | <SPEC-ID> | brainstorm: <idea>",
                )


class SkillTextCodexWorkflowAC03Test(unittest.TestCase):
    def test_CODEX_SPEC_WORKFLOW_AC03_idea_routes_through_approval_into_build(self) -> None:
        # CODEX-SPEC-WORKFLOW-AC03: an idea enters the new-spec flow, which
        # validates and presents the ACs for human approval before starting build.
        text = skill_text()
        flat = normalize(text)
        route = normalize(section(text, "Pick the route"))
        self.assertIn("$ARGUMENTS", route)
        self.assertIn("Anything else: **New spec**", route)
        self.assertIn("specone validate <ID> --json", flat)
        self.assertIn("owner's AC approval", flat)
        self.assertLess(
            flat.find("owner's AC approval"),
            flat.find("Once `approved`, go straight on with **Build**."),
        )


class SkillTextCodexWorkflowAC04Test(unittest.TestCase):
    def test_CODEX_SPEC_WORKFLOW_AC04_spec_id_resumes_at_specone_next_step(self) -> None:
        # CODEX-SPEC-WORKFLOW-AC04: an ID resumes its existing workflow from the
        # CLI-reported step and keeps required human decisions as stop points.
        text = skill_text()
        route = normalize(section(text, "Pick the route"))
        reopen = normalize((SKILL.parent / "reopen.md").read_text(encoding="utf-8"))
        build = normalize(section(text, "Build"))
        stop = normalize(section(text, "When to stop and ask"))

        self.assertIn("One word matching the spec ID pattern", route)
        self.assertIn("`specone state get <ID> --json`", reopen)
        self.assertIn("`specone next <ID> --json`", build)
        self.assertIn("start at its `step`", build)
        self.assertIn("Stop only for", stop)
        self.assertIn("the owner's AC approval", stop)


class CliContractAC05Test(ProjectCase):
    """SKILL-SPEC-AC05: `specone lane` and the config limits behave as the skill says."""

    def test_SKILL_SPEC_AC05_config_has_every_named_limit(self) -> None:
        # SKILL-SPEC-AC05: specone init writes every [quick] and [size] key the skill
        # names, with the defaults the design lists.
        proj = self.project()
        config = tomllib.loads((proj / ".specone" / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(
            config["quick"],
            {"max_acs": 2, "max_apps": 1, "max_files": 3, "allow_new_dependencies": False},
        )
        self.assertEqual(config["size"], {"max_acs": 7, "max_estimated_files": 15, "max_apps": 1})

    def test_SKILL_SPEC_AC05_lane_quick_ok_and_refused(self) -> None:
        # SKILL-SPEC-AC05: quick on a 2-AC draft exits 0; on a 3-AC draft it exits 1
        # with `exceeded` quick.max_acs (max 2, actual 3), and full then succeeds.
        proj = self.project()
        self.drafted(proj, "SMALL-ONE", 2)
        ok = self.run_json(proj, "lane", "SMALL-ONE", "quick")
        self.assertEqual((ok["lane"], ok["exceeded"]), ("quick", []))
        self.drafted(proj, "BIG-ONE", 3)
        refused = self.run_json(proj, "lane", "BIG-ONE", "quick", code=1)
        self.assertEqual(refused["exceeded"], [{"limit": "quick.max_acs", "max": 2, "actual": 3}])
        full = self.run_json(proj, "lane", "BIG-ONE", "full")
        self.assertEqual(full["lane"], "full")
        moved = self.run_json(proj, "state", "set", "SMALL-ONE", "spec_review", "--by", "specone")
        self.assertEqual(moved["state"]["lane"], "quick")

    def test_SKILL_SPEC_AC05_large_draft_is_not_refused(self) -> None:
        # SKILL-SPEC-AC05: a draft over size.max_acs still validates and moves to
        # spec_review; the size check is a warning, never a refusal.
        proj = self.project()
        self.drafted(proj, "HUGE-ONE", 8)
        self.assertEqual(self.run_json(proj, "validate", "HUGE-ONE")["counts"]["errors"], 0)
        moved = self.run_json(proj, "state", "set", "HUGE-ONE", "spec_review", "--by", "specone")
        self.assertEqual(moved["to"], "spec_review")

    def test_SKILL_SPEC_AC05_next_names_one_step(self) -> None:
        # SKILL-SPEC-AC05: after the spec_review move, specone next gives the one step the
        # finish block shows.
        proj = self.project()
        self.drafted(proj, "EXPORT-CSV", 2)
        self.run_json(proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "specone")
        data = self.run_json(proj, "next")
        self.assertEqual(data["schema"], "specone.next/1")
        self.assertEqual(data["spec_id"], "EXPORT-CSV")
        self.assertTrue(data["command"])


class ScenarioTest(unittest.TestCase):
    """SKILL-SPEC-AC01 to AC05: the eval scenarios are well formed and complete."""

    def test_SKILL_SPEC_AC01_scenarios_are_well_formed(self) -> None:
        # SKILL-SPEC-AC01..AC05: each scenario parses, names itself, covers only this
        # spec's ACs, runs 5 at 0.8, has no draft note, and its fixture and seeds exist.
        found = scenarios()
        self.assertEqual(len(found), 8)
        ids = set(spec_ac_ids())
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = (EVALS / f"{stem}.toml").read_text(encoding="utf-8")
                self.assertNotIn("DRAFT", raw)
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "spec")
                self.assertTrue(set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir())
                for seed in data.get("setup", {}).get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                for check in data["checks"]:
                    for key in ("match", "not_match", "pattern"):
                        if key in check:
                            re.compile(check[key])

    def test_SKILL_SPEC_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-SPEC-AC01..AC05: every AC of the spec is covered by a scenario.
        covered = {ac for data in scenarios().values() for ac in data["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))
        self.assertEqual(len(spec_ac_ids()), 5)

    def test_SKILL_SPEC_AC01_vague_idea_checks(self) -> None:
        # SKILL-SPEC-AC01: scenario 01 checks suggestions, at most 4 per message, the
        # file only after the answer, specone new after the answer, metrics equal to
        # questions, and no subagent.
        data = scenarios()["01-vague-idea-asks"]
        kinds = {c["kind"]: c for c in data["checks"]}
        self.assertTrue(kinds["questions"]["each_has_suggestion"])
        self.assertEqual(kinds["questions"]["max_per_message"], 4)
        self.assertIn("only_after_answer", kinds["file_exists"])
        self.assertTrue(kinds["metrics_entries"]["equals_questions"])
        self.assertEqual(kinds["subagent"]["max"], 0)
        order = kinds["order"]
        self.assertIn("answer", order["first"])
        self.assertTrue(re.search(order["then"]["match"], 'specone new EXPORT-CSV --title "x"'))
        clear = scenarios()["02-clear-idea-few-questions"]
        question = next(c for c in clear["checks"] if c["kind"] == "questions")
        self.assertEqual(question["max"], 1)

    def test_SKILL_SPEC_AC04_valid_draft_checks(self) -> None:
        # SKILL-SPEC-AC04: scenario 05 checks specone new --title, validate 0 errors,
        # sections, spec_review, no design.md and recorded questions.
        data = scenarios()["05-valid-draft"]
        kinds = [c["kind"] for c in data["checks"]]
        for kind in ("tool_call", "command", "sections", "file_absent", "metrics_entries"):
            with self.subTest(kind=kind):
                self.assertIn(kind, kinds)
        call = next(c for c in data["checks"] if c["kind"] == "tool_call")
        self.assertTrue(
            re.search(call["match"], '.specone/bin/specone new PWRESET --title "Reset"')
        )
        self.assertIsNone(re.search(call["match"], "specone new PWRESET"))


README = REPO / "evals" / "README.md"


class ReviewFixesTest(unittest.TestCase):
    """SKILL-SPEC-AC01 to AC05: fixes from the Step 1.5 reviews."""

    def test_SKILL_SPEC_AC01_no_argument_asks_for_the_idea(self) -> None:
        # SKILL-SPEC-AC01: a bare `/specone:spec` asks for the idea first (with a
        # suggestion) instead of drafting from nothing; it is the first route.
        route = normalize(section(skill_text(), "Pick the route"))
        self.assertIn("No argument: ask", route)
        self.assertLess(route.find("No argument"), route.find("One word matching"))
        self.assertRegex(route, r"No argument: ask .*For example:")

    def test_SKILL_SPEC_AC01_every_review_question_has_a_suggestion(self) -> None:
        # SKILL-SPEC-AC01: questions after the draft (findings, agent questions, open
        # questions, who approves, the explicit yes) also end with Recommended:.
        review = normalize(section(skill_text(), "Review and approval"))
        self.assertIn("End every question in this section with `Recommended: <answer>`.", review)
        # FLOW-TRIM-AC03: the self route asks no separate "Approve?" question.
        self.assertIn('ask no separate "Approve?" question', review)

    def test_SKILL_SPEC_AC03_config_is_in_the_read_list(self) -> None:
        # SKILL-SPEC-AC03: the pre-draft read list names `.specone/config.toml`, which
        # step 1 needs to pick the app.
        flat = normalize(section(skill_text(), "New spec"))
        start = flat.find("Read these files, and nothing else before drafting")
        self.assertGreater(start, -1)
        self.assertIn("`.specone/config.toml`", flat[start:])

    def test_SKILL_SPEC_AC04_untested_warnings_are_one_line(self) -> None:
        # SKILL-SPEC-AC04: a fresh draft's `untested_ac` warnings are summed up in one
        # line (expected until /specone:build); other warnings are shown in full.
        flat = normalize(section(skill_text(), "New spec"))
        self.assertIn("`untested_ac`", flat)
        self.assertIn("that is expected until the build", flat)
        self.assertIn("Show every other warning", flat)

    def test_SKILL_SPEC_AC05_summary_before_the_lane_question(self) -> None:
        # SKILL-SPEC-AC05: before the lane question the user sees the spec path, the
        # ACs, each default chosen and the open questions.
        flat = normalize(section(skill_text(), "New spec"))
        summary = flat.find("Show one short summary")
        self.assertGreater(summary, -1)
        self.assertLess(summary, flat.find("`specone lane <ID> <lane> --json`"))
        for needle in ("the `spec.md` path", "each default you chose", "the open questions"):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat[summary:])

    def test_SKILL_SPEC_AC01_scenario_01_allows_the_review_agent(self) -> None:
        # SKILL-SPEC-AC01: scenario 01 forbids interview subagents but not the
        # spec review a full-lane draft needs; questions are counted only
        # up to the spec_review move (later ones are po findings and approval).
        agent = checks("01-vague-idea-asks", "subagent")[0]
        for name in ("spec-reviewer", "specone:spec-reviewer"):
            with self.subTest(name=name):
                self.assertIsNone(re.fullmatch(agent["name"], name))
        self.assertIsNotNone(re.fullmatch(agent["name"], "general-purpose"))
        move = 'specone state set EXPORT-CSV spec_review --by specone --note "draft written" --json'
        for stem in ("01-vague-idea-asks", "05-valid-draft"):
            with self.subTest(scenario=stem):
                metric = checks(stem, "metrics_entries")[0]
                self.assertTrue(metric["equals_questions"])
                self.assertEqual(metric["before"]["tool"], "Bash")
                self.assertRegex(move, metric["before"]["match"])
        readme = normalize(README.read_text(encoding="utf-8"))
        self.assertIn("`before`", readme)

    def test_SKILL_SPEC_AC04_scenario_05_checks_the_move_not_the_end_state(self) -> None:
        # SKILL-SPEC-AC04: a correct run may go on to approval, so scenario 05 checks
        # the history entry to spec_review, not the final state.
        history = checks("05-valid-draft", "history")
        self.assertEqual(len(history), 1)
        self.assertEqual((history[0]["spec"], history[0]["to"]), ("*", "spec_review"))
        for check in checks("05-valid-draft", "command"):
            with self.subTest(run=check["run"]):
                self.assertNotIn("json_match", check)

    def test_SKILL_SPEC_AC02_brainstorm_checks_the_answered_turn(self) -> None:
        # SKILL-SPEC-AC02: scenario 03 checks the message the pick answer replied to
        # (`answered_by`), not a `turn` number; the README defines the selector.
        rule = scenarios()["03-brainstorm"]["user_script"]["answers"][0]["when"]
        turn_checks = checks("03-brainstorm", "transcript")
        self.assertEqual(len(turn_checks), 3)
        for check in turn_checks:
            with self.subTest(check=check["match"]):
                self.assertNotIn("turn", check)
                self.assertEqual(check["answered_by"], rule)
        readme = normalize(README.read_text(encoding="utf-8"))
        self.assertIn("`answered_by`", readme)

    def test_SKILL_SPEC_AC05_lane_refusal_is_proved_by_order(self) -> None:
        # SKILL-SPEC-AC05: scenario 08 proves the refusal was handled (quick, then
        # full), accepts any actual over the max, and shows the refusal; 07 checks
        # the full lane was set by a call, not by default.
        order = checks("08-lane-refused", "order")[0]
        self.assertRegex("specone lane TODO-IMPORTANT quick --json", order["first"]["match"])
        self.assertRegex("specone lane TODO-IMPORTANT full --json", order["then"]["match"])
        self.assertNotRegex("specone lane TODO-IMPORTANT quick --json", order["then"]["match"])
        limit, refusal = checks("08-lane-refused", "transcript")
        for actual in (3, 4, 12):
            with self.subTest(actual=actual):
                line = f"`quick.max_acs`: max 2, the draft has {actual}."
                self.assertTrue(transcript_passes(limit, line))
        self.assertFalse(transcript_passes(limit, "`quick.max_acs`: max 2, the draft has 2."))
        stays = "The CLI refused quick; it stays in the full lane."
        self.assertTrue(transcript_passes(refusal, stays))
        full = checks("07-too-large", "tool_call")[0]
        self.assertRegex("specone lane ADMIN-EXPORT full --json", full["match"])
        self.assertEqual(full["min"], 1)

    def test_SKILL_SPEC_AC05_readme_seed_row_matches_the_seed(self) -> None:
        # SKILL-SPEC-AC05: the README row of export-csv-spec matches the seed
        # (2 ACs, app `proj`), which later steps' evals rely on.
        readme = README.read_text(encoding="utf-8")
        row = next(line for line in readme.splitlines() if line.startswith("| `export-csv-spec`"))
        self.assertIn("2 ACs", row)
        self.assertIn("app `proj`", row)
        seed = SEEDS / "export-csv-spec" / "specs" / "features" / "export-csv" / "spec.md"
        text = seed.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^### EXPORT-CSV-AC\d{2}:", text, re.M)), 2)
        self.assertIn("app: proj", text)


class E2EFixesTest(ProjectCase):
    """SKILL-SPEC-AC04, AC05: fixes from the Step 1.5 end-to-end check."""

    def test_SKILL_SPEC_AC05_finish_scopes_next_to_the_spec(self) -> None:
        # SKILL-SPEC-AC05: once the run has a spec ID, Finish asks `specone next <ID>`,
        # so another spec that waits cannot take the one next step.
        finish = normalize(section(skill_text(), "Finish"))
        self.assertIn("run `specone next <ID> --json` instead", finish)
        self.assertIn("unknown ID", finish)

    def test_SKILL_SPEC_AC05_next_with_id_names_that_spec(self) -> None:
        # SKILL-SPEC-AC05: spec A waits for developer review and spec B was just
        # approved; plain `next` names A, `next B` names B (what Finish shows).
        proj = self.project()
        self.drafted(proj, "EXPORT-CSV", 2)
        self.run_json(proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "specone")
        (proj / "specs" / "features" / "export-csv" / "review-request.md").write_text(
            "# Review request\n", encoding="utf-8"
        )
        path = self.drafted(proj, "IMPORT-CSV", 2)
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("- [ ] Should done todos be in the file?\n", ""), "utf-8")
        self.run_json(proj, "state", "set", "IMPORT-CSV", "spec_review", "--by", "specone")
        self.assertTrue(self.run_json(proj, "approve", "IMPORT-CSV", "--by", "anna")["approved"])
        self.assertEqual(self.run_json(proj, "next")["spec_id"], "EXPORT-CSV")
        scoped = self.run_json(proj, "next", "IMPORT-CSV")
        self.assertEqual(scoped["spec_id"], "IMPORT-CSV")
        self.assertIn("IMPORT-CSV", scoped["command"])

    def test_SKILL_SPEC_AC04_spec_review_move_skips_a_spec_already_there(self) -> None:
        # SKILL-SPEC-AC04: step 8 reads the state first and skips the move when the
        # spec is already in spec_review (a reopened spec), because the CLI refuses
        # spec_review -> spec_review; it then goes on to the review, not to Finish.
        step8 = normalize(section(skill_text(), "New spec").split("8. **Move to review.**")[1])
        self.assertIn("`specone state get <ID> --json`", step8)
        self.assertIn("already `spec_review`, skip the move", step8)
        self.assertLess(step8.find("skip the move"), step8.find(SPEC_REVIEW_CALL))
        proj = self.project()
        self.drafted(proj, "EXPORT-CSV", 2)
        self.run_json(proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "specone")
        again = self.run_json(
            proj, "state", "set", "EXPORT-CSV", "spec_review", "--by", "specone", code=1
        )
        self.assertEqual([r["code"] for r in again["refusals"]], ["not_allowed"])


if __name__ == "__main__":
    unittest.main()
