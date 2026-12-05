"""Tests for knowledge sources, `specone knowledge record` and patterns (spec: CLI-KNOWLEDGE).

AC IDs of fixture specs are built from parts (`flow_support.ac_ids`) so that
tracing this repository does not count them as mentions of real ACs.
"""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import (
    ac_ids,
    design_md,
    json_out,
    read_state,
    spec_md,
    spec_rel,
    write_state,
)
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli
from tests.test_map import refuse_opening

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
LESSONS = ".specone/knowledge/common/lessons.md"
PATTERNS = ".specone/knowledge/common/patterns.md"


def entry(frm: str | None, to: str) -> dict[str, Any]:
    """Builds one history entry."""
    return {
        "from": frm,
        "to": to,
        "at": "2026-12-01T09:00:00Z",
        "by": "specone",
        "note": "",
        "rework": False,
        "forced": False,
    }


PATH_TO_VERIFYING = [
    entry(None, "draft"),
    entry("draft", "spec_review"),
    entry("spec_review", "approved"),
    entry("approved", "planned"),
    entry("planned", "implementing"),
    entry("implementing", "reviewing"),
    entry("reviewing", "verifying"),
]


class KnowledgeCase(unittest.TestCase):
    """Base class: temporary projects and CLI helpers."""

    def project(self, files: dict[str, str | bytes] | None = None, config: str = "") -> Path:
        """Writes a project with the spec `DEMO` and more files.

        Args:
            files: More files.
            config: The config text.

        Returns:
            The project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        base: dict[str, str | bytes] = {
            spec_rel(SPEC): spec_md(SPEC),
            ".specone/config.toml": config,
        }
        base.update(files or {})
        return make_project(tmp, base)

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--root` and JSON output."""
        return json_out([*args, "--root", str(root)])

    def issues(self, root: Path, *ids: str) -> list[dict[str, Any]]:
        """Returns the `knowledge_source_missing` issues of `specone validate`."""
        _code, payload = self.cli(root, "validate", *ids)
        self.assertEqual(check(payload, load_schema("validate-1")), [], payload)
        return [i for i in payload["issues"] if i["code"] == "knowledge_source_missing"]


class SourcesAC01Test(KnowledgeCase):
    """CLI-KNOWLEDGE-AC01: cited knowledge sources exist."""

    def test_CLI_KNOWLEDGE_AC01_missing_paths_and_lines_reported(self) -> None:
        lessons = (
            "# Lessons\n\n"
            "- Good. <!-- source: src/a.py:2, updated: 2026-12-02 -->\n"
            "- Gone. <!-- source: src/missing.py, updated: 2026-12-02 -->\n"
            "- Too far. <!-- source: src/a.py:99, updated: 2026-12-02 -->\n"
            f"- From an AC. <!-- source: {AC1}, updated: 2026-12-02 -->\n"
            "- Starter. <!-- source: starter, updated: 2026-11-30 -->\n"
            "<!-- source: specone init, updated: 2026-12-02 -->\n"
            "- Cited `src/a.py:1` and `src/gone.py:4` and `snake_case` names.\n"
            "- A web page <!-- source: https://example.com/a.b, updated: 2026-12-02 -->\n"
        )
        root = self.project({LESSONS: lessons, "src/a.py": "a = 1\nb = 2\nc = 3\n"})
        found = sorted((i["line"], i["file"], i["severity"]) for i in self.issues(root))
        self.assertEqual(
            found,
            [(4, LESSONS, "error"), (5, LESSONS, "error"), (9, LESSONS, "error")],
        )
        messages = " ".join(i["message"] for i in self.issues(root))
        for needle in ("src/missing.py", "src/a.py:99", "src/gone.py:4"):
            self.assertIn(needle, messages)
        code, _payload = self.cli(root, "validate")
        self.assertEqual(code, 1)

    def test_CLI_KNOWLEDGE_AC01_app_paths_resolve_from_the_app(self) -> None:
        config = '[[apps]]\nname = "web"\npath = "web"\n'
        app_file = ".specone/knowledge/apps/web/stack.md"
        text = "- Node. <!-- source: package.json:1, updated: 2026-12-02 -->\n"
        root = self.project({app_file: text, "web/package.json": "{}\n"}, config)
        self.assertEqual(self.issues(root), [])
        (root / "web/package.json").unlink()
        self.assertEqual([i["file"] for i in self.issues(root)], [app_file])

    def test_CLI_KNOWLEDGE_AC01_source_outside_the_root_is_missing(self) -> None:
        # CLI-KNOWLEDGE-AC01 (security recheck round 1): a symlinked folder that
        # leads outside the root never probes outside files; the source is missing.
        import tempfile

        outside = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (outside / "x.py").write_text("x = 1\n", encoding="utf-8")
        text = "- Out. <!-- source: link/x.py:1, updated: 2026-12-02 -->\n"
        root = self.project({LESSONS: text})
        (root / "link").symlink_to(outside, target_is_directory=True)
        self.assertEqual([i["line"] for i in self.issues(root)], [1])

    def test_CLI_KNOWLEDGE_AC01_secret_file_never_opened(self) -> None:
        text = "- Keys. <!-- source: .env:3, updated: 2026-12-02 -->\n"
        root = self.project({LESSONS: text, ".env": "NOT_A_SECRET=1\n"})
        with refuse_opening([root / ".env"]) as attempts:
            self.assertEqual(self.issues(root), [])
        self.assertEqual(attempts, [])

    def test_CLI_KNOWLEDGE_AC01_not_checked_for_one_spec(self) -> None:
        root = self.project({LESSONS: "- x <!-- source: src/none.py, updated: d -->\n"})
        self.assertEqual(len(self.issues(root)), 1)
        self.assertEqual(self.issues(root, SPEC), [])


class RecordAC02Test(KnowledgeCase):
    """CLI-KNOWLEDGE-AC02: `specone knowledge record`."""

    def test_CLI_KNOWLEDGE_AC02_summary_recorded(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="verifying", history=PATH_TO_VERIFYING)
        code, payload = self.cli(
            root, "knowledge", "record", SPEC, "--summary", "rounding rule", "--by", "ann"
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("knowledge-1")), [], payload)
        record = payload["knowledge"]
        self.assertEqual(
            (record["summary"], record["nothing_new"], record["reason"], record["by"]),
            ("rounding rule", False, None, "ann"),
        )
        self.assertEqual(record["move_index"], len(PATH_TO_VERIFYING))
        self.assertEqual(read_state(root, SPEC)["knowledge"], record)
        _code, state = self.cli(root, "state", "get", SPEC)
        self.assertEqual(check(state, load_schema("state-1")), [], state)

    def test_CLI_KNOWLEDGE_AC02_nothing_new_with_reason(self) -> None:
        root = self.project()
        code, payload = self.cli(
            root, "knowledge", "record", SPEC, "--nothing-new", "--reason", "typo fix"
        )
        self.assertEqual(code, 0, payload)
        record = payload["knowledge"]
        self.assertEqual((record["summary"], record["nothing_new"]), (None, True))
        self.assertEqual((record["reason"], record["by"]), ("typo fix", "specone"))

    def test_CLI_KNOWLEDGE_AC02_usage_errors(self) -> None:
        root = self.project()
        for args in (
            [],
            ["--summary", "a", "--nothing-new", "--reason", "b"],
            ["--nothing-new"],
            ["--summary", " "],
            ["--nothing-new", "--reason", ""],
        ):
            with self.subTest(args=args):
                code, _out, _err = run_cli(
                    ["knowledge", "record", SPEC, *args, "--root", str(root)]
                )
                self.assertEqual(code, 2)
        self.assertFalse((root / spec_rel("DEMO", "state.json")).exists())

    def test_CLI_KNOWLEDGE_AC02_refused_while_a_source_is_missing(self) -> None:
        # CLI-KNOWLEDGE-AC02 (owner plan C.3, recheck round 3): no record while a
        # knowledge line cites a file or line that does not exist.
        root = self.project({LESSONS: "- Gone. <!-- source: src/gone.py:4 -->\n"})
        code, payload = self.cli(root, "knowledge", "record", SPEC, "--summary", "x")
        self.assertEqual(code, 1, payload)
        self.assertIn("src/gone.py", str(payload))
        self.assertIn(f"{LESSONS}:1", str(payload))
        self.assertFalse((root / spec_rel("DEMO", "state.json")).exists())

    def test_CLI_KNOWLEDGE_AC02_secret_values_masked(self) -> None:
        # CLI-KNOWLEDGE-AC02 (security recheck round 3): the state file is
        # committed, so secret values in the texts are masked.
        root = self.project()
        secret = "ghp_" + "a1B2" * 9
        code, payload = self.cli(
            root, "knowledge", "record", SPEC, "--summary", f"token {secret} API_KEY=supersecret99"
        )
        self.assertEqual(code, 0, payload)
        saved = read_state(root, SPEC)["knowledge"]["summary"]
        self.assertNotIn(secret, saved)
        self.assertNotIn("supersecret99", saved)
        self.assertIn("***", saved)

    def test_CLI_KNOWLEDGE_AC02_reads_stdin(self) -> None:
        root = self.project()
        with mock.patch("sys.stdin", io.StringIO("learned a lot\n")):
            code, payload = self.cli(root, "knowledge", "record", SPEC, "--summary", "-")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["knowledge"]["summary"], "learned a lot")


class DoneGuardAC03Test(KnowledgeCase):
    """CLI-KNOWLEDGE-AC03: `done` needs the knowledge step."""

    def codes(self, root: Path) -> list[str]:
        """Asks to move DEMO to done and returns the refusal codes."""
        _code, payload = self.cli(root, "state", "set", SPEC, "done")
        return [r["code"] for r in payload["refusals"]]

    def test_CLI_KNOWLEDGE_AC03_done_refused_until_recorded(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="verifying", history=PATH_TO_VERIFYING)
        self.assertIn("knowledge_missing", self.codes(root))
        _code, payload = self.cli(root, "state", "set", SPEC, "done")
        found = next(r for r in payload["refusals"] if r["code"] == "knowledge_missing")
        self.assertTrue(found["forceable"])
        self.assertIn("specone knowledge record DEMO", found["message"])
        # A record from before the last move into implementing does not count.
        old = {
            "at": "2026-12-01T09:00:00Z",
            "by": "specone",
            "summary": "x",
            "nothing_new": False,
            "reason": None,
            "move_index": 3,
        }
        write_state(root, SPEC, state="verifying", history=PATH_TO_VERIFYING, knowledge=old)
        self.assertIn("knowledge_missing", self.codes(root))
        code, payload = self.cli(
            root, "knowledge", "record", SPEC, "--nothing-new", "--reason", "none"
        )
        self.assertEqual(code, 0, payload)
        self.assertNotIn("knowledge_missing", self.codes(root))

    def test_CLI_KNOWLEDGE_AC03_record_before_last_verifying_does_not_count(self) -> None:
        # CLI-KNOWLEDGE-AC03 (owner plan C.4, recheck round 3): the knowledge step
        # comes after the final code, so a record from before the spec last
        # entered verifying (an early record, then a fix round) does not count.
        root = self.project()
        early = {
            "at": "2026-12-01T09:00:00Z",
            "by": "specone",
            "summary": "x",
            "nothing_new": False,
            "reason": None,
            "move_index": 5,  # after implementing, before verifying
        }
        write_state(root, SPEC, state="verifying", history=PATH_TO_VERIFYING, knowledge=early)
        self.assertIn("knowledge_missing", self.codes(root))
        early["move_index"] = len(PATH_TO_VERIFYING)
        write_state(root, SPEC, state="verifying", history=PATH_TO_VERIFYING, knowledge=early)
        self.assertNotIn("knowledge_missing", self.codes(root))

    def test_CLI_KNOWLEDGE_AC03_done_refused_on_missing_source(self) -> None:
        # CLI-KNOWLEDGE-AC03 (owner plan C.3, recheck round 3): a knowledge line
        # with a made-up source blocks done, even when the record exists.
        root = self.project()
        record = {
            "at": "2026-12-01T09:00:00Z",
            "by": "specone",
            "summary": "x",
            "nothing_new": False,
            "reason": None,
            "move_index": len(PATH_TO_VERIFYING),
        }
        write_state(root, SPEC, state="verifying", history=PATH_TO_VERIFYING, knowledge=record)
        (root / LESSONS).parent.mkdir(parents=True, exist_ok=True)
        (root / LESSONS).write_text("- Made up. <!-- source: src/nope.py:3 -->\n")
        _code, payload = self.cli(root, "state", "set", SPEC, "done")
        found = next(r for r in payload["refusals"] if r["code"] == "knowledge_missing")
        self.assertIn(f"{LESSONS}:1", found["message"])
        self.assertTrue(found["forceable"])

    def test_CLI_KNOWLEDGE_AC03_not_checked_for_other_moves(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="verifying", history=PATH_TO_VERIFYING)
        _code, payload = self.cli(root, "state", "set", SPEC, "implementing")
        self.assertNotIn("knowledge_missing", [r["code"] for r in payload["refusals"]])


PATTERN_TEXT = """# Patterns

How we do common things here.

## API errors

- Use: `src/api/errors.py:3`
- Helper: `api_error` in `src/api/errors.py`
- Paths: `src/api/**`
<!-- source: src/api/errors.py:3, updated: 2026-12-02 -->

## Money

- Use: `src/billing/money.py:1`
- Helper: `to_cents` in `src/billing/money.py`
<!-- source: src/billing/money.py:1, updated: 2026-12-02 -->
"""


class PatternsAC04Test(KnowledgeCase):
    """CLI-KNOWLEDGE-AC04: matching pattern entries in `specone context`."""

    def pattern_project(self, code: str = "", design: str | None = None) -> Path:
        """Writes DEMO with patterns and source files.

        Args:
            code: The spec's `code` field line, or empty.
            design: The design.md text, or None.

        Returns:
            The project root.
        """
        spec = spec_md(SPEC)
        if code:
            spec = spec.replace("owner: tester\n", f"owner: tester\n{code}\n", 1)
        files: dict[str, str | bytes] = {
            spec_rel(SPEC): spec,
            PATTERNS: PATTERN_TEXT,
            LESSONS: "# Lessons\n",
            "src/api/errors.py": "a\nb\ndef api_error(): ...\n",
            "src/billing/money.py": "def to_cents(): ...\n",
        }
        if design is not None:
            files[spec_rel(SPEC, "design.md")] = design
        return self.project(files)

    def titles(self, payload: dict[str, Any]) -> list[str]:
        """Returns the pattern titles of a context payload."""
        return [p["title"] for p in payload["patterns"]]

    def test_CLI_KNOWLEDGE_AC04_entries_match_spec_code(self) -> None:
        root = self.pattern_project("code: [src/api/orders.py]")
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("context-1")), [], payload)
        self.assertEqual(self.titles(payload), ["API errors"])
        first = payload["patterns"][0]
        self.assertEqual((first["file"], first["line"]), (PATTERNS, 5))
        self.assertIn("`api_error`", first["text"])
        paths = [row["path"] for row in payload["files"] + payload["knowledge"]]
        self.assertNotIn(PATTERNS, paths)
        self.assertIn(LESSONS, paths)
        # Without Paths, the folder of the Use file decides.
        root = self.pattern_project("code: [src/billing/tax.py]")
        _code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(self.titles(payload), ["Money"])

    def test_CLI_KNOWLEDGE_AC04_all_entries_when_nothing_to_match(self) -> None:
        root = self.pattern_project()
        _code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(self.titles(payload), ["API errors", "Money"])
        without = self.project({spec_rel(SPEC): spec_md(SPEC)})
        _code, small = self.cli(without, "context", SPEC)
        self.assertEqual(small["patterns"], [])
        self.assertGreater(payload["estimated_tokens"], small["estimated_tokens"])

    def test_CLI_KNOWLEDGE_AC04_starter_placeholder_not_sent(self) -> None:
        starter = Path(__file__).resolve().parents[1] / "src/specone/templates/knowledge/common"
        text = (starter / "patterns.md").read_text(encoding="utf-8")
        root = self.project({PATTERNS: text})
        _code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(payload["patterns"], [])
        self.assertEqual(self.issues(root), [])  # its placeholders are not citations

    def test_CLI_KNOWLEDGE_AC04_task_files_decide(self) -> None:
        design = design_md(SPEC, [AC1, AC2]).replace(
            "Task 2 (covers", "Task 2 in `src/billing/money.py` (covers"
        )
        root = self.pattern_project("code: [src/api/orders.py]", design)
        code, payload = self.cli(root, "context", SPEC, "--task", "1.2")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.titles(payload), ["Money"])


if __name__ == "__main__":
    unittest.main()


class PlanSourcesAC05Test(KnowledgeCase):
    """CLI-KNOWLEDGE-AC05: the plan's reuse lines cite real code (owner plan C.3, C.5)."""

    def design(self, tasks: str, stack: str = "- none\n") -> str:
        """Builds a design.md with the given Tasks and Stack check bodies."""
        return f"# Design\n\n## Approach\n\nx\n\n## Stack check\n\n{stack}\n## Tasks\n\n{tasks}\n"

    def plan_issues(self, root: Path) -> list[tuple[str, str, int]]:
        """Returns (code, severity, line) of the plan issues for DEMO."""
        _code, payload = self.cli(root, "validate", SPEC)
        self.assertEqual(check(payload, load_schema("validate-1")), [], payload)
        return sorted(
            (i["code"], i["severity"], i["line"])
            for i in payload["issues"]
            if i["code"].startswith("plan_")
        )

    def test_CLI_KNOWLEDGE_AC05_reuse_citations_must_exist(self) -> None:
        tasks = (
            f"- [ ] 1.1 Write failing tests (covers: {AC1}, {AC2})\n"
            f"- [ ] 1.2 Add it (covers: {AC1}; reuse: clean_title (src/a.py:2))\n"
            f"- [ ] 1.3 Add more (covers: {AC2}; reuse: helper (src/gone.py:1))\n"
            f"- [ ] 1.4 Add the rest (covers: {AC2}; reuse: x (src/a.py:40))\n"
            f"- [ ] 1.5 Something new (covers: {AC2}; new pattern: no helper fits)\n"
        )
        root = self.project(
            {spec_rel(SPEC, "design.md"): self.design(tasks), "src/a.py": "a = 1\nb = 2\n"}
        )
        found = self.plan_issues(root)
        self.assertEqual(
            found, [("plan_source_missing", "error", 15), ("plan_source_missing", "error", 16)]
        )

    def test_CLI_KNOWLEDGE_AC05_plan_guard_refuses_unchecked_plan(self) -> None:
        # CLI-KNOWLEDGE-AC05 (owner plan C.3 and C.5, recheck round 3): the move to
        # planned or implementing is refused (forceable) while a `reuse:` cites
        # missing code or a code task says neither `reuse:` nor `new pattern:`.
        cases = {
            "missing source": (
                f"- [ ] 1.2 Add it (covers: {AC1}, {AC2}; reuse: x (src/gone.py:1))\n"
            ),
            "no reuse line": f"- [ ] 1.2 Add it (covers: {AC1}, {AC2})\n",
        }
        for name, line in cases.items():
            with self.subTest(name):
                tasks = f"- [ ] 1.1 Write failing tests (covers: {AC1}, {AC2})\n" + line
                root = self.project({spec_rel(SPEC, "design.md"): self.design(tasks)})
                write_state(root, SPEC, state="approved", history=PATH_TO_VERIFYING[:3])
                code, payload = self.cli(root, "state", "set", SPEC, "planned")
                self.assertEqual(code, 1, payload)
                found = next(r for r in payload["refusals"] if r["code"] == "plan_unchecked")
                self.assertTrue(found["forceable"])
                self.assertIn("design.md:", found["message"])
        tasks = (
            f"- [ ] 1.1 Write failing tests (covers: {AC1}, {AC2})\n"
            f"- [ ] 1.2 Add it (covers: {AC1}, {AC2}; new pattern: no helper fits)\n"
        )
        root = self.project({spec_rel(SPEC, "design.md"): self.design(tasks)})
        write_state(root, SPEC, state="approved", history=PATH_TO_VERIFYING[:3])
        code, payload = self.cli(root, "state", "set", SPEC, "planned")
        self.assertEqual(code, 0, payload)

    def test_CLI_KNOWLEDGE_AC05_code_task_without_reuse_warns(self) -> None:
        tasks = (
            f"- [ ] 1.1 Write failing tests (covers: {AC1}, {AC2})\n"
            f"- [ ] 1.2 Add it (covers: {AC1}, {AC2})\n"
            f"- [x] 1.3 Done before (covers: {AC2})\n"
        )
        stack = "- requests 2.32.3 (stack.md)\n- flask latest\n"
        root = self.project({spec_rel(SPEC, "design.md"): self.design(tasks, stack)})
        self.assertEqual(self.plan_issues(root), [])  # draft: an old or unbuilt plan
        write_state(root, SPEC, state="implementing", history=PATH_TO_VERIFYING[:5])
        found = self.plan_issues(root)
        self.assertEqual(
            found, [("plan_latest_version", "warning", 10), ("plan_reuse_missing", "warning", 15)]
        )
        _code, payload = self.cli(root, "validate", SPEC)
        self.assertTrue(payload["ok"], payload)
