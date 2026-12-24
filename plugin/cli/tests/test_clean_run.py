"""Tests for verify runs in a clean checkout of HEAD (spec: CLEAN-RUN).

With `clean_run = true` for an app, `specone testrun --phase verify` (and
`--phase green --skip-proven` when nothing is reused) runs the command in a
temporary `git worktree` of HEAD, links the work tree's git-ignored
`node_modules`, `.venv` and `venv` folders into it, records
`checkout: "clean"` and removes the checkout after the run. When the
checkout cannot be made, the run falls back to the work tree and says why.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from specone.secrets import mask_local_paths
from tests.flow_support import json_out, read_state, spec_md, write_state
from tests.git_support import git
from tests.schema_check import check, load_schema
from tests.support import PY, rmtree_force, run_cli
from tests.test_done_lean import sha
from tests.test_verify_once import SharedProofCase
from tests.test_workflow import SPEC, path_to

DOCS = Path(__file__).resolve().parents[3] / "docs"
CLEAN_CONFIG = '[[apps]]\nname = "app"\npath = "app"\nclean_run = true\n'
PLAIN_CONFIG = '[[apps]]\nname = "app"\npath = "app"\n'
COMMITTED = "committed\n"
# Writes what the command saw to the report file and prints its folder.
PROBE = """import json, pathlib, sys
here = pathlib.Path.cwd()
data = {
    "cwd": str(here),
    "tracked": (here / "tracked.txt").read_text(),
    "new": (here / "new.txt").exists(),
    "dep": (here / "node_modules" / "dep.txt").exists(),
    "venv": (here.parent / ".venv" / "v.txt").exists(),
    "build": (here / "build").exists(),
    "conftest": (here / "conftest.py").exists(),
}
pathlib.Path(sys.argv[1]).write_text(json.dumps(data))
print("ran in", here)
sys.exit(int(sys.argv[2]) if len(sys.argv) > 2 else 0)
"""
IGNORE = "node_modules/\n.venv/\nbuild/\nconftest.py\n"
SCHEMAS = ("testrun-1", "context-1", "handoff-1", "state-1", "state-list-1", "move-1")


class CleanRunCase(SharedProofCase):
    """A git project with app `app`, an uncommitted change and ignored folders."""

    def setUp(self) -> None:
        super().setUp()
        self.report = self.tmp() / "report.json"
        self.cmd = f'{PY} probe.py "{self.report}"'

    def repo(self, config: str = CLEAN_CONFIG, *, extra: dict[str, str] | None = None) -> Path:
        """Commits the project, then makes the work tree dirty and adds ignored folders."""
        files = {
            ".gitignore": IGNORE,
            "app/probe.py": PROBE,
            "app/tracked.txt": COMMITTED,
            **(extra or {}),
        }
        root = self.project(config=config, extra=files, spec=spec_md(SPEC, app="app"))
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        (root / "app" / "tracked.txt").write_text("changed\n", encoding="utf-8")
        (root / "app" / "new.txt").write_text("new\n", encoding="utf-8")
        for rel in ("app/node_modules/dep.txt", ".venv/v.txt", "app/build/out.txt"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("x\n", encoding="utf-8")
        (root / "app" / "conftest.py").write_text("# ignored loader\n", encoding="utf-8")
        write_state(root, SPEC, state="verifying", history=path_to("verifying"), runs=[])
        return root

    def run_phase(
        self, root: Path, phase: str = "verify", *extra: str, cmd: str | None = None
    ) -> tuple[int, dict[str, Any]]:
        """Runs `testrun DEMO --phase <phase> --cmd <cmd> [extra] --json`."""
        argv = ["testrun", SPEC, "--phase", phase, "--cmd", cmd or self.cmd, *extra]
        return json_out([*argv, "--root", str(root)])

    def text(self, root: Path, phase: str = "verify", cmd: str | None = None) -> tuple[int, str]:
        """Runs the same command with text output."""
        argv = ["testrun", SPEC, "--phase", phase, "--cmd", cmd or self.cmd, "--root", str(root)]
        code, out, _err = run_cli(argv)
        return code, out

    def seen(self) -> dict[str, Any]:
        """Returns what the command saw."""
        seen: dict[str, Any] = json.loads(self.report.read_text(encoding="utf-8"))
        return seen

    def worktrees(self, root: Path) -> list[str]:
        """Lists the worktree paths git knows for the project."""
        out = git(root, "worktree", "list", "--porcelain")
        return [
            line[len("worktree ") :] for line in out.splitlines() if line.startswith("worktree ")
        ]

    def assert_clean(self, root: Path, seen: dict[str, Any]) -> None:
        """Asserts the command ran in a checkout of HEAD, not in the work tree."""
        self.assertNotEqual(Path(seen["cwd"]).resolve(), (root / "app").resolve(), seen)
        self.assertEqual(Path(seen["cwd"]).name, "app", seen)
        self.assertEqual(seen["tracked"], COMMITTED, seen)
        self.assertFalse(seen["new"], seen)

    def assert_work_tree(self, root: Path, seen: dict[str, Any]) -> None:
        """Asserts the command ran in the work tree."""
        self.assertEqual(Path(seen["cwd"]).resolve(), (root / "app").resolve(), seen)
        self.assertTrue(seen["new"], seen)


class CleanCheckoutAC01Test(CleanRunCase):
    """CLEAN-RUN-AC01: a verify run uses a clean checkout of HEAD."""

    def test_CLEAN_RUN_AC01_verify_runs_in_checkout_of_head(self) -> None:
        # CLEAN-RUN-AC01: the app folder inside a new checkout of HEAD in the
        # temp folder; neither the uncommitted change nor the untracked file.
        root = self.repo()
        code, payload = self.run_phase(root)
        self.assertEqual(code, 0, payload)
        seen = self.seen()
        self.assert_clean(root, seen)
        temp = Path(tempfile.gettempdir()).resolve()
        self.assertTrue(Path(seen["cwd"]).resolve().is_relative_to(temp), seen)

    def test_CLEAN_RUN_AC01_green_skip_proven_runs_in_checkout(self) -> None:
        # CLEAN-RUN-AC01: green with --skip-proven, nothing reused, is a clean run too.
        root = self.repo()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"), runs=[])
        code, payload = self.run_phase(root, "green", "--skip-proven")
        self.assertEqual(code, 0, payload)
        self.assert_clean(root, self.seen())
        self.assertEqual(payload["run"].get("checkout"), "clean", payload)

    @unittest.skipIf(sys.platform == "win32", "links need a privilege on Windows")
    def test_CLEAN_RUN_AC01_dependency_folders_are_linked(self) -> None:
        # CLEAN-RUN-AC01: ignored node_modules and .venv are linked; other
        # ignored folders and files are not in the checkout.
        root = self.repo()
        code, payload = self.run_phase(root)
        self.assertEqual(code, 0, payload)
        seen = self.seen()
        self.assertTrue(seen["dep"], seen)
        self.assertTrue(seen["venv"], seen)
        self.assertFalse(seen["build"], seen)
        self.assertFalse(seen["conftest"], seen)
        # The work tree's folders survive the removal of the checkout.
        self.assertTrue((root / "app" / "node_modules" / "dep.txt").is_file())
        self.assertTrue((root / ".venv" / "v.txt").is_file())

    def test_CLEAN_RUN_AC01_record_matches_work_tree_run(self) -> None:
        # CLEAN-RUN-AC01: checkout clean, dirty false (no dependency folder
        # linked), commit HEAD; command, hash and cwd as a work-tree run records them.
        root = self.repo()
        shutil.rmtree(root / "app" / "node_modules")
        shutil.rmtree(root / ".venv")
        head = self.head(root)
        code, payload = self.run_phase(root)
        self.assertEqual(code, 0, payload)
        run = payload["run"]
        self.assertEqual(run.get("checkout"), "clean", run)
        self.assertIs(run["dirty"], False)
        self.assertEqual(run["commit"], head)
        self.assertEqual(run["cwd"], "app")
        self.assertEqual(run["command_sha256"], sha(self.cmd))
        # A work-tree run records the command with local paths masked
        # (CLI-HARDENING-AC08): the interpreter may sit under the home folder.
        self.assertEqual(run["command"], mask_local_paths(self.cmd, root))
        self.assertEqual(check(payload, load_schema("testrun-1")), [], payload)
        self.assertEqual(read_state(root, SPEC)["runs"][-1], run)

    @unittest.skipIf(sys.platform == "win32", "links need a privilege on Windows")
    def test_CLEAN_RUN_AC01_linked_folder_keeps_work_tree_dirty(self) -> None:
        # CLEAN-RUN-AC01 (v0.32 final audit): a linked `.venv` or `node_modules`
        # can load uncommitted work-tree code (an editable install), so the run
        # records the work tree's `dirty` and is never clean proof at HEAD.
        root = self.repo()
        code, payload = self.run_phase(root)
        self.assertEqual(code, 0, payload)
        run = payload["run"]
        self.assertEqual(run.get("checkout"), "clean", run)
        self.assertIs(run["dirty"], True)
        self.assertEqual(read_state(root, SPEC)["runs"][-1]["dirty"], True)

    def test_CLEAN_RUN_AC01_checkout_path_masked_and_no_loaders(self) -> None:
        # CLEAN-RUN-AC01: the checkout path is `<project>` in output_tail; no
        # ignored_loaders and no loader warning.
        root = self.repo()
        code, out = self.text(root)
        self.assertEqual(code, 0, out)
        cwd = self.seen()["cwd"]
        run = read_state(root, SPEC)["runs"][-1]
        self.assertIn("ran in <project>", run["output_tail"])
        self.assertNotIn(cwd, run["output_tail"])
        self.assertNotIn(str(Path(cwd).parent), run["output_tail"])
        self.assertNotIn("ignored_loaders", run)
        self.assertNotIn("git-ignored", out)

    def test_CLEAN_RUN_AC01_checkout_top_masked_when_project_is_below_git_top(self) -> None:
        # CLEAN-RUN-AC01: with the project root below the git top level, the
        # checkout's own top folder shows in output_tail as the work tree's top
        # folder would (masked as any local path), never as the checkout path.
        files = {"app/top.py": "import pathlib\nprint('top is', pathlib.Path.cwd().parents[1])\n"}
        src = self.project(config=CLEAN_CONFIG, extra=files, spec=spec_md(SPEC, app="app"))
        top = self.tmp()
        root = top / "proj"
        shutil.copytree(src, root)
        (top / "README.md").write_text("top\n", encoding="utf-8")
        git(top, "init", "-q", "-b", "main")
        git(top, "add", "-A")
        git(top, "commit", "-q", "-m", "base")
        write_state(root, SPEC, state="verifying", history=path_to("verifying"), runs=[])
        code, payload = self.run_phase(root, cmd=f"{PY} top.py")
        self.assertEqual(code, 0, payload)
        run = payload["run"]
        self.assertEqual(run.get("checkout"), "clean", run)
        tail = run["output_tail"].replace("\r\n", "\n")  # Windows writes `\r\n`
        self.assertIn(f"top is {mask_local_paths(str(top), root)}\n", tail)
        self.assertNotIn("specone-run-", run["output_tail"])

    def test_CLEAN_RUN_AC01_text_notes_head_and_uncommitted_count(self) -> None:
        # CLEAN-RUN-AC01: the notes name the short HEAD and the uncommitted files.
        root = self.repo()
        code, out = self.text(root)
        self.assertEqual(code, 0, out)
        self.assertIn(f"ran in a clean checkout of HEAD {self.head(root)[:7]}", out)
        self.assertRegex(out, r"\b2 uncommitted files were not part of the run")

    def test_CLEAN_RUN_AC01_checkout_removed_after_pass_and_timeout(self) -> None:
        # CLEAN-RUN-AC01: removed after the run, also after a timeout.
        root = self.repo()
        self.run_phase(root)
        self.assertEqual(len(self.worktrees(root)), 1, self.worktrees(root))
        slow = f'{PY} -c "import time; time.sleep(30)"'
        code, payload = self.run_phase(root, "verify", "--timeout", "1", cmd=slow)
        self.assertEqual(code, 1, payload)
        self.assertIs(payload["run"]["timed_out"], True)
        self.assertEqual(len(self.worktrees(root)), 1, self.worktrees(root))

    def test_CLEAN_RUN_AC01_checkout_removed_when_command_cannot_start(self) -> None:
        # CLEAN-RUN-AC01: removed after a failure to start.
        from specone import workflow
        from specone.command import SpeconeError

        root = self.repo()
        fail = SpeconeError("cannot run the test command: boom")
        with mock.patch.object(workflow, "_execute", side_effect=fail):
            code, payload = self.run_phase(root)
        self.assertEqual(code, 1, payload)
        self.assertEqual(len(self.worktrees(root)), 1, self.worktrees(root))


class FallbackAC02Test(CleanRunCase):
    """CLEAN-RUN-AC02: the work tree is the fallback."""

    def assert_fallback(self, root: Path, reason: str) -> None:
        code, out = self.text(root)
        self.assertEqual(code, 0, out)
        self.assert_work_tree(root, self.seen())
        self.assertIn("clean checkout not used: ", out)
        self.assertIn(reason, out)
        run = read_state(root, SPEC)["runs"][-1]
        self.assertNotIn("checkout", run)
        self.assertIs(run["dirty"], True)
        if (root / ".git").exists():
            self.assertEqual(len(self.worktrees(root)), 1, self.worktrees(root))

    def test_CLEAN_RUN_AC02_submodules_and_missing_app_fall_back(self) -> None:
        # CLEAN-RUN-AC02: `.gitmodules` at HEAD, or an app folder not in HEAD.
        with self.subTest("gitmodules"):
            root = self.repo(extra={".gitmodules": ""})
            self.assert_fallback(root, "submodules")
        with self.subTest("app not in HEAD"):
            root = self.repo()
            git(root, "rm", "-q", "-r", "--cached", "app")
            git(root, "commit", "-q", "-m", "drop app")
            self.assert_fallback(root, "app")

    def test_CLEAN_RUN_AC02_no_git_and_failed_link_fall_back(self) -> None:
        # CLEAN-RUN-AC02: outside git, and a link that cannot be made; the
        # half-made checkout is removed.
        with self.subTest("no git"):
            root = self.repo()
            rmtree_force(root / ".git")  # git objects are read-only on Windows
            code, out = self.text(root)
            self.assertEqual(code, 0, out)
            self.assert_work_tree(root, self.seen())
            self.assertIn("clean checkout not used: ", out)
            self.assertNotIn("checkout", read_state(root, SPEC)["runs"][-1])
        with self.subTest("link fails"):
            root = self.repo()
            with mock.patch("os.symlink", side_effect=OSError(1, "not permitted")):
                self.assert_fallback(root, "link")

    def test_CLEAN_RUN_AC02_exit_code_follows_phase(self) -> None:
        # CLEAN-RUN-AC02: a failing verify run exits 1, clean or fallback.
        for extra in ({}, {".gitmodules": ""}):
            with self.subTest(extra=extra):
                root = self.repo(extra=extra)
                code, payload = self.run_phase(root, cmd=f"{self.cmd} 3")
                self.assertEqual(code, 1, payload)
                self.assertIs(payload["run"]["matched"], False)

    def test_CLEAN_RUN_AC02_removal_failure_keeps_result(self) -> None:
        # CLEAN-RUN-AC02: a locked checkout cannot be removed; the run still
        # passes and the text says so.
        root = self.repo(PLAIN_CONFIG.replace('path = "app"', 'path = "."') + "clean_run = true\n")
        lock = f"{PY} -c \"import subprocess; subprocess.run(['git', 'worktree', 'lock', '.'])\""
        code, out = self.text(root, cmd=lock)
        self.assertEqual(code, 0, out)
        self.assertIn("could not remove the clean checkout ", out)
        left = [p for p in self.worktrees(root) if Path(p).resolve() != root.resolve()]
        self.assertEqual(len(left), 1, left)
        git(root, "worktree", "unlock", left[0])
        git(root, "worktree", "remove", "--force", left[0])
        self.assertEqual(read_state(root, SPEC)["runs"][-1].get("checkout"), "clean")


class SettingAC03Test(CleanRunCase):
    """CLEAN-RUN-AC03: the setting is checked and off by default."""

    def test_CLEAN_RUN_AC03_off_by_default_and_when_false(self) -> None:
        # CLEAN-RUN-AC03: no clean_run, or false: the work tree, no checkout.
        for config in (PLAIN_CONFIG, PLAIN_CONFIG + "clean_run = false\n"):
            with self.subTest(config=config):
                root = self.repo(config)
                code, payload = self.run_phase(root)
                self.assertEqual(code, 0, payload)
                self.assert_work_tree(root, self.seen())
                self.assertNotIn("checkout", payload["run"])

    def test_CLEAN_RUN_AC03_red_and_plain_green_use_work_tree(self) -> None:
        # CLEAN-RUN-AC03: red and green without --skip-proven ignore clean_run.
        root = self.repo()
        write_state(root, SPEC, state="implementing", history=path_to("implementing"), runs=[])
        for phase, cmd in (("red", f"{self.cmd} 1"), ("green", self.cmd)):
            with self.subTest(phase=phase):
                _code, payload = self.run_phase(root, phase, cmd=cmd)
                self.assertIs(payload["run"]["matched"], True, payload)
                self.assert_work_tree(root, self.seen())
                self.assertNotIn("checkout", payload["run"])

    def test_CLEAN_RUN_AC03_bad_value_is_config_error(self) -> None:
        # CLEAN-RUN-AC03: a clean_run that is not a boolean names clean_run.
        root = self.repo(PLAIN_CONFIG + 'clean_run = "yes"\n')
        code, payload = self.run_phase(root)
        self.assertEqual(code, 1, payload)
        self.assertIn("clean_run", json.dumps(payload))
        self.assertFalse(self.report.exists())

    def test_CLEAN_RUN_AC03_checkout_in_run_schemas_and_docs(self) -> None:
        # CLEAN-RUN-AC03: every run-record schema has an optional `checkout`
        # string; docs/cli-json.md lists it.
        for name in SCHEMAS:
            with self.subTest(schema=name):
                runs = list(run_records(load_schema(name)))
                self.assertTrue(runs, name)
                for record in runs:
                    self.assertEqual(record["properties"]["checkout"].get("type"), "string")
                    self.assertNotIn("checkout", record.get("required", []))
        text = (DOCS / "cli-json.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"`checkout`")
        self.assertRegex(text, r"`clean_run`")


@unittest.skipIf(sys.platform == "win32", "links need a privilege on Windows")
class LinkedDependencyFolderTest(unittest.TestCase):
    """CLEAN-RUN-AC01: a dependency folder that is a link to a folder is linked too."""

    def test_CLEAN_RUN_AC01_link_to_a_folder_is_linked(self) -> None:
        # CLEAN-RUN-AC01: a `.venv` that links to a folder elsewhere (as in a
        # git worktree) is listed; a `node_modules` link to a file is not.
        from specone import checkout

        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        root = tmp / "repo"
        root.mkdir()
        git(root, "init", "-q")
        (root / ".gitignore").write_text(".venv\nnode_modules\nvenv/\n", encoding="utf-8")
        real = tmp / "real-venv"
        real.mkdir()
        (root / ".venv").symlink_to(real, target_is_directory=True)
        (tmp / "afile").write_text("x", encoding="utf-8")
        (root / "node_modules").symlink_to(tmp / "afile")
        (root / "venv").mkdir()
        (root / "venv" / "v.txt").write_text("v", encoding="utf-8")
        self.assertEqual(checkout.linked_folders(root), [".venv", "venv"])


def run_records(node: Any) -> Any:
    """Yields every schema object that describes a test run record."""
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict) and {"command_sha256", "move_index", "phase"} <= set(props):
            yield node
        for value in node.values():
            yield from run_records(value)
    elif isinstance(node, list):
        for value in node:
            yield from run_records(value)


if __name__ == "__main__":
    unittest.main()
