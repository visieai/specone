"""Tests for `specone context`, `specone next` and `specone handoff` (spec: CLI-CONTEXT).

`specone.context` is imported inside the tests, so a missing module fails only
the tests that need it. Tests run through `specone.cli.main`, which imports
every command module.

AC IDs of fixture specs are built from parts (`flow_support.ac_ids`) so that
tracing this repository does not count them as mentions of real ACs.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import (
    ac_ids,
    design_md,
    green_runs,
    json_out,
    spec_md,
    spec_rel,
    write_state,
)
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli

SPEC = "DEMO"
AC1, AC2 = ac_ids(SPEC, 2)
QUESTION = "Which database do we use?"

API_WEB_CONFIG = (
    '[[apps]]\nname = "api"\npath = "services/api"\ntest = "pytest -q"\n'
    'lint = "ruff check ."\n\n'
    '[[apps]]\nname = "web"\npath = "web"\ntest = "npm test"\n'
)

KNOWLEDGE = {
    ".specone/knowledge/common/stack.md": "Python 3.11.",  # 12 chars -> 3 tokens
    ".specone/knowledge/common/style/naming.md": "snake_case names",  # 16 -> 4
    ".specone/knowledge/apps/api/conventions.md": "Use FastAPI routers here.",  # 25 -> 7
    ".specone/knowledge/apps/web/ui.md": "React components only.",
}


def ceil4(text: str) -> int:
    """Returns characters / 4, rounded up.

    Args:
        text: The text.

    Returns:
        The approximate token count.
    """
    return (len(text) + 3) // 4


def run_record(
    phase: str, exit_code: int, *, commit: str | None, matched: bool = True, move_index: int = 0
) -> dict[str, Any]:
    """Builds one test run record.

    Args:
        phase: `red`, `green` or `verify`.
        exit_code: The command's exit code.
        commit: The commit the run saw.
        matched: Whether the result matched the phase.
        move_index: `len(history)` when the run started.

    Returns:
        A run dict as in the state file contract.
    """
    return {
        "phase": phase,
        "command": "python -m unittest",
        "cwd": ".",
        "exit_code": exit_code,
        "timed_out": False,
        "matched": matched,
        "commit": commit,
        "dirty": False,
        "duration_s": 0.5,
        "started_at": "2026-12-01T10:00:00Z",
        "output_tail": "",
        "move_index": move_index,
    }


def blocker_finding() -> dict[str, Any]:
    """Builds one valid open blocker finding for `specone findings add`.

    Returns:
        The finding dict.
    """
    return {
        "lens": "security",
        "severity": "blocker",
        "slug": "sql-injection",
        "file": "src/db.py",
        "line": 4,
        "ac": None,
        "summary": "User input reaches the SQL query.",
        "evidence": "src/db.py:4 builds the query with an f-string.",
        "verified": False,
    }


class ContextCase(unittest.TestCase):
    """Base class: temporary projects and CLI helpers."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--root` and JSON output.

        Args:
            root: The project root.
            *args: The command and its arguments.

        Returns:
            The exit code and the payload.
        """
        return json_out([*args, "--root", str(root)])

    def assert_schema(self, payload: Mapping[str, Any], name: str) -> None:
        """Checks a payload against a schema in docs/schemas.

        Args:
            payload: The JSON payload.
            name: The schema name, for example `context-1`.
        """
        self.assertEqual(check(dict(payload), load_schema(name)), [], payload)

    def snapshot(self, root: Path) -> dict[str, tuple[int, bytes]]:
        """Records every file under a folder with its mtime and content.

        Args:
            root: The folder.

        Returns:
            POSIX path to (mtime_ns, bytes).
        """
        return {
            p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.read_bytes())
            for p in root.rglob("*")
            if p.is_file()
        }

    def add_blocker(self, root: Path, spec_id: str) -> None:
        """Records one open blocker finding for a spec through `specone findings add`.

        Args:
            root: The project root.
            spec_id: The spec ID.
        """
        source = self.tmp() / "findings.json"
        source.write_text(json.dumps([blocker_finding()]), encoding="utf-8")
        target = root / str(blocker_finding()["file"])  # findings name real files (C.3)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_text("x = 1\n" * 100, encoding="utf-8")
        code, payload = self.cli(
            root, "findings", "add", spec_id, "--lens", "security", "--input", str(source)
        )
        self.assertEqual(code, 0, payload)


# --- CLI-CONTEXT-AC01: context bundle ----------------------------------------


class ContextBundleTest(ContextCase):
    """CLI-CONTEXT-AC01: one JSON document with everything a skill needs."""

    def project(self) -> Path:
        """Writes a project with apps `api` and `web` and spec DEMO of app `api`.

        Returns:
            The project root.
        """
        files: dict[str, str | bytes] = {
            ".specone/config.toml": API_WEB_CONFIG,
            spec_rel(SPEC): spec_md(SPEC, app="api", open_questions=[QUESTION]),
            spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2], done=1, total=2),
            # A test that mentions only the first AC (CLI-CONTEXT-AC01 trace per AC).
            "tests/test_demo.py": f"def test_one():\n    # covers {AC1}\n    pass\n",
        }
        files.update(KNOWLEDGE)
        return make_project(self.tmp(), files)

    def test_CLI_CONTEXT_AC01_bundle_fields_and_schema(self) -> None:
        root = self.project()
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        self.assertEqual(payload["schema"], "specone.context/1")
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["id"], SPEC)

        # Parsed spec: front matter, ACs and open questions.
        spec = payload["spec"]
        self.assertEqual(spec["file"], spec_rel(SPEC))
        self.assertEqual(spec["frontmatter"]["id"], SPEC)
        self.assertEqual(spec["frontmatter"]["app"], "api")
        self.assertEqual([ac["id"] for ac in spec["acs"]], [AC1, AC2])
        self.assertEqual(len(spec["open_questions"]), 1)
        self.assertIn(QUESTION, spec["open_questions"][0])

        # State and lane (no state file: the default draft/full).
        self.assertEqual(payload["state"]["state"], "draft")
        self.assertEqual(payload["state"]["lane"], "full")
        self.assertIsNone(payload["state"]["last_run"])

        # Allowed next states from the move table.
        self.assertIn("spec_review", payload["allowed_next"])
        self.assertNotIn("done", payload["allowed_next"])

        # Trace per AC.
        trace = {row["id"]: row["tests"] for row in payload["trace"]}
        self.assertEqual(set(trace), {AC1, AC2})
        self.assertEqual([t["file"] for t in trace[AC1]], ["tests/test_demo.py"])
        self.assertEqual(trace[AC2], [])

        # The app's configured commands (missing keys are null).
        self.assertEqual(
            payload["app"],
            {
                "name": "api",
                "path": "services/api",
                "test": "pytest -q",
                "lint": "ruff check .",
                "typecheck": None,
                "check": None,  # VERIFY-CHECK-AC01: an unset `check` is null
                "spec_test_in_check": False,  # no `check`, so false
            },
        )

        # Design summary.
        self.assertEqual(payload["design"]["file"], spec_rel(SPEC, "design.md"))
        self.assertEqual(payload["design"]["tasks_done"], 1)
        self.assertEqual(payload["design"]["tasks_total"], 2)
        self.assertIsNone(payload["task"])

        # Files read for the bundle, with tokens, and their sum.
        paths = [f["path"] for f in payload["files"]]
        self.assertIn(spec_rel(SPEC), paths)
        self.assertIn(spec_rel(SPEC, "design.md"), paths)
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(payload["estimated_tokens"], sum(f["tokens"] for f in payload["files"]))
        spec_text = (root / spec_rel(SPEC)).read_text(encoding="utf-8")
        spec_row = next(f for f in payload["files"] if f["path"] == spec_rel(SPEC))
        self.assertEqual(spec_row["tokens"], ceil4(spec_text))

    def test_CLI_CONTEXT_AC01_only_own_app_knowledge(self) -> None:
        root = self.project()
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        knowledge = {row["path"]: row["tokens"] for row in payload["knowledge"]}
        expected = {
            path: ceil4(text) for path, text in KNOWLEDGE.items() if "/apps/web/" not in path
        }
        self.assertEqual(knowledge, expected)
        self.assertFalse(any("/apps/web/" in path for path in knowledge))
        files = {row["path"] for row in payload["files"]}
        self.assertTrue(set(expected) <= files)
        self.assertNotIn(".specone/knowledge/apps/web/ui.md", files)

    def test_CLI_CONTEXT_AC01_spec_without_app_gets_common_knowledge_only(self) -> None:
        files: dict[str, str | bytes] = {
            ".specone/config.toml": API_WEB_CONFIG,
            spec_rel(SPEC): spec_md(SPEC),
        }
        files.update(KNOWLEDGE)
        root = make_project(self.tmp(), files)
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertIsNone(payload["app"])
        self.assertIsNone(payload["design"])
        self.assertEqual(
            {row["path"] for row in payload["knowledge"]}, {p for p in KNOWLEDGE if "/common/" in p}
        )

    def test_CLI_CONTEXT_AC01_unknown_app_is_warned_by_name(self) -> None:
        # CLI-CONTEXT-AC01: `app: mobile` names no configured app; say so, by name.
        files: dict[str, str | bytes] = {
            ".specone/config.toml": API_WEB_CONFIG,
            spec_rel(SPEC): spec_md(SPEC, app="mobile"),
        }
        root = make_project(self.tmp(), files)
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        unknown = [w for w in payload["warnings"] if w["code"] == "app_unknown"]
        self.assertEqual(len(unknown), 1, payload)
        self.assertIn("mobile", unknown[0]["message"])
        self.assertIn("api", unknown[0]["message"])
        code, out, _err = run_cli(["context", SPEC, "--root", str(root)])
        self.assertEqual(code, 0, out)
        self.assertIn("mobile", out)
        self.assertNotIn("names no app", out)

    def test_CLI_CONTEXT_AC01_tokens_is_chars_over_4_rounded_up(self) -> None:
        from specone.context import tokens

        self.assertEqual(tokens(""), 0)
        self.assertEqual(tokens("abcd"), 1)
        self.assertEqual(tokens("abcde"), 2)
        self.assertEqual(tokens("x" * 40001), 10001)

    def test_CLI_CONTEXT_AC01_context_and_next_are_read_only(self) -> None:
        root = self.project()
        write_state(root, SPEC, state="draft")
        before = self.snapshot(root)
        for args in (("context", SPEC), ("next", SPEC), ("next",)):
            with self.subTest(args=args):
                code, payload = self.cli(root, *args)
                self.assertEqual(code, 0, payload)
        self.assertEqual(self.snapshot(root), before)


# --- VERIFY-CHECK-AC01: the app's check command ------------------------------


class AppCheckTest(ContextCase):
    """VERIFY-CHECK-AC01: `app.check` is the app's check command, or null."""

    def check_project(self, web_check: str) -> Path:
        """Writes apps `api` (check set) and `web`, with specs DEMO (api) and WEB (web).

        Args:
            web_check: The raw `check` line of app `web`, or "" to leave it out.

        Returns:
            The project root.
        """
        config = (
            '[[apps]]\nname = "api"\npath = "services/api"\ntest = "pytest -q"\n'
            'lint = "ruff check ."\ncheck = "make check"\n\n'
            f'[[apps]]\nname = "web"\npath = "web"\ntest = "npm test"\n{web_check}'
        )
        return make_project(
            self.tmp(),
            {
                ".specone/config.toml": config,
                spec_rel(SPEC): spec_md(SPEC, app="api"),
                spec_rel("WEB"): spec_md("WEB", app="web"),
            },
        )

    def test_VERIFY_CHECK_AC01_check_set_is_in_app(self) -> None:
        # VERIFY-CHECK-AC01: the spec's app sets `check`: `app.check` is the
        # command; the other app fields are unchanged; schema-valid.
        root = self.check_project("")
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        self.assertEqual(
            payload["app"],
            {
                "name": "api",
                "path": "services/api",
                "test": "pytest -q",
                "lint": "ruff check .",
                "typecheck": None,
                "check": "make check",
                "spec_test_in_check": False,  # the spec sets no `test`
            },
        )

    def test_VERIFY_CHECK_AC01_missing_blank_or_non_string_check_is_null(self) -> None:
        # VERIFY-CHECK-AC01: `check` missing, blank or not a string: `check: null`
        # (counts as not set); the other app fields are unchanged; schema-valid.
        for label, line in (
            ("missing", ""),
            ("empty", 'check = ""\n'),
            ("blank", 'check = "   "\n'),
            ("number", "check = 5\n"),
            ("list", 'check = ["make", "check"]\n'),
            ("bool", "check = true\n"),
        ):
            with self.subTest(check=label):
                root = self.check_project(line)
                code, payload = self.cli(root, "context", "WEB")
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "context-1")
                self.assertEqual(
                    payload["app"],
                    {
                        "name": "web",
                        "path": "web",
                        "test": "npm test",
                        "lint": None,
                        "typecheck": None,
                        "check": None,
                        "spec_test_in_check": False,  # no `check`
                    },
                )


# --- CLI-CONTEXT-AC02: next step for one spec --------------------------------


def module_md(paths: str) -> str:
    """Builds a module knowledge file (CLI-INIT-AC06) with a `paths` line.

    Args:
        paths: The raw `paths:` value, for example `[app/api/**]`.

    Returns:
        The file text.
    """
    return f"---\npaths: {paths}\nsource: x/apps.py\n---\n\n# Module\n\n## Purpose\n"


MODULES = {
    ".specone/knowledge/apps/api/modules/billing.md": module_md("[services/api/billing/**]"),
    ".specone/knowledge/apps/api/modules/users.md": module_md("[services/api/users/**]"),
    ".specone/knowledge/apps/api/modules/tests.md": module_md("[services/api/tests/**]"),
    ".specone/knowledge/apps/web/modules/billing.md": module_md("[services/api/billing/**]"),
}


def spec_with_paths(code: str | None, tests: str | None) -> str:
    """Builds spec DEMO of app `api` with optional `code` and `tests` fields.

    Args:
        code: The raw `code:` value, or None to leave it out.
        tests: The raw `tests:` value, or None to leave it out.

    Returns:
        The spec text.
    """
    extra = (f"code: {code}\n" if code else "") + (f"tests: {tests}\n" if tests else "")
    return spec_md(SPEC, app="api").replace("owner: tester\n", f"owner: tester\n{extra}", 1)


class ModuleKnowledgeTest(ContextCase):
    """CLI-CONTEXT-AC01: module files by path overlap in `apps` mode (D0036)."""

    def project(self, mode: str, spec: str, extra: Mapping[str, str] | None = None) -> Path:
        """Writes apps `api` and `web` with module files and spec DEMO.

        Args:
            mode: The `[knowledge] mode` value.
            spec: The spec text.
            extra: More files.

        Returns:
            The project root.
        """
        config = API_WEB_CONFIG + f'\n[knowledge]\nmode = "{mode}"\n'
        files: dict[str, str | bytes] = {".specone/config.toml": config, spec_rel(SPEC): spec}
        files.update(KNOWLEDGE)
        files.update(MODULES)
        files.update(extra or {})
        return make_project(self.tmp(), files)

    def knowledge(self, root: Path) -> tuple[set[str], dict[str, Any]]:
        """Runs context and returns the knowledge paths and the payload."""
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        return {row["path"] for row in payload["knowledge"]}, payload

    def test_CLI_CONTEXT_AC01_apps_mode_loads_overlapping_modules_only(self) -> None:
        spec = spec_with_paths("[services/api/billing/invoice.py]", "[services/api/tests/]")
        paths, payload = self.knowledge(self.project("apps", spec))
        base = {p for p in KNOWLEDGE if "/apps/web/" not in p}
        self.assertEqual(
            paths,
            base
            | {
                ".specone/knowledge/apps/api/modules/billing.md",
                ".specone/knowledge/apps/api/modules/tests.md",
            },
        )
        files = {row["path"] for row in payload["files"]}
        self.assertIn(".specone/knowledge/apps/api/modules/billing.md", files)
        self.assertNotIn(".specone/knowledge/apps/web/modules/billing.md", files)
        self.assertEqual(payload["warnings"], [])

    def test_CLI_CONTEXT_AC01_wide_spec_glob_reaches_modules(self) -> None:
        spec = spec_with_paths("[services/api/**/*.py]", None)
        paths, _payload = self.knowledge(self.project("apps", spec))
        mods = {p for p in paths if "/modules/" in p}
        self.assertEqual(len(mods), 3)
        narrow = spec_with_paths("[services/api/*.py]", None)
        paths, _payload = self.knowledge(self.project("apps", narrow))
        self.assertEqual({p for p in paths if "/modules/" in p}, set())

    def test_CLI_CONTEXT_AC01_spec_without_code_or_tests_gets_no_modules(self) -> None:
        paths, _payload = self.knowledge(self.project("apps", spec_with_paths(None, None)))
        self.assertEqual({p for p in paths if "/modules/" in p}, set())
        self.assertEqual(paths, {p for p in KNOWLEDGE if "/apps/web/" not in p})

    def test_CLI_CONTEXT_AC01_common_mode_never_loads_modules(self) -> None:
        spec = spec_with_paths("[services/api/billing/invoice.py]", None)
        paths, payload = self.knowledge(self.project("common", spec))
        self.assertEqual(paths, {p for p in KNOWLEDGE if "/apps/web/" not in p})
        self.assertEqual(payload["warnings"], [])

    def test_CLI_CONTEXT_AC01_module_without_valid_paths_is_warned_not_loaded(self) -> None:
        bad = {
            ".specone/knowledge/apps/api/modules/none.md": "# No front matter\n",
            ".specone/knowledge/apps/api/modules/empty.md": module_md("[]"),
            ".specone/knowledge/apps/api/modules/text.md": module_md("services/api/billing/**"),
            ".specone/knowledge/apps/api/modules/up.md": module_md("[../outside/**]"),
            ".specone/knowledge/apps/api/modules/abs.md": module_md("[/etc/**]"),
            ".specone/knowledge/apps/api/modules/broken.md": "---\n  bad: [x\n---\n",
        }
        spec = spec_with_paths("[services/api/billing/invoice.py]", None)
        paths, payload = self.knowledge(self.project("apps", spec, bad))
        for rel in bad:
            self.assertNotIn(rel, paths)
        self.assertIn(".specone/knowledge/apps/api/modules/billing.md", paths)
        warned = sorted(w["file"] for w in payload["warnings"])
        self.assertEqual(warned, sorted(bad))
        self.assertEqual({w["code"] for w in payload["warnings"]}, {"module_paths_invalid"})

    def test_CLI_CONTEXT_AC01_folder_entry_without_slash_reaches_module(self) -> None:
        spec = spec_with_paths("[services/api/billing]", None)
        extra = {"services/api/billing/invoice.py": "x = 1\n"}
        paths, _payload = self.knowledge(self.project("apps", spec, extra))
        self.assertIn(".specone/knowledge/apps/api/modules/billing.md", paths)

    def test_CLI_CONTEXT_AC01_unknown_mode_and_big_files_warn(self) -> None:
        spec = spec_with_paths("[services/api/billing/invoice.py]", None)
        big = {".specone/knowledge/apps/api/huge.md": "word " * 2000}
        root = self.project("app", spec, big)
        _paths, payload = self.knowledge(root)
        codes = {w["code"] for w in payload["warnings"]}
        self.assertEqual(codes, {"knowledge_mode_invalid", "file_over_budget"})
        code, out, _err = run_cli(["context", SPEC, "--root", str(root)])
        self.assertEqual(code, 0, out)
        self.assertIn("warning: knowledge_mode_invalid", out)

    def test_CLI_CONTEXT_AC01_globs_overlap(self) -> None:
        from specone.trace import compile_glob, globs_overlap

        def overlap(a: str, b: str) -> bool:
            result = globs_overlap(compile_glob(a), compile_glob(b))
            self.assertEqual(result, globs_overlap(compile_glob(b), compile_glob(a)), (a, b))
            return result

        self.assertTrue(overlap("app/api/**", "app/api/x.py"))
        self.assertTrue(overlap("app/api/**", "app/**"))
        self.assertTrue(overlap("app/api/**", "**/*.py"))
        self.assertTrue(overlap("app/api/**", "app/*/x.py"))
        self.assertTrue(overlap("app/(auth)/**", "app/(auth)/page.tsx"))
        self.assertTrue(overlap("app/[id]/**", "app/[id]/page.tsx"))
        self.assertTrue(overlap("a/*.py", "a/b*.py"))
        self.assertFalse(overlap("app/api/**", "app/api"))
        self.assertFalse(overlap("app/api/**", "app/apis/x.py"))
        self.assertFalse(overlap("app/api/**", "app/*.py"))
        self.assertFalse(overlap("app/api/**", "tests/test_x.py"))
        self.assertFalse(overlap("app/[id]/**", "app/i/page.tsx"))
        self.assertFalse(overlap("a/b", "a/b/c"))


class ReviewRoleTest(ContextCase):
    """CLI-CONTEXT-AC08: `--role review` keeps only what a reviewer needs."""

    def test_CLI_CONTEXT_AC08_review_role_keeps_stack_conventions_and_modules(self) -> None:
        config = API_WEB_CONFIG + '\n[knowledge]\nmode = "apps"\n'
        spec = spec_with_paths("[services/api/billing/invoice.py]", None)
        files: dict[str, str | bytes] = {".specone/config.toml": config, spec_rel(SPEC): spec}
        files.update(KNOWLEDGE)
        files.update(MODULES)
        root = make_project(self.tmp(), files)
        code, full = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, full)
        self.assertIsNone(full["role"])
        code, payload = self.cli(root, "context", SPEC, "--role", "review")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        self.assertEqual(payload["role"], "review")
        kept = {
            ".specone/knowledge/common/stack.md",
            ".specone/knowledge/apps/api/conventions.md",
            ".specone/knowledge/apps/api/modules/billing.md",
        }
        self.assertEqual({row["path"] for row in payload["knowledge"]}, kept)
        paths = {row["path"] for row in payload["files"]}
        self.assertNotIn(".specone/knowledge/common/style/naming.md", paths)
        self.assertTrue(kept <= paths)
        self.assertEqual(payload["estimated_tokens"], sum(f["tokens"] for f in payload["files"]))
        self.assertLess(payload["estimated_tokens"], full["estimated_tokens"])
        self.assertEqual(payload["patterns"], full["patterns"])


class NextForSpecTest(ContextCase):
    """CLI-CONTEXT-AC02: one action, a one-line reason and a command per state."""

    def test_CLI_CONTEXT_AC02_action_per_state(self) -> None:
        cases: list[tuple[str, dict[str, Any], dict[str, str], str, str | None]] = [
            ("draft", {}, {}, "review spec", "/specone:spec {id}"),
            # CLI-CONTEXT Constraints (step-1-5 item 12): the review comes first.
            ("spec_review", {}, {}, "approve", "/specone:spec {id}"),
            (
                "spec_review",
                {},
                {"review-request.md": "Please review.\n"},
                "developer review",
                "specone approve",
            ),
            ("approved", {}, {}, "start build", "/specone:spec {id}"),
            ("planned", {}, {}, "build", "/specone:spec {id}"),
            ("implementing", {"runs": green_runs(0)}, {}, "build", "/specone:spec {id}"),
            ("reviewing", {"runs": green_runs(0)}, {}, "build", "/specone:spec {id}"),
            ("verifying", {"runs": green_runs(0)}, {}, "build", "/specone:spec {id}"),
            (
                "blocked",
                {"blocked_from": "implementing", "question": QUESTION},
                {},
                "answer blocked question",
                "/specone:spec {id}",
            ),
            ("done", {}, {}, "done", None),
            # HUMAN-COMMANDS-AC03: a cancelled spec names starting a new one.
            ("cancelled", {}, {}, "cancelled", "/specone:spec <idea>"),
        ]
        for state, fields, extra, action, command in cases:
            with self.subTest(state=state, action=action):
                files: dict[str, str | bytes] = {
                    spec_rel(SPEC): spec_md(SPEC),
                    spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
                }
                for name, text in extra.items():
                    files[spec_rel(SPEC, name)] = text
                root = make_project(self.tmp(), files)
                write_state(root, SPEC, state=state, **fields)
                code, payload = self.cli(root, "next", SPEC)
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "next-1")
                self.assertEqual(payload["schema"], "specone.next/1")
                self.assertEqual(payload["spec_id"], SPEC)
                self.assertEqual(payload["action"], action)
                self.assertTrue(payload["reason"].strip())
                self.assertNotIn("\n", payload["reason"])
                if command is None:
                    self.assertIsNone(payload["command"])
                else:
                    self.assertTrue(
                        payload["command"].startswith(command.format(id=SPEC)), payload["command"]
                    )
                if state == "blocked":
                    self.assertIn(QUESTION, payload["reason"])
                if action == "build":
                    self.assertIn(state, payload["reason"])

    def test_CLI_CONTEXT_AC02_command_uses_placed_skill_entry_point(self) -> None:
        cases = (
            (".claude/skills/specone-spec", "/specone-spec"),
            (".agents/skills/specone-spec", "the skill specone-spec"),
        )
        for folder, entry in cases:
            with self.subTest(folder=folder):
                root = make_project(
                    self.tmp(),
                    {
                        spec_rel(SPEC): spec_md(SPEC),
                        spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
                        f"{folder}/SKILL.md": "---\nname: specone-spec\n---\n",
                    },
                )
                write_state(root, SPEC, state="approved")
                code, payload = self.cli(root, "next", SPEC)
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "next-1")
                self.assertEqual(payload["command"], f"{entry} {SPEC}")

    def test_CLI_CONTEXT_AC02_open_blockers_give_fix_blockers(self) -> None:
        root = make_project(
            self.tmp(),
            {
                spec_rel(SPEC): spec_md(SPEC),
                spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
            },
        )
        self.add_blocker(root, SPEC)
        write_state(root, SPEC, state="reviewing", runs=green_runs(0))
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        self.assertEqual(payload["action"], "fix blockers")
        self.assertIn("F1", payload["reason"])
        self.assertEqual(payload["command"], f"/specone:spec {SPEC}")

    def test_CLI_CONTEXT_AC02_unknown_id_lists_known(self) -> None:
        root = make_project(
            self.tmp(),
            {
                spec_rel(SPEC): spec_md(SPEC),
                spec_rel("OTHER"): spec_md("OTHER"),
            },
        )
        for command in ("context", "next"):
            with self.subTest(command=command):
                code, payload = self.cli(root, command, "NOPE")
                self.assertEqual(code, 1, payload)
                self.assertEqual(payload["schema"], "specone.error/1")
                self.assertIn("NOPE", payload["error"])
                self.assertIn(SPEC, payload["error"])
                self.assertIn("OTHER", payload["error"])


# --- CLI-CONTEXT-AC03: next step for the project -----------------------------


class NextForProjectTest(ContextCase):
    """CLI-CONTEXT-AC03: the single most urgent action, in a fixed rule order."""

    def test_CLI_CONTEXT_AC03_not_initialized_gives_init(self) -> None:
        root = self.tmp()
        (root / "README.md").write_text("no specone here\n", encoding="utf-8")
        for args in (("next",), ("next", "ANY")):
            with self.subTest(args=args):
                code, payload = self.cli(root, *args)
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "next-1")
                self.assertEqual(payload["action"], "init")
                self.assertIsNone(payload["spec_id"])
                # Owner plan 2026-12-02 (PROGRESS B.2): `/specone:spec` sets up on first use.
                self.assertEqual(payload["command"], "/specone:spec <idea>")
                self.assertEqual(payload["cli_command"], "specone init")
                self.assertTrue(payload["reason"].strip())
        self.assertFalse((root / ".specone").exists())

    def test_CLI_CONTEXT_AC03_empty_project_suggests_spec(self) -> None:
        root = make_project(self.tmp(), {})
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        self.assertEqual(payload["action"], "spec")
        self.assertIsNone(payload["spec_id"])
        self.assertTrue(payload["command"].startswith("/specone:spec"))
        self.assertTrue(payload["cli_command"].startswith("specone new"))
        self.assertIn("no specs yet", payload["reason"])

    def test_CLI_CONTEXT_AC03_project_next_uses_placed_skill(self) -> None:
        cases = (
            (".claude/skills/specone-spec", "/specone-spec"),
            (".agents/skills/specone-spec", "the skill specone-spec"),
        )
        for folder, entry in cases:
            with self.subTest(folder=folder):
                root = make_project(
                    self.tmp(), {f"{folder}/SKILL.md": "---\nname: specone-spec\n---\n"}
                )
                code, payload = self.cli(root, "next")
                self.assertEqual(code, 0, payload)
                self.assertEqual(payload["action"], "spec")
                self.assertEqual(payload["command"], f"{entry} <idea>")

    def test_CLI_CONTEXT_AC03_unconfirmed_stack_is_mentioned(self) -> None:
        stack = {".specone/knowledge/apps/web/stack.md": "# Stack\n\nstatus: unconfirmed\n"}
        root = make_project(self.tmp(), stack)
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertIn("web", payload["reason"])
        self.assertIn("review", payload["reason"])

    def test_CLI_CONTEXT_AC03_text_puts_cli_command_first(self) -> None:
        # CLI-CONTEXT-AC03 text, as SIMPLE-NEXT-AC01 prints it: the reason, then
        # one `run:` line; `--json` keeps both commands.
        root = make_project(self.tmp(), {})
        code, out, _err = run_cli(["next", "--root", str(root)])
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("spec: no specs yet"), out)
        self.assertEqual(lines[1], "  run: /specone:spec <idea>")
        self.assertNotIn("  cli:", out)
        code, payload = self.cli(root, "next")
        self.assertEqual(payload["command"], "/specone:spec <idea>")
        self.assertTrue(payload["cli_command"].startswith("specone new"), payload)

    def test_CLI_CONTEXT_AC03_rule_order(self) -> None:
        # IDs sort so that a less urgent spec always comes first in load order;
        # the rule order, not the file order, must pick the winner.
        specs: dict[str, tuple[str, dict[str, Any]]] = {
            "ALPHA": ("approved", {}),
            "BRAVO": ("draft", {}),
            "CHARLIE": ("implementing", {"runs": green_runs(0)}),
            "DELTA": ("spec_review", {}),
            "ECHO": ("reviewing", {"runs": green_runs(0)}),
            "FOXTROT": ("blocked", {"blocked_from": "implementing", "question": QUESTION}),
            "GOLF": ("done", {}),
        }
        files: dict[str, str | bytes] = {}
        for spec_id in specs:
            files[spec_rel(spec_id)] = spec_md(spec_id)
            files[spec_rel(spec_id, "design.md")] = design_md(spec_id, ac_ids(spec_id, 2))
        root = make_project(self.tmp(), files)
        self.add_blocker(root, "ECHO")
        for spec_id, (state, fields) in specs.items():
            write_state(root, spec_id, state=state, **fields)

        expected = [
            ("FOXTROT", "answer blocked question"),  # blocked questions
            ("ECHO", "fix blockers"),  # open review blockers
            ("DELTA", "approve"),  # waiting approvals
            ("CHARLIE", "build"),  # in progress (before drafts)
            ("BRAVO", "review spec"),  # in progress: drafts
            ("ALPHA", "start build"),  # approved, not started
        ]
        for spec_id, action in expected:
            with self.subTest(winner=spec_id):
                code, payload = self.cli(root, "next")
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "next-1")
                self.assertEqual(
                    (payload["spec_id"], payload["action"]), (spec_id, action), payload
                )
            write_state(root, spec_id, state="cancelled")

        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["action"], "spec")
        self.assertIsNone(payload["spec_id"])

    def test_CLI_CONTEXT_AC03_developer_review_counts_as_waiting_approval(self) -> None:
        files: dict[str, str | bytes] = {
            spec_rel("ALPHA"): spec_md("ALPHA"),
            spec_rel("BRAVO"): spec_md("BRAVO"),
            spec_rel("BRAVO", "review-request.md"): "Please review.\n",
        }
        root = make_project(self.tmp(), files)
        write_state(root, "ALPHA", state="approved")
        write_state(root, "BRAVO", state="spec_review")
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["spec_id"], payload["action"]), ("BRAVO", "developer review"))

    def test_CLI_CONTEXT_AC03_first_spec_in_load_order_wins_within_group(self) -> None:
        files: dict[str, str | bytes] = {
            spec_rel("ALPHA"): spec_md("ALPHA"),
            spec_rel("BRAVO"): spec_md("BRAVO"),
        }
        root = make_project(self.tmp(), files)
        for spec_id in ("ALPHA", "BRAVO"):
            write_state(
                root,
                spec_id,
                state="blocked",
                blocked_from="draft",
                question=f"{spec_id} question?",
            )
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["spec_id"], "ALPHA")
        self.assertIn("ALPHA question?", payload["reason"])


# --- CLI-CONTEXT-AC04: handoff note and context budget -----------------------


def git(root: Path, *args: str) -> str:
    """Runs git inside a temporary repository with a local identity.

    Args:
        root: The repository folder.
        *args: The git arguments.

    Returns:
        Stripped stdout.
    """
    done = subprocess.run(
        [
            "git",
            "-c",
            "user.name=Tester",
            "-c",
            "user.email=tester@example.com",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def budget_design() -> str:
    """Builds a design whose task 1.3 names files and shares an AC with one row.

    Returns:
        The design text: tasks 1.1 and 1.2 done, 1.3 open.
    """
    return (
        f"# Design: {SPEC}\n\n## Approach\n\nSimple.\n\n"
        "## Files to change\n\n"
        "| File | Change | ACs |\n|---|---|---|\n"
        f"| `src/app.py` | Edit | {AC2} |\n"
        f"| `src/unrelated.py` | Edit | {AC1} |\n\n"
        "## Tasks\n\n"
        f"- [x] 1.1 First (covers: {AC1})\n"
        f"- [x] 1.2 Second (covers: {AC1})\n"
        f"- [ ] 1.3 Change `src/extra.py` and `src/missing.py` (covers: {AC2})\n\n"
        "## Risks\n\n- None.\n"
    )


class AcceptedNextTest(ContextCase):
    """Owner-accepted recommendations of 2026-12-01 (CLI-CONTEXT AC02, AC03, Constraints)."""

    def spec_project(self, state: str, extra: Mapping[str, str] | None = None) -> Path:
        """Writes a project with `DEMO` in a state.

        Args:
            state: The state.
            extra: More files to write.

        Returns:
            The project root.
        """
        files: dict[str, str | bytes] = {
            spec_rel(SPEC): spec_md(SPEC),
            spec_rel(SPEC, "design.md"): design_md(SPEC, [AC1, AC2]),
        }
        files.update(extra or {})
        root = make_project(self.tmp(), files)
        write_state(root, SPEC, state=state)
        return root

    def test_CLI_CONTEXT_AC02_spec_review_command_is_the_spec_skill(self) -> None:
        # CLI-CONTEXT Constraints (step-1-5 items 12 and 13).
        root = self.spec_project("spec_review")
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        self.assertEqual(payload["action"], "approve")
        self.assertEqual(payload["command"], f"/specone:spec {SPEC}")
        # APPROVE-NO-ID-AC01: the only spec waiting needs no ID.
        self.assertEqual(payload["cli_command"], "specone approve")
        root = self.spec_project("spec_review", {spec_rel(SPEC, "review-request.md"): "x\n"})
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(payload["action"], "developer review")
        # OWNER-COMMANDS-AC03 (replaces APPROVE-BY-DEFAULT-AC01 review F5 here): the
        # reason names no CLI approve command, so no `--by` either.
        self.assertTrue(
            payload["reason"].startswith("the spec waits for a developer to review and approve it"),
            payload["reason"],
        )
        self.assertNotIn("specone approve", payload["reason"])
        self.assertEqual(payload["command"], "specone approve")

    def test_CLI_CONTEXT_AC02_commands_name_the_project_launcher(self) -> None:
        # CLI-CONTEXT Constraints (step-1-4 item 5): `.specone/bin/specone` when it exists.
        launcher = {".specone/bin/specone": "#!/bin/sh\n"}
        root = self.spec_project("approved", launcher)
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["cli_command"], f".specone/bin/specone state set {SPEC} planned")
        root = self.spec_project(
            "spec_review", {**launcher, spec_rel(SPEC, "review-request.md"): "x"}
        )
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(payload["command"], ".specone/bin/specone approve")
        self.assertEqual(payload["cli_command"], payload["command"])
        stack = {**launcher, ".specone/knowledge/apps/web/stack.md": "status: unconfirmed\n"}
        root = make_project(self.tmp(), stack)
        code, payload = self.cli(root, "next")
        self.assertEqual(
            payload["cli_command"],
            ".specone/bin/specone stack detect --app web --write --confirmed",
        )
        root = make_project(
            self.tmp(), {".specone/knowledge/apps/web/stack.md": "status: unconfirmed\n"}
        )
        code, payload = self.cli(root, "next")
        self.assertEqual(
            payload["cli_command"], "specone stack detect --app web --write --confirmed"
        )

    def test_CLI_CONTEXT_AC02_launcher_from_a_subfolder_runs_as_typed(self) -> None:
        # CLI-CONTEXT Constraints, CLI-PROJECT-AC01: from `apps/web` the hint
        # names the launcher relative to that folder, so it runs as typed.
        import contextlib

        root = self.spec_project("approved", {".specone/bin/specone": "#!/bin/sh\n"})
        sub = root / "apps" / "web"
        sub.mkdir(parents=True, exist_ok=True)
        with contextlib.chdir(sub):
            code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assertTrue(
            payload["cli_command"].startswith("../../.specone/bin/specone state set "), payload
        )
        self.assertTrue((sub / payload["cli_command"].split()[0]).is_file())
        with contextlib.chdir(root):
            code, payload = self.cli(root, "next", SPEC)
        self.assertTrue(payload["cli_command"].startswith(".specone/bin/specone state set "))


# --- CLI-CONTEXT-AC05 to AC07 (Phase 1 checkpoint, owner-accepted) ------------------

SK_ID = "SK001-LOGIN"
SP_ID = "SP-LOGIN"
SK_SOURCE = "specs/001-login/spec.md"
SP_SOURCE = "docs/superpowers/plans/2026-12-01-login.md"


def generated_md(spec_id: str, tool: str, source: str) -> str:
    """Builds a spec as `specone adopt` writes it (ADOPT-AC04).

    Args:
        spec_id: The spec ID.
        tool: `spec-kit` or `superpowers`.
        source: The source path.

    Returns:
        The spec text.
    """
    (ac,) = ac_ids(spec_id, 1)
    return (
        f"---\nid: {spec_id}\ntitle: Login\nstatus: active\nowner: {tool}\n"
        f"generated: specone adopt\nsource: {source}\n---\n\n# Login\n\n"
        "## Purpose\n\nGenerated.\n\n## Acceptance criteria\n\n"
        f"### {ac}: One\n\n- **Given** a\n- **When** b\n- **Then** c\n\n"
        "## Constraints and non-goals\n\n- None.\n\n## History\n\n- Generated.\n"
    )


class PlanDataTest(ContextCase):
    """CLI-CONTEXT-AC05: plan data in the context bundle."""

    def test_CLI_CONTEXT_AC05_missing_acs_files_and_unique_covers(self) -> None:
        ac1, ac2, ac3 = ac_ids(SPEC, 3)
        design = (
            f"# Design: {SPEC}\n\n## Files to change\n\n| File | Change | ACs |\n|---|---|---|\n"
            f"| `src/a.py` | New | {ac1} |\n| `src/b.py` | Edit | {ac1}, {ac2} |\n\n"
            f"## Tasks\n\n- [ ] 1.1 Test {ac2} then {ac1} and {ac2} again (covers: {ac2})\n"
        )
        root = make_project(
            self.tmp(),
            {spec_rel(SPEC): spec_md(SPEC, acs=3), spec_rel(SPEC, "design.md"): design},
        )
        write_state(root, SPEC, state="approved")
        code, payload = self.cli(root, "context", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        self.assertEqual(payload["design"]["missing_acs"], [ac3])
        self.assertEqual(
            payload["design"]["files"],
            [{"path": "src/a.py", "acs": [ac1]}, {"path": "src/b.py", "acs": [ac1, ac2]}],
        )
        self.assertEqual(payload["design"]["tasks"][0]["covers"], [ac2, ac1])
        # The plan guard names the same list.
        code, moved = self.cli(root, "state", "set", SPEC, "planned", "--by", "t")
        self.assertEqual(code, 1, moved)
        self.assertIn(ac3, json.dumps(moved))
        self.assertNotIn(ac1 + ",", moved["refusals"][0]["message"])


class StartStepTest(ContextCase):
    """CLI-CONTEXT-AC06: the build step `/specone:spec <ID>` starts with."""

    def step_for(self, state: str, lane: str, *, done: int = 0, **fields: Any) -> object:
        """Runs `specone next <id>` for DEMO in a state and returns `step`."""
        # CLI-WORKFLOW-AC03 (D0051 A6): `done` needs a configured test command;
        # the app `test` is the command `run_record` writes.
        files: dict[str, str | bytes] = {
            ".specone/config.toml": (
                '[[apps]]\nname = "proj"\npath = "."\ntest = "python -m unittest"\n'
            ),
            spec_rel(SPEC): spec_md(SPEC, app="proj"),
        }
        if fields.pop("design", True):
            files[spec_rel(SPEC, "design.md")] = design_md(SPEC, [AC1, AC2], done=done)
        review = fields.pop("review", False)
        root = make_project(self.tmp(), files)
        self.last_root = root
        write_state(root, SPEC, state=state, lane=lane, **fields)
        if review:
            source = self.tmp() / "none.json"
            source.write_text("[]", encoding="utf-8")
            for lens in ("spec-compliance", "security"):  # the end review has two lenses
                args = ("findings", "add", SPEC, "--lens", lens, "--input", str(source))
                self.assertEqual(self.cli(root, *args)[0], 0)
        code, payload = self.cli(root, "next", SPEC)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        return payload["step"]

    def test_CLI_CONTEXT_AC06_step_per_state(self) -> None:
        history = [{"from": "reviewing", "to": "verifying", "by": "t", "at": "x", "note": None}]
        verify_ok = run_record("verify", 0, commit=None, move_index=1)
        cases: list[tuple[str, str, dict[str, Any], object]] = [
            ("approved", "full", {"design": False}, "plan"),
            ("approved", "quick", {"design": False}, "implement"),
            ("planned", "full", {}, "implement"),
            ("implementing", "full", {"done": 1}, "implement"),
            ("implementing", "full", {"done": 2, "runs": green_runs(0)}, "implement"),
            ("reviewing", "full", {}, "review"),
            ("verifying", "full", {"history": history}, "verify"),
            ("verifying", "quick", {"history": history}, "review"),
            ("verifying", "full", {"history": history, "runs": [verify_ok]}, "verify"),
            (
                "verifying",
                "full",
                {"history": history, "runs": [verify_ok], "review": True},
                "done",
            ),
            ("verifying", "quick", {"history": history, "review": True}, "verify"),
            ("draft", "full", {}, None),
            ("spec_review", "full", {}, None),
            ("done", "full", {}, None),
            ("blocked", "full", {"blocked_from": "implementing", "question": "q"}, None),
        ]
        for state, lane, fields, step in cases:
            with self.subTest(state=state, lane=lane, fields=sorted(fields)):
                self.assertEqual(self.step_for(state, lane, **fields), step)

    def test_FRICTION_FIXES_AC02_verifying_reason_names_step(self) -> None:
        history = [{"from": "reviewing", "to": "verifying", "by": "t", "at": "x", "note": None}]
        # Amended 2026-12-23: the reason follows `step`, so text and JSON agree.
        cases = (
            ("full", {"history": history}, "verify", "verify (tests, lint, typecheck"),
            ("full", {"history": history, "review": True}, "verify", "verify (tests, lint"),
            ("quick", {"history": history}, "review", "run the review"),
        )
        for lane, fields, step, words in cases:
            with self.subTest(lane=lane, fields=sorted(fields)):
                self.step_for("verifying", lane, **fields)
                root = self.last_root
                payload = self.cli(root, "next", SPEC)[1]
                self.assertEqual(payload["step"], step)
                self.assertIn(words, payload["reason"])

    def test_CLI_CONTEXT_AC06_project_next_has_step(self) -> None:
        root = make_project(self.tmp(), {})
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        self.assertIsNone(payload["step"])


class AdoptedNextTest(ContextCase):
    """CLI-CONTEXT-AC07: adopted specs and host-tool projects (E2E bug 4)."""

    def test_CLI_CONTEXT_AC07_generated_spec_gets_prove(self) -> None:
        root = make_project(
            self.tmp(),
            {
                spec_rel(SK_ID): generated_md(SK_ID, "spec-kit", SK_SOURCE),
                spec_rel(SP_ID): generated_md(SP_ID, "superpowers", SP_SOURCE),
                # E2E-FIXES-AC06: /speckit.specone.verify only with a host folder.
                ".specify/memory/constitution.md": "# c\n",
            },
        )
        code, payload = self.cli(root, "next", SK_ID)
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        self.assertEqual(payload["action"], "prove")
        self.assertIn("Spec Kit", payload["reason"])
        self.assertEqual(payload["command"], "/speckit.specone.verify")
        self.assertEqual(
            payload["cli_command"],
            f"specone adopt {SK_SOURCE} && specone validate --require-tests {SK_ID}",
        )
        self.assertIsNone(payload["step"])
        code, payload = self.cli(root, "next", SP_ID)
        self.assertEqual(payload["action"], "prove")
        # Owner plan 2026-12-02 (PROGRESS section B.3): no superpowers-check command.
        self.assertEqual(payload["command"], "/specone:status")
        for value in (payload["command"], payload["cli_command"], payload["reason"]):
            self.assertNotIn("/specone:spec", value)
            self.assertNotIn("/specone:build", value)

    def test_CLI_CONTEXT_AC07_project_skips_generated_specs(self) -> None:
        root = make_project(
            self.tmp(),
            {
                spec_rel(SK_ID): generated_md(SK_ID, "spec-kit", SK_SOURCE),
                spec_rel(SPEC): spec_md(SPEC),
            },
        )
        # LEGACY-SPECS-AC01: a spec with no state.json is legacy; SPEC is a pipeline draft.
        write_state(root, SPEC, state="draft")
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["spec_id"], payload["action"]), (SPEC, "review spec"))

    def test_CLI_CONTEXT_AC07_host_files_without_specs_suggest_adopt(self) -> None:
        for host in (".specify/memory/constitution.md", SP_SOURCE):
            with self.subTest(host=host):
                root = make_project(self.tmp(), {host: "# x\n"})
                code, payload = self.cli(root, "next")
                self.assertEqual(code, 0, payload)
                self.assert_schema(payload, "next-1")
                self.assertEqual(payload["action"], "adopt")
                self.assertEqual(payload["command"], "specone adopt")
                self.assertNotIn("/specone:spec", json.dumps(payload))

    def test_CLI_CONTEXT_AC07_current_adoption_gets_prove(self) -> None:
        # CLI-CONTEXT-AC07 (step-1-7 item 5): after a current adoption the
        # project step is `prove`; a stale adoption (adopt --check would
        # change something) is `adopt` again.
        from tests.adopt_support import LOGIN_PLAN, SP_LOGIN

        root = make_project(self.tmp(), {SP_LOGIN: LOGIN_PLAN})
        self.assertEqual(self.cli(root, "adopt")[0], 0)
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "next-1")
        self.assertEqual(payload["action"], "prove")
        self.assertEqual(payload["command"], "/specone:status")
        self.assertEqual(payload["cli_command"], "specone validate --require-tests")
        self.assertNotIn("/specone:spec", json.dumps(payload))
        status_skill = root / ".agents/skills/specone-status/SKILL.md"
        status_skill.parent.mkdir(parents=True)
        status_skill.write_text("---\nname: specone-status\n---\n", encoding="utf-8")
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["command"], "the skill specone-status")
        plan = root / SP_LOGIN
        plan.write_text(plan.read_text(encoding="utf-8").replace("Login", "Sign-in"), "utf-8")
        code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["action"], payload["command"]), ("adopt", "specone adopt"))


class OneReadPerSpecTest(ContextCase):
    """QA-MASS-AC05 + Constraints (speed, Q1): one run reads each spec file once."""

    def test_QA_MASS_AC05_each_command_reads_each_spec_once(self) -> None:
        import collections

        import specone.spec as spec_module

        files: dict[str, str | bytes] = {spec_rel(f"S{n}"): spec_md(f"S{n}") for n in range(1, 4)}
        files["tests/test_s1.py"] = f"# {ac_ids('S1', 1)[0]}\n"
        root = make_project(self.tmp(), files)
        from specone.secrets import read_bounded as real

        for command in (
            ["validate"],
            ["validate", "--require-tests"],
            ["status"],
            ["context", "S1"],
            ["context", "S1"],
            ["next"],
            ["next", "S1"],
        ):
            reads: collections.Counter[str] = collections.Counter()

            def counted(path: Path, limit: int, reads: collections.Counter[str] = reads) -> bytes:
                reads[str(path)] += 1
                return real(path, limit)

            with self.subTest(command=command):
                with mock.patch.object(spec_module, "read_bounded", counted):
                    code, _payload = self.cli(root, *command)
                self.assertIn(code, (0, 1))
                self.assertEqual(len(reads), 3, reads)
                self.assertEqual(max(reads.values()), 1, reads)

    def test_QA_MASS_AC05_next_parses_each_spec_once(self) -> None:
        # The test above counts only the loader's reads; the state folder
        # lookup parsed each spec.md again.
        import specone.spec as spec_module
        import specone.state as state_module

        files: dict[str, str | bytes] = {spec_rel(f"S{n}"): spec_md(f"S{n}") for n in range(1, 4)}
        root = make_project(self.tmp(), files)
        real = spec_module.parse_spec
        parsed: list[str] = []

        def counted(text: str, path: Path, project_root: Path) -> spec_module.Spec:
            parsed.append(path.parent.name)
            return real(text, path, project_root)

        with (
            mock.patch.object(spec_module, "parse_spec", counted),
            mock.patch.object(state_module, "parse_spec", counted),
        ):
            code, payload = self.cli(root, "next")
        self.assertEqual(code, 0, payload)
        self.assertEqual(sorted(parsed), ["s1", "s2", "s3"])


class HandoffAndBudgetTest(ContextCase):
    """CLI-CONTEXT-AC04: handoff note and the per-task context budget."""

    APP = "def app():\n    return 1\n"
    EXTRA = "EXTRA = 'x' * 10\n"
    UNRELATED = "# not part of task 1.3\n" * 50

    def project(self, config: str = "") -> Path:
        """Writes a project with spec DEMO in `implementing` and a three-task design.

        Args:
            config: The `.specone/config.toml` text.

        Returns:
            The project root.
        """
        root = make_project(
            self.tmp(),
            {
                ".specone/config.toml": config,
                spec_rel(SPEC): spec_md(SPEC, open_questions=[QUESTION]),
                spec_rel(SPEC, "design.md"): budget_design(),
                "src/app.py": self.APP,
                "src/extra.py": self.EXTRA,
                "src/unrelated.py": self.UNRELATED,
                "src/other.py": "OTHER = 1\n",
            },
        )
        write_state(root, SPEC, state="implementing", runs=green_runs(0))
        return root

    def test_CLI_CONTEXT_AC04_task_budget(self) -> None:
        root = self.project()
        code, payload = self.cli(root, "context", SPEC, "--task", "1.3")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        task = payload["task"]
        self.assertEqual(task["id"], "1.3")
        self.assertFalse(task["done"])
        self.assertEqual(task["covers"], [AC2])
        # Backticked paths of the task line plus rows sharing an AC; missing skipped.
        task_files = {row["path"]: row["tokens"] for row in task["files"]}
        self.assertEqual(
            task_files, {"src/extra.py": ceil4(self.EXTRA), "src/app.py": ceil4(self.APP)}
        )
        paths = [row["path"] for row in payload["files"]]
        self.assertIn("src/extra.py", paths)
        self.assertIn("src/app.py", paths)
        self.assertNotIn("src/unrelated.py", paths)
        self.assertNotIn("src/missing.py", paths)
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(payload["estimated_tokens"], sum(r["tokens"] for r in payload["files"]))
        self.assertEqual(payload["max_context_tokens"], 40000)
        self.assertFalse(payload["over_budget"])

        small = self.project("[agents]\nmax_context_tokens = 10\n")
        code, payload = self.cli(small, "context", SPEC, "--task", "1.3")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["max_context_tokens"], 10)
        self.assertGreater(payload["estimated_tokens"], 10)
        self.assertTrue(payload["over_budget"])

    def test_CLI_CONTEXT_AC04_task_files_add_tests_helpers_modules(self) -> None:
        # CLI-CONTEXT-AC04 (step-1-7 item 17): a task also needs the tests that
        # cite its ACs, the app's test helpers and, in `apps` mode, the module
        # files whose `paths` overlap those files.
        config = '[knowledge]\nmode = "apps"\n\n[[apps]]\nname = "web"\npath = "."\n'
        module = "---\npaths: [{glob}]\n---\n\n# Module\n"
        root = make_project(
            self.tmp(),
            {
                ".specone/config.toml": config,
                spec_rel(SPEC): spec_md(SPEC, app="web"),
                spec_rel(SPEC, "design.md"): budget_design(),
                "src/app.py": self.APP,
                "src/extra.py": self.EXTRA,
                "tests/test_two.py": f"# {AC2}\ndef test_two():\n    pass\n",
                "tests/test_one.py": f"# {AC1}\ndef test_one():\n    pass\n",
                "tests/conftest.py": "import pytest\n",
                "tests/helpers.py": "def make():\n    return 1\n",
                "tests/test_untraced.py": "def test_x():\n    pass\n",
                ".specone/knowledge/apps/web/modules/src.md": module.format(glob="src/**"),
                ".specone/knowledge/apps/web/modules/docs.md": module.format(glob="docs/**"),
            },
        )
        write_state(root, SPEC, state="implementing", runs=green_runs(0))
        code, payload = self.cli(root, "context", SPEC, "--task", "1.3")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        task_paths = {row["path"] for row in payload["task"]["files"]}
        self.assertEqual(
            task_paths,
            {
                "src/extra.py",
                "src/app.py",
                "tests/test_two.py",
                "tests/conftest.py",
                "tests/helpers.py",
                ".specone/knowledge/apps/web/modules/src.md",
            },
        )
        paths = [row["path"] for row in payload["files"]]
        self.assertTrue(task_paths <= set(paths))
        self.assertNotIn("tests/test_one.py", paths)
        self.assertNotIn("tests/test_untraced.py", paths)
        self.assertNotIn(".specone/knowledge/apps/web/modules/docs.md", paths)
        self.assertEqual(payload["estimated_tokens"], sum(r["tokens"] for r in payload["files"]))

    def test_CLI_CONTEXT_AC04_unknown_task_exit_1(self) -> None:
        root = self.project()
        code, payload = self.cli(root, "context", SPEC, "--task", "9.9")
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIn("9.9", payload["error"])

    def test_CLI_CONTEXT_AC04_handoff_needs_a_note(self) -> None:
        root = self.project()
        for extra in ((), ("--note", ""), ("--note", "   ")):
            with self.subTest(extra=extra):
                code, payload = self.cli(root, "handoff", SPEC, *extra)
                self.assertEqual(code, 2, payload)
        self.assertFalse((root / ".specone" / "state" / f"{SPEC}.handoff.md").exists())

    @unittest.skipIf(shutil.which("git") is None, "git is not installed")
    def test_CLI_CONTEXT_AC04_committed_task_counts_as_done(self) -> None:
        # CLI-CONTEXT-AC04 (E2E recheck round 3): a task whose `Task: <n>` commit
        # exists on the branch is done, even before its box is checked, so a
        # resumed run never redoes it; other specs' commits do not count.
        root = self.project()
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        git(root, "switch", "-q", "-c", "specone/demo")
        (root / "src" / "extra.py").write_text("EXTRA = 2\n", encoding="utf-8")
        git(root, "commit", "-q", "-am", "feat(OTHER): not ours\n\nTask: 1.3")
        code, payload = self.cli(root, "handoff", SPEC, "--note", "resume")
        self.assertEqual(payload["next_task"]["id"], "1.3", payload)
        (root / "src" / "other.py").write_text("OTHER = 2\n", encoding="utf-8")
        git(root, "commit", "-q", "-am", f"feat({SPEC}): task three\n\nTask: 1.3")
        code, payload = self.cli(root, "handoff", SPEC, "--note", "resume")
        self.assertEqual(code, 0, payload)
        self.assertEqual((payload["tasks_done"], payload["tasks_total"]), (3, 3))
        self.assertIsNone(payload["next_task"])
        code, payload = self.cli(root, "context", SPEC)
        done = {t["id"]: t["done"] for t in payload["design"]["tasks"]}
        self.assertTrue(done["1.3"], payload)

    def test_CLI_CONTEXT_AC04_handoff_note_contents(self) -> None:
        root = self.project()
        git(root, "init", "-q")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "first")
        base = git(root, "rev-parse", "HEAD")
        # One recorded test run: a matched green run at the first commit.
        write_state(root, SPEC, state="implementing", runs=[run_record("green", 0, commit=base)])
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "state")
        # Changed since the green run: one commit, one edit, one new file.
        (root / "src" / "other.py").write_text("OTHER = 2\n", encoding="utf-8")
        git(root, "commit", "-q", "-am", "later commit")
        (root / "src" / "app.py").write_text(self.APP + "# edited\n", encoding="utf-8")
        (root / "src" / "new.py").write_text("NEW = 1\n", encoding="utf-8")

        code, payload = self.cli(root, "handoff", SPEC, "--note", "stopped at task 1.3")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "handoff-1")
        self.assertEqual(payload["schema"], "specone.handoff/1")
        handoff = root / ".specone" / "state" / f"{SPEC}.handoff.md"
        self.assertEqual(payload["file"], f".specone/state/{SPEC}.handoff.md")
        self.assertEqual((payload["lane"], payload["state"]), ("full", "implementing"))
        self.assertEqual((payload["tasks_done"], payload["tasks_total"]), (2, 3))
        self.assertEqual(payload["next_task"]["id"], "1.3")
        changed = payload["changed_files"]
        self.assertIsNotNone(changed)
        self.assertEqual(changed, sorted(set(changed)))
        # specone's own runtime files are left out (E2E 2026-12-01).
        self.assertEqual(set(changed), {"src/app.py", "src/new.py", "src/other.py"})
        self.assertEqual(payload["last_run"]["phase"], "green")
        self.assertEqual(payload["last_run"]["commit"], base)
        self.assertEqual(len(payload["open_questions"]), 1)
        self.assertIn(QUESTION, payload["open_questions"][0])
        self.assertEqual(payload["note"], "stopped at task 1.3")

        text = handoff.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(f"# Handoff: {SPEC}"), text)
        for expected in (
            "- Lane: full",
            "- State: implementing",
            "- Done: 2 of 3",
            "- Next: 1.3",
            "- src/app.py",
            "- src/new.py",
            "- src/other.py",
            "green",
            "exit 0",
            "matched",
            QUESTION,
            "## Note",
            "stopped at task 1.3",
        ):
            self.assertIn(expected, text)

    def test_CLI_CONTEXT_AC04_handoff_outside_git(self) -> None:
        root = self.project()
        if (
            shutil.which("git") is not None
            and subprocess.run(
                ["git", "rev-parse", "--git-dir"],
                cwd=root,
                capture_output=True,
                check=False,
            ).returncode
            == 0
        ):
            self.skipTest("the temporary folder is inside a git repository")
        code, payload = self.cli(root, "handoff", SPEC, "--note", "pause")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "handoff-1")
        self.assertIsNone(payload["changed_files"])
        text = (root / ".specone" / "state" / f"{SPEC}.handoff.md").read_text(encoding="utf-8")
        self.assertIn("not a git repository", text)
        self.assertIn("pause", text)

    def test_CLI_CONTEXT_AC04_handoff_per_task_and_in_context(self) -> None:
        # CLI-CONTEXT-AC04 (owner plan C2): `handoff --task` names the task; the
        # next fresh agent finds the note through `specone context`.
        root = self.project()
        code, payload = self.cli(root, "context", SPEC)
        self.assertIsNone(payload["handoff"])
        code, payload = self.cli(root, "handoff", SPEC, "--note", "half done", "--task", "1.3")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "handoff-1")
        self.assertEqual(payload["task"]["id"], "1.3")
        text = (root / ".specone" / "state" / f"{SPEC}.handoff.md").read_text(encoding="utf-8")
        self.assertIn("## Current task\n- 1.3 ", text)
        code, payload = self.cli(root, "context", SPEC, "--task", "1.3")
        self.assertEqual(code, 0, payload)
        self.assert_schema(payload, "context-1")
        rel = f".specone/state/{SPEC}.handoff.md"
        self.assertEqual(payload["handoff"], rel)
        self.assertIn(rel, [row["path"] for row in payload["files"]])
        code, payload = self.cli(root, "handoff", SPEC, "--note", "x", "--task", "9.9")
        self.assertEqual(code, 1, payload)
        code, payload = self.cli(root, "handoff", SPEC, "--note", "x")
        self.assertIsNone(payload["task"])


if __name__ == "__main__":
    unittest.main()
