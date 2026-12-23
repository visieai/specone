"""Tests for the short context output and the trimmed bundles (spec: CONTEXT-TRIM).

`specone.context` is reached through `specone.cli.main` (as in `test_context.py`).
AC IDs of fixture specs are built from parts (`flow_support.ac_ids`) so that
tracing this repository does not count them as mentions of real ACs.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import design_md, spec_md, spec_rel, write_state
from tests.schema_check import load_schema
from tests.support import make_project, run_cli
from tests.test_context import AC1, AC2, SPEC, ContextCase, run_record
from tests.test_plugin_files import normalize
from tests.test_skill_spec import section

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS_DIR = REPO / "plugin" / "skills"
COPIES_DIR = CLI_DIR / "src" / "specone" / "templates" / "skills"

BRIEF_KEYS = {
    "spec_id",
    "state",
    "lane",
    "question",
    "verify_rounds",
    "review_fix_rounds",
    "step",
    "design",
}
TASK_KEYS = {"task", "estimated_tokens", "over_budget"}
ROLES = ("plan", "test", "implement", "review")


def verify_failed_history() -> list[dict[str, Any]]:
    """Builds a history with one failed verify round after approval.

    Returns:
        The history entries.
    """

    def move(src: str | None, dst: str, note: str = "") -> dict[str, Any]:
        return {
            "from": src,
            "to": dst,
            "at": "2026-12-01T10:00:00Z",
            "by": "specone",
            "note": note,
            "rework": False,
            "forced": False,
        }

    return [
        move(None, "draft"),
        move("draft", "spec_review"),
        move("spec_review", "approved"),
        move("approved", "planned"),
        move("planned", "implementing"),
        move("implementing", "reviewing"),
        move("reviewing", "verifying"),
        move("verifying", "implementing", "verify failed: test"),
    ]


class BriefCase(ContextCase):
    """Base class: a project with spec DEMO."""

    def project(self, *, tasks: int | None = 2) -> Path:
        """Writes spec DEMO, with a design of `tasks` tasks (none when None).

        Args:
            tasks: The number of tasks, or None for no `design.md`.

        Returns:
            The project root.
        """
        files: dict[str, str | bytes] = {
            spec_rel(SPEC): spec_md(SPEC),
            "src/app.py": "app = 1\n",
            "tests/test_demo.py": f"def test_one():\n    # covers {AC1}\n    pass\n",
        }
        if tasks is not None:
            files[spec_rel(SPEC, "design.md")] = design_md(SPEC, [AC1, AC2], done=1, total=tasks)
        root = make_project(self.tmp(), files)
        write_state(root, SPEC, state="implementing", history=verify_failed_history())
        return root

    def brief(self, root: Path, *args: str) -> tuple[int, dict[str, Any], str]:
        """Runs `specone context DEMO --brief --json` with extra arguments.

        Args:
            root: The project root.
            *args: Extra arguments.

        Returns:
            The exit code, the payload and the raw stdout.
        """
        code, out, _err = run_cli(
            ["context", SPEC, "--brief", *args, "--root", str(root), "--json"]
        )
        try:
            payload = json.loads(out)
        except json.JSONDecodeError:
            self.fail("--brief --json did not print JSON")
        return code, payload, out


class BriefTest(BriefCase):
    """CONTEXT-TRIM-AC01: a short context output for the main session."""

    def test_CONTEXT_TRIM_AC01_brief_fields_and_schema(self) -> None:
        root = self.project()
        code, payload, _out = self.brief(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["schema"], "specone.context-brief/1")
        self.assert_schema(payload, "context-brief-1")
        self.assertEqual(set(payload) - {"schema", "ok"}, BRIEF_KEYS)
        self.assertEqual(payload["spec_id"], SPEC)
        self.assertEqual(payload["state"], "implementing")
        self.assertEqual(payload["lane"], "full")
        self.assertIsNone(payload["question"])
        self.assertEqual(payload["verify_rounds"], 1)
        _code, nxt = self.cli(root, "next", SPEC)
        self.assertEqual(payload["step"], nxt["step"])
        _code, full = self.cli(root, "context", SPEC)
        design = full["design"]
        self.assertEqual(
            payload["design"],
            {
                "tasks_total": design["tasks_total"],
                "tasks_done": design["tasks_done"],
                "missing_acs": design["missing_acs"],
            },
        )

    def test_CONTEXT_TRIM_AC01_question_of_a_blocked_spec(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="blocked", blocked_from="implementing", question="Which?")
        code, payload, _out = self.brief(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["state"], "blocked")
        self.assertEqual(payload["question"], "Which?")
        self.assert_schema(payload, "context-brief-1")

    def test_CONTEXT_TRIM_AC01_design_null_without_design_md(self) -> None:
        root = self.project(tasks=None)
        code, payload, _out = self.brief(root)
        self.assertEqual(code, 0, payload)
        self.assertIsNone(payload["design"])
        self.assert_schema(payload, "context-brief-1")

    def test_CONTEXT_TRIM_AC01_task_and_role_match_the_full_bundle(self) -> None:
        root = self.project()
        for extra in ((), *(("--role", role) for role in ROLES)):
            with self.subTest(extra=extra):
                code, payload, _out = self.brief(root, "--task", "1.2", *extra)
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "context-brief-1")
                self.assertEqual(set(payload) - {"schema", "ok"}, BRIEF_KEYS | TASK_KEYS)
                _code, full = self.cli(root, "context", SPEC, "--task", "1.2", *extra)
                task = full["task"]
                self.assertEqual(
                    payload["task"],
                    {"id": task["id"], "done": task["done"], "covers": task["covers"]},
                )
                self.assertEqual(payload["estimated_tokens"], full["estimated_tokens"])
                self.assertEqual(payload["over_budget"], full["over_budget"])

    def test_CONTEXT_TRIM_AC01_role_without_task_gives_brief_fields(self) -> None:
        root = self.project()
        code, payload, _out = self.brief(root, "--role", "plan")
        self.assertEqual(code, 0, payload)
        self.assertEqual(set(payload) - {"schema", "ok"}, BRIEF_KEYS)

    def test_CONTEXT_TRIM_AC01_at_most_2000_characters_for_20_tasks(self) -> None:
        root = self.project(tasks=20)
        for extra in ((), ("--task", "1.20", "--role", "implement")):
            with self.subTest(extra=extra):
                code, payload, out = self.brief(root, *extra)
                self.assertEqual(code, 0, payload)
                self.assertIsNone(payload["question"])
                self.assertEqual(payload["design"]["tasks_total"], 20)
                self.assertLessEqual(len(out), 2000, msg=f"{len(out)} characters")

    def test_CONTEXT_TRIM_AC01_unknown_id_or_task_exits_1(self) -> None:
        root = self.project()
        no_design = self.project(tasks=None)
        cases = (
            (root, "NOPE", ()),
            (root, SPEC, ("--task", "9.9")),
            (no_design, SPEC, ("--task", "1.1")),
        )
        for project, spec_id, extra in cases:
            with self.subTest(spec_id=spec_id, extra=extra):
                code, payload = self.cli(project, "context", spec_id, "--brief", *extra)
                full_code, full = self.cli(project, "context", spec_id, *extra)
                self.assertEqual(code, 1)
                self.assertEqual(full_code, 1)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertEqual(payload["error"], full["error"])

    def test_CONTEXT_TRIM_AC01_brief_writes_no_file(self) -> None:
        root = self.project()
        before = self.snapshot(root)
        for extra in ((), ("--task", "1.1", "--role", "test")):
            with self.subTest(extra=extra):
                code, payload, _out = self.brief(root, *extra)
                self.assertEqual(code, 0, payload)
                code, _out, _err = run_cli(
                    ["context", SPEC, "--brief", *extra, "--root", str(root)]
                )
                self.assertEqual(code, 0)
        self.assertEqual(self.snapshot(root), before)

    def test_CONTEXT_TRIM_AC01_text_form_prints_the_same_fields(self) -> None:
        root = self.project()
        for extra, keys in (((), BRIEF_KEYS), (("--task", "1.2"), BRIEF_KEYS | TASK_KEYS)):
            with self.subTest(extra=extra):
                code, out, _err = run_cli(["context", SPEC, "--brief", *extra, "--root", str(root)])
                self.assertEqual(code, 0)
                labels = {line.split(":", 1)[0].strip() for line in out.splitlines() if ":" in line}
                self.assertEqual(labels, keys, msg="text labels differ from the brief fields")
                self.assertIn("implementing", out)

    def test_CONTEXT_TRIM_AC01_without_brief_unchanged(self) -> None:
        root = self.project()
        for extra in ((), ("--task", "1.2"), ("--role", "plan")):
            with self.subTest(extra=extra):
                code, payload = self.cli(root, "context", SPEC, *extra)
                self.assertEqual(code, 0, payload)
                self.assertEqual(payload["schema"], "specone.context/1")
                self.assert_schema(payload, "context-1")
                self.assertNotIn("verify_rounds", payload)
                self.assertNotIn("step", payload)
                self.assertIsInstance(payload["state"], dict)


# --- CONTEXT-TRIM-AC02: data fixtures ---------------------------------------


def fixture_design() -> str:
    """Builds a design: task 1.1 names a fixture folder, task 1.2 names nothing.

    Returns:
        The design text.
    """
    return (
        f"# Design: {SPEC}\n\n## Approach\n\nSimple.\n\n"
        "## Files to change\n\n"
        "| File | Change | ACs |\n|---|---|---|\n"
        f"| `src/app.py` | Edit | {AC1}, {AC2} |\n"
        f"| `tests/rows/row.yaml` | New | {AC1} |\n\n"
        "## Tasks\n\n"
        f"- [ ] 1.1 Write tests reading `blobs/` (covers: {AC1})\n"
        f"- [ ] 1.2 Change the app (covers: {AC2})\n"
        f"- [ ] 1.3 Read `unused.txt` in the app (covers: {AC2})\n\n"
        "## Risks\n\n- None.\n"
    )


FIXTURE_FILES: dict[str, str | bytes] = {
    ".specone/config.toml": '[[apps]]\nname = "web"\npath = "."\n',
    "src/app.py": "app = 1\n",
    "tests/test_one.py": f"# {AC1}\ndef test_one():\n    open('sample.json')\n",
    "tests/conftest.py": "DATA = 'only_conftest.csv'\n",
    "tests/helpers.py": "def make():\n    return 'helper_named.txt'\n",
    "tests/data/sample.json": '{"a": 1}\n',
    "tests/other/sample.json": '{"b": 2}\n',
    "tests/data/only_conftest.csv": "a,b\n",
    "tests/data/helper_named.txt": "helper\n",
    "tests/data/unused.txt": "x" * 400 + "\n",
    "tests/upper/Sample.JSON": "case\n",
    "tests/blobs/a.txt": "a\n",
    "tests/blobs/deep/b.txt": "b\n",
    "tests/rows/row.yaml": "row: 1\n",
}
ALWAYS = {"tests/conftest.py", "tests/helpers.py"}
FIXTURES = {
    "tests/data/sample.json",
    "tests/other/sample.json",
    "tests/data/only_conftest.csv",
    "tests/data/helper_named.txt",
    "tests/data/unused.txt",
    "tests/upper/Sample.JSON",
    "tests/blobs/a.txt",
    "tests/blobs/deep/b.txt",
    "tests/rows/row.yaml",
}


class TaskFixturesTest(ContextCase):
    """CONTEXT-TRIM-AC02: task bundles list only the data fixtures their task uses."""

    def project(self) -> Path:
        """Writes a project whose tests folder holds several data fixtures.

        Returns:
            The project root.
        """
        files = dict(FIXTURE_FILES)
        files[spec_rel(SPEC)] = spec_md(SPEC, app="web")
        files[spec_rel(SPEC, "design.md")] = fixture_design()
        root = make_project(self.tmp(), files)
        write_state(root, SPEC, state="implementing")
        return root

    def task_files(self, root: Path, task: str) -> tuple[dict[str, Any], set[str]]:
        """Runs `specone context DEMO --task <task>`.

        Args:
            root: The project root.
            task: The task number.

        Returns:
            The payload and its `task.files` paths.
        """
        code, payload = self.cli(root, "context", SPEC, "--task", task)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        return payload, {row["path"] for row in payload["task"]["files"]}

    def test_CONTEXT_TRIM_AC02_only_named_fixtures(self) -> None:
        root = self.project()
        payload, paths = self.task_files(root, "1.1")
        listed = paths & FIXTURES
        self.assertEqual(
            listed,
            {
                "tests/data/sample.json",
                "tests/other/sample.json",
                "tests/data/only_conftest.csv",
                "tests/data/helper_named.txt",
                "tests/blobs/a.txt",
                "tests/blobs/deep/b.txt",
                "tests/rows/row.yaml",
            },
        )
        self.assertTrue(paths >= ALWAYS)
        self.assertIn("tests/test_one.py", paths)
        all_paths = {row["path"] for row in payload["files"]}
        self.assertNotIn("tests/data/unused.txt", all_paths)
        self.assertNotIn("tests/upper/Sample.JSON", all_paths)
        self.assertEqual(payload["estimated_tokens"], sum(r["tokens"] for r in payload["files"]))

    def test_CONTEXT_TRIM_AC02_no_test_file_no_name_lists_no_fixture(self) -> None:
        root = self.project()
        payload, paths = self.task_files(root, "1.2")
        self.assertEqual(paths & FIXTURES, set())
        self.assertTrue(paths >= ALWAYS)
        self.assertIn("src/app.py", paths)
        self.assertEqual(payload["estimated_tokens"], sum(r["tokens"] for r in payload["files"]))

    def test_CONTEXT_TRIM_AC02_conftest_names_count_without_test_file(self) -> None:
        # CONTEXT-TRIM-AC02 (review F1): a task with no test file whose task line
        # names a fixture also gets the fixtures a listed conftest.py names.
        root = self.project()
        _payload, paths = self.task_files(root, "1.3")
        self.assertEqual(
            paths & FIXTURES,
            {
                "tests/data/unused.txt",
                "tests/data/only_conftest.csv",
                "tests/data/helper_named.txt",
            },
        )

    def test_CONTEXT_TRIM_AC02_relative_path_names_a_fixture(self) -> None:
        root = self.project()
        (root / "tests" / "test_one.py").write_text(
            f"# {AC1}\ndef test_one():\n    open('other/sample.json')\n", encoding="utf-8"
        )
        _payload, paths = self.task_files(root, "1.1")
        self.assertIn("tests/other/sample.json", paths)
        self.assertIn("tests/data/sample.json", paths)  # same file name
        self.assertNotIn("tests/data/unused.txt", paths)


# --- CONTEXT-TRIM-AC03: role bundles ----------------------------------------


class RoleTrimTest(ContextCase):
    """CONTEXT-TRIM-AC03: role bundles leave out what the role does not read."""

    def project(self) -> Path:
        """Writes spec DEMO with a design, a traced test and a recorded run.

        Returns:
            The project root.
        """
        files: dict[str, str | bytes] = {
            spec_rel(SPEC): spec_md(SPEC),
            spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2], done=1, total=3),
            "src/app.py": "app = 1\n",
            "tests/test_demo.py": f"def test_one():\n    # covers {AC1}\n    pass\n",
        }
        root = make_project(self.tmp(), files)
        run = run_record("red", 1, commit=None)
        run["output_tail"] = "FAILED test_one"
        write_state(root, SPEC, state="implementing", runs=[run])
        return root

    def context(self, root: Path, *args: str) -> dict[str, Any]:
        """Runs `specone context DEMO` and checks it succeeds and validates.

        Args:
            root: The project root.
            *args: Extra arguments.

        Returns:
            The payload.
        """
        code, payload = self.cli(root, "context", SPEC, *args)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        return payload

    def test_CONTEXT_TRIM_AC03_last_run_output_tail_by_role(self) -> None:
        root = self.project()
        for task in ((), ("--task", "1.2")):
            full = self.context(root, *task)
            self.assertEqual(full["state"]["last_run"]["output_tail"], "FAILED test_one")
            for role in ROLES:
                with self.subTest(task=task, role=role):
                    payload = self.context(root, *task, "--role", role)
                    last = payload["state"]["last_run"]
                    if role == "implement":
                        self.assertEqual(last, full["state"]["last_run"])
                    else:
                        expected = dict(full["state"]["last_run"])
                        del expected["output_tail"]
                        self.assertEqual(last, expected)

    def test_CONTEXT_TRIM_AC03_plan_trace_drops_lines(self) -> None:
        root = self.project()
        full = self.context(root)
        self.assertTrue(any(row["tests"] for row in full["trace"]), "fixture has no trace")
        for role in ROLES:
            with self.subTest(role=role):
                payload = self.context(root, "--role", role)
                if role == "plan":
                    expected = [
                        {**row, "tests": [{"file": t["file"]} for t in row["tests"]]}
                        for row in full["trace"]
                    ]
                    self.assertEqual(payload["trace"], expected)
                else:
                    self.assertEqual(payload["trace"], full["trace"])

    def test_CONTEXT_TRIM_AC03_task_and_role_keep_only_that_task(self) -> None:
        root = self.project()
        full = self.context(root, "--task", "1.2")
        self.assertEqual(len(full["design"]["tasks"]), 3)
        for role in ROLES:
            with self.subTest(role=role):
                payload = self.context(root, "--task", "1.2", "--role", role)
                design = payload["design"]
                self.assertEqual([t["id"] for t in design["tasks"]], ["1.2"])
                self.assertEqual(design["tasks"][0], full["design"]["tasks"][1])
                self.assertEqual(design["tasks_total"], full["design"]["tasks_total"])
                self.assertEqual(design["tasks_done"], full["design"]["tasks_done"])
                self.assertEqual(design["tasks_total"], 3)
                self.assertEqual(design["tasks_done"], 1)
        for role in ROLES:
            with self.subTest(role=role, task=None):
                payload = self.context(root, "--role", role)
                self.assertEqual(len(payload["design"]["tasks"]), 3)

    def test_CONTEXT_TRIM_AC03_without_role_unchanged(self) -> None:
        root = self.project()
        for task in ((), ("--task", "1.2")):
            with self.subTest(task=task):
                payload = self.context(root, *task)
                self.assertIn("output_tail", payload["state"]["last_run"])
                self.assertTrue(all("line" in t for row in payload["trace"] for t in row["tests"]))
                self.assertEqual(len(payload["design"]["tasks"]), 3)

    def test_CONTEXT_TRIM_AC03_schema_makes_cut_fields_optional(self) -> None:
        schema = load_schema("context-1")
        last_run = schema["properties"]["state"]["properties"]["last_run"]
        self.assertNotIn("output_tail", last_run["required"])
        self.assertIn("output_tail", last_run["properties"])
        test_row = schema["properties"]["trace"]["items"]["properties"]["tests"]["items"]
        self.assertNotIn("line", test_row["required"])
        self.assertIn("file", test_row["required"])


# --- CONTEXT-TRIM-AC04 and AC05: skill text ---------------------------------


def copies(*parts: str) -> list[Path]:
    """Returns a skill file and its portable copy.

    Args:
        *parts: The skill folder name and file name, for example `plan`, `SKILL.md`.

    Returns:
        The source file and `specone-<skill>/<file>` under the copies folder.
    """
    skill, *rest = parts
    return [SKILLS_DIR.joinpath(skill, *rest), COPIES_DIR.joinpath(f"specone-{skill}", *rest)]


BRIEF = "`specone context <ID> --brief --json`"
BRIEF_TASK = "`specone context <ID> --brief --task <n> --role <role> --json`"


def flat(path: Path) -> str:
    """Reads a file with its whitespace collapsed.

    Args:
        path: The file.

    Returns:
        The normalized text.
    """
    return normalize(path.read_text(encoding="utf-8"))


def numbered(text: str, number: int) -> str:
    """Returns one top-level numbered item of a normalized step list.

    Args:
        text: The normalized text.
        number: The item number.

    Returns:
        The text from `<number>. ` up to the next `<number + 1>. `.
    """
    start = re.search(rf"(?:^| ){number}\. ", text)
    if start is None:
        raise AssertionError(f"no item {number}")
    end = re.search(rf" {number + 1}\. ", text[start.end() :])
    return text[start.start() : start.end() + end.start() if end else len(text)]


class SkillBriefTest(unittest.TestCase):
    """CONTEXT-TRIM-AC04: skills read the short output in the main session."""

    def test_CONTEXT_TRIM_AC04_spec_after_each_step_item_1(self) -> None:
        for path in copies("spec", "SKILL.md"):
            with self.subTest(copy=str(path.relative_to(REPO))):
                after = normalize(section(path.read_text(encoding="utf-8"), "After each step"))
                item = numbered(after, 1)
                self.assertIn(BRIEF, item)
                self.assertNotIn("`specone context <ID> --json`", item)

    def test_CONTEXT_TRIM_AC04_plan_steps_7_and_8(self) -> None:
        for path in copies("plan", "SKILL.md"):
            with self.subTest(copy=str(path.relative_to(REPO))):
                steps = normalize(section(path.read_text(encoding="utf-8"), "Steps"))
                step7 = steps[steps.index("7. **") : steps.index("8. **")]
                step8 = steps[steps.index("8. **") :]
                self.assertIn(BRIEF, step7)
                self.assertIn("`design.missing_acs`", step7)
                self.assertIn(BRIEF, step8)
                self.assertNotIn("`specone context <ID> --json`", step7)
                self.assertNotIn("`specone context <ID> --json`", step8)

    def test_CONTEXT_TRIM_AC04_full_lane_tests_first_bullet(self) -> None:
        for path in copies("implement", "full-lane.md"):
            with self.subTest(copy=str(path.relative_to(REPO))):
                text = flat(path)
                tests_step = text[text.index("5. **Tests**") :]
                self.assertIn(f"Run {BRIEF_TASK}. When `over_budget` is true", tests_step)
                self.assertIn(
                    "It reads `specone context <ID> --task <n> --role <role> --json` itself.",
                    tests_step,
                )

    def test_CONTEXT_TRIM_AC04_verify_failures_step_2(self) -> None:
        for path in copies("verify", "failures.md"):
            with self.subTest(copy=str(path.relative_to(REPO))):
                item = numbered(flat(path)[flat(path).index("## When a check fails") :], 2)
                self.assertIn(f"`verify_rounds` from {BRIEF}", item)
                self.assertNotIn("specone state get", item)

    def test_CONTEXT_TRIM_AC04_no_other_call_uses_brief(self) -> None:
        expected = {
            "spec/SKILL.md": 1,
            "plan/SKILL.md": 2,
            "implement/full-lane.md": 1,
            "verify/failures.md": 1,
        }
        found: dict[str, int] = {}
        for path in sorted(SKILLS_DIR.rglob("*.md")):
            count = flat(path).count("--brief")
            if count:
                found[path.relative_to(SKILLS_DIR).as_posix()] = count
        self.assertEqual(found, expected)
        copy_found: dict[str, int] = {}
        for path in sorted(COPIES_DIR.rglob("*.md")):
            count = flat(path).count("--brief")
            if count:
                rel = path.relative_to(COPIES_DIR).as_posix().removeprefix("specone-")
                copy_found[rel] = count
        self.assertEqual(copy_found, expected)

    def test_CONTEXT_TRIM_AC04_other_state_get_calls_unchanged(self) -> None:
        for path in copies("spec", "SKILL.md"):
            with self.subTest(copy=str(path.relative_to(REPO))):
                # COMMAND-CONSISTENCY-AC05: spec reads `verify_rounds` from the brief
                # context call it already makes, no longer from `specone state get`.
                self.assertIn(
                    "(`verify_rounds` from the brief `specone context` call above)",
                    flat(path),
                )
        for path in copies("review", "SKILL.md"):
            with self.subTest(copy=str(path.relative_to(REPO))):
                self.assertIn("Run `specone state get <ID> --json` (read `lane`", flat(path))


class ReviewSecondPassTest(unittest.TestCase):
    """CONTEXT-TRIM-AC05: the second review pass runs only for blockers and majors."""

    def step3(self, path: Path) -> str:
        """Returns step 3 of the review skill's Steps.

        Args:
            path: The review `SKILL.md` (source or copy).

        Returns:
            The normalized step 3 text.
        """
        steps = normalize(section(path.read_text(encoding="utf-8"), "Steps"))
        return steps[steps.index("3. **Second pass and record**") : steps.index("4. **Decide.**")]

    def test_CONTEXT_TRIM_AC05_only_blockers_and_majors_in_both_lanes(self) -> None:
        for path in copies("review", "SKILL.md"):
            with self.subTest(copy=str(path.relative_to(REPO))):
                step = self.step3(path)
                self.assertNotIn("In the quick lane, only its blocker", step)
                for needle in (
                    "In both lanes, also inline, only its blocker and major findings go to "
                    "the second pass",
                    "A lens with no blocker or major finding starts no second reviewer",
                    'its minor and nit findings are recorded as found, with `"verified": false`',
                    "how many blocker and major findings were dropped",
                ):
                    self.assertIn(needle, step)


if __name__ == "__main__":
    unittest.main()
