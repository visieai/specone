"""Tests for test tracing and `specone trace` (spec: CLI-TRACE).

`specone.trace` is imported inside the tests, so a missing module fails only the
tests that need it.

Example AC IDs in the fixtures are built from parts (`ac_id`, `under`), so
that tracing this repository does not count them as mentions of real ACs
(CLI-TRACE design, Risks).
"""

from __future__ import annotations

import fnmatch
import io
import json
import os
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any
from unittest import mock

from specone.project import load_project
from specone.spec import load_specs
from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, make_project, run_cli

SPECS = "specs/features"

GWT = "- **Given** a thing\n- **When** it runs\n- **Then** it works\n"

ONE_MB = 1_000_000


def match_segments(pattern: tuple[str, ...], path: tuple[str, ...]) -> bool:
    """Matches glob segments against path segments (the reference matcher).

    Plain recursion with fnmatch, so the table matcher behind
    `Glob.fullmatch` can be checked against it.

    Args:
        pattern: Glob segments, `**` standing for any number of folders.
        path: Path segments.

    Returns:
        True when the whole path matches.
    """

    @cache
    def match(i: int, j: int) -> bool:
        if i == len(pattern):
            return j == len(path)
        if pattern[i] == "**":
            if i == len(pattern) - 1:
                return j < len(path)
            return any(match(i + 1, k) for k in range(j, len(path) + 1))
        if j == len(path):
            return False
        return fnmatch.fnmatchcase(path[j], pattern[i]) and match(i + 1, j + 1)

    return match(0, 0)


def ac_id(prefix: str, number: int) -> str:
    """Builds an AC ID in hyphen form from its parts.

    Args:
        prefix: The spec root ID.
        number: The AC number.

    Returns:
        The AC ID: the prefix, `-AC` and two digits.
    """
    return f"{prefix}-AC{number:02d}"


def under(prefix: str, number: int) -> str:
    """Builds an AC ID in underscore form from its parts.

    Args:
        prefix: The spec root ID (hyphens allowed).
        number: The AC number.

    Returns:
        The AC ID with every hyphen replaced by an underscore.
    """
    return ac_id(prefix, number).replace("-", "_")


def spec_file(spec_id: str) -> str:
    """Returns the POSIX path of a spec relative to the project root.

    Args:
        spec_id: The spec ID; its folder is the lower-cased ID.

    Returns:
        The relative path of `spec.md`.
    """
    return f"{SPECS}/{spec_id.lower()}/spec.md"


def spec_text(
    spec_id: str, acs: Sequence[tuple[int, str]], tests: Sequence[str] | None = None
) -> str:
    """Builds a valid `spec.md`.

    Args:
        spec_id: The `id` field.
        acs: AC numbers with their titles.
        tests: Values of the `tests` front matter field, or None to leave it out.

    Returns:
        The spec text.
    """
    front = f"id: {spec_id}\ntitle: A test spec\nstatus: draft\nowner: tester\n"
    if tests is not None:
        front += "tests: [" + ", ".join(tests) + "]\n"
    ac_text = "".join(f"### {ac_id(spec_id, num)}: {title}\n\n{GWT}\n" for num, title in acs)
    return (
        f"---\n{front}---\n\n# {spec_id} title\n\n"
        "## Purpose\n\nWhy this exists.\n\n"
        f"## Acceptance criteria\n\n{ac_text}"
        "## Constraints and non-goals\n\n- None.\n\n"
        "## Open questions\n\n"
        "## History\n\n- Created.\n"
    )


def line_of(text: str, needle: str) -> int:
    """Finds the 1-based line number of the first line that contains a text.

    Args:
        text: The file text.
        needle: The text to look for.

    Returns:
        The line number.

    Raises:
        AssertionError: When no line contains the text.
    """
    for number, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} not found")


class TraceCase(unittest.TestCase):
    """Base class with project and CLI helpers."""

    def project(self, files: Mapping[str, str | bytes]) -> Path:
        """Writes a temporary project.

        Args:
            files: POSIX paths relative to the root mapped to their content.

        Returns:
            The resolved project root.
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        return make_project(tmp, files)

    def scan(self, root: Path) -> Any:
        """Runs `scan_tests` on a project with all its specs.

        Args:
            root: The project root.

        Returns:
            The `Scan` result.
        """
        from specone.trace import scan_tests

        project = load_project(str(root))
        specs, _ = load_specs(project)
        return scan_tests(project, specs)

    def run_json(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone <args> --root <root> --json`.

        Args:
            root: The project root.
            *args: The command and its arguments.

        Returns:
            The exit code and the decoded stdout.
        """
        import specone.trace  # noqa: F401  (registers the trace checks with validate)

        code, out, err = run_cli([*args, "--root", str(root), "--json"])
        try:
            payload: dict[str, Any] = json.loads(out)
        except ValueError:
            self.fail(f"stdout is not one JSON document: {out!r}; stderr: {err!r}")
        return code, payload

    def issues(self, payload: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
        """Returns the issues of a validate payload with one code.

        Args:
            payload: The decoded `specone.validate/1` payload.
            code: The issue code.

        Returns:
            The matching issues.
        """
        self.assertEqual(payload.get("schema"), "specone.validate/1", payload)
        found: list[dict[str, Any]] = list(payload.get("issues", []))
        return [issue for issue in found if issue.get("code") == code]


class DiscoveryAC01Test(TraceCase):
    def test_CLI_TRACE_AC01_default_globs_match(self) -> None:
        from specone.trace import DEFAULT_TEST_GLOBS, compile_glob, is_test_file

        self.assertEqual(
            tuple(DEFAULT_TEST_GLOBS),
            (
                "**/test_*.py",
                "**/*_test.py",
                "**/tests/**/*.py",
                "**/*.test.js",
                "**/*.test.ts",
                "**/*.test.jsx",
                "**/*.test.tsx",
                "**/*.spec.js",
                "**/*.spec.ts",
                "**/*.spec.jsx",
                "**/*.spec.tsx",
            ),
        )
        globs = [compile_glob(pattern) for pattern in DEFAULT_TEST_GLOBS]
        matching = (
            "test_root.py",
            "a/b/test_x.py",
            "pkg/x_test.py",
            "tests/conftest.py",
            "pkg/tests/helpers/util.py",
            "web/a.test.js",
            "web/a.test.ts",
            "web/a.test.jsx",
            "web/a.test.tsx",
            "web/a.spec.js",
            "web/a.spec.ts",
            "web/a.spec.jsx",
            "web/a.spec.tsx",
        )
        for rel in matching:
            with self.subTest(rel=rel):
                self.assertTrue(is_test_file(rel, globs), rel)
        not_matching = (
            "src/main.py",
            "pkg/testing.py",
            "pkg/tests.py",
            "web/app.js",
            "web/a.spec.py",
            "tests/data.txt",
            "docs/test_notes.md",
        )
        for rel in not_matching:
            with self.subTest(rel=rel):
                self.assertFalse(is_test_file(rel, globs), rel)
        # `*` and `?` never cross a folder; `**/` also matches no folder.
        self.assertFalse(compile_glob("src/*.py").fullmatch("src/a/b.py"))
        self.assertTrue(compile_glob("src/?.py").fullmatch("src/a.py"))
        self.assertFalse(compile_glob("src/?.py").fullmatch("src/ab.py"))
        self.assertTrue(compile_glob("**/x.py").fullmatch("x.py"))
        self.assertTrue(compile_glob("e2e/**").fullmatch("e2e/a/b.js"))

    def test_CLI_TRACE_AC01_spec_tests_globs_added(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text(
                    "ALPHA", [(1, "One")], tests=["e2e/**/*.cy.js", "checks/verify.py"]
                ),
                "e2e/login.cy.js": f"// {ac_id('ALPHA', 1)}\n",
                "e2e/a/b/flow.cy.js": "// nothing\n",
                "checks/verify.py": "# nothing\n",
                "checks/other.py": f"# {ac_id('ALPHA', 1)}\n",
                "src/x.py": f"# {ac_id('ALPHA', 1)}\n",
            }
        )
        scan = self.scan(root)
        files = set(scan.files)
        self.assertTrue(
            {"e2e/login.cy.js", "e2e/a/b/flow.cy.js", "checks/verify.py"} <= files, files
        )
        self.assertNotIn("checks/other.py", files)
        self.assertNotIn("src/x.py", files)
        self.assertEqual(
            {(m.ac_id, m.file, m.line) for m in scan.mentions},
            {(ac_id("ALPHA", 1), "e2e/login.cy.js", 1)},
        )

    def full_tree(self) -> tuple[Path, set[str]]:
        """Writes the AC01 tree with ignored folders, secrets and bad files.

        Returns:
            The project root and the set of test files that tracing must find
            (scanned or skipped).
        """
        ghost = ac_id("GHOST", 9)
        files: dict[str, str | bytes] = {
            spec_file("ALPHA"): spec_text(
                "ALPHA", [(1, "One")], tests=["checks/verify.py", "tests/**"]
            ),
            "test_root.py": "# root\n",
            "pkg/sub/test_a.py": "# a\n",
            "pkg/b_test.py": "# b\n",
            "tests/conftest.py": "# conftest\n",
            "tests/helpers/util.py": "# util\n",
            "tests/data.txt": "data\n",
            "checks/verify.py": "# verify\n",
            "web/a.test.js": "// a\n",
            "web/b.test.ts": "// b\n",
            "web/c.test.jsx": "// c\n",
            "web/d.test.tsx": "// d\n",
            "web/e.spec.js": "// e\n",
            "web/f.spec.ts": "// f\n",
            "web/g.spec.jsx": "// g\n",
            "web/h.spec.tsx": "// h\n",
            # Not test files.
            "src/main.py": f"# {ghost}\n",
            "pkg/testing.py": f"# {ghost}\n",
            "web/app.js": f"// {ghost}\n",
            # Secret names inside a test folder that the `tests/**` glob matches.
            "tests/.env.test": f"SECRET={ghost}\n",
            "tests/server.key": f"{ghost}\n",
            "tests/id_rsa": f"{ghost}\n",
            # Too large, and not UTF-8.
            "tests/test_big.py": f"# {ac_id('ALPHA', 1)}\n" + "x" * (ONE_MB + 16) + "\n",
            "tests/test_bin.py": b"\xff\xfe\x00# " + ac_id("ALPHA", 1).encode() + b"\n",
        }
        for folder in (
            ".git",
            "node_modules",
            ".venv",
            "venv",
            "__pycache__",
            "dist",
            "build",
            ".specone",
        ):
            files[f"{folder}/test_x.py"] = f"# {ghost}\n"
            files[f"{folder}/tests/y.test.js"] = f"// {ghost}\n"
            files[f"web/{folder}/z.spec.ts"] = f"// {ghost}\n"
        root = self.project(files)
        expected = {
            "test_root.py",
            "pkg/sub/test_a.py",
            "pkg/b_test.py",
            "tests/conftest.py",
            "tests/helpers/util.py",
            "tests/data.txt",
            "checks/verify.py",
            "web/a.test.js",
            "web/b.test.ts",
            "web/c.test.jsx",
            "web/d.test.tsx",
            "web/e.spec.js",
            "web/f.spec.ts",
            "web/g.spec.jsx",
            "web/h.spec.tsx",
            "tests/test_big.py",
            "tests/test_bin.py",
        }
        return root, expected

    def test_CLI_TRACE_AC01_ignored_folders_and_secrets_never_scanned(self) -> None:
        root, expected = self.full_tree()
        opened: list[str] = []
        real_io_open = io.open
        real_os_open = os.open

        def spy_open(file: Any, *args: Any, **kwargs: Any) -> Any:
            opened.append(os.fspath(file) if not isinstance(file, int) else "")
            return real_io_open(file, *args, **kwargs)

        def spy_os_open(path: Any, *args: Any, **kwargs: Any) -> Any:
            opened.append(os.fspath(path))
            return real_os_open(path, *args, **kwargs)

        with (
            mock.patch("builtins.open", spy_open),
            mock.patch("io.open", spy_open),
            mock.patch("os.open", spy_os_open),
        ):
            scan = self.scan(root)
        found = set(scan.files) | {skipped.file for skipped in scan.skipped}
        self.assertEqual(found, expected)
        secret_names = {".env.test", "server.key", "id_rsa"}
        self.assertEqual([p for p in opened if Path(p).name in secret_names], [])
        # Nothing from ignored folders, non-test files or secret files is counted.
        self.assertEqual([m for m in scan.mentions if m.ac_id == ac_id("GHOST", 9)], [])

    def test_CLI_TRACE_AC01_large_and_non_utf8_skipped_with_warning(self) -> None:
        from specone.trace import MAX_TEST_FILE_BYTES

        self.assertEqual(MAX_TEST_FILE_BYTES, ONE_MB)  # "over 1 MB" in the AC
        root, _ = self.full_tree()
        scan = self.scan(root)
        self.assertEqual(
            {(s.file, s.reason) for s in scan.skipped},
            {("tests/test_big.py", "too_large"), ("tests/test_bin.py", "not_utf8")},
        )
        self.assertEqual([m for m in scan.mentions if m.ac_id == ac_id("ALPHA", 1)], [])

        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 0, payload)
        skipped = self.issues(payload, "test_file_skipped")
        self.assertEqual(
            sorted((i["file"], i["severity"]) for i in skipped),
            [("tests/test_big.py", "warning"), ("tests/test_bin.py", "warning")],
        )

        code, payload = self.run_json(root, "trace")
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            sorted((s["file"], s["reason"]) for s in payload["skipped"]),
            [("tests/test_big.py", "too_large"), ("tests/test_bin.py", "not_utf8")],
        )

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can read anything")
    @POSIX_ONLY
    def test_CLI_TRACE_AC01_unreadable_file_skipped(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")]),
                "tests/test_locked.py": f"# {ac_id('ALPHA', 1)}\n",
            }
        )
        locked = root / "tests" / "test_locked.py"
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o644)
        scan = self.scan(root)
        self.assertEqual(
            {(s.file, s.reason) for s in scan.skipped}, {("tests/test_locked.py", "unreadable")}
        )


class FrictionDedupeTest(TraceCase):
    """FRICTION-FIXES-AC01: a def line and a comment inside it count once."""

    def test_FRICTION_FIXES_AC01_def_and_comment_listed_once(self) -> None:
        a1, a2 = ac_id("ALPHA", 1), ac_id("ALPHA", 2)
        text = (
            f"def test_{under('ALPHA', 1)}_x():\n"
            f"    # {a1}: the same test\n"
            f"    # also {a2}\n"
            "    assert True\n"
            "\n"
            f"# {a1} outside any test\n"
        )
        root = self.project({"tests/test_a.py": text})
        scan = self.scan(root)
        rows = [(m.ac_id, m.line) for m in scan.mentions]
        self.assertEqual(rows.count((a1, 1)), 1)
        self.assertNotIn((a1, 2), rows)
        self.assertIn((a2, 3), rows)
        self.assertIn((a1, 6), rows)


class MentionsAC02Test(TraceCase):
    def test_CLI_TRACE_AC02_hyphen_and_underscore_forms(self) -> None:
        from specone.trace import find_ac_refs

        login3 = ac_id("LOGIN", 3)
        login4 = ac_id("LOGIN", 4)
        self.assertEqual(find_ac_refs(f"# covers {login3}"), [login3])
        self.assertEqual(find_ac_refs(f"def test_{under('LOGIN', 4)}_works():"), [login4])
        self.assertEqual(find_ac_refs(f"{under('LOGIN', 4)}"), [login4])
        self.assertEqual(find_ac_refs(f"x-{login3}-y"), [login3])

    def test_CLI_TRACE_AC02_longer_number_does_not_match(self) -> None:
        from specone.trace import find_ac_refs

        login3 = ac_id("LOGIN", 3)
        self.assertNotIn(login3, find_ac_refs(f"see {login3}1 here"))
        self.assertEqual(find_ac_refs(f"see {login3}12 here"), [])
        # A letter or digit glued to the ID is not a boundary.
        self.assertEqual(find_ac_refs(f"x{login3}"), [])
        self.assertEqual(find_ac_refs(f"{login3}x"), [])

    def test_CLI_TRACE_AC02_leftmost_longest_no_overlap(self) -> None:
        from specone.trace import find_ac_refs

        cli_core = ac_id("CLI-CORE", 3)
        self.assertEqual(find_ac_refs(f"x_{under('CLI-CORE', 3)}_y"), [cli_core])
        self.assertEqual(find_ac_refs(f"x_{cli_core}_y"), [cli_core])
        self.assertNotIn(ac_id("CORE", 3), find_ac_refs(f"x_{under('CLI-CORE', 3)}_y"))
        login1 = ac_id("LOGIN", 1)
        pay2 = ac_id("PAY", 2)
        self.assertEqual(find_ac_refs(f"{login1} and {under('PAY', 2)}"), [login1, pay2])

    def test_CLI_TRACE_AC02_mentions_have_file_and_line(self) -> None:
        test_text = (
            '"""Login tests."""\n'
            f"# covers {ac_id('LOGIN', 3)}\n"
            "\n"
            f"def test_{under('LOGIN', 4)}_ok() -> None:\n"
            f"    name = 'abc_{under('CLI-CORE', 3)}_def'\n"
        )
        root = self.project(
            {
                spec_file("LOGIN"): spec_text("LOGIN", [(3, "Three"), (4, "Four")]),
                spec_file("CLI-CORE"): spec_text("CLI-CORE", [(3, "Three")]),
                spec_file("CORE"): spec_text("CORE", [(3, "Three")]),
                "tests/test_login.py": test_text,
            }
        )
        rel = "tests/test_login.py"
        scan = self.scan(root)
        self.assertEqual(
            {(m.ac_id, m.file, m.line) for m in scan.mentions},
            {
                (ac_id("LOGIN", 3), rel, 2),
                (ac_id("LOGIN", 4), rel, 4),
                (ac_id("CLI-CORE", 3), rel, 5),
            },
        )

        code, payload = self.run_json(root, "trace")
        self.assertEqual(code, 0, payload)
        tests_by_ac = {ac["id"]: ac["tests"] for spec in payload["specs"] for ac in spec["acs"]}
        self.assertEqual(tests_by_ac[ac_id("LOGIN", 3)], [{"file": rel, "line": 2}])
        self.assertEqual(tests_by_ac[ac_id("LOGIN", 4)], [{"file": rel, "line": 4}])
        self.assertEqual(tests_by_ac[ac_id("CLI-CORE", 3)], [{"file": rel, "line": 5}])
        self.assertEqual(tests_by_ac[ac_id("CORE", 3)], [])


class ValidateChecksAC03Test(TraceCase):
    def checked_project(self, *, with_unknown: bool) -> tuple[Path, str]:
        """Writes a project with one tested and one untested AC.

        Args:
            with_unknown: Whether the test file also mentions an undefined AC.

        Returns:
            The project root and the spec text.
        """
        text = spec_text("LOGIN", [(1, "Tested"), (2, "Untested")])
        test_text = f"# {ac_id('LOGIN', 1)}\n\n"
        if with_unknown:
            test_text += f"\n# {ac_id('GHOST', 7)}\n"
        root = self.project({spec_file("LOGIN"): text, "tests/test_login.py": test_text})
        return root, text

    def test_CLI_TRACE_AC03_unknown_ac_is_error_with_location(self) -> None:
        root, _ = self.checked_project(with_unknown=True)
        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 1, payload)
        unknown = self.issues(payload, "unknown_ac")
        self.assertEqual(len(unknown), 1, payload)
        issue = unknown[0]
        self.assertEqual(issue["severity"], "error", issue)
        self.assertEqual(issue["file"], "tests/test_login.py", issue)
        self.assertEqual(issue["line"], 4, issue)
        self.assertIsNone(issue["spec_id"], issue)
        self.assertIn(ac_id("GHOST", 7), issue["message"])
        self.assertTrue(issue["hint"], issue)

    def test_CLI_TRACE_AC03_untested_ac_warning(self) -> None:
        root, text = self.checked_project(with_unknown=False)
        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 0, payload)
        untested = self.issues(payload, "untested_ac")
        self.assertEqual(len(untested), 1, payload)
        issue = untested[0]
        self.assertEqual(issue["severity"], "warning", issue)
        self.assertEqual(issue["file"], spec_file("LOGIN"), issue)
        self.assertEqual(issue["line"], line_of(text, f"### {ac_id('LOGIN', 2)}"), issue)
        self.assertIn(ac_id("LOGIN", 2), issue["message"])
        self.assertEqual(self.issues(payload, "unknown_ac"), [])
        self.assertEqual(payload["counts"]["errors"], 0, payload)
        self.assertEqual(payload["counts"]["warnings"], 1, payload)

    def test_CLI_TRACE_AC03_untested_ac_error_with_require_tests(self) -> None:
        root, text = self.checked_project(with_unknown=False)
        code, payload = self.run_json(root, "validate", "--require-tests")
        self.assertEqual(code, 1, payload)
        untested = self.issues(payload, "untested_ac")
        self.assertEqual(len(untested), 1, payload)
        issue = untested[0]
        self.assertEqual(issue["severity"], "error", issue)
        self.assertEqual(issue["file"], spec_file("LOGIN"), issue)
        self.assertEqual(issue["line"], line_of(text, f"### {ac_id('LOGIN', 2)}"), issue)

    def test_CLI_TRACE_AC03_no_test_files_reports_every_ac_untested(self) -> None:
        root = self.project({spec_file("LOGIN"): spec_text("LOGIN", [(1, "A"), (2, "B")])})
        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 0, payload)
        self.assertEqual(len(self.issues(payload, "untested_ac")), 2, payload)


class TraceReportAC04Test(TraceCase):
    def report_project(self) -> Path:
        """Writes a project with two specs and their tests.

        Returns:
            The project root.
        """
        login_test = (
            f"# {ac_id('LOGIN', 1)} and again {ac_id('LOGIN', 1)}\n"
            f"def test_{under('LOGIN', 3)}_x() -> None: ...\n"
            f"# {ac_id('LOGIN', 1)}\n"
        )
        return self.project(
            {
                spec_file("LOGIN"): spec_text("LOGIN", [(1, "One"), (2, "Two"), (3, "Three")]),
                spec_file("PAY"): spec_text("PAY", [(1, "Charge")]),
                "tests/test_login.py": login_test,
                "web/pay.test.ts": f"it('{ac_id('PAY', 1)}', () => {{}});\n",
            }
        )

    def test_CLI_TRACE_AC04_report_per_ac_and_counts(self) -> None:
        root = self.report_project()
        code, payload = self.run_json(root, "trace")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["schema"], "specone.trace/1")
        self.assertIs(payload["ok"], True)
        specs = {spec["id"]: spec for spec in payload["specs"]}
        self.assertEqual(set(specs), {"LOGIN", "PAY"})
        login = specs["LOGIN"]
        self.assertEqual(login["file"], spec_file("LOGIN"))
        self.assertEqual((login["tested"], login["total"]), (2, 3))
        rel = "tests/test_login.py"
        self.assertEqual(
            login["acs"],
            [
                {
                    "id": ac_id("LOGIN", 1),
                    "title": "One",
                    "tests": [{"file": rel, "line": 1}, {"file": rel, "line": 3}],
                },
                {"id": ac_id("LOGIN", 2), "title": "Two", "tests": []},
                {"id": ac_id("LOGIN", 3), "title": "Three", "tests": [{"file": rel, "line": 2}]},
            ],
        )
        pay = specs["PAY"]
        self.assertEqual((pay["tested"], pay["total"]), (1, 1))
        self.assertEqual(pay["acs"][0]["tests"], [{"file": "web/pay.test.ts", "line": 1}], payload)
        self.assertEqual(payload["counts"], {"tested": 3, "total": 4})
        self.assertEqual(payload["skipped"], [])

    def test_CLI_TRACE_AC04_selected_ids_only(self) -> None:
        root = self.report_project()
        code, payload = self.run_json(root, "trace", "LOGIN")
        self.assertEqual(code, 0, payload)
        self.assertEqual([spec["id"] for spec in payload["specs"]], ["LOGIN"])
        self.assertEqual(payload["counts"], {"tested": 2, "total": 3})

        code, payload = self.run_json(root, "trace", "pay")
        self.assertEqual(code, 0, payload)
        self.assertEqual([spec["id"] for spec in payload["specs"]], ["PAY"])
        self.assertEqual(payload["counts"], {"tested": 1, "total": 1})

    def test_CLI_TRACE_AC04_output_matches_schema(self) -> None:
        # Also covers CLI-CORE-AC03 (JSON output matches its published schema).
        root = self.report_project()
        (root / "tests" / "test_bin.py").write_bytes(b"\xff\xfe\n")
        code, payload = self.run_json(root, "trace")
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("trace-1")), [])
        self.assertEqual(payload["skipped"], [{"file": "tests/test_bin.py", "reason": "not_utf8"}])

    def test_CLI_TRACE_AC04_unknown_id_is_error(self) -> None:
        root = self.report_project()
        code, payload = self.run_json(root, "trace", "NOPE")
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIs(payload["ok"], False)
        self.assertIn("NOPE", payload["error"])
        self.assertEqual(check(payload, load_schema("error-1")), [])

    def test_CLI_TRACE_AC04_text_report(self) -> None:
        import specone.trace  # noqa: F401  (makes sure the command module exists)

        root = self.report_project()
        code, out, err = run_cli(["trace", "--root", str(root)])
        self.assertEqual(code, 0, err)
        self.assertIn(ac_id("LOGIN", 1), out)
        self.assertIn(ac_id("LOGIN", 2), out)
        self.assertIn("tests/test_login.py", out)
        with self.assertRaises(ValueError):
            json.loads(out)


class TraceRobustnessTest(TraceCase):
    def test_CLI_TRACE_AC01_fifo_and_symlinks_not_opened(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")]),
                "tests/test_ok.py": f"# {ac_id('ALPHA', 1)}\n",
            }
        )
        secret = root / ".env"
        secret.write_text(f"# {ac_id('LEAK', 9)}\n")
        try:
            (root / "tests" / "test_link.py").symlink_to(secret)
        except OSError as exc:  # pragma: no cover - platform without symlinks
            self.skipTest(f"symlinks not available: {exc}")
        if hasattr(os, "mkfifo"):
            os.mkfifo(root / "tests" / "test_fifo.py")  # Reading it would block forever.
        scan = self.scan(root)
        self.assertEqual(scan.files, ["tests/test_ok.py"])
        self.assertEqual(scan.skipped, [])
        self.assertNotIn(ac_id("LEAK", 9), {m.ac_id for m in scan.mentions})
        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 0, payload)
        self.assertNotIn(ac_id("LEAK", 9), json.dumps(payload))

    def test_CLI_TRACE_AC01_repeated_wildcard_globs_stay_fast(self) -> None:
        import time

        from specone.trace import compile_glob

        path = "/".join(["a"] * 30) + "/y.py"
        start = time.perf_counter()
        self.assertFalse(compile_glob("**/" * 12 + "x.py").fullmatch(path))
        self.assertFalse(compile_glob("*a" * 12 + "b").fullmatch("a" * 60))
        self.assertTrue(compile_glob("**/**/**/y.py").fullmatch(path))
        self.assertLess(time.perf_counter() - start, 1.0)

    def test_CLI_TRACE_AC01_fast_matcher_equals_reference(self) -> None:
        # CLI-TRACE-AC01 + QA-MASS Constraints (speed, Q1): the table matcher
        # behind `Glob.fullmatch` gives the same answer as the reference one.
        import itertools

        from specone.trace import compile_glob

        patterns = [
            "**",
            "**/test_*.py",
            "**/tests/**/*.py",
            "src/**",
            "src/*/x.py",
            "a/**/b/**",
            "?.py",
            "[x]/*.ts",
            "**/*.test.ts",
            "e2e/**/*.cy.js",
            "",
        ]
        names = ["a", "b", "src", "tests", "x.py", "test_a.py", "[x]", "q.test.ts", "", "c.cy.js"]
        paths = ["/".join(p) for n in range(1, 4) for p in itertools.product(names, repeat=n)]
        for pattern in patterns:
            glob = compile_glob(pattern)
            for path in paths:
                with self.subTest(pattern=pattern, path=path):
                    want = match_segments(glob.segments, tuple(path.split("/")))
                    self.assertEqual(glob.fullmatch(path), want)

    def test_CLI_TRACE_AC01_glob_set_equals_any_fullmatch(self) -> None:
        # CLI-TRACE-AC01 + QA-MASS Constraints (speed, Q1): GlobSet answers like
        # `any(glob.fullmatch(path))` for exact, folder and wildcard globs.
        import itertools

        from specone.trace import GlobSet, compile_glob, is_test_file

        globs = [
            compile_glob(p)
            for p in ("tests/a.py", "e2e/x/**", "[x]/y.py", "**/test_*.py", "src/*/z.ts", "**")
        ]
        names = ["tests", "e2e", "x", "a.py", "[x]", "y.py", "test_q.py", "src", "z.ts"]
        paths = ["/".join(p) for n in range(1, 4) for p in itertools.product(names, repeat=n)]
        for chosen in (globs[:-1], globs):
            glob_set = GlobSet(chosen)
            self.assertEqual(list(glob_set), chosen)
            for path in paths:
                with self.subTest(path=path, count=len(chosen)):
                    want = any(g.fullmatch(path) for g in chosen)
                    self.assertEqual(is_test_file(path, glob_set), want)

    def test_CLI_TRACE_AC02_long_line_linear_time(self) -> None:
        import time

        from specone.trace import find_ac_refs

        start = time.perf_counter()
        self.assertEqual(find_ac_refs("A_" * 500_000), [])
        self.assertEqual(find_ac_refs("A-" * 500_000 + "x"), [])
        # Linear time is ~0.3 s here; Python 3.11 under coverage on a CI
        # runner is ~1.1 s. A quadratic scan of 1M characters takes hours.
        self.assertLess(time.perf_counter() - start, 5.0)
        login3 = ac_id("LOGIN", 3)
        self.assertEqual(find_ac_refs("A_" * 1000 + login3), ["A-" * 1000 + login3])

    def test_CLI_TRACE_AC02_pattern_only_matching(self) -> None:
        from specone.trace import find_ac_refs

        # Matching is by pattern alone: leading uppercase words are part of the ID.
        self.assertEqual(
            find_ac_refs(f"EXPECTED_{under('LOGIN', 3)} = 1"), [ac_id("EXPECTED-LOGIN", 3)]
        )

    def test_CLI_TRACE_AC03_unknown_ac_filtered_by_selected_ids(self) -> None:
        root = self.project(
            {
                spec_file("LOGIN"): spec_text("LOGIN", [(1, "One")]),
                "tests/test_a.py": (
                    f"# {ac_id('LOGIN', 1)}\n# {ac_id('GHOST', 7)}\n# {ac_id('LOGIN', 9)}\n"
                ),
            }
        )
        code, payload = self.run_json(root, "validate", "LOGIN")
        self.assertEqual(code, 1, payload)
        unknown = self.issues(payload, "unknown_ac")
        self.assertEqual([(i["file"], i["line"]) for i in unknown], [("tests/test_a.py", 3)])
        self.assertIn(ac_id("LOGIN", 9), unknown[0]["message"])
        code, payload = self.run_json(root, "validate")
        self.assertEqual(len(self.issues(payload, "unknown_ac")), 2, payload)

    def test_CLI_TRACE_AC03_no_specs_reports_no_unknown_ac(self) -> None:
        root = self.project({f"{SPECS}/.keep": "", "tests/test_a.py": f"# {ac_id('LOGIN', 1)}\n"})
        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 0, payload)
        self.assertEqual([i["code"] for i in payload["issues"]], ["no_specs"])

    def test_CLI_TRACE_AC03_unreadable_spec_gives_no_false_unknown_ac(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")]),
                spec_file("GAMMA"): b"\xff\xfe not utf-8",
                "tests/test_a.py": f"# {ac_id('ALPHA', 1)}\n# {ac_id('GAMMA', 1)}\n",
            }
        )
        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 1, payload)
        self.assertEqual(self.issues(payload, "unknown_ac"), [])
        self.assertEqual(len(self.issues(payload, "read_error")), 1, payload)

    def test_CLI_TRACE_AC04_unreadable_spec_listed_as_skipped(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")]),
                spec_file("GAMMA"): b"\xff\xfe not utf-8",
            }
        )
        code, payload = self.run_json(root, "trace", "GAMMA")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["specs"], [])
        self.assertEqual(payload["skipped"], [{"file": spec_file("GAMMA"), "reason": "not_utf8"}])
        self.assertEqual(check(payload, load_schema("trace-1")), [])
        code, payload = self.run_json(root, "trace")
        self.assertEqual([s["id"] for s in payload["specs"]], ["ALPHA"])
        self.assertIn({"file": spec_file("GAMMA"), "reason": "not_utf8"}, payload["skipped"])


class AcceptedTraceTest(TraceCase):
    """Owner-accepted recommendations of 2026-12-01 (CLI-TRACE AC03, Constraints)."""

    def state(self, spec_id: str, state: str, blocked_from: str | None = None) -> tuple[str, str]:
        """Builds a state file entry for `make_project`.

        Args:
            spec_id: The spec ID.
            state: The state.
            blocked_from: The origin of a blocked spec.

        Returns:
            The state file path and its JSON text.
        """
        data = {
            "schema_version": 1,
            "id": spec_id,
            "state": state,
            "lane": "full",
            "approval": None,
            "blocked_from": blocked_from,
            "question": "q?" if blocked_from else None,
            "runs": [],
            "history": [],
        }
        return spec_file(spec_id).replace("spec.md", "state.json"), json.dumps(data)

    def test_CLI_TRACE_AC03_from_state_implementing(self) -> None:
        # CLI-TRACE-AC03 (step-1-4 item 17): untested ACs are errors only from implementing.
        files: dict[str, str | bytes] = {}
        cases = {
            "DRAFTY": ("draft", None),
            "IMPLY": ("implementing", None),
            "DONEY": ("done", None),
            "BLOCKEARLY": ("blocked", "approved"),
            "BLOCKLATE": ("blocked", "reviewing"),
        }
        for spec_id, (state, origin) in cases.items():
            files[spec_file(spec_id)] = spec_text(spec_id, [(1, "Untested")])
            path, text = self.state(spec_id, state, origin)
            files[path] = text
        root = self.project(files)
        code, payload = self.run_json(
            root, "validate", "--require-tests", "--from-state", "implementing"
        )
        self.assertEqual(code, 1, payload)
        self.assertEqual(check(payload, load_schema("validate-1")), [], payload)
        severity = {i["spec_id"]: i["severity"] for i in self.issues(payload, "untested_ac")}
        self.assertEqual(
            severity,
            {
                "DRAFTY": "warning",
                "IMPLY": "error",
                "DONEY": "error",
                "BLOCKEARLY": "warning",
                "BLOCKLATE": "error",
            },
        )
        only_early = {k: v for k, v in files.items() if "EARLY" in k or "DRAFTY" in k.upper()}
        root = self.project(only_early)
        code, payload = self.run_json(
            root, "validate", "--require-tests", "--from-state", "implementing"
        )
        self.assertEqual(code, 0, payload)

    def test_CLI_TRACE_AC03_from_state_needs_require_tests(self) -> None:
        # CLI-TRACE-AC03: --from-state alone is a usage error (exit 2).
        root = self.project({spec_file("LOGIN"): spec_text("LOGIN", [(1, "A")])})
        code, _out, _err = run_cli(
            ["validate", "--from-state", "implementing", "--root", str(root), "--json"]
        )
        self.assertEqual(code, 2)

    def test_CLI_TRACE_AC03_folder_entry_traces_every_file_below(self) -> None:
        # CLI-TRACE Constraints (step-1-5 items 4 and 9): `evals/x/` is read as `evals/x/**`.
        text = spec_text("LOGIN", [(1, "A")], tests=["evals/login/"])
        root = self.project(
            {
                spec_file("LOGIN"): text,
                "evals/login/01-first.toml": f"# {ac_id('LOGIN', 1)}\n",
            }
        )
        code, payload = self.run_json(root, "validate", "LOGIN", "--require-tests")
        self.assertEqual(code, 0, payload)
        from specone.trace import entry_glob

        self.assertEqual(entry_glob("evals/login/"), "evals/login/**")
        self.assertEqual(entry_glob("tests/test_x.py"), "tests/test_x.py")


class SyntaxCheckAC05Test(TraceCase):
    """CLI-TRACE-AC05: a cited Python test file that does not parse (syntax only)."""

    def broken_project(self) -> Path:
        """Writes a project whose Python and JS test files have syntax errors."""
        text = spec_text("LOGIN", [(1, "One"), (2, "Two")])
        py = f"# {ac_id('LOGIN', 1)}\nimport os\nos.remove('/nope')\n\ndef test_x(:\n    pass\n"
        js = f"// {ac_id('LOGIN', 2)}\ntest('x', () => {{{{\n"
        return self.project(
            {spec_file("LOGIN"): text, "tests/test_login.py": py, "tests/login.test.js": js}
        )

    def test_CLI_TRACE_AC05_syntax_error_warning_ac_still_tested(self) -> None:
        root = self.broken_project()
        code, payload = self.run_json(root, "validate", "--require-tests")
        self.assertEqual(code, 0, payload)
        found = self.issues(payload, "test_syntax_error")
        self.assertEqual(len(found), 1, payload)
        issue = found[0]
        self.assertEqual(issue["severity"], "warning")
        self.assertEqual(issue["file"], "tests/test_login.py")
        self.assertEqual(issue["line"], 5)
        self.assertEqual(self.issues(payload, "untested_ac"), [])
        self.assertTrue((root / "tests/test_login.py").exists())
        self.assertFalse(list(root.rglob("__pycache__")))

    def test_CLI_TRACE_AC05_no_check_without_require_tests(self) -> None:
        root = self.broken_project()
        code, payload = self.run_json(root, "validate")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.issues(payload, "test_syntax_error"), [])

    def test_CLI_TRACE_AC05_parse_only_never_imports(self) -> None:
        root = self.broken_project()
        (root / "tests/test_login.py").write_text(
            f"# {ac_id('LOGIN', 1)}\nraise SystemExit('ran')\n", encoding="utf-8"
        )
        with mock.patch("importlib.import_module", side_effect=AssertionError("imported")):
            code, payload = self.run_json(root, "validate", "--require-tests")
        self.assertEqual(code, 0, payload)
        self.assertEqual(self.issues(payload, "test_syntax_error"), [])

    def test_CLI_TRACE_AC05_too_complex_to_parse_is_a_warning(self) -> None:
        root = self.broken_project()
        (root / "tests/test_login.py").write_text(
            f"# {ac_id('LOGIN', 1)}\nx = 1" + "+1" * 300_000 + "\n", encoding="utf-8"
        )
        code, payload = self.run_json(root, "validate", "--require-tests")
        self.assertEqual(code, 0, payload)
        found = self.issues(payload, "test_syntax_error")
        self.assertEqual(len(found), 1, payload)
        self.assertEqual(found[0]["severity"], "warning")
        self.assertIn("too complex to parse", found[0]["message"])

    def test_CLI_TRACE_AC05_parser_errors_become_problems(self) -> None:
        from specone.trace import syntax_problem

        for err in (RecursionError("deep"), MemoryError("Parser stack overflowed")):
            with self.subTest(err=type(err).__name__):
                with mock.patch("specone.trace.ast.parse", side_effect=err):
                    problem = syntax_problem("tests/test_x.py", "x = 1\n")
                self.assertIsNotNone(problem)
                self.assertIn("too complex to parse", problem.message if problem else "")


class NotTestsAC01Test(TraceCase):
    """Markdown files and files under `specs_dir` never count as tests (CLI-TRACE-AC01)."""

    def test_CLI_TRACE_AC01_markdown_and_specs_dir_files_not_scanned(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text(
                    "ALPHA",
                    [(1, "One"), (2, "Two")],
                    tests=["docs/**", f"{SPECS}/alpha/*.py", "tests/test_alpha.py"],
                ),
                "docs/notes.md": f"# {ac_id('ALPHA', 1)}\n# {ac_id('GHOST', 7)}\n",
                "docs/check.py": "# nothing\n",
                f"{SPECS}/alpha/check.py": f"# {ac_id('ALPHA', 1)}\n",
                f"{SPECS}/x/test_a.py": f"# {ac_id('ALPHA', 1)}\n",
                f"{SPECS}/x/tests/helper.py": f"# {ac_id('ALPHA', 1)}\n",
                "tests/test_alpha.py": f"# {ac_id('ALPHA', 2)}\n",
            }
        )
        scan = self.scan(root)
        files = set(scan.files)
        for rel in (
            "docs/notes.md",
            f"{SPECS}/alpha/check.py",
            f"{SPECS}/x/test_a.py",
            f"{SPECS}/x/tests/helper.py",
        ):
            with self.subTest(rel=rel):
                self.assertNotIn(rel, files)
        self.assertEqual(files, {"docs/check.py", "tests/test_alpha.py"})
        self.assertEqual(
            {(m.ac_id, m.file, m.line) for m in scan.mentions},
            {(ac_id("ALPHA", 2), "tests/test_alpha.py", 1)},
        )

    def test_CLI_TRACE_AC01_excluded_mentions_do_not_count_in_validate(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One"), (2, "Two")], tests=["docs/**"]),
                "docs/notes.md": f"# {ac_id('ALPHA', 1)}\n# {ac_id('GHOST', 7)}\n",
                "docs/check.py": f"# {ac_id('ALPHA', 2)}\n",
                f"{SPECS}/x/test_a.py": f"# {ac_id('ALPHA', 1)}\n# {ac_id('GHOST', 8)}\n",
            }
        )
        code, payload = self.run_json(root, "validate")
        self.assertEqual(self.issues(payload, "unknown_ac"), [], payload)
        untested = {issue["message"] for issue in self.issues(payload, "untested_ac")}
        self.assertEqual(len(untested), 1, payload)
        self.assertIn(ac_id("ALPHA", 1), next(iter(untested)))
        self.assertEqual(code, 0, payload)

    def test_CLI_TRACE_AC01_glob_matching_only_non_tests_is_error(self) -> None:
        cases = {
            "markdown": ("docs/**/*.md", {"docs/guide.md": "# guide\n"}),
            "specs_dir": (f"{SPECS}/alpha/*.py", {f"{SPECS}/alpha/check.py": "# x\n"}),
            "both": ("docs/**", {"docs/guide.md": "# guide\n", f"{SPECS}/alpha/x.md": "x\n"}),
        }
        for name, (pattern, extra) in cases.items():
            with self.subTest(case=name):
                root = self.project(
                    {
                        spec_file("ALPHA"): spec_text(
                            "ALPHA", [(1, "One")], tests=[pattern, "tests/test_alpha.py"]
                        ),
                        "tests/test_alpha.py": f"# {ac_id('ALPHA', 1)}\n",
                        **extra,
                    }
                )
                code, payload = self.run_json(root, "validate")
                found = self.issues(payload, "tests_glob_not_tests")
                self.assertEqual(len(found), 1, payload)
                issue = found[0]
                self.assertEqual(issue["severity"], "error", issue)
                self.assertEqual(issue["spec_id"], "ALPHA", issue)
                self.assertIn(pattern, issue["message"], issue)
                self.assertEqual(code, 1, payload)

    def test_CLI_TRACE_AC01_glob_also_matching_real_test_is_no_error(self) -> None:
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One")], tests=["docs/**"]),
                "docs/guide.md": "# guide\n",
                "docs/check.py": f"# {ac_id('ALPHA', 1)}\n",
            }
        )
        code, payload = self.run_json(root, "validate")
        self.assertEqual(self.issues(payload, "tests_glob_not_tests"), [], payload)
        self.assertEqual(code, 0, payload)

    def test_CLI_TRACE_AC01_symlinked_specs_dir_files_not_scanned(self) -> None:
        # CLI-TRACE-AC01: specs_dir that is a symlink to a real folder; files in
        # the real folder are still under specs_dir and never count as tests.
        root = self.project(
            {
                ".specone/config.toml": 'specs_dir = "speclink"\n',
                "real/specs/alpha/spec.md": spec_text(
                    "ALPHA",
                    [(1, "One"), (2, "Two")],
                    tests=["real/specs/alpha/*.py", "tests/test_alpha.py"],
                ),
                "real/specs/alpha/check.py": f"# {ac_id('ALPHA', 1)}\n",
                "tests/test_alpha.py": f"# {ac_id('ALPHA', 2)}\n",
            }
        )
        try:
            (root / "speclink").symlink_to(root / "real" / "specs", target_is_directory=True)
        except OSError as exc:  # pragma: no cover - platform without symlinks
            self.skipTest(f"symlinks not available: {exc}")
        scan = self.scan(root)
        self.assertNotIn("real/specs/alpha/check.py", set(scan.files))
        self.assertEqual(set(scan.files), {"tests/test_alpha.py"})
        self.assertEqual(
            {(m.ac_id, m.file, m.line) for m in scan.mentions},
            {(ac_id("ALPHA", 2), "tests/test_alpha.py", 1)},
        )

    def test_CLI_TRACE_AC01_specs_dir_dot_spec_folder_files_not_scanned(self) -> None:
        # CLI-TRACE-AC01: with specs_dir = "." (accepted by load_config), a file
        # in a spec's own folder (the folder holding its spec.md) never counts as
        # a test; files outside spec folders still do.
        root = self.project(
            {
                ".specone/config.toml": 'specs_dir = "."\n',
                "alpha/spec.md": spec_text(
                    "ALPHA",
                    [(1, "One"), (2, "Two")],
                    tests=["alpha/check.py", "tests/test_alpha.py"],
                ),
                "alpha/check.py": f"# {ac_id('ALPHA', 1)}\n",
                "tests/test_alpha.py": f"# {ac_id('ALPHA', 2)}\n",
            }
        )
        scan = self.scan(root)
        self.assertNotIn("alpha/check.py", set(scan.files))
        self.assertEqual(set(scan.files), {"tests/test_alpha.py"})
        self.assertEqual(
            {(m.ac_id, m.file, m.line) for m in scan.mentions},
            {(ac_id("ALPHA", 2), "tests/test_alpha.py", 1)},
        )

    def test_HARDENING_AC05_which_files_count_as_tests(self) -> None:
        # HARDENING-AC05: with specs_dir = "." only a spec's own folder is left
        # out; with another specs_dir, every file under it is left out.
        root = self.project(
            {
                ".specone/config.toml": 'specs_dir = "."\n',
                "alpha/spec.md": spec_text("ALPHA", [(1, "One"), (2, "Two")], tests=["**/*.py"]),
                "alpha/check.py": f"# {ac_id('ALPHA', 1)}\n",
                "tests/test_alpha.py": f"# {ac_id('ALPHA', 2)}\n",
            }
        )
        self.assertEqual(set(self.scan(root).files), {"tests/test_alpha.py"})
        root = self.project(
            {
                spec_file("ALPHA"): spec_text("ALPHA", [(1, "One"), (2, "Two")], tests=["**/*.py"]),
                "specs/features/other/helper.py": f"# {ac_id('ALPHA', 1)}\n",
                "tests/test_alpha.py": f"# {ac_id('ALPHA', 2)}\n",
            }
        )
        self.assertEqual(set(self.scan(root).files), {"tests/test_alpha.py"})

    def test_CLI_TRACE_AC01_markdown_any_case_not_scanned(self) -> None:
        # CLI-TRACE-AC01: the Markdown check ignores case (.MD, .Md, .mD).
        root = self.project(
            {
                spec_file("ALPHA"): spec_text(
                    "ALPHA", [(1, "One"), (2, "Two")], tests=["docs/**", "tests/test_alpha.py"]
                ),
                "docs/NOTES.MD": f"# {ac_id('ALPHA', 1)}\n",
                "docs/x.Md": f"# {ac_id('ALPHA', 1)}\n",
                "docs/y.mD": f"# {ac_id('ALPHA', 1)}\n",
                "tests/test_alpha.py": f"# {ac_id('ALPHA', 2)}\n",
            }
        )
        scan = self.scan(root)
        files = set(scan.files)
        for rel in ("docs/NOTES.MD", "docs/x.Md", "docs/y.mD"):
            with self.subTest(rel=rel):
                self.assertNotIn(rel, files)
        self.assertEqual(files, {"tests/test_alpha.py"})
        self.assertEqual(
            {(m.ac_id, m.file, m.line) for m in scan.mentions},
            {(ac_id("ALPHA", 2), "tests/test_alpha.py", 1)},
        )


if __name__ == "__main__":
    unittest.main()
