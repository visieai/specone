"""Tests for `scripts/dist_smoke.py`, the release smoke of the built `dist` tip.

Spec: DIST-SMOKE-AC01 (the smoke runs the built CLI in an empty project),
DIST-SMOKE-AC02 (any failure exits non-zero and names the step) and
DIST-SMOKE-AC03 (the release workflow smokes before it publishes). Every
`dist` commit is built in a temporary repository; the specone repository
itself is never touched. Broken tips use a tiny fake launcher so each case
stays fast; one case smokes a real copy of this checkout.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from specone import __version__
from tests.git_support import REPO, commit_all, copy_specone, git, path_env, python_dir

SCRIPT = REPO / "scripts" / "dist_smoke.py"
WORKFLOW = REPO / ".github" / "workflows" / "release.yml"
MAKEFILE = REPO / "Makefile"
VERSION = "9.8.7"
WANT_ARGS = [
    ["--version"],
    ["init", "--tools", "claude,codex", "--json"],
    ["next"],
    ["validate", "--json"],
]

FAKE_LAUNCHER = """#!/usr/bin/env python3
import json, os, subprocess, sys, time
LOG = {log!r}
PLAN = json.loads({plan!r})
args = sys.argv[1:]
key = args[0] if args else ""
head = subprocess.run(
    ["git", "log", "-1", "--format=%an <%ae>", "--name-only"],
    capture_output=True, text=True, check=False,
).stdout
with open(LOG, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({{
        "args": args, "cwd": os.getcwd(), "env": dict(os.environ),
        "launcher": os.path.abspath(__file__), "head": head,
    }}) + "\\n")
step = PLAN.get(key, {{}})
time.sleep(step.get("sleep", 0))
sys.stdout.write(step.get("out", ""))
sys.stderr.write(step.get("err", ""))
sys.exit(step.get("code", 0))
"""


def good_plan() -> dict[str, dict[str, Any]]:
    """Returns what each command of a healthy fake CLI prints and exits with."""
    return {
        "--version": {"out": f"specone {VERSION}\n"},
        "init": {"out": json.dumps({"ok": True, "warnings": [{"code": "no_apps"}]})},
        "next": {"out": "spec: no specs yet\n"},
        "validate": {"out": json.dumps({"ok": True, "issues": [], "counts": {"errors": 0}})},
    }


def script_env(tmp: Path, *, path: str | None = None) -> dict[str, str]:
    """Builds the environment the smoke script runs in: no git identity at all."""
    env = path_env(tmp)
    for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(tmp / "leak")
    if path is not None:
        env["PATH"] = path
    return env


def run_smoke(tmp: Path, *args: str, env: dict[str, str] | None = None) -> tuple[int, str]:
    """Runs the smoke script and returns its exit code and combined output."""
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=tmp,
        env=env if env is not None else script_env(tmp),
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    return proc.returncode, proc.stderr + proc.stdout


def smoke_module() -> Any:
    """Loads `scripts/dist_smoke.py` by file path."""
    spec = importlib.util.spec_from_file_location("dist_smoke", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeDist:
    """A temporary repository whose `dist` branch holds a fake built tree."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.repo = tmp / "src"
        self.repo.mkdir()
        self.log = tmp / "calls.jsonl"
        git(self.repo, "init", "-q")
        self.plan = good_plan()
        self.write("plugin/cli/src/specone/__init__.py", f'__version__ = "{VERSION}"\n')
        self.write(
            ".claude-plugin/marketplace.json", json.dumps({"name": "specone", "plugins": []})
        )
        self.write(
            "plugin/.claude-plugin/plugin.json", json.dumps({"name": "specone", "version": VERSION})
        )
        self.write_launcher()
        self.commit()

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_launcher(self) -> None:
        launcher = self.repo / "specone"
        launcher.write_text(
            FAKE_LAUNCHER.format(log=str(self.log), plan=json.dumps(self.plan)), encoding="utf-8"
        )
        launcher.chmod(0o755)

    def commit(self) -> None:
        commit_all(self.repo, "dist build")
        git(self.repo, "branch", "-f", "dist", "HEAD")

    def calls(self) -> list[dict[str, Any]]:
        if not self.log.exists():
            return []
        lines = self.log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]

    def smoke(self, *extra: str, version: str = VERSION) -> tuple[int, str]:
        return run_smoke(self.tmp, "--repo", str(self.repo), "--version", version, *extra)


def first_line(out: str) -> str:
    return out.strip().splitlines()[0] if out.strip() else ""


class SmokeRunsBuiltCliAC01Test(unittest.TestCase):
    """DIST-SMOKE-AC01: the smoke runs the built CLI in an empty project."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_DIST_SMOKE_AC01_healthy_fake_tip_runs_commands_in_order_isolated(self) -> None:
        dist = FakeDist(self.tmp)
        code, out = dist.smoke()
        self.assertEqual(code, 0, out)
        calls = dist.calls()
        self.assertEqual([call["args"] for call in calls], WANT_ARGS)
        launcher = Path(calls[0]["launcher"])
        root = launcher.parent.parent
        self.assertFalse(root.exists(), "the temp folder is removed after a pass")
        self.assertFalse(str(root).startswith(str(dist.repo)), "temp folder is outside the repo")
        for call in calls:
            cwd = Path(call["cwd"])
            env = call["env"]
            with self.subTest(args=call["args"]):
                # The copy and the project sit side by side in the smoke's own temp folder.
                self.assertEqual(cwd.parent, root)
                self.assertNotEqual(cwd, launcher.parent)
                self.assertIn("specone-smoke <smoke@invalid>", call["head"])
                self.assertIn("main.py", call["head"])
                for key in ("HOME", "XDG_CACHE_HOME", "CLAUDE_CONFIG_DIR"):
                    self.assertTrue(
                        Path(env[key]).is_relative_to(root), f"{key}={env[key]} not in {root}"
                    )
                self.assertEqual(env.get("GIT_CONFIG_GLOBAL"), os.devnull)
                self.assertEqual(env.get("SPECONE_NO_UPDATE_CHECK"), "1")
                self.assertNotIn("PYTHONPATH", env)

    def test_DIST_SMOKE_AC01_copy_never_sees_another_cli_plugin_or_index(self) -> None:
        # DIST-SMOKE-AC01: the isolated environment also drops variables that would point
        # the copy at another CLI, plugin or git index, so only the dist copy runs.
        dist = FakeDist(self.tmp)
        env = script_env(self.tmp)
        env["SPECONE_CLI"] = str(self.tmp / "other-cli")
        env["CLAUDE_PLUGIN_ROOT"] = str(self.tmp / "other-plugin")
        env["GIT_INDEX_FILE"] = str(self.tmp / "other-index")
        code, out = run_smoke(self.tmp, "--repo", str(dist.repo), "--version", VERSION, env=env)
        self.assertEqual(code, 0, out)
        for call in dist.calls():
            with self.subTest(args=call["args"]):
                for key in ("SPECONE_CLI", "CLAUDE_PLUGIN_ROOT", "GIT_INDEX_FILE", "PYTHONPATH"):
                    self.assertNotIn(key, call["env"])

    def test_DIST_SMOKE_AC01_tip_files_come_from_the_dist_commit_not_the_worktree(self) -> None:
        dist = FakeDist(self.tmp)
        # A broken working tree and a dirty index do not change the result: only `dist` counts.
        (dist.repo / "specone").unlink()
        (dist.repo / "plugin/.claude-plugin/plugin.json").write_text("{", encoding="utf-8")
        code, out = dist.smoke()
        self.assertEqual(code, 0, out)

    def test_DIST_SMOKE_AC01_real_copy_of_this_checkout_passes(self) -> None:
        source = copy_specone(self.tmp / "src")
        git(source, "init", "-q")
        commit_all(source, "dist build")
        git(source, "branch", "-f", "dist", "HEAD")
        code, out = run_smoke(self.tmp, "--repo", str(source), "--version", __version__)
        self.assertEqual(code, 0, out)

    def test_DIST_SMOKE_AC01_only_repo_and_version_options(self) -> None:
        # DIST-SMOKE-AC01: the script takes only --repo and --version; it always tests the
        # `dist` branch with a fixed 60-second limit, so --ref and --timeout are refused.
        self.assertTrue(SCRIPT.is_file(), f"{SCRIPT} is missing")
        module = smoke_module()
        args = module.build_parser().parse_args(["--version", VERSION])
        self.assertEqual(sorted(vars(args)), ["repo", "version"])
        self.assertEqual(args.repo, ".")
        self.assertEqual(module.TIMEOUT, 60)
        for extra in (["--ref", "main"], ["--timeout", "5"]):
            with self.subTest(option=extra[0]):
                code, out = run_smoke(self.tmp, "--version", VERSION, *extra)
                self.assertEqual(code, 2, out)
                self.assertIn(extra[0], out)

    def test_DIST_SMOKE_AC01_no_make_target_and_dist_is_unchanged(self) -> None:
        # DIST-SMOKE-AC01: no Makefile target runs the smoke; `make dist` does not run it.
        text = MAKEFILE.read_text(encoding="utf-8")
        targets = dict(re.findall(r"(?m)^([\w-]+):[^\n]*\n((?:\t[^\n]*\n)*)", text))
        self.assertNotIn("dist-smoke", targets)
        self.assertNotIn("dist_smoke", text)


class SmokeFailuresAC02Test(unittest.TestCase):
    """DIST-SMOKE-AC02: any failure exits non-zero, names the step and stops."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.dist = FakeDist(self.tmp)

    def assert_fails(self, out_code: tuple[int, str], *names: str) -> str:
        code, out = out_code
        self.assertEqual(code, 1, out)
        line = first_line(out)
        for name in names:
            self.assertIn(name, line)
        return out

    def test_DIST_SMOKE_AC02_command_exit_names_command_tail_stops_and_cleans(self) -> None:
        self.dist.plan["next"] = {
            "out": "".join(f"out-{n:04d}\n" for n in range(1, 251)),
            "err": "".join(f"out-{n:04d}\n" for n in range(251, 301)),
            "code": 3,
        }
        self.dist.write_launcher()
        self.dist.commit()
        out = self.assert_fails(self.dist.smoke(), "next", "3")
        self.assertIn("out-0300", out)
        self.assertIn("out-0101", out)
        self.assertNotIn("out-0100", out)
        calls = self.dist.calls()
        self.assertEqual([c["args"] for c in calls], WANT_ARGS[:3], "stops at the first failure")
        self.assertFalse(Path(calls[0]["launcher"]).parent.parent.exists())

    def test_DIST_SMOKE_AC02_invalid_json_names_init(self) -> None:
        self.dist.plan["init"] = {"out": "not json"}
        self.dist.write_launcher()
        self.dist.commit()
        line = first_line(self.assert_fails(self.dist.smoke(), "init"))
        self.assertRegex(line, r"(?i)json")

    def test_DIST_SMOKE_AC02_init_not_ok_or_skills_conflict_fails(self) -> None:
        for out, name in (
            ({"ok": False, "warnings": []}, "init"),
            ({"ok": True, "warnings": [{"code": "skills_conflict"}]}, "skills_conflict"),
        ):
            with self.subTest(name=name):
                self.dist.plan["init"] = {"out": json.dumps(out)}
                self.dist.write_launcher()
                self.dist.commit()
                self.assert_fails(self.dist.smoke(), name)

    def test_DIST_SMOKE_AC02_validate_errors_fail(self) -> None:
        self.dist.plan["validate"] = {
            "out": json.dumps(
                {"ok": False, "issues": [{"severity": "error"}], "counts": {"errors": 1}}
            )
        }
        self.dist.write_launcher()
        self.dist.commit()
        self.assert_fails(self.dist.smoke(), "validate")

    def test_DIST_SMOKE_AC02_wrong_version_names_version_or_file(self) -> None:
        self.assert_fails(self.dist.smoke(version="1.2.3"), "--version")
        self.dist.plan["--version"] = {"out": f"specone {VERSION}\n"}
        self.dist.write("plugin/cli/src/specone/__init__.py", '__version__ = "0.0.1"\n')
        self.dist.commit()
        self.assert_fails(self.dist.smoke(), "__init__.py")

    def test_DIST_SMOKE_AC02_bad_manifests_name_the_file(self) -> None:
        self.dist.write("plugin/.claude-plugin/plugin.json", json.dumps({"version": "0.0.1"}))
        self.dist.commit()
        self.assert_fails(self.dist.smoke(), "plugin.json")
        self.dist.write("plugin/.claude-plugin/plugin.json", json.dumps({"version": VERSION}))
        self.dist.write(".claude-plugin/marketplace.json", "{not json")
        self.dist.commit()
        self.assert_fails(self.dist.smoke(), "marketplace.json")

    def test_DIST_SMOKE_AC02_missing_launcher_fails(self) -> None:
        (self.dist.repo / "specone").unlink()
        self.dist.commit()
        line = first_line(self.assert_fails(self.dist.smoke(), "specone"))
        self.assertRegex(line, r"(?i)missing|not found")

    @unittest.skipIf(os.name == "nt", "Windows has no executable bit (DIST-SMOKE constraints)")
    def test_DIST_SMOKE_AC02_non_executable_launcher_fails(self) -> None:
        (self.dist.repo / "specone").chmod(0o644)
        self.dist.commit()
        line = first_line(self.assert_fails(self.dist.smoke(), "specone"))
        self.assertRegex(line, r"(?i)executable")

    def test_DIST_SMOKE_AC02_timeout_is_killed_and_reported(self) -> None:
        self.dist.plan["--version"] = {"out": f"specone {VERSION}\n", "sleep": 30}
        self.dist.write_launcher()
        self.dist.commit()
        # The limit is fixed (60 s); the test shortens it in-process to keep the case fast.
        module = smoke_module()
        module.TIMEOUT = 1
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(err):
            code = module.main(["--repo", str(self.dist.repo), "--version", VERSION])
        self.assert_fails((code, err.getvalue()), "--version", "timed out after 1s")

    def test_DIST_SMOKE_AC02_missing_template_in_real_copy_fails_init(self) -> None:
        source = copy_specone(self.tmp / "real")
        (source / "plugin/cli/src/specone/templates/AGENTS.md").unlink()
        git(source, "init", "-q")
        commit_all(source, "dist build")
        git(source, "branch", "-f", "dist", "HEAD")
        code, out = run_smoke(self.tmp, "--repo", str(source), "--version", __version__)
        self.assertEqual(code, 1, out)
        self.assertIn("init", first_line(out))

    def test_DIST_SMOKE_AC02_setup_errors_exit_2_with_one_line(self) -> None:
        plain = self.tmp / "plain"
        plain.mkdir()
        no_git_path = str(python_dir(self.tmp))
        no_dist = self.tmp / "no-dist"
        no_dist.mkdir()
        git(no_dist, "init", "-q")
        (no_dist / "a.txt").write_text("a\n", encoding="utf-8")
        commit_all(no_dist, "no dist branch")
        cases = {
            "missing ref": (["--repo", str(no_dist), "--version", VERSION], None, "dist"),
            "not a repo": (
                ["--repo", str(plain), "--version", VERSION],
                None,
                "not a git repository",
            ),
            "git not found": (
                ["--repo", str(self.dist.repo), "--version", VERSION],
                no_git_path,
                "git",
            ),
            "no version": (["--repo", str(self.dist.repo)], None, "--version"),
            "bad version": (["--repo", str(self.dist.repo), "--version", "1.2"], None, "1.2"),
        }
        for label, (args, path, needle) in cases.items():
            with self.subTest(case=label):
                code, out = run_smoke(self.tmp, *args, env=script_env(self.tmp, path=path))
                self.assertEqual(code, 2, out)
                self.assertEqual(len(out.strip().splitlines()), 1, out)
                self.assertIn(needle, out)
        self.assertEqual(self.dist.calls(), [], "a setup error runs no command")


class ReleaseWorkflowSmokeAC03Test(unittest.TestCase):
    """DIST-SMOKE-AC03: the publish job smoke-tests before it pushes or releases."""

    def test_DIST_SMOKE_AC03_smoke_step_runs_between_build_and_publish(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        publish = text.split("\n  publish:\n", 1)[1]
        steps = re.split(r"(?m)^      - ", publish)
        by_name = {}
        for step in steps:
            name = re.match(r"name: (.+)", step)
            if name:
                by_name[name.group(1).strip()] = step
        smoke = by_name.get("Smoke-test the built package")
        self.assertIsNotNone(smoke, "no smoke step in the publish job")
        assert smoke is not None
        run = re.search(r"(?m)^\s*run: (.+)$", smoke)
        assert run is not None, "the smoke step has no run line"
        self.assertEqual(run.group(1).strip(), 'python scripts/dist_smoke.py --version "${TAG#v}"')
        self.assertNotRegex(smoke, r"(?m)^\s*(if|continue-on-error):")
        order = [
            publish.index("name: " + name)
            for name in (
                "make dist",
                "Smoke-test the built package",
                "Push the dist branch",
                "Create the GitHub Release",
            )
        ]
        self.assertEqual(order, sorted(order))
        self.assertNotRegex(publish, r"(?m)^    (if|continue-on-error):")


if __name__ == "__main__":
    unittest.main()
