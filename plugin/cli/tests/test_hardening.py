"""Robustness tests added by the Step 1.2/1.3 review fixes.

Each test cites the AC whose guarantee it protects against hostile or broken
input: a spec ID that names a path, a commit value used as a git option, a
test command that outlives its timeout, deeply nested manifests and broken
state history.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

from tests.flow_support import json_out, spec_md, spec_rel, write_state
from tests.support import make_project

SPEC = "DEMO"
PY = shlex.quote(sys.executable)


class HardeningCase(unittest.TestCase):
    """Base class: temporary projects."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def project(self, files: dict[str, str | bytes] | None = None, config: str = "") -> Path:
        """Writes a project with the spec `DEMO` under `<tmp>/a/b/c/root`.

        Args:
            files: More files to write.
            config: The `.specone/config.toml` text.

        Returns:
            The project root (four folders below the temporary folder).
        """
        root = self.tmp() / "a" / "b" / "c" / "root"
        root.mkdir(parents=True)
        base: dict[str, str | bytes] = {
            spec_rel(SPEC): spec_md(SPEC),
            ".specone/config.toml": config,
        }
        base.update(files or {})
        return make_project(root, base)

    def cli(self, root: Path, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs a command with `--root` and JSON output.

        Args:
            root: The project root.
            *args: The command and its arguments.

        Returns:
            The exit code and the payload.
        """
        return json_out([*args, "--root", str(root)])


class SpecIdPathTest(HardeningCase):
    """CLI-STATE-AC04: a spec ID from front matter never names a path."""

    def test_CLI_STATE_AC04_path_like_id_is_refused_and_writes_nothing(self) -> None:
        bad = "../../../../escape"
        root = self.project({"specs/features/evil/spec.md": spec_md(SPEC).replace(SPEC, bad, 1)})
        before = sorted(p for p in root.parents[3].rglob("*"))
        for argv in (
            ("state", "set", bad, "blocked", "--question", "q"),
            ("state", "get", bad),
            ("metrics", "add", bad, "--question", "q"),
        ):
            with self.subTest(argv=argv):
                code, payload = self.cli(root, *argv)
                self.assertEqual(code, 1, payload)
                self.assertIn("invalid spec id", payload["error"])
        self.assertEqual(sorted(p for p in root.parents[3].rglob("*")), before)


class UseApproveHintTest(HardeningCase):
    """CLI-APPROVE-AC01: `state set approved` hints at `specone approve` from any state."""

    def test_CLI_APPROVE_AC01_hint_from_draft(self) -> None:
        root = self.project()
        for extra in ((), ("--force", "--note", "please")):
            with self.subTest(extra=extra):
                code, payload = self.cli(root, "state", "set", SPEC, "approved", *extra)
                self.assertEqual(code, 1, payload)
                self.assertEqual([r["code"] for r in payload["refusals"]], ["use_approve"])
                self.assertIn("specone approve", payload["refusals"][0]["message"])
                self.assertFalse((root / "specs/features/demo/state.json").exists())


@unittest.skipIf(shutil.which("git") is None, "git is not installed")
class HandoffBaseTest(HardeningCase):
    """CLI-CONTEXT-AC04: a commit from the state file is never a git option."""

    def test_CLI_CONTEXT_AC04_option_like_commit_is_ignored(self) -> None:
        root = self.project()
        for args in (("init", "-q"), ("add", "-A")):
            subprocess.run(["git", *args], cwd=root, check=True)
        run = {
            "phase": "green",
            "command": "true",
            "cwd": ".",
            "exit_code": 0,
            "timed_out": False,
            "matched": True,
            "commit": "--output=PWNED.txt",
            "dirty": False,
            "duration_s": 0.1,
            "started_at": "2026-12-01T10:00:00Z",
            "output_tail": "",
            "move_index": 0,
        }
        write_state(root, SPEC, state="implementing", runs=[run])
        code, payload = self.cli(root, "handoff", SPEC, "--note", "stop")
        self.assertEqual(code, 0, payload)
        self.assertFalse((root / "PWNED.txt").exists())


class TestrunLimitsTest(HardeningCase):
    """CLI-WORKFLOW-AC04: the timeout holds and the app path stays inside the root."""

    def test_CLI_WORKFLOW_AC04_timeout_holds_when_grandchild_keeps_pipe(self) -> None:
        root = self.project()
        child = "import os,time; os.setsid(); time.sleep(30)"
        command = f'{PY} -c "{child}" & {PY} -c "import time; time.sleep(30)"'
        if sys.platform == "win32":  # pragma: no cover - POSIX process groups
            self.skipTest("POSIX only")
        start = time.monotonic()
        code, payload = self.cli(
            root, "testrun", SPEC, "--phase", "green", "--cmd", command, "--timeout", "1"
        )
        self.assertEqual(code, 1, payload)
        self.assertTrue(payload["run"]["timed_out"])
        self.assertLess(time.monotonic() - start, 15)

    def test_CLI_WORKFLOW_AC04_stdin_is_empty(self) -> None:
        root = self.project()
        command = f'{PY} -c "import sys; sys.exit(len(sys.stdin.read()))"'
        code, payload = self.cli(root, "testrun", SPEC, "--phase", "green", "--cmd", command)
        self.assertEqual(code, 0, payload)

    def test_CLI_WORKFLOW_AC04_app_path_outside_root_refused(self) -> None:
        for path in ("../outside", "missing"):
            with self.subTest(path=path):
                config = f'[[apps]]\nname = "web"\npath = "{path}"\ntest = "true"\n'
                root = self.project(config=config)
                code, payload = self.cli(root, "testrun", SPEC, "--phase", "green")
                self.assertEqual(code, 1, payload)
                self.assertIn("not a folder inside the project", payload["error"])


class NestedManifestTest(HardeningCase):
    """CLI-STACK-AC05: a deeply nested manifest is a warning, not a crash."""

    def test_CLI_STACK_AC05_deep_nesting_is_manifest_invalid(self) -> None:
        deep_json = '{"name": "web", "dependencies": ' + "[" * 200_000 + "}"
        deep_toml = '[project]\nname = "api"\nx = ' + "[" * 200_000 + "\n"
        for name, text in (("package.json", deep_json), ("pyproject.toml", deep_toml)):
            with self.subTest(name=name):
                root = self.tmp()
                (root / name).write_text(text, encoding="utf-8")
                code, payload = json_out(["stack", "detect", "--root", str(root)])
                self.assertEqual(code, 0, payload)
                codes = [w["code"] for w in payload["warnings"]]
                self.assertIn("manifest_invalid", codes, payload)


class BrokenHistoryTest(HardeningCase):
    """CLI-METRICS-AC02: seconds per state skip broken history entries."""

    def test_CLI_METRICS_AC02_bad_history_entries_skipped(self) -> None:
        from specone.metrics import seconds_per_state

        history: list[Any] = [
            {"to": "draft", "at": "2026-12-01T09:00:00Z"},
            "not a dict",
            {"to": "spec_review", "at": "2026-12-01T09:00:00"},  # naive time
            {"to": "spec_review", "at": "2026-12-01T09:10:00Z"},
        ]
        self.assertEqual(seconds_per_state(history), {"draft": 600.0})
        root = self.project()
        write_state(root, SPEC, history=history)
        code, payload = self.cli(root, "metrics", "record", SPEC)
        self.assertEqual(code, 0, payload)


if __name__ == "__main__":
    unittest.main()


class ProgramLookupTest(HardeningCase):
    """FORK-SECURITY-AC05 (recheck round 2): never run a program from the current folder.

    On Windows `shutil.which` searches the current folder first, so a
    `git.bat` in a pull request's tree would run on any git call.
    """

    def test_FORK_SECURITY_AC05_find_program_skips_the_current_folder(self) -> None:
        from unittest import mock

        from specone import secrets

        tmp = self.tmp()
        repo = tmp / "repo"
        tools = tmp / "tools"
        repo.mkdir()
        tools.mkdir()
        (repo / "git.bat").write_text("echo pwned\n", encoding="utf-8")
        (tools / "git.exe").write_text("", encoding="utf-8")
        path = os.pathsep.join(["", ".", "relative", str(tools)])
        env = {"PATHEXT": ".COM;.EXE;.BAT;.CMD"}
        with mock.patch.dict(os.environ, env), mock.patch("os.getcwd", return_value=str(repo)):
            found = secrets.find_program("git", path=path, windows=True)
            self.assertEqual(found, str(tools / "git.exe"))
            self.assertIsNone(secrets.find_program("git", path=".", windows=True))

    def test_FORK_SECURITY_AC05_find_program_posix_needs_an_executable(self) -> None:
        from specone import secrets

        tools = self.tmp()
        program = tools / "git"
        program.write_text("#!/bin/sh\n", encoding="utf-8")
        self.assertIsNone(secrets.find_program("git", path=str(tools), windows=False))
        program.chmod(0o755)
        self.assertEqual(secrets.find_program("git", path=str(tools), windows=False), str(program))
        self.assertIsNone(secrets.find_program("git", path="", windows=False))

    def test_FORK_SECURITY_AC05_git_runner_uses_find_program(self) -> None:
        from unittest import mock

        from specone import secrets

        with mock.patch.object(secrets, "find_program", return_value=None) as finder:
            self.assertIsNone(secrets.git(self.tmp(), "status"))
            self.assertIsNone(secrets.git_files(self.tmp()))
        self.assertEqual(finder.call_count, 2)


class RuntimeDirTest(HardeningCase):
    """CLI-STATE-AC04 (security recheck round 2): runtime files stay inside the root."""

    def test_CLI_STATE_AC04_symlinked_state_folder_is_refused(self) -> None:
        root = self.project()
        outside = self.tmp()
        (root / ".specone/state").symlink_to(outside, target_is_directory=True)
        code, payload = self.cli(root, "handoff", SPEC, "--note", "x")
        self.assertNotEqual(code, 0, payload)
        self.assertIn("outside the project", payload["error"])
        code, payload = self.cli(root, "metrics", "add", SPEC, "--tokens", "3")
        self.assertEqual(list(outside.iterdir()), [])

    def test_CLI_STATE_AC04_symlinked_state_or_metrics_file_is_refused(self) -> None:
        # D0045: a committed state.json or metrics.json symlink is never read or written.
        for name, argv in (
            ("metrics.json", ("metrics", "add", SPEC, "--tokens", "3")),
            ("state.json", ("state", "get", SPEC)),
        ):
            with self.subTest(file=name):
                root = self.project()
                outside = self.tmp() / "secret.json"
                outside.write_text('{"token": "x"}\n', encoding="utf-8")
                (root / "specs/features/demo" / name).symlink_to(outside)
                code, payload = self.cli(root, *argv)
                self.assertNotEqual(code, 0, payload)
                self.assertIn("symlink", payload["error"])
                self.assertEqual(outside.read_text(encoding="utf-8"), '{"token": "x"}\n')

    @unittest.skipIf(sys.platform == "win32", "O_NOFOLLOW")
    def test_CLI_STATE_AC04_lock_file_symlink_is_not_followed(self) -> None:
        root = self.project()
        outside = self.tmp()
        state = root / ".specone/state"
        state.mkdir(parents=True, exist_ok=True)
        (state / f"{SPEC}.json.lock").symlink_to(outside / "planted")
        self.cli(root, "state", "set", SPEC, "spec_review", "--by", "x")
        self.assertFalse((outside / "planted").exists())
