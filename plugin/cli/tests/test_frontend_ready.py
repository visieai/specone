"""Tests for FRONTEND-READY: UI test runner, checkable UI ACs, JS load errors."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import json_out
from tests.support import make_project

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "plugin" / "skills"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"
MESSAGE = (
    "no UI test runner for web (react); suggested: Vitest with Testing Library "
    "for components, Playwright for end-to-end"
)


def package(**fields: Any) -> str:
    return json.dumps({"name": "web", "private": True, **fields})


class RunnerAC01Test(unittest.TestCase):
    """FRONTEND-READY-AC01: a missing UI test runner is found early."""

    def detect(self, files: dict[str, str]) -> list[dict[str, Any]]:
        # CLI-INIT-AC01: the root app takes the project folder name, so the folder is `web`.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())) / "web"
        tmp.mkdir()
        root = make_project(tmp, {".specone/config.toml": "", **files})
        code, payload = json_out(["stack", "detect", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        return [w for w in payload["warnings"] if w["code"] == "ui_test_runner_missing"]

    def test_FRONTEND_READY_AC01_react_without_runner_warns(self) -> None:
        # FRONTEND-READY-AC01
        warnings = self.detect({"package.json": package(dependencies={"react": "18.3.1"})})
        self.assertEqual(len(warnings), 1, warnings)
        self.assertEqual(warnings[0]["message"], MESSAGE)
        self.assertEqual(warnings[0]["files"], ["package.json"])

    def test_FRONTEND_READY_AC01_order_and_groups(self) -> None:
        # FRONTEND-READY-AC01: the warning follows no_test_command; a runner only
        # in optional or peer dependencies does not count.
        # CLI-INIT-AC01: the root app takes the project folder name, so the folder is `web`.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())) / "web"
        tmp.mkdir()
        files = {
            "package.json": package(
                dependencies={"react": "18.3.1"},
                peerDependencies={"vitest": "2.1.8"},
                optionalDependencies={"jest": "29.7.0"},
            )
        }
        root = make_project(tmp, {".specone/config.toml": "", **files})
        _code, payload = json_out(["stack", "detect", "--root", str(root)])
        codes = [w["code"] for w in payload["warnings"] if w["app"] == "web"]
        self.assertIn("ui_test_runner_missing", codes)
        self.assertLess(codes.index("no_test_command"), codes.index("ui_test_runner_missing"))

    def test_FRONTEND_READY_AC01_runner_present_no_warning(self) -> None:
        # FRONTEND-READY-AC01
        cases = {
            "dev vitest": package(
                dependencies={"react": "18.3.1"}, devDependencies={"vitest": "2.1.8"}
            ),
            "karma": package(
                dependencies={"@angular/core": "19.0.0"}, devDependencies={"karma": "6.4.4"}
            ),
            "node --test script": package(
                dependencies={"react": "18.3.1"}, scripts={"test": "node --test"}
            ),
            "no framework": package(dependencies={"lodash": "4.17.21"}),
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.detect({"package.json": text}), [])

    def test_FRONTEND_READY_AC01_workspace_root_runner(self) -> None:
        # FRONTEND-READY-AC01: a runner in the workspace root counts.
        warnings = self.detect(
            {
                "package.json": json.dumps(
                    {
                        "name": "root",
                        "private": True,
                        "workspaces": ["apps/*"],
                        "devDependencies": {"jest": "29.7.0"},
                    }
                ),
                "apps/web/package.json": package(dependencies={"vue": "3.5.13"}),
            }
        )
        self.assertEqual(warnings, [])


def text(path: Path) -> str:
    return " ".join(path.read_text("utf-8").split())


class SkillsAC02AC03Test(unittest.TestCase):
    """FRONTEND-READY-AC02 and AC03: the skills ask; UI ACs are checkable."""

    def test_FRONTEND_READY_AC02_skills_ask_never_install(self) -> None:
        # FRONTEND-READY-AC02
        for path in (
            SKILLS / "init" / "SKILL.md",
            SKILLS / "spec" / "new-spec.md",
            PORTABLE / "specone-init" / "SKILL.md",
            PORTABLE / "specone-spec" / "new-spec.md",
        ):
            with self.subTest(path=str(path)):
                body = text(path)
                self.assertIn("ui_test_runner_missing", body)
                self.assertIn("Vitest with Testing Library", body)
                self.assertIn("Playwright", body)
                self.assertIn("install nothing", body)
                self.assertIn("Recommended: yes", body)  # CLEAR-QUESTIONS-AC02
                self.assertIn("instead of proposing a test command", body)
                self.assertIn("--test-command", body)

    def test_FRONTEND_READY_AC03_ui_acs_are_behaviour(self) -> None:
        # FRONTEND-READY-AC03
        for path in (SKILLS / "spec" / "new-spec.md", PORTABLE / "specone-spec" / "new-spec.md"):
            with self.subTest(path=str(path)):
                body = text(path)
                self.assertIn("what a test can check", body)
                self.assertIn("colour, spacing, fonts", body)
                self.assertIn("go under Constraints and non-goals", body)


class LoadErrorsAC04Test(unittest.TestCase):
    """FRONTEND-READY-AC04: JavaScript load errors are collection errors."""

    def collected(self, output: str, exit_code: int = 1) -> bool:
        from specone.workflow import collection_error

        return collection_error("npx vitest run", exit_code, output)

    def test_FRONTEND_READY_AC04_load_errors(self) -> None:
        # FRONTEND-READY-AC04
        for output in (
            "Error: Failed to load url /src/x.ts (resolved id: /src/x.ts)",
            "Error: Failed to parse source for import analysis because the content",
            "Error: Transform failed with 1 error:",
            "Error: No test suite found in file /src/a.test.ts",
            " FAIL  src/a.test.ts [ src/a.test.ts ]\nSyntaxError: Unexpected token '}'",
            " ✓ src/b.test.ts (3 tests)\n"
            " FAIL  src/a.test.ts [ src/a.test.ts ]\nError: Failed to load url ./x",
        ):
            with self.subTest(output=output[:40]):
                self.assertTrue(self.collected(output))

    def test_FRONTEND_READY_AC04_header_needs_the_next_line(self) -> None:
        # FRONTEND-READY-AC04: only the line right after the header counts.
        spaced = " FAIL  src/a.test.ts [ src/a.test.ts ]\n\n\nSyntaxError: Unexpected token"
        self.assertFalse(self.collected(spaced))

    def test_FRONTEND_READY_AC04_red_stays_red(self) -> None:
        # FRONTEND-READY-AC04: a SyntaxError inside a test, exit 0, or not started.
        inside = " FAIL  src/a.test.ts > parses config\nSyntaxError: Unexpected token in JSON"
        self.assertFalse(self.collected(inside))
        self.assertFalse(self.collected("Error: Failed to load url /x", exit_code=0))
        self.assertFalse(self.collected("Error: Failed to load url /x", exit_code=127))


class TestrunAC04Test(unittest.TestCase):
    """FRONTEND-READY-AC04 through `specone testrun`."""

    def run_output(self, phase: str, output: str) -> tuple[int, dict[str, Any], str]:
        from tests.flow_support import spec_md, write_state
        from tests.support import PY, run_cli
        from tests.test_workflow import SPEC

        # CLI-INIT-AC01: the root app takes the project folder name, so the folder is `web`.
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())) / "web"
        tmp.mkdir()
        root = make_project(
            tmp,
            {
                ".specone/config.toml": "",
                f"specs/features/{SPEC.lower()}/spec.md": spec_md(SPEC),
                "out.txt": output,
            },
        )
        write_state(root, SPEC, state="implementing")
        # Python, not `cat`: Windows runs test commands with cmd.exe.
        script = f"{PY} -c \"import sys; sys.stdout.write(open('out.txt').read()); sys.exit(1)\""
        code, payload = json_out(
            ["testrun", SPEC, "--phase", phase, "--cmd", script, "--root", str(root)]
        )
        _c, text, _e = run_cli(
            ["testrun", SPEC, "--phase", phase, "--cmd", script, "--root", str(root)]
        )
        return code, payload, text

    def test_FRONTEND_READY_AC04_testrun_records_and_says_so(self) -> None:
        # FRONTEND-READY-AC04
        for phase in ("red", "green"):
            with self.subTest(phase=phase):
                _code, payload, text = self.run_output(
                    phase, "Error: Failed to load url /src/x.ts\n"
                )
                self.assertIs(payload["run"]["collection_error"], True)
                self.assertIn("the tests did not run", text)

    def test_FRONTEND_READY_AC04_test_level_syntax_error_stays_red(self) -> None:
        # FRONTEND-READY-AC04
        output = " FAIL  src/a.test.ts > parses config\nSyntaxError: Unexpected token in JSON\n"
        code, payload, _text = self.run_output("red", output)
        self.assertEqual(code, 0, payload)
        self.assertIs(payload["run"]["collection_error"], False)
        self.assertIs(payload["run"]["matched"], True)
