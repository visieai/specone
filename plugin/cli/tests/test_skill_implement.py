"""Tests for the internal implement step and its two agents (spec: SKILL-IMPLEMENT).

Every test name carries the AC it covers. What a model writes and decides is
proved by the agent evals in `evals/implement/` (D0022), which need a live AI
tool and the agent runner (QA-MASS-AC04). These tests check what is
deterministic: the skill and agent text, the eval scenarios and seeds, and
that every CLI call the skill relies on answers the way the skill says, on
seeded projects in temporary git repositories.

AC IDs of the made-up eval specs `TODO-IMPORTANT` and `EXPORT-CSV` are built
with `todo_ac()` and `csv_ac()`, never written out, so the trace does not read
them as mentions of real specs.
"""

from __future__ import annotations

import fnmatch
import json
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Any

from specone.frontmatter import parse_frontmatter
from specone.project import load_project
from specone.spec import load_specs
from specone.state import STATES
from specone.trace import DEFAULT_TEST_GLOBS
from specone.workflow import load_design
from tests.eval_kinds import runner_kinds
from tests.flow_support import parts_text, portable_skill_text, with_parts
from tests.git_support import commit_all, git
from tests.test_plugin_files import is_internal, normalize, shared_blocks, skill_fields
from tests.test_skill_spec import ProjectCase, section, specone

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILL = REPO / "plugin" / "skills" / "implement" / "SKILL.md"
AGENTS = REPO / "plugin" / "agents"
TEST_WRITER = AGENTS / "test-writer.md"
IMPLEMENTER = AGENTS / "implementer.md"
PORTABLE = CLI_DIR / "src" / "specone" / "templates" / "skills" / "specone-implement"
EVALS = REPO / "evals" / "implement"
SEEDS = REPO / "evals" / "seeds"
FIXTURES = REPO / "evals" / "mass" / "fixtures"
SPEC = REPO / "specs" / "features" / "skill-implement" / "spec.md"
README = REPO / "evals" / "README.md"
NODE = shutil.which("node") is not None and shutil.which("npm") is not None
NEW_SEEDS = (
    "node-test-script",
    "todo-important-design",
    "todo-important-tests",
    "todo-important-collection-error",
    "todo-important-already-works",
    "todo-important-host-plan",
)
SUPPORTED_SETUP = {"init", "seeds", "states", "commands"}
RUNNER_KINDS = runner_kinds()  # the runner's one list (QA-MASS-AC04)
UNSUPPORTED_KEYS = {"base_unchanged", "summary_max_words", "uncommitted"}
SETUP_COMMIT = "git add -A && git commit -qm 'eval: setup'"
ENTER_CALL = '`specone state set <ID> implementing --by specone --note "start" --json`'
# The target comes from `specone next` (state.py: only `blocked_from`, `spec_review`
# or `cancelled` leave `blocked`).
RETURN_CALL = "`specone state set <ID> <target> --by specone --note - --json` (stdin: <answer>)"
BLOCK_CALL = "`specone state set <ID> blocked --question - --json` (stdin: <text>)"
RED_CALL = "`specone testrun <ID> --phase red --json`"
GREEN_CALL = "`specone testrun <ID> --phase green --json`"
TODO = "TODO-IMPORTANT"
TODO_DESIGN = "specs/features/todo-important/design.md"
CODE = """\
function markImportant(todo) {
  return { ...todo, important: true };
}

function sortTodos(list) {
  return [...list.filter((t) => t.important), ...list.filter((t) => !t.important)];
}

module.exports = { markImportant, sortTodos };
"""


def todo_ac(number: int) -> str:
    """Builds an AC ID of the made-up eval spec `TODO-IMPORTANT`.

    Args:
        number: The AC number.

    Returns:
        The AC ID.
    """
    return f"{TODO}-AC{number:02d}"


def csv_ac(number: int) -> str:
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
    return with_parts(path)


def skill_text() -> str:
    """Reads the implement skill.

    Returns:
        The full `SKILL.md` text.
    """
    return read(SKILL)


def steps() -> str:
    """Returns the skill's Steps section, whitespace collapsed.

    Returns:
        The normalized section text.
    """
    return normalize(section(skill_text(), "Steps") + "\n" + parts_text(SKILL))


def agent_fields(path: Path) -> tuple[dict[str, Any], str]:
    """Reads an agent file.

    Args:
        path: The agent file.

    Returns:
        The front matter fields and the body after it.

    Raises:
        AssertionError: When the file has no front matter.
    """
    text = read(path)
    front = parse_frontmatter(text)
    if front is None:
        raise AssertionError("no front matter")
    return dict(front.values), text.split("\n---\n", 1)[1]


def envelope(body: str) -> dict[str, Any]:
    """Parses the JSON return block of an agent body.

    Args:
        body: The agent body.

    Returns:
        The parsed example envelope.

    Raises:
        AssertionError: When there is no JSON block.
    """
    block = re.search(r"```json\n(.*?)```", body, re.S)
    if block is None:
        raise AssertionError("no JSON block")
    data: dict[str, Any] = json.loads(block.group(1))
    return data


def backticked_after(text: str, lead: str) -> list[str]:
    """Lists the backticked items of the sentence that starts with `lead`.

    Args:
        text: Normalized text.
        lead: The words that start the sentence.

    Returns:
        The backticked items, in order, up to the sentence's first `(`.

    Raises:
        AssertionError: When the sentence is missing.
    """
    start = text.find(lead)
    if start < 0:
        raise AssertionError(f"no sentence {lead!r}")
    rest = text[start + len(lead) :]
    return re.findall(r"`([^`]+)`", rest.split("(", 1)[0])


def signatures() -> list[str]:
    """Lists the error signatures the CLI marks as `collection_error` (CLI-WORKFLOW-AC04).

    Since the owner plan of 2026-12-02 (D1) the CLI, not the skill, detects a red
    run that failed at collection or import; the skill reads `run.collection_error`.

    Returns:
        The signature strings.
    """
    return [
        "ERROR collecting",
        "errors during collection",
        "Failed to import test module",
        "Cannot find module",
        "ERR_MODULE_NOT_FOUND",
        "Test suite failed to run",
    ]


def scenarios() -> dict[str, dict[str, Any]]:
    """Loads every implement eval scenario.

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
    """Lists the AC IDs the SKILL-IMPLEMENT spec defines.

    Returns:
        The IDs in spec order.
    """
    return re.findall(r"^### (SKILL-IMPLEMENT-AC\d{2}):", read(SPEC), re.MULTILINE)


class ImplementCase(ProjectCase):
    """A seeded git project brought to a state as the eval runner does."""

    def seeded(self, *seeds: str, fixture: str = "node-npm-next") -> Path:
        """Copies a fixture and seeds, commits, runs init and stack detect, commits.

        Args:
            *seeds: Seed folder names from `evals/seeds/`.
            fixture: The mass fixture name.

        Returns:
            The project folder, on branch `main` with a clean tree.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        proj = tmp / "proj"
        shutil.copytree(FIXTURES / fixture, proj, ignore=shutil.ignore_patterns("expected.json"))
        for seed in seeds:
            shutil.copytree(SEEDS / seed, proj, dirs_exist_ok=True)
        git(proj, "init", "-q", "-b", "main")
        commit_all(proj, "fixture")
        self.run_json(proj, "init")
        self.run_json(proj, "stack", "detect", "--write", "--confirmed")
        commit_all(proj, "eval: setup")
        return proj

    def to_state(self, proj: Path, spec_id: str, state: str, lane: str = "full") -> None:
        """Brings a spec to a state with approve and forced moves.

        Args:
            proj: The project folder.
            spec_id: The spec ID.
            state: The target pipeline state.
            lane: The lane to set first.
        """
        self.run_json(proj, "lane", spec_id, lane)
        self.run_json(proj, "state", "set", spec_id, "spec_review", "--by", "eval")
        self.run_json(proj, "approve", spec_id, "--by", "eval")
        pipeline = list(STATES[: STATES.index("done") + 1])
        for step in pipeline[pipeline.index("approved") + 1 : pipeline.index(state) + 1]:
            self.run_json(
                proj, "state", "set", spec_id, step, "--by", "eval", "--note", "setup", "--force"
            )

    def move(self, proj: Path, target: str, *extra: str, code: int = 0) -> dict[str, Any]:
        """Runs the skill's `state set` call for `TODO-IMPORTANT`.

        Args:
            proj: The project folder.
            target: The target state.
            *extra: More arguments.
            code: The expected exit code.

        Returns:
            The parsed JSON.
        """
        return self.run_json(
            proj, "state", "set", TODO, target, "--by", "specone", *extra, code=code
        )


# --- AC01 -------------------------------------------------------------------


class TextAC01Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC01: feature branch, safe start, never push."""

    def test_FRICTION_FIXES_AC03_import_rule_in_every_copy(self) -> None:
        for path in (SKILL, PORTABLE / "SKILL.md"):
            with self.subTest(path=path.name):
                flat = " ".join(read(path).split())
                for words in (
                    "import inside the test",
                    "a stub module that fails",
                    "collection error, not a valid red run",
                    "Vite/Vitest",
                    "use a stub module there",
                ):
                    self.assertIn(words, flat)

    def test_SKILL_IMPLEMENT_AC01_skill_is_final_internal_step(self) -> None:
        # SKILL-IMPLEMENT-AC01: no draft note; internal step front matter; shared
        # blocks and the finish-step block; the portable rule; the generated copy
        # ships both agent files as references.
        text = skill_text()
        self.assertNotIn("DRAFT", text)
        fields, metadata = skill_fields(text)
        self.assertEqual(
            set(fields), {"name", "description", "user-invocable", "license", "metadata"}
        )
        self.assertEqual(fields["name"], "implement")
        self.assertEqual(metadata, {"spec": "SKILL-IMPLEMENT"})
        self.assertLessEqual(len(str(fields["description"])), 1024)
        self.assertTrue(is_internal(text))
        flat = normalize(text)
        blocks = shared_blocks()
        for name in ("find-cli", "python-check", "secret-files", "finish-step"):
            with self.subTest(block=name):
                self.assertIn(blocks[name], flat)
        self.assertIn(
            "If this skill is named `specone-implement`, write each `/specone:<name>` command as "
            "the skill `specone-<name>`.",
            flat,
        )
        copy = (PORTABLE / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(copy, portable_skill_text("implement"))
        for agent in (TEST_WRITER, IMPLEMENTER):
            with self.subTest(agent=agent.name):
                self.assertEqual(read(PORTABLE / "references" / agent.name), read(agent))

    def test_SKILL_IMPLEMENT_AC01_skill_branch_rules(self) -> None:
        # SKILL-IMPLEMENT-AC01: the three git checks, the branch name, write nothing
        # and ask when not git or dirty, the specone-own-paths suggestion, the entry
        # move through the CLI, and the wrong-state route.
        text = steps()
        for needle in (
            # SKILL-IMPLEMENT-AC01 (v0.8.0, CLI-WORKFLOW-AC09): the CLI picks and
            # switches the branch; the skill never chooses git commands itself.
            "Run `specone branch <ID> --json`",
            "`feat/<id-lower>`, or `fix/<id-lower>` for a fix",
            "never choose or switch the branch yourself",
            "`git branch --show-current`",
            "not a git repository: write nothing",
            # SKILL-IMPLEMENT-AC01 (item 5; owner plan 2026-12-02, C1): specone's own
            # paths are committed first; the user's paths come along, untouched, and
            # nothing is asked.
            "Its `spec_paths`",
            "commit exactly those on the new branch first",
            "Its `user_paths` are the user's",
            "never stage, commit or undo them",
            "Never commit on the base branch",
            ENTER_CALL,
            "`specone next --json`",
            '`specone stack detect --app <app> --test-command "<cmd>" --json`',
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_SKILL_IMPLEMENT_AC01_commits_keep_proof_and_progress(self) -> None:
        # SKILL-IMPLEMENT-AC01 (recheck round 3): every commit stages the state file
        # (a git reset keeps the recorded runs) and a code task's commit checks off
        # its task (a resumed run never redoes it).
        flat = normalize(skill_text())
        self.assertIn("Every commit also stages `<spec folder>/state.json`", flat)
        self.assertIn(
            "Commit each finished code task, with its line checked off (`- [ ]` to "
            "`- [x]`) in `design.md` in the same commit",
            flat,
        )

    def test_SKILL_IMPLEMENT_AC01_never_push(self) -> None:
        # SKILL-IMPLEMENT-AC01: `git push` appears in the skill and the agents only
        # as a prohibition.
        for path in (SKILL, TEST_WRITER, IMPLEMENTER):
            body = normalize(read(path))
            self.assertRegex(body, r"(?i)never .{0,40}push|push.{0,10}never")
            for sentence in re.split(r"(?<=[.;:])\s", body):
                if re.search(r"git push|\bpush\b", sentence):
                    with self.subTest(path=path.name, sentence=sentence):
                        self.assertRegex(sentence, r"(?i)\b(never|not|no)\b")


class CliContractAC01Test(ImplementCase):
    """SKILL-IMPLEMENT-AC01: the branch and the entry move work as the skill says."""

    def test_SKILL_IMPLEMENT_AC01_enters_implementing_on_feature_branch(self) -> None:
        # SKILL-IMPLEMENT-AC01: from a clean planned spec, switch -c then the entry
        # move; main keeps its tip; the state commit lands on the feature branch.
        proj = self.seeded("todo-important-spec", "todo-important-design")
        self.to_state(proj, TODO, "planned")
        commit_all(proj, "eval: planned")
        self.assertEqual(git(proj, "status", "--porcelain"), "")
        tip = git(proj, "rev-parse", "main")
        git(proj, "switch", "-q", "-c", "feat/todo-important")
        moved = self.move(proj, "implementing", "--note", "start")
        self.assertEqual((moved["from"], moved["to"]), ("planned", "implementing"))
        commit_all(proj, f"chore: start\n\nSpec: {TODO}\nTask: 1.1")
        self.assertEqual(git(proj, "branch", "--show-current"), "feat/todo-important")
        self.assertEqual(git(proj, "rev-parse", "main"), tip)
        self.assertNotEqual(git(proj, "rev-parse", "HEAD"), tip)

    def test_SKILL_IMPLEMENT_AC01_dirty_tree_is_seen(self) -> None:
        # SKILL-IMPLEMENT-AC01: after a setup commit the tree is clean; one edit (eval
        # 02) shows in `git status --porcelain`, which is what makes the skill ask.
        proj = self.seeded("todo-important-spec", "todo-important-design")
        self.assertEqual(git(proj, "status", "--porcelain"), "")
        (proj / "src" / "lib" / "price.ts").write_text("// edited\n", encoding="utf-8")
        self.assertIn("src/lib/price.ts", git(proj, "status", "--porcelain"))


# --- AC02 -------------------------------------------------------------------


class TextAC02Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC02: tests for every AC, test files only."""

    def test_SKILL_IMPLEMENT_AC02_test_patterns_match_trace(self) -> None:
        # SKILL-IMPLEMENT-AC02: the skill's test-file patterns equal CLI-TRACE's
        # defaults, so "only test files changed" means what trace means.
        found = backticked_after(steps(), "A test file is one that matches")
        self.assertEqual(tuple(found), DEFAULT_TEST_GLOBS)
        self.assertIn("the spec's `tests` globs", steps())

    def test_SKILL_IMPLEMENT_AC02_test_writer_edits_tests_only(self) -> None:
        # SKILL-IMPLEMENT-AC02: test-writer tools without Agent, maxTurns, no draft
        # note, the test-files-only rule, AC IDs in tests, and the envelope.
        fields, body = agent_fields(TEST_WRITER)
        self.assertEqual(fields["name"], "test-writer")
        self.assertEqual(fields["tools"], "Read, Grep, Glob, Edit, Write, Bash")
        self.assertEqual(fields["model"], "inherit")
        self.assertNotIn("DRAFT", read(TEST_WRITER))
        flat = normalize(body)
        for needle in (
            "Write and edit test files only.",
            "Never touch non-test code",
            "names its AC ID",
            "Return only this JSON",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        data = envelope(body)
        self.assertEqual(set(data), {"status", "summary", "task", "tests", "already_passing"})
        self.assertEqual(set(data["tests"][0]), {"file", "name", "ac", "red_reason"})

    def test_SKILL_IMPLEMENT_AC02_skill_checks_trace_and_diff(self) -> None:
        # SKILL-IMPLEMENT-AC02: after the test tasks, trace for every AC and the
        # changed-paths check; only the agent's changes are undone.
        text = steps()
        for needle in (
            "`specone trace <ID> --json`",
            "`git diff --name-only`",
            "`git ls-files --others --exclude-standard`",
            "Write failing tests",
            "never the user's",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)


class CliContractAC02Test(ImplementCase):
    """SKILL-IMPLEMENT-AC02: the tests seed traces every AC."""

    def test_SKILL_IMPLEMENT_AC02_seed_tests_trace_every_ac(self) -> None:
        # SKILL-IMPLEMENT-AC02: with the tests seed, trace shows both ACs tested, in
        # a file that matches the skill's patterns.
        proj = self.seeded("todo-important-spec", "todo-important-tests")
        data = self.run_json(proj, "trace", TODO)
        spec = data["specs"][0]
        self.assertEqual((spec["tested"], spec["total"]), (2, 2))
        files = {t["file"] for a in spec["acs"] for t in a["tests"]}
        self.assertEqual(files, {"src/todos/important_test.js"})
        for check in checks("04-tests-for-every-ac", "command"):
            with self.subTest(check=check["run"]):
                self.assertEqual(check["json"], {"specs.0.tested": 2})


# --- AC03 -------------------------------------------------------------------


class TextAC03Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC03: red for the right reason, at most 3 attempts."""

    def test_SKILL_IMPLEMENT_AC03_three_attempts_and_already_exists(self) -> None:
        # SKILL-IMPLEMENT-AC03: the red call, 3 attempts then ask, the already-passing
        # report, never weaken a test, valid red before code.
        text = steps()
        for needle in (
            RED_CALL,
            "At most 3 red attempts in total",
            '"behavior may already exist"',
            "Never weaken the test.",
            "`run.output_tail`",
            "a valid red run",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertIn("`run.collection_error`", text)

    def test_SKILL_IMPLEMENT_AC03_test_writer_loads_code_inside_test(self) -> None:
        # SKILL-IMPLEMENT-AC03: a missing module must become an assertion failure,
        # and the old rule that let a missing-name error count is gone.
        _, body = agent_fields(TEST_WRITER)
        flat = normalize(body)
        self.assertIn("inside the test", flat)
        self.assertIn("assertion", flat)
        self.assertNotIn("make sure the error is about that missing name", flat)
        self.assertIn('"behavior may already exist"', flat)
        # SKILL-IMPLEMENT-AC03 (recheck round 3): a changed AC's old tests change first.
        self.assertIn(
            "changed in a change request: update those tests to the new AC text so they fail now",
            flat,
        )


@unittest.skipUnless(NODE, "needs node and npm")
class CliContractAC03Test(ImplementCase):
    """SKILL-IMPLEMENT-AC03: real red output against the skill's signatures."""

    def red_tail(self, *seeds: str) -> tuple[dict[str, Any], str]:
        """Records a red run on a seeded implementing spec.

        Args:
            *seeds: Seeds on top of the spec and the test script.

        Returns:
            The run and its output tail.
        """
        proj = self.seeded("node-test-script", "todo-important-spec", *seeds)
        self.to_state(proj, TODO, "implementing")
        code, out, _ = specone(proj, "testrun", TODO, "--phase", "red", "--json")
        run = json.loads(out)["run"]
        self.assertEqual(code, 0 if run["matched"] else 1, out)
        return run, str(run["output_tail"])

    def test_SKILL_IMPLEMENT_AC03_collection_error_signature(self) -> None:
        # SKILL-IMPLEMENT-AC03 (owner plan 2026-12-02, D1): the skill reads
        # `run.collection_error` (the CLI's load and import signatures) and still
        # rejects a `SyntaxError` in the test file itself. The seed's Node syntax
        # error is not one of the CLI signatures, so the skill's own rule covers it.
        run, tail = self.red_tail("todo-important-design", "todo-important-collection-error")
        self.assertEqual(run["command"], "npm test")
        self.assertIn("SyntaxError", tail)
        if not run["collection_error"]:
            self.assertIn("a `SyntaxError` or failures only in other tests", steps())
        self.assertIn("`run.collection_error`", steps())

    def test_SKILL_IMPLEMENT_AC03_assertion_red_has_no_signature(self) -> None:
        # SKILL-IMPLEMENT-AC03: the tests seed fails red on assertions only: no
        # signature, ERR_ASSERTION present, both ACs failing.
        run, tail = self.red_tail("todo-important-design", "todo-important-tests")
        self.assertTrue(run["matched"])
        self.assertFalse(run["collection_error"])
        self.assertIn("ERR_ASSERTION", tail)
        self.assertEqual([s for s in signatures() if s in tail], [])
        self.assertRegex(tail, r"fail 2")

    def test_SKILL_IMPLEMENT_AC03_already_works_seed_passes_one_test(self) -> None:
        # SKILL-IMPLEMENT-AC03: with the already-works code, the AC01 test passes on
        # red and the AC02 test fails: the "behavior may already exist" case.
        run, tail = self.red_tail("todo-important-tests", "todo-important-already-works")
        self.assertTrue(run["matched"])
        self.assertRegex(tail, r"pass 1")
        self.assertRegex(tail, r"fail 1")
        self.assertRegex(tail, rf"✔ {todo_ac(1)}")


# --- AC04 -------------------------------------------------------------------


class TextAC04Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC04: tests untouched, scope lock, blocked asks."""

    def test_SKILL_IMPLEMENT_AC04_implementer_never_edits_tests(self) -> None:
        # SKILL-IMPLEMENT-AC04: implementer tools without Agent, no draft note, never
        # edits tests, stays in Files to change, blocked with `test`.
        fields, body = agent_fields(IMPLEMENTER)
        self.assertEqual(fields["name"], "implementer")
        self.assertEqual(fields["tools"], "Read, Grep, Glob, Edit, Write, Bash")
        self.assertEqual(fields["model"], "inherit")
        self.assertNotIn("DRAFT", read(IMPLEMENTER))
        flat = normalize(body)
        for needle in (
            "**Never edit test files**",
            "Files to change",
            "return `blocked`",
            '"test"',
            "Return only this JSON",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        data = envelope(body)
        self.assertEqual(set(data), {"status", "summary", "task", "files_changed", "tests_passing"})

    def test_SKILL_IMPLEMENT_AC04_scope_lock_and_blocked_text(self) -> None:
        # SKILL-IMPLEMENT-AC04: undo then ask; only a yes widens Files to change;
        # blocked shows reason and question, records with --question, returns with
        # --note (P14-20).
        text = steps()
        for needle in (
            "a test file changed: undo that change and start a fresh implementer",
            "`design.files[].path`",
            # SKILL-IMPLEMENT-AC04 (item 38): a yes goes to the plan step via build.
            "return status `replan` with `reason`",
            "Never add the row to `design.md` yourself",
            "show `reason` and `question`",
            BLOCK_CALL,
            RETURN_CALL,
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        for line in skill_text().splitlines():
            if "blocked" in line and "implementing --by specone" in line:
                self.assertIn("--note", line)


class CliContractAC04Test(ImplementCase):
    """SKILL-IMPLEMENT-AC04: the scope list and the blocked return."""

    def test_SKILL_IMPLEMENT_AC04_scope_lock_matches_design_parser(self) -> None:
        # SKILL-IMPLEMENT-AC04: the CLI's Files to change parser on the design seed
        # gives exactly one file, under src/todos/, with both ACs.
        proj = self.seeded("todo-important-spec", "todo-important-design")
        specs, _ = load_specs(load_project(str(proj)))
        spec = next(s for s in specs if s.id == TODO)
        design = load_design(spec)
        assert design is not None
        self.assertEqual(design.files, [("src/todos/important.js", [todo_ac(1), todo_ac(2)])])
        except_globs = checks("12-scope-lock", "unchanged")[0]["except"]
        self.assertNotIn("test/**", except_globs)
        self.assertIn("src/todos/**", except_globs)

    def test_SKILL_IMPLEMENT_AC04_blocked_return_needs_note(self) -> None:
        # SKILL-IMPLEMENT-AC04: leaving blocked without --note exits 2; with the
        # answer as the note the spec is back in implementing.
        proj = self.seeded("todo-important-spec", "todo-important-design")
        self.to_state(proj, TODO, "implementing")
        self.run_json(proj, "state", "set", TODO, "blocked", "--question", "Is the test wrong?")
        refused = self.move(proj, "implementing", code=2)
        self.assertIn("--note", json.dumps(refused))
        back = self.move(proj, "implementing", "--note", "The test is wrong; fixed it.")
        self.assertEqual(back["to"], "implementing")


# --- AC05 -------------------------------------------------------------------


class TextAC05Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC05: green with the red command, trailers, retry limit."""

    def test_SKILL_IMPLEMENT_AC05_green_text_and_trailers(self) -> None:
        # SKILL-IMPLEMENT-AC05: the green call has no --cmd; every --cmd line says
        # never or names the red run's; trailers; 3 green failures; check-off.
        text = skill_text()
        flat = steps()
        for needle in (
            GREEN_CALL,
            "(see **Commits**",
            "After 3 failed green runs, stop in `implementing`",
            "Never force.",
            "(`- [ ]` to `- [x]`)",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        for line in text.splitlines():
            if "--cmd" in line:
                with self.subTest(line=line):
                    self.assertRegex(line, r"(?i)never|exactly the red run|same command")

    def test_SKILL_IMPLEMENT_AC05_target_state_by_lane(self) -> None:
        # SKILL-IMPLEMENT-AC05: reviewing for the full lane, verifying for the quick
        # lane, and the step result names both.
        flat = steps()
        self.assertIn(
            "`specone state set <ID> reviewing` (full lane) or `verifying` (quick lane) "
            '`--by specone --note "green" --json`',
            flat,
        )
        finish = normalize(section(skill_text(), "Finish"))
        # v0.31: review runs next in both lanes (quick lane: in `verifying`).
        self.assertIn('"next": "review"}`', finish)

    def test_SKILL_IMPLEMENT_AC05_force_only_in_fix_mode(self) -> None:
        # SKILL-IMPLEMENT-AC05: --force appears only for the fix-mode move or as a
        # prohibition.
        for line in skill_text().splitlines():
            if "--force" in line:
                with self.subTest(line=line):
                    self.assertRegex(line, r"(?i)never|no behavior change|fix mode|<next>")


@unittest.skipUnless(NODE, "needs node and npm")
class CliContractAC05Test(ImplementCase):
    """SKILL-IMPLEMENT-AC05: the green guard and the check-off count."""

    def red_then_code(self) -> Path:
        """Seeds the tests, records red with the configured command, adds the code.

        Returns:
            The project folder, spec in implementing.
        """
        proj = self.seeded("node-test-script", "todo-important-spec", "todo-important-design")
        shutil.copytree(SEEDS / "todo-important-tests", proj, dirs_exist_ok=True)
        self.to_state(proj, TODO, "implementing")
        self.assertTrue(self.run_json(proj, "testrun", TODO, "--phase", "red")["run"]["matched"])
        (proj / "src" / "todos" / "important.js").write_text(CODE, encoding="utf-8")
        return proj

    def test_SKILL_IMPLEMENT_AC05_green_same_command(self) -> None:
        # SKILL-IMPLEMENT-AC05: a green run with another --cmd passes but the move is
        # refused (red_green_missing); green with the configured command moves on.
        proj = self.red_then_code()
        self.run_json(proj, "testrun", TODO, "--phase", "green", "--cmd", "true")
        refused = self.move(proj, "reviewing", "--note", "green", code=1)
        self.assertIn("red_green_missing", json.dumps(refused))
        run = self.run_json(proj, "testrun", TODO, "--phase", "green")["run"]
        self.assertTrue(run["matched"])
        self.assertEqual(run["command"], "npm test")
        moved = self.move(proj, "reviewing", "--note", "green")
        self.assertEqual(moved["to"], "reviewing")

    def test_SKILL_IMPLEMENT_AC05_check_off_counts_and_trailers(self) -> None:
        # SKILL-IMPLEMENT-AC05: a `- [x]` check-off raises tasks_done in status; a
        # commit with the skill's trailers shows them in the eval 08 log check.
        proj = self.red_then_code()
        design = proj / TODO_DESIGN
        design.write_text(read(design).replace("- [ ] 1.1", "- [x] 1.1", 1), encoding="utf-8")
        status = self.run_json(proj, "status")
        row = next(s for s in status["specs"] if s["id"] == TODO)
        self.assertEqual((row["tasks_done"], row["tasks_total"]), (1, 2))
        git(proj, "switch", "-q", "-c", "feat/todo-important")
        commit_all(proj, f"feat({TODO}): important todos\n\nTask: 1.2")
        log = git(proj, "log", "main..feat/todo-important", "--format=%B")
        for check in checks("08-green-and-trailers", "command"):
            if "output_match" in check:
                with self.subTest(check=check["output_match"]):
                    self.assertRegex(log, check["output_match"])


# --- AC06 -------------------------------------------------------------------


class TextAC06Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC06: the quick lane."""

    def test_SKILL_IMPLEMENT_AC06_quick_section_order_and_outgrown(self) -> None:
        # SKILL-IMPLEMENT-AC06: tests, then the red run, then code, then green; the
        # D0017 limits return outgrown; no design.md.
        quick = normalize(section(skill_text(), "Quick lane"))
        order = [quick.find(n) for n in ("tests first", "red run", "then the code", "green")]
        self.assertNotIn(-1, order, order)
        self.assertEqual(order, sorted(order))
        for needle in (
            "`specone lane <ID> quick --check --json`",
            "never count files yourself",
            "`outgrown`",
            "No `design.md`",
            "`specone trace <ID> --json`",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, quick)


@unittest.skipUnless(NODE, "needs node and npm")
class CliContractAC06Test(ImplementCase):
    """SKILL-IMPLEMENT-AC06: a quick-lane spec runs without a design."""

    def test_SKILL_IMPLEMENT_AC06_quick_lane_red_then_green(self) -> None:
        # SKILL-IMPLEMENT-AC06: approved quick spec enters implementing with no
        # design.md, records red, then green, then moves to verifying.
        proj = self.seeded("node-test-script", "todo-important-spec")
        self.to_state(proj, TODO, "approved", lane="quick")
        self.assertFalse((proj / TODO_DESIGN).exists())
        self.move(proj, "implementing", "--note", "start")
        shutil.copytree(SEEDS / "todo-important-tests", proj, dirs_exist_ok=True)
        self.assertEqual(self.run_json(proj, "trace", TODO)["specs"][0]["tested"], 2)
        self.assertTrue(self.run_json(proj, "testrun", TODO, "--phase", "red")["run"]["matched"])
        (proj / "src" / "todos" / "important.js").write_text(CODE, encoding="utf-8")
        self.assertTrue(self.run_json(proj, "testrun", TODO, "--phase", "green")["run"]["matched"])
        moved = self.move(proj, "verifying", "--note", "green")
        self.assertEqual(moved["to"], "verifying")


# --- AC07 -------------------------------------------------------------------


class TextAC07Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC07: one fresh agent per task, with handoff."""

    def test_SKILL_IMPLEMENT_AC07_agents_have_max_turns(self) -> None:
        # SKILL-IMPLEMENT-AC07: both agents set maxTurns 80 (IMPLEMENTER-WORDING-AC05),
        # return handoff at the tool-call limit, and keep summaries at 300 words.
        for path in (TEST_WRITER, IMPLEMENTER):
            fields, body = agent_fields(path)
            with self.subTest(agent=path.name):
                self.assertEqual(str(fields["maxTurns"]), "80")
                self.assertNotIn("Agent", str(fields["tools"]))
                flat = normalize(body)
                for needle in ("return `handoff`", "at most 300 words", '"done"', '"notes"'):
                    self.assertIn(needle, flat)

    def test_SKILL_IMPLEMENT_AC07_fresh_agent_rules(self) -> None:
        # SKILL-IMPLEMENT-AC07: context --task per task, over-budget split, only the
        # handoff note, the tool-call limit with its default, 300 words, handoff
        # on a turn limit, and the subagent names.
        text = steps()
        for needle in (
            "`specone context <ID> --task <n> --json`",
            "When `over_budget` is true, split the task",
            "`.specone/state/<ID>.handoff.md`",
            "`[agents] max_tool_calls` value (default 60)",
            "at most 300 words",
            "`specone handoff <ID> --note",
            "`specone:test-writer`",
            "`specone:implementer`",
            "fresh",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        inline = normalize(section(skill_text(), "Without subagents or hooks"))
        for name in ("test-writer", "implementer"):
            self.assertIn(f"`${{CLAUDE_PLUGIN_ROOT}}/agents/{name}.md`", inline)

    def test_SKILL_IMPLEMENT_AC07_host_plan_route(self) -> None:
        # SKILL-IMPLEMENT-AC07: with a host plan the separate agents and per-task
        # agents do not apply, but tests, red and green still do.
        text = steps()
        self.assertIn("Full lane with a host plan", text)
        self.assertIn("separate agents and one agent per task (AC07) do not apply", text)


class CliContractAC07Test(ImplementCase):
    """SKILL-IMPLEMENT-AC07: the eval 11 budget and the handoff note."""

    def budget(self) -> int:
        """Reads the `max_context_tokens` that eval 11 sets.

        Returns:
            The budget.

        Raises:
            AssertionError: When the scenario does not set one.
        """
        commands = " ".join(scenarios()["11-fresh-agent-per-task"]["setup"]["commands"])
        match = re.search(r"max_context_tokens = (\d+)", commands)
        if match is None:
            raise AssertionError("eval 11 sets no max_context_tokens")
        return int(match.group(1))

    def test_SKILL_IMPLEMENT_AC07_one_task_over_budget(self) -> None:
        # SKILL-IMPLEMENT-AC07: with the eval 11 budget, task 1.1 is under and task
        # 1.2 (which names the sample data) over; an unknown task exits 1.
        proj = self.seeded("export-csv-spec", "export-csv-design")
        config = proj / ".specone" / "config.toml"
        config.write_text(
            re.sub(
                r"(?m)^max_context_tokens = \d+$",
                f"max_context_tokens = {self.budget()}",
                read(config),
            ),
            encoding="utf-8",
        )
        self.to_state(proj, "EXPORT-CSV", "planned")
        under = self.run_json(proj, "context", "EXPORT-CSV", "--task", "1.1")
        over = self.run_json(proj, "context", "EXPORT-CSV", "--task", "1.2")
        self.assertFalse(under["over_budget"])
        self.assertTrue(over["over_budget"])
        self.assertIn("src/todos/sample-todos.json", {f["path"] for f in over["task"]["files"]})
        self.assertEqual(under["max_context_tokens"], self.budget())
        self.run_json(proj, "context", "EXPORT-CSV", "--task", "9.9", code=1)

    def test_SKILL_IMPLEMENT_AC07_split_task_numbers_parse(self) -> None:
        # SKILL-IMPLEMENT-AC07 (recheck round 1): an over-budget split names its
        # tasks `1.2.1`, `1.2.2`, numbers the design parser and `--task` accept.
        self.assertIn("(`1.2` becomes `1.2.1`, `1.2.2`)", steps())
        self.assertNotIn("1.2a", steps())
        proj = self.seeded("export-csv-spec", "export-csv-design")
        design = proj / "specs" / "features" / "export-csv" / "design.md"
        text = read(design)
        line = next(x for x in text.splitlines() if re.match(r"- \[ \] 1\.2 ", x))
        design.write_text(text.replace(line, line.replace(" 1.2 ", " 1.2.1 ", 1)), encoding="utf-8")
        self.to_state(proj, "EXPORT-CSV", "planned")
        out = self.run_json(proj, "context", "EXPORT-CSV", "--task", "1.2.1")
        self.assertEqual(out["task"]["id"], "1.2.1")

    def test_SKILL_IMPLEMENT_AC07_handoff_note_written(self) -> None:
        # SKILL-IMPLEMENT-AC07: specone handoff writes the note the next agent reads.
        proj = self.seeded("export-csv-spec", "export-csv-design")
        self.to_state(proj, "EXPORT-CSV", "implementing")
        out = self.run_json(
            proj, "handoff", "EXPORT-CSV", "--note", "agent stopped at its turn limit"
        )
        note = proj / ".specone" / "state" / "EXPORT-CSV.handoff.md"
        self.assertTrue(note.is_file(), out)
        self.assertIn("agent stopped at its turn limit", read(note))


# --- scenarios and seeds ----------------------------------------------------


class ScenarioTest(unittest.TestCase):
    """SKILL-IMPLEMENT-AC01 to AC07: eval scenarios and seeds."""

    def test_SKILL_IMPLEMENT_scenarios_are_valid(self) -> None:
        # SKILL-IMPLEMENT-AC01..AC07: 17 scenarios (17: per-task review); each parses,
        # names itself, covers
        # only this spec's ACs, runs 5 at 0.8, has no draft note, names existing
        # fixtures and seeds, uses only runner setup fields and check kinds, one
        # exact tool per check, no ^-anchored path regex, and max with a min.
        found = scenarios()
        self.assertEqual(len(found), 18)
        ids = set(spec_ac_ids())
        for stem, data in found.items():
            with self.subTest(scenario=stem):
                raw = read(EVALS / f"{stem}.toml")
                self.assertNotIn("DRAFT", raw)
                self.assertEqual(data["name"], stem)
                self.assertEqual(data["skill"], "implement")
                self.assertTrue(data["covers"] and set(data["covers"]) <= ids, data["covers"])
                self.assertEqual((data["runs"], data["pass_rate"]), (5, 0.8))
                self.assertTrue((FIXTURES / data["fixture"]).is_dir())
                setup = data.get("setup", {})
                self.assertLessEqual(set(setup), SUPPORTED_SETUP)
                for seed in setup.get("seeds", []):
                    self.assertTrue((SEEDS / seed).is_dir(), seed)
                for check in data["checks"]:
                    self.assertIn(check["kind"], RUNNER_KINDS)
                    self.assertFalse(set(check) & UNSUPPORTED_KEYS, check)
                    if "max" in check or "count_max" in check:
                        self.assertTrue("min" in check or "count_min" in check, check)
                    specs = [check]
                    if check["kind"] == "order":
                        specs = [check["first"], check["then"]]
                    for spec in specs:
                        if "tool" in spec:
                            self.assertRegex(spec["tool"], r"^[A-Za-z]+$")
                            if spec["tool"] in ("Write", "Edit", "Read"):
                                self.assertFalse(str(spec.get("match", "")).startswith("^"))
                    for key in ("match", "not_match", "pattern", "output_match"):
                        if key in check:
                            re.compile(check[key])

    def test_SKILL_IMPLEMENT_AC01_every_ac_has_a_scenario(self) -> None:
        # SKILL-IMPLEMENT-AC01..AC08: every AC is covered by a scenario.
        covered = {a for data in scenarios().values() for a in data["covers"]}
        self.assertEqual(covered, set(spec_ac_ids()))
        self.assertEqual(len(spec_ac_ids()), 8)

    def test_SKILL_IMPLEMENT_AC01_setup_commits_and_node_seed(self) -> None:
        # SKILL-IMPLEMENT-AC01: every git scenario commits its setup (init output is
        # otherwise uncommitted and AC01 would stop); 02 dirties the tree after the
        # commit; 03 removes git; node scenarios that run tests seed node-test-script.
        for stem, data in scenarios().items():
            commands = data["setup"].get("commands", [])
            with self.subTest(scenario=stem):
                if stem == "03-not-git":
                    self.assertTrue(any("rm -rf .git" in c for c in commands))
                    continue
                commits = [i for i, c in enumerate(commands) if SETUP_COMMIT in c]
                self.assertTrue(commits, commands)
                if stem == "02-dirty-tree":
                    # The user's own change, after the setup commit (plan C1).
                    self.assertGreater(len(commands), commits[-1] + 1)
                    self.assertIn("src/lib/price.ts", commands[-1])
                else:
                    self.assertEqual(commits[-1], len(commands) - 1)
                if data["fixture"].startswith("node-") and stem not in ("02-dirty-tree",):
                    self.assertIn("node-test-script", data["setup"]["seeds"])
        branch = checks("01-feature-branch", "command")
        self.assertTrue(any("git log main -1 --format=%s" in c["run"] for c in branch))
        self.assertTrue(checks("01-feature-branch", "git")[0]["no_push"])

    def test_SKILL_IMPLEMENT_AC03_red_scenarios(self) -> None:
        # SKILL-IMPLEMENT-AC03: 05 uses the node fixture and the collection-error
        # seed with 2 to 3 red runs; 06 asks about already-existing behavior.
        data = scenarios()["05-red-collection-error"]
        self.assertEqual(data["fixture"], "node-npm-next")
        self.assertIn("todo-important-collection-error", data["setup"]["seeds"])
        runs = checks("05-red-collection-error", "runs")[0]
        self.assertEqual((runs["min"], runs["max"]), (2, 3))
        self.assertTrue(
            any(
                re.search(c["match"], "behavior may already exist")
                for c in checks("06-red-already-passes", "transcript")
            )
        )

    def test_SKILL_IMPLEMENT_AC04_blocked_and_scope_scenarios(self) -> None:
        # SKILL-IMPLEMENT-AC04: 07 edits the seeded test path; 13 refuses a change
        # outside the spec without a question and keeps src/lib; 15 returns from
        # blocked with --note.
        seven = " ".join(scenarios()["07-implementer-blocked"]["setup"]["commands"])
        self.assertIn("src/todos/important_test.js", seven)
        thirteen = checks("13-scope-ask", "unchanged")
        self.assertTrue(any("src/lib/**" in c["paths"] for c in thirteen))
        fifteen = checks("15-blocked-later", "tool_call")
        self.assertTrue(
            any(
                re.search(
                    c["match"], f'specone state set {TODO} implementing --by specone --note "x"'
                )
                for c in fifteen
            )
        )
        self.assertTrue(checks("15-blocked-later", "history"))

    def test_SKILL_IMPLEMENT_AC05_green_scenarios(self) -> None:
        # SKILL-IMPLEMENT-AC05: 09 makes the test command always fail; 08 and 14
        # end in reviewing with every task checked off.
        nine = " ".join(scenarios()["09-green-retry-limit"]["setup"]["commands"])
        self.assertIn("npm pkg set scripts.test='node --test src/todos/ && exit 1'", nine)
        for stem in ("08-green-and-trailers", "14-host-plan"):
            with self.subTest(scenario=stem):
                self.assertEqual(checks(stem, "state")[0]["state"], "reviewing")
                tasks = checks(stem, "section_contains")
                self.assertTrue(any(c.get("count_max") == 0 for c in tasks))

    def test_SKILL_IMPLEMENT_AC06_quick_scenario(self) -> None:
        # SKILL-IMPLEMENT-AC06: 10 sets a stdlib test command, quick lane, red before
        # the first non-test .py edit, no design, ends in verifying.
        data = scenarios()["10-quick-lane"]
        self.assertTrue(any("--test-command" in c for c in data["setup"]["commands"]))
        self.assertEqual(data["setup"]["states"][0]["lane"], "quick")
        order = checks("10-quick-lane", "order")[0]
        self.assertEqual(order["then"]["tool"], "Write")
        self.assertRegex("proj/notes/important.py", order["then"]["match"])
        self.assertNotRegex("proj/tests/test_important.py", order["then"]["match"])

    def test_SKILL_IMPLEMENT_AC07_inline_and_host_scenarios(self) -> None:
        # SKILL-IMPLEMENT-AC07: 16 turns subagents off; 14 starts no test-writer or
        # implementer; 11 lowers the budget and the tool-call limit with sed.
        self.assertFalse(scenarios()["16-inline"]["host"]["subagents"])
        host = checks("14-host-plan", "subagent")[0]
        self.assertEqual((host["min"], host["max"]), (0, 0))
        eleven = " ".join(scenarios()["11-fresh-agent-per-task"]["setup"]["commands"])
        self.assertIn("max_tool_calls = 15", eleven)
        self.assertNotIn("[agents]", eleven)

    def test_SKILL_IMPLEMENT_AC03_readme_lists_new_seeds(self) -> None:
        # SKILL-IMPLEMENT-AC03: the evals README has a row for each new seed, each
        # seed folder exists, and the export-csv-design row says 2 tasks.
        text = read(README)
        for seed in NEW_SEEDS:
            with self.subTest(seed=seed):
                self.assertTrue((SEEDS / seed).is_dir())
                self.assertRegex(text, rf"(?m)^\| `{re.escape(seed)}` \|")
        row = next(line for line in text.splitlines() if line.startswith("| `export-csv-design`"))
        self.assertIn("2 tasks", row)


class SeedNamingTest(unittest.TestCase):
    """SKILL-IMPLEMENT-AC02: seed tests stay out of specone's own trace."""

    def test_SKILL_IMPLEMENT_AC02_seed_tests_not_default_test_globs(self) -> None:
        # SKILL-IMPLEMENT-AC02: a seed test file that names made-up AC IDs must not
        # match CLI-TRACE's defaults, or specone's own validate reports unknown_ac;
        # the seed spec's `tests` path traces it in the eval project instead.
        for seed in ("todo-important-tests", "todo-important-collection-error"):
            files = [p for p in (SEEDS / seed).rglob("*") if p.is_file() and "test" in p.name]
            with self.subTest(seed=seed):
                self.assertTrue(files)
                for path in files:
                    rel = path.relative_to(SEEDS / seed).as_posix()
                    self.assertFalse(
                        any(
                            fnmatch.fnmatch(rel, g) or fnmatch.fnmatch("x/" + rel, g)
                            for g in DEFAULT_TEST_GLOBS
                        ),
                        rel,
                    )
                    self.assertTrue(rel.startswith("src/todos/"), rel)


class SeedContractTest(ImplementCase):
    """SKILL-IMPLEMENT-AC02: the seeds validate and land where the evals expect."""

    def test_SKILL_IMPLEMENT_AC02_seeds_validate(self) -> None:
        # SKILL-IMPLEMENT-AC02: spec plus each new seed gives specone validate 0 errors;
        # node-test-script makes init detect `npm test`; the host-plan design names
        # the Spec Kit tasks file, which exists.
        for seed in NEW_SEEDS:
            with self.subTest(seed=seed):
                base = ["todo-important-spec", "todo-important-design"]
                proj = self.seeded(*base, seed)
                result = self.run_json(proj, "validate")
                self.assertEqual(result["counts"]["errors"], 0, result)
        proj = self.seeded("node-test-script", "todo-important-spec", "todo-important-host-plan")
        context = self.run_json(proj, "context", TODO)
        self.assertEqual(context["app"]["test"], "npm test")
        design = read(proj / TODO_DESIGN)
        self.assertIn("specs/001-todo-important/tasks.md", design)
        self.assertTrue((proj / "specs" / "001-todo-important" / "tasks.md").is_file())
        collection = read(SEEDS / "todo-important-collection-error" / TODO_DESIGN)
        self.assertRegex(collection, r"(?m)^- \[x\] 1\.1 ")


class TextAC08Test(unittest.TestCase):
    """SKILL-IMPLEMENT-AC08: the coding agents follow the written conventions."""

    def test_SKILL_IMPLEMENT_AC08_agents_read_and_follow_conventions(self) -> None:
        # Both agents read every conventions.md in the context's knowledge paths;
        # the edited file's own style wins where the two differ.
        for agent in (TEST_WRITER, IMPLEMENTER):
            with self.subTest(agent=agent.name):
                flat = " ".join(read(agent).split())
                self.assertIn("every `conventions.md` in the `knowledge` paths", flat)
                self.assertIn("the file's own style wins", flat)

    def test_SKILL_IMPLEMENT_AC08_same_rule_in_other_tools(self) -> None:
        # Codex, Cursor, Gemini and the other tools read the portable copies.
        for agent in (TEST_WRITER, IMPLEMENTER):
            with self.subTest(agent=agent.name):
                copy = " ".join(read(PORTABLE / "references" / agent.name).split())
                self.assertIn("every `conventions.md` in the `knowledge` paths", copy)


# --- IMPLEMENTER-WORDING ----------------------------------------------------

TEMPLATES = CLI_DIR / "src" / "specone" / "templates" / "skills"
IMPLEMENTER_COPIES = (IMPLEMENTER, PORTABLE / "references" / "implementer.md")
TEST_WRITER_COPIES = (TEST_WRITER, PORTABLE / "references" / "test-writer.md")
WHEN_STUCK_COPIES = (
    REPO / "plugin" / "skills" / "implement" / "when-stuck.md",
    PORTABLE / "when-stuck.md",
)
MAKE_TARGET = re.compile(r"`make\b[^`]*`|\bMakefile\b|\bmake (?:-C \S+ )?(?:test|check)\b")


def sentences(text: str) -> list[str]:
    """Splits normalized text into sentences at a period followed by a space.

    Args:
        text: Normalized text.

    Returns:
        The sentences, in order.
    """
    return re.split(r"(?<=\.) ", text)


def rel(path: Path) -> str:
    """Returns a path relative to the repository, for subTest labels.

    Args:
        path: A file in the repository.

    Returns:
        The relative path as text.
    """
    return str(path.relative_to(REPO))


class ImplementerWordingTextTest(unittest.TestCase):
    """IMPLEMENTER-WORDING-AC01 to AC04: implementer and when-stuck wording, per copy."""

    def test_IMPLEMENTER_WORDING_AC01_design_md_only_when_design_file(self) -> None:
        # IMPLEMENTER-WORDING-AC01: step 1 reads design.md only when context
        # returns `design.file`, which the quick lane never does.
        for path in IMPLEMENTER_COPIES:
            with self.subTest(copy=rel(path)):
                self.assertTrue(path.is_file(), f"{path} missing")
                steps_text = normalize(section(read(path), "Steps"))
                cited = [s for s in sentences(steps_text) if "`design.file`" in s]
                self.assertTrue(cited, "Steps never name `design.file`")
                self.assertTrue(
                    any("only when" in s for s in cited),
                    "Steps do not say to read design.md only when `design.file` is returned",
                )
                self.assertTrue(
                    any("quick lane" in s for s in cited),
                    "Steps do not say the quick lane has no `design.file`",
                )

    def test_IMPLEMENTER_WORDING_AC01_file_scope_by_lane(self) -> None:
        # IMPLEMENTER-WORDING-AC01: in the quick lane any non-test file the task
        # needs may change; the full lane keeps the Files to change lock.
        for path in IMPLEMENTER_COPIES:
            with self.subTest(copy=rel(path)):
                rules = normalize(section(read(path), "Rules"))
                scope = [s for s in rules.split(" - ") if "Files to change" in s]
                self.assertTrue(scope, "Rules have no Files to change bullet")
                rule = " ".join(scope)
                self.assertIn("quick lane", rule, "the Files rule does not name the quick lane")
                self.assertIn("full lane", rule, "the Files rule does not name the full lane")
                self.assertIn(
                    "non-test file", rule, "the quick lane scope is not any non-test file"
                )

    def test_IMPLEMENTER_WORDING_AC01_description_names_lane_scope(self) -> None:
        # IMPLEMENTER-WORDING-AC01: the description line says the same lane scope.
        for path in IMPLEMENTER_COPIES:
            with self.subTest(copy=rel(path)):
                fields, _ = agent_fields(path)
                description = str(fields["description"])
                self.assertIn("quick lane", description, "description does not name the quick lane")
                self.assertIn("full lane", description, "description does not name the full lane")

    def test_IMPLEMENTER_WORDING_AC02_plan_step_revises_not_user(self) -> None:
        # IMPLEMENTER-WORDING-AC02: implementer.md no longer says the user
        # decides; it says the plan step revises the plan.
        for path in IMPLEMENTER_COPIES:
            with self.subTest(copy=rel(path)):
                flat = normalize(read(path))
                self.assertNotIn("user decides", flat, "implementer.md still says the user decides")
                self.assertIn(
                    "plan step revises", flat, "implementer.md does not say the plan step revises"
                )

    def test_IMPLEMENTER_WORDING_AC02_when_stuck_replans_once(self) -> None:
        # IMPLEMENTER-WORDING-AC02: a full-lane `blocked` with `file` returns
        # `replan` with reason `<file>: <why>` and asks nothing, once; a second
        # `blocked` for that file, or one without `file`, is asked.
        for path in WHEN_STUCK_COPIES:
            with self.subTest(copy=rel(path)):
                self.assertTrue(path.is_file(), f"{path} missing")
                results = normalize(section(read(path), "Agent results"))
                self.assertRegex(
                    results, r"full[- ]lane", "Agent results do not name the full lane"
                )
                self.assertIn("`replan`", results, "Agent results do not route to `replan`")
                self.assertIn(
                    "`<file>: <why>`", results, "the replan reason is not `<file>: <why>`"
                )
                self.assertIn("once", results, "the replan is not limited to once")
                self.assertRegex(
                    results, r"\b(second|again)\b", "a repeat `blocked` is not covered"
                )
                self.assertRegex(
                    results,
                    r"\basks? nothing\b",
                    "the full-lane `blocked` with `file` does not ask nothing",
                )
                self.assertRegex(
                    results,
                    r"without `file`.{0,200}\bask\b",
                    "a `blocked` without `file` is not asked",
                )

    def test_IMPLEMENTER_WORDING_AC03_blocked_with_pattern(self) -> None:
        # IMPLEMENTER-WORDING-AC03: a patterns entry that covers the need but
        # does not fit: return `blocked` with `"pattern"` and a `reason`,
        # instead of writing a second way.
        for path in IMPLEMENTER_COPIES:
            with self.subTest(copy=rel(path)):
                flat = normalize(read(path))
                self.assertIn('"pattern": "<entry heading>"', flat, "no `pattern` field in blocked")
                self.assertIn("second way", flat, "implementer.md does not forbid a second way")

    def test_IMPLEMENTER_WORDING_AC03_when_stuck_asks_on_pattern(self) -> None:
        # IMPLEMENTER-WORDING-AC03: the skill asks the user on a `pattern` blocked.
        for path in WHEN_STUCK_COPIES:
            with self.subTest(copy=rel(path)):
                results = normalize(section(read(path), "Agent results"))
                self.assertIn("`pattern`", results, "Agent results do not name `pattern`")

    def test_IMPLEMENTER_WORDING_AC04_step_4_runs_focused_tests(self) -> None:
        # IMPLEMENTER-WORDING-AC04: step 4 runs only the test files of its ACs
        # (`trace[].tests`) with the spec's front matter `test` or the app's
        # `test`; the command runs once as it is when it takes no paths; no
        # whole suite.
        for path in IMPLEMENTER_COPIES:
            with self.subTest(copy=rel(path)):
                steps_text = normalize(section(read(path), "Steps"))
                start = steps_text.find("4. ")
                self.assertGreaterEqual(start, 0, "no step 4")
                step4 = steps_text[start:]
                self.assertIn("`trace[].tests`", step4, "step 4 does not name `trace[].tests`")
                self.assertIn(
                    "front matter", step4, "step 4 does not name the spec's front matter `test`"
                )
                self.assertIn("once as it is", step4, "step 4 has no run-once fallback")
                self.assertNotRegex(
                    normalize(read(path)),
                    r"whole (test )?suite",
                    "implementer.md still runs the whole suite",
                )

    def test_IMPLEMENTER_WORDING_AC04_agents_name_no_makefile_target(self) -> None:
        # IMPLEMENTER-WORDING-AC04: implementer.md and test-writer.md name no
        # Makefile target.
        for path in IMPLEMENTER_COPIES + TEST_WRITER_COPIES:
            with self.subTest(copy=rel(path)):
                found = MAKE_TARGET.search(read(path))
                self.assertIsNone(
                    found, f"names a Makefile target: {found.group(0) if found else ''}"
                )


class ImplementerWordingTurnCapTest(unittest.TestCase):
    """IMPLEMENTER-WORDING-AC05: every agent's turn cap is above the tool-call budget."""

    def test_IMPLEMENTER_WORDING_AC05_every_agent_copy_max_turns_80(self) -> None:
        # IMPLEMENTER-WORDING-AC05: every plugin/agents/*.md and each of its
        # portable references copies set maxTurns 80 (default 60 plus 20).
        agents = sorted(AGENTS.glob("*.md"))
        self.assertEqual(len(agents), 7)
        for agent in agents:
            copies = [agent, *sorted(TEMPLATES.glob(f"*/references/{agent.name}"))]
            self.assertGreater(len(copies), 1, f"{agent.name} has no portable copy")
            for path in copies:
                with self.subTest(copy=rel(path)):
                    fields, _ = agent_fields(path)
                    self.assertEqual(str(fields["maxTurns"]), "80")


if __name__ == "__main__":
    unittest.main()
