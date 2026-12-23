"""Tests for the v0.32 finishing touches (spec: FINISH-TOUCHES).

AC01: the plugin launcher keeps the guard hook's bytecode in the user cache
folder. AC02: the plugin ships only the templates a skill reads. AC03:
`next` is listed with the commands the skills use. AC04: a refused reuse
for uncommitted feature files says why. AC05: DIST-SMOKE's Windows launcher
form is consistent (review F3).
"""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import json_out, read_state
from tests.support import run_cli
from tests.test_dist_smoke import smoke_module
from tests.test_green_once import GreenCase
from tests.test_verify_once import clean_run, failed_run
from tests.test_workflow import SPEC

REPO = Path(__file__).resolve().parents[3]
CLI = REPO / "plugin" / "cli"
LAUNCHER = CLI / "bin" / "specone"
PAYLOAD: dict[str, Any] = {
    "session_id": "s",
    "hook_event_name": "PreToolUse",
    "tool_name": "Read",
    "tool_input": {"file_path": "README.md"},
}
# A secret file name, built so no command or file here names one literally.
SECRET_NAME = "." + "env"
DROP = ("PYTHONPYCACHEPREFIX", "PYTHONDONTWRITEBYTECODE", "PYTHONPATH", "XDG_CACHE_HOME")
DROP_HOME = ("HOME", "LOCALAPPDATA", "USERPROFILE")


def cache_folder_function(name: str = "cache_folder") -> Any:
    """Returns one launcher function (default `cache_folder`), compiled on its own."""
    tree = ast.parse(LAUNCHER.read_text(encoding="utf-8"))
    nodes: list[ast.stmt] = [
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name
    ]
    assert nodes, f"the launcher has no {name} function"
    module = ast.Module(body=nodes, type_ignores=[])
    scope: dict[str, Any] = {"os": os}
    exec(compile(module, str(LAUNCHER), "exec"), scope)  # noqa: S102 - our own launcher
    return scope[name]


def expected_cache(home: Path) -> Path:
    """The cache folder the launcher uses on this OS for a temp home."""
    if sys.platform == "darwin":
        return home / "Library" / "Caches" / "specone"
    if os.name == "nt":
        return home / "local" / "specone" / "Cache"
    return home / ".cache" / "specone"


def pyc_files(folder: Path) -> list[Path]:
    """Every `.pyc` file under a folder."""
    return sorted(folder.rglob("*.pyc")) if folder.exists() else []


def snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    """Every file under a folder with its mtime and size."""
    return {
        str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in folder.rglob("*") if p.is_file()
    }


class LauncherCase(unittest.TestCase):
    """A copy of the launcher and the CLI source in a temp folder."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.plugin = self.tmp / "plugin"
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
        shutil.copytree(CLI / "bin", self.plugin / "cli" / "bin", ignore=ignore)
        shutil.copytree(CLI / "src", self.plugin / "cli" / "src", ignore=ignore)
        self.launcher = self.plugin / "cli" / "bin" / "specone"
        self.project = self.tmp / "project"
        self.project.mkdir()
        (self.project / "README.md").write_text("# demo\n", encoding="utf-8")
        self.home = self.tmp / "home"
        self.home.mkdir()

    def env(self, **changes: str | None) -> dict[str, str]:
        """The environment of a run: a temp home, no user bytecode settings."""
        env = {k: v for k, v in os.environ.items() if k not in (*DROP, *DROP_HOME)}
        env["SPECONE_NO_UPDATE_CHECK"] = "1"
        env["HOME"] = str(self.home)
        if os.name == "nt":
            env["LOCALAPPDATA"] = str(self.home / "local")
            env["USERPROFILE"] = str(self.home)
        for name, value in changes.items():
            if value is None:
                env.pop(name, None)
            else:
                env[name] = value
        return env

    def run_launcher(
        self, env: dict[str, str], *args: str, payload: dict[str, Any] | None = None
    ) -> tuple[int, str, str]:
        """Runs the copied launcher with a hook payload on stdin."""
        proc = subprocess.run(
            [sys.executable, str(self.launcher), *(args or ("guard",))],
            input=json.dumps({**(payload or PAYLOAD), "cwd": str(self.project)}),
            capture_output=True,
            text=True,
            cwd=self.project,
            env=env,
            timeout=60,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def assert_no_pycache(self) -> None:
        """No `__pycache__` folder under the plugin copy or the project."""
        for folder in (self.plugin, self.project):
            self.assertEqual(list(folder.rglob("__pycache__")), [], folder)
            self.assertEqual(pyc_files(folder), [], folder)


class GuardCacheAC01Test(LauncherCase):
    """FINISH-TOUCHES-AC01: the guard hook keeps compiled code in the user cache."""

    def test_FINISH_TOUCHES_AC01_first_run_writes_cache_second_writes_nothing(self) -> None:
        # FINISH-TOUCHES-AC01: .pyc only under the cache folder; a second run writes no file.
        cache = expected_cache(self.home)
        code, _out, err = self.run_launcher(self.env())
        self.assertEqual(code, 0, err)
        self.assertTrue(pyc_files(cache), f"no bytecode under {cache}")
        self.assertEqual(
            [p for p in pyc_files(self.tmp) if not p.is_relative_to(cache)], [], "pyc elsewhere"
        )
        self.assert_no_pycache()
        before = snapshot(self.tmp)
        code, _out, err = self.run_launcher(self.env())
        self.assertEqual(code, 0, err)
        self.assertEqual(snapshot(self.tmp), before)

    def test_FINISH_TOUCHES_AC01_output_and_exit_same_as_without_cache(self) -> None:
        # FINISH-TOUCHES-AC01: same output and exit code with and without the cache.
        secret = {**PAYLOAD, "tool_input": {"file_path": SECRET_NAME}}
        for payload in (PAYLOAD, secret):
            with self.subTest(file=str(payload["tool_input"])):
                cached = self.run_launcher(self.env(), payload=payload)
                plain = self.run_launcher(self.env(HOME="", LOCALAPPDATA=""), payload=payload)
                self.assertEqual(cached, plain)

    def test_FINISH_TOUCHES_AC01_unusable_cache_runs_as_before(self) -> None:
        # FINISH-TOUCHES-AC01: a cache that cannot be made or written: no bytecode,
        # nothing extra printed.
        baseline = self.run_launcher(self.env(HOME="", LOCALAPPDATA=""))
        home_var = "LOCALAPPDATA" if os.name == "nt" else "HOME"
        cases: list[tuple[str, dict[str, str | None]]] = [
            ("file in place", {}),
            ("home empty", {home_var: ""}),
            ("home unset", {home_var: None}),
        ]
        if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() != 0:
            cases.append(("no write permission", {}))
        for case, changes in cases:
            with self.subTest(case=case):
                cache = expected_cache(self.home)
                shutil.rmtree(self.home)
                self.home.mkdir()
                if case == "file in place":
                    cache.parent.mkdir(parents=True)
                    cache.write_text("not a folder\n", encoding="utf-8")
                if case == "no write permission":
                    cache.mkdir(parents=True)
                    cache.chmod(0o500)
                    self.addCleanup(cache.chmod, 0o700)
                self.assertEqual(self.run_launcher(self.env(**changes)), baseline)
                self.assertEqual(pyc_files(self.tmp), [])
                self.assert_no_pycache()

    def test_FINISH_TOUCHES_AC01_cache_folder_per_os(self) -> None:
        # FINISH-TOUCHES-AC01: the cache folder of each OS; a relative or empty
        # XDG_CACHE_HOME is ignored; no home gives no folder.
        cache_folder = cache_folder_function()
        join = os.path.join
        home = os.path.abspath("h")
        xdg = os.path.abspath("x")
        local = os.path.abspath("l")
        rows: list[tuple[str, dict[str, str], str | None]] = [
            ("darwin", {"HOME": home}, join(home, "Library", "Caches", "specone")),
            ("linux", {"HOME": home, "XDG_CACHE_HOME": xdg}, join(xdg, "specone")),
            ("linux", {"HOME": home}, join(home, ".cache", "specone")),
            ("linux", {"HOME": home, "XDG_CACHE_HOME": "rel"}, join(home, ".cache", "specone")),
            ("linux", {"HOME": home, "XDG_CACHE_HOME": ""}, join(home, ".cache", "specone")),
            ("win32", {"LOCALAPPDATA": local}, join(local, "specone", "Cache")),
            ("darwin", {"HOME": ""}, None),
            ("linux", {}, None),
            ("win32", {"LOCALAPPDATA": "", "HOME": home}, None),
            # v0.32 final audit: only an absolute HOME or LOCALAPPDATA is used.
            ("darwin", {"HOME": "rel"}, None),
            ("linux", {"HOME": "~"}, None),
            ("linux", {"HOME": "rel", "XDG_CACHE_HOME": xdg}, None),
            ("win32", {"LOCALAPPDATA": "rel"}, None),
        ]
        for platform, env, want in rows:
            with self.subTest(platform=platform, env=env):
                self.assertEqual(cache_folder(env, platform), want)

    def test_FINISH_TOUCHES_AC01_cache_inside_project_or_plugin_is_not_used(self) -> None:
        # FINISH-TOUCHES-AC01 (v0.32 final audit): a home that is the current
        # folder, inside it, inside the plugin folder, relative or `~` gives no
        # cache: no bytecode anywhere, output as without the cache.
        baseline = self.run_launcher(self.env(HOME="", LOCALAPPDATA=""))
        home_var = "LOCALAPPDATA" if os.name == "nt" else "HOME"
        cases = {
            "project": str(self.project),
            "inside project": str(self.project / "sub"),
            "inside plugin": str(self.plugin / "cli"),
            "relative": "sub",
            "tilde": "~",
        }
        for case, home in cases.items():
            with self.subTest(case=case):
                self.assertEqual(self.run_launcher(self.env(**{home_var: home})), baseline)
                self.assertEqual(pyc_files(self.tmp), [])
                self.assert_no_pycache()
                for folder in (self.project / "sub", self.project / "~"):
                    self.assertFalse(folder.exists(), folder)

    def test_FINISH_TOUCHES_AC01_cache_on_another_drive_is_used(self) -> None:
        # FINISH-TOUCHES-AC01 (v0.32 final re-audit): on Windows a cache on
        # another drive than the project makes commonpath raise ValueError;
        # that is "not inside", so the cache stays on.
        import ntpath

        inside = cache_folder_function("inside")
        cache = r"D:\Users\me\AppData\Local\specone\Cache"
        self.assertFalse(inside(cache, r"C:\work\project", ntpath))
        self.assertTrue(inside(r"C:\work\project\sub", r"C:\work\project", ntpath))
        self.assertFalse(inside("/home/me/.cache/specone", "/work/project", os.path))

    def test_FINISH_TOUCHES_AC01_other_commands_and_user_prefix(self) -> None:
        # FINISH-TOUCHES-AC01 (owner decision 2026-12-23, v0.32 speed audit):
        # every command uses the same cache; without a safe cache folder it
        # writes no bytecode; a user's PYTHONPYCACHEPREFIX is kept.
        cache = expected_cache(self.home)
        code, out, err = self.run_launcher(self.env(), "--version")
        self.assertEqual(code, 0, err)
        self.assertIn("specone", out)
        self.assertTrue(pyc_files(cache), f"no bytecode under {cache}")
        self.assertEqual([p for p in pyc_files(self.tmp) if not p.is_relative_to(cache)], [])
        shutil.rmtree(self.home)
        self.home.mkdir()
        home_var = "LOCALAPPDATA" if os.name == "nt" else "HOME"
        code, out, err = self.run_launcher(self.env(**{home_var: str(self.project)}), "--version")
        self.assertEqual(code, 0, err)
        self.assertEqual(pyc_files(self.tmp), [])
        own = self.tmp / "own"
        code, _out, err = self.run_launcher(self.env(PYTHONPYCACHEPREFIX=str(own)))
        self.assertEqual(code, 0, err)
        self.assertTrue(pyc_files(own))
        self.assertFalse(expected_cache(self.home).exists())
        self.assert_no_pycache()


REMOVED = (
    "plugin/templates/AGENTS.md",
    "plugin/templates/feature-spec.md",
    "plugin/templates/decision.md",
    "plugin/templates/knowledge/",
    "templates/decision.md",
)
DECISIONS = ("0013-engineering-standards.md", "0029-slim-dist-branch.md")
D0035 = "0035-common-knowledge-ships-inside-fspec.md"


def status_and_body(path: Path) -> tuple[str, str]:
    """Splits a decision into its Status entry and the rest of the text."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("- Status:"))
    end = start + 1
    while end < len(lines) and lines[end].startswith("  "):
        end += 1
    return " ".join(lines[start:end]), "\n".join(lines[:start] + lines[end:])


class TemplatesAC02Test(unittest.TestCase):
    """FINISH-TOUCHES-AC02: the plugin ships only the templates a skill reads."""

    def test_FINISH_TOUCHES_AC02_plugin_templates_hold_two_files(self) -> None:
        # FINISH-TOUCHES-AC02: exactly design.md and change-note.md; the CLI copies stay.
        folder = REPO / "plugin" / "templates"
        files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
        self.assertEqual(files, ["change-note.md", "design.md"])
        packaged = CLI / "src" / "specone" / "templates"
        self.assertTrue((packaged / "AGENTS.md").is_file())
        self.assertTrue(any((packaged / "knowledge" / "common").glob("*.md")))
        from specone.workflow import SPEC_TEMPLATE

        self.assertIn("## Acceptance criteria", SPEC_TEMPLATE)
        template = REPO / "docs" / "decisions" / "TEMPLATE.md"
        self.assertTrue(template.is_file())
        self.assertIn("Status", template.read_text(encoding="utf-8"))
        for rel in ("CONTRIBUTING.md", "docs/decisions/README.md"):
            with self.subTest(doc=rel):
                self.assertIn("docs/decisions/TEMPLATE.md", (REPO / rel).read_text("utf-8"))

    def test_FINISH_TOUCHES_AC02_no_file_names_a_removed_path(self) -> None:
        # FINISH-TOUCHES-AC02: no plugin, script, test or current doc names a removed path.
        files = [
            p
            for top in ("plugin", "scripts")
            for p in (REPO / top).rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.resolve() != Path(__file__)
        ]
        files += [
            REPO / rel
            for rel in (
                "CONTRIBUTING.md",
                "README.md",
                "plugin/cli/ARCHITECTURE.md",
                "docs/PROJECT_BRIEF.md",
                "docs/decisions/README.md",
            )
        ]
        for path in files:
            text = path.read_bytes().decode("utf-8", "replace")
            for removed in REMOVED:
                with self.subTest(file=str(path.relative_to(REPO)), removed=removed):
                    self.assertNotIn(removed, text)

    def test_FINISH_TOUCHES_AC02_decisions_note_d0060_in_status(self) -> None:
        # FINISH-TOUCHES-AC02: D0013, D0029 and D0035 note D0060 in their Status line.
        folder = REPO / "docs" / "decisions"
        for name in (*DECISIONS, D0035):
            with self.subTest(decision=name):
                status, _body = status_and_body(folder / name)
                self.assertIn("superseded in part by D0060", status)
        self.assertTrue(list(folder.glob("0060-*.md")))


class HelpAC03Test(unittest.TestCase):
    """FINISH-TOUCHES-AC03: `next` is listed with the commands the skills use."""

    def groups(self) -> dict[str, list[str]]:
        code, out, _err = run_cli(["--help"])
        self.assertEqual(code, 0)
        found: dict[str, list[str]] = {}
        title = ""
        for line in out.splitlines():
            if line.endswith(":") and not line.startswith(" "):
                title = line[:-1]
                found[title] = []
            elif title and line.startswith("  ") and not line.startswith("   "):
                found[title].append(line.split()[0])
        return found

    def test_FINISH_TOUCHES_AC03_help_lists_next_under_skills(self) -> None:
        # FINISH-TOUCHES-AC03: "you use" is init, status, validate, audit; next is a skill command.
        groups = self.groups()
        self.assertEqual(groups["you use"], ["init", "status", "validate", "audit"])
        self.assertEqual(groups["you decide"], ["approve"])
        skills = groups["used by the skills"]
        self.assertEqual(skills.count("next"), 1)
        self.assertEqual(skills, sorted(skills))
        titles = ("you use", "you decide", "used by the skills")
        everywhere = [n for title in titles for n in groups[title]]
        self.assertEqual(everywhere.count("next"), 1)

    def test_FINISH_TOUCHES_AC03_readme_lists_the_same_groups(self) -> None:
        # FINISH-TOUCHES-AC03: the README's --help paragraph lists the same groups.
        text = " ".join((REPO / "README.md").read_text(encoding="utf-8").split())
        self.assertIn(
            "**you use** (`init`, `status`, `validate`, `audit`), **you decide** (`approve`)", text
        )


NOTE = "no reuse of another spec's run: 1 uncommitted feature files"


class ReuseNoteAC04Test(GreenCase):
    """FINISH-TOUCHES-AC04: a refused reuse for uncommitted feature files says why."""

    def verify_argv(self, root: Path) -> list[str]:
        argv = ["testrun", SPEC, "--phase", "verify", "--cmd", self.cmd, "--skip-proven"]
        return [*argv, "--root", str(root)]

    def dirty_project(self) -> Path:
        root = self.project_with()
        self.other(root, [clean_run(self.cmd, self.head(root))])
        (root / "src.py").write_text("x = 2\n", encoding="utf-8")
        return root

    def test_FINISH_TOUCHES_AC04_verify_note_and_json(self) -> None:
        # FINISH-TOUCHES-AC04: verify --skip-proven with a dirty feature file.
        root = self.dirty_project()
        self.verifying(root)
        code, out, _err = run_cli(self.verify_argv(root))
        self.assertEqual(code, 0, out)
        self.assertIn(f"\nnote: {NOTE}", out)
        self.assertTrue(self.marker.exists())
        code, payload = json_out([*self.verify_argv(root), "--json"])
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload.get("reuse_refused"), NOTE)
        self.assertNotIn("proven_by", read_state(root, SPEC)["runs"][-1])

    def test_FINISH_TOUCHES_AC04_green_note_and_json(self) -> None:
        # FINISH-TOUCHES-AC04: green --skip-proven while implementing, dirty feature file.
        root = self.dirty_project()
        self.implementing(root)
        argv = ["testrun", SPEC, "--phase", "green", "--skip-proven", "--cmd", self.cmd]
        _code, out, _err = run_cli([*argv, "--root", str(root)])
        self.assertIn(f"\nnote: {NOTE}", out)
        self.implementing(root)
        _code, payload = self.green_cmd(root)
        self.assertEqual(payload.get("reuse_refused"), NOTE, payload)

    def test_FINISH_TOUCHES_AC04_unknown_git_state_and_reuse_give_no_field(self) -> None:
        # FINISH-TOUCHES-AC04: an unknown git state is no count; nothing refused, no field.
        from specone.workflow import DIRTY_UNKNOWN

        root = self.project_with()
        self.other(root, [clean_run(self.cmd, self.head(root))])
        self.verifying(root)
        with mock.patch("specone.workflow.dirty_feature_files", return_value=[DIRTY_UNKNOWN]):
            code, payload = json_out([*self.verify_argv(root), "--json"])
        self.assertEqual(code, 0, payload)
        self.assertNotIn("reuse_refused", payload)
        self.verifying(root)
        code, payload = json_out([*self.verify_argv(root), "--json"])
        self.assertEqual(payload.get("proven_by"), "OTHER", payload)
        self.assertNotIn("reuse_refused", payload)

    def test_FINISH_TOUCHES_AC04_failed_run_note_in_json(self) -> None:
        # FINISH-TOUCHES-AC04: an existing refusal note (a failed run) is in reuse_refused.
        root = self.project_with()
        head = self.head(root)
        self.other(root, [clean_run(self.cmd, head), failed_run(self.cmd, head)])
        self.verifying(root)
        code, payload = json_out([*self.verify_argv(root), "--json"])
        self.assertEqual(code, 0, payload)
        self.assertEqual(
            payload.get("reuse_refused"),
            "no reuse of another spec's run: OTHER has a failed run of it at this commit",
        )

    def test_FINISH_TOUCHES_AC04_docs_and_schema_name_the_field(self) -> None:
        # FINISH-TOUCHES-AC04: docs/cli-json.md and testrun-1.schema.json name reuse_refused.
        self.assertIn("reuse_refused", (REPO / "docs" / "cli-json.md").read_text("utf-8"))
        schema = json.loads(
            (REPO / "docs" / "schemas" / "testrun-1.schema.json").read_text("utf-8")
        )
        self.assertIn("reuse_refused", json.dumps(schema))


class DistSmokeAC05Test(unittest.TestCase):
    """FINISH-TOUCHES-AC05: DIST-SMOKE's Windows launcher form is consistent (F3)."""

    def test_FINISH_TOUCHES_AC05_windows_launcher_uses_sys_executable(self) -> None:
        # FINISH-TOUCHES-AC05: on Windows launcher_argv is [sys.executable, <copy>/specone].
        module = smoke_module()
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp)
            (copy / "specone").write_text("#!/bin/sh\n", encoding="utf-8")
            with mock.patch.object(module.os, "name", "nt"):
                argv = module.launcher_argv(copy)
            self.assertEqual(argv, [sys.executable, str(copy / "specone")])
        script = (REPO / "scripts" / "dist_smoke.py").read_text(encoding="utf-8")
        line = next(t for t in script.splitlines() if 'os.name == "nt"' in t)
        self.assertNotIn("pragma: no cover", line)

    def test_FINISH_TOUCHES_AC05_spec_constraint_says_sys_executable(self) -> None:
        # FINISH-TOUCHES-AC05: one DIST-SMOKE bullet names sys.executable; none says python3.
        text = (REPO / "specs" / "features" / "dist-smoke" / "spec.md").read_text("utf-8")
        constraints = text.split("## Constraints and non-goals", 1)[1].split("\n## ", 1)[0]
        bullets = [b for b in constraints.split("\n- ") if "Windows" in b and "launcher" in b]
        self.assertEqual(len(bullets), 1, bullets)
        self.assertIn("sys.executable", bullets[0])
        self.assertNotIn("python3 <copy>/specone", constraints)
