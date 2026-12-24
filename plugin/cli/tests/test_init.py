"""Tests for `specone init` (spec: CLI-INIT, AC01 to AC06).

Every test name carries the AC it covers. `specone.init` is loaded inside the
tests (through `init_module`), so a missing module fails only the tests that
need it. Fixtures from `evals/mass/fixtures/` are copied (without
`expected.json`) into a temporary folder named after the fixture, and never
modified. Launcher tests copy `plugin/cli/src` and `plugin/cli/bin` into
temporary folders and run them with `sys.executable` (no network, no install).
"""

from __future__ import annotations

import contextlib
import datetime
import importlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from specone import __version__
from tests.git_support import commit_all, copy_specone, git, path_env
from tests.git_support import run as run_cmd
from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, copy_fixture, run_cli

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
TEMPLATES = CLI_DIR / "src" / "specone" / "templates"
CONFIG = ".specone/config.toml"
LAUNCHER = ".specone/bin/specone"
COMMON = ".specone/knowledge/common"
COMMON_FILES = (
    "README.md",
    "conventions.md",
    "security.md",
    "dependency-policy.md",
    "review-checklist.md",
    "lessons.md",
    "patterns.md",  # CLI-KNOWLEDGE-AC04 (owner plan C5)
)
KNOWLEDGE_FILES = (
    "product.md",
    "workflow.md",
    "stack.md",
    "architecture.md",
    "domain.md",
    "integrations.md",
    "lessons.md",
)
FOLDERS = (".specone/state/", ".specone/reports/", "specs/features/")
MARKER = "NOT-A-REAL-SECRET"
SOURCE_RE = re.compile(r"<!-- source: [^,]+, updated: (\d{4}-\d{2}-\d{2}) -->")
# No autonomy, [dependencies] or [agents] max_failed_attempts (INIT-UNREAD-SETTINGS-AC01).
DEFAULTS: dict[str, Any] = {
    "specs_dir": "specs/features",
    "quick": {
        "max_acs": 2,
        "max_apps": 1,
        "max_files": 3,
        "allow_new_dependencies": False,
    },
    "reviewers": {"spec": "self", "code": "self"},
    "size": {"max_acs": 7, "max_estimated_files": 15, "max_apps": 1},
    "knowledge": {
        "mode": "common",
        "common_path": ".specone/knowledge/common",
        "file_token_budget": 1500,
    },
    "agents": {"max_context_tokens": 40000, "max_tool_calls": 60},
    "models": {"default": "inherit", "light": "sonnet"},
}


def init_module() -> Any:
    """Imports `specone.init` at test time.

    Returns:
        The `specone.init` module (typed `Any` so the tests type-check before it exists).
    """
    return importlib.import_module("specone.init")


@contextlib.contextmanager
def temp_dir() -> Iterator[Path]:
    """Creates a temporary folder.

    Yields:
        The resolved path of a new, empty temporary folder.
    """
    with tempfile.TemporaryDirectory() as name:
        yield Path(name).resolve()


def write_files(root: Path, files: Mapping[str, str | bytes]) -> Path:
    """Writes files below a folder (no `.specone/config.toml` is added).

    Args:
        root: The project folder; created when missing.
        files: POSIX paths relative to `root` mapped to their content.

    Returns:
        `root`.
    """
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return root


def snapshot(root: Path) -> dict[str, bytes | None]:
    """Records every file and folder below a folder.

    Args:
        root: The folder to record.

    Returns:
        POSIX paths relative to `root` mapped to file bytes (None for folders).
    """
    found: dict[str, bytes | None] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        found[rel] = None if path.is_dir() else path.read_bytes()
    return found


def copy_cli(dest: Path) -> Path:
    """Copies the specone CLI (`bin/` and `src/`) into a folder.

    Args:
        dest: The folder that receives `bin/specone` and `src/specone/`.

    Returns:
        The path of the copied `bin/specone`.
    """
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(CLI_DIR / "bin", dest / "bin")
    shutil.copytree(
        CLI_DIR / "src", dest / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    return dest / "bin" / "specone"


def clean_env(**extra: str) -> dict[str, str]:
    """Builds a subprocess environment without specone or plugin variables.

    Args:
        **extra: Variables to set.

    Returns:
        A copy of `os.environ` without SPECONE_CLI, CLAUDE_PLUGIN_ROOT,
        CLAUDE_CONFIG_DIR, CLAUDE_CODE_PLUGIN_CACHE_DIR and PYTHONPATH, plus
        `extra`.
    """
    env = {
        key: value
        for key, value in os.environ.items()
        if key
        not in {
            "SPECONE_CLI",
            "CLAUDE_PLUGIN_ROOT",
            "CLAUDE_CONFIG_DIR",
            "CLAUDE_CODE_PLUGIN_CACHE_DIR",
            "PYTHONPATH",
        }
    }
    env.update(extra)
    return env


def run_script(script: Path, args: list[str], env: dict[str, str], cwd: Path) -> tuple[int, str]:
    """Runs a Python script in a subprocess.

    Args:
        script: The script to run with `sys.executable`.
        args: Arguments after the script.
        env: The environment.
        cwd: The working folder.

    Returns:
        The exit code and stdout + stderr.
    """
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        timeout=60,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def today_dates() -> set[str]:
    """Returns today's date (and the next day's, in case a test runs over midnight).

    Returns:
        A set of `YYYY-MM-DD` strings.
    """
    now = datetime.date.today()
    return {now.isoformat(), (now + datetime.timedelta(days=1)).isoformat()}


def payload_kind(payload: dict[str, Any], name: str) -> str:
    """Returns the detected kind of one app in a `specone.init/1` payload."""
    return next(str(app["kind"]) for app in payload["apps"] if app["name"] == name)


class InitTestCase(unittest.TestCase):
    """Helpers shared by the CLI-INIT tests."""

    def init(self, root: Path, *extra: str) -> tuple[int, dict[str, Any]]:
        """Runs `specone --root <root> init --json` and checks the schema on exit 0.

        Args:
            root: The project root.
            *extra: Extra arguments after `init`.

        Returns:
            The exit code and the decoded payload.
        """
        code, out, _err = run_cli(["--root", str(root), "init", "--json", *extra])
        try:
            payload: dict[str, Any] = json.loads(out)
        except json.JSONDecodeError:
            self.fail(f"stdout is not one JSON document (exit {code}): {out!r}")
        if code == 0:
            errors = check(payload, load_schema("init-1"))
            self.assertEqual(errors, [], f"payload does not match init-1: {payload}")
        return code, payload

    def init_ok(self, root: Path, *extra: str) -> dict[str, Any]:
        """Runs init and asserts exit 0.

        Args:
            root: The project root.
            *extra: Extra arguments after `init`.

        Returns:
            The decoded payload.
        """
        code, payload = self.init(root, *extra)
        self.assertEqual(code, 0, payload)
        return payload

    def config(self, root: Path) -> dict[str, Any]:
        """Parses the written config with tomllib.

        Args:
            root: The project root.

        Returns:
            The decoded config.
        """
        return tomllib.loads((root / CONFIG).read_text(encoding="utf-8"))

    def app_names(self, payload: dict[str, Any]) -> dict[str, str]:
        """Maps app names to paths.

        Args:
            payload: A `specone.init/1` payload.

        Returns:
            App name to path.
        """
        return {app["name"]: app["path"] for app in payload["apps"]}

    def warning_keys(self, payload: dict[str, Any]) -> list[tuple[str, str | None]]:
        """Lists warnings as (code, app).

        Args:
            payload: A `specone.init/1` payload.

        Returns:
            One tuple per warning, in output order.
        """
        return [(w["code"], w["app"]) for w in payload["warnings"]]


class AppDetectionTests(InitTestCase):
    """CLI-INIT-AC01: detect apps."""

    def test_CLI_INIT_AC01_detects_apps_up_to_depth_2(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            write_files(root, {"a/b/c/pyproject.toml": '[project]\nname = "deep"\n'})
            payload = self.init_ok(root)
            self.assertEqual(
                self.app_names(payload),
                {"api": "apps/api", "web": "apps/web", "docs-site": "docs-site"},
            )
            apps = self.config(root)["apps"]
            self.assertEqual(
                [(a["name"], a["path"]) for a in apps],
                [(a["name"], a["path"]) for a in payload["apps"]],
            )

    def test_CLI_INIT_AC01_root_app_named_after_project_folder(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            payload = self.init_ok(root)
            self.assertEqual(self.app_names(payload), {"python-flask": "."})
            self.assertTrue((root / ".specone/knowledge/apps/python-flask/stack.md").is_file())

    def test_CLI_INIT_AC01_every_marker_makes_an_app(self) -> None:
        # Markers: pyproject.toml, setup.py, requirements*.txt, package.json, and
        # Pipfile (spec Clarification 2026-12-01).
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "one/pyproject.toml": '[project]\nname = "one"\n',
                    "two/setup.py": "from setuptools import setup\nsetup()\n",
                    "three/requirements-dev.txt": "pytest==9.0.1\n",
                    "four/package.json": '{"name": "four"}\n',
                    "five/Pipfile": '[packages]\nrequests = "*"\n',
                },
            )
            payload = self.init_ok(root)
            self.assertEqual(
                self.app_names(payload),
                {"one": "one", "two": "two", "three": "three", "four": "four", "five": "five"},
            )

    def test_CLI_INIT_AC01_pipfile_fixture_is_an_app(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("python-pipfile", tmp)
            payload = self.init_ok(root)
            self.assertEqual(self.app_names(payload), {"python-pipfile": "."})
            self.assertNotIn(("no_apps", None), self.warning_keys(payload))

    def test_CLI_INIT_AC01_skips_hidden_vendor_and_submodules(self) -> None:
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "api/pyproject.toml": '[project]\nname = "api"\n',
                    ".hidden/pyproject.toml": '[project]\nname = "hidden"\n',
                    "node_modules/lib/package.json": '{"name": "lib"}\n',
                    ".venv/pkg/setup.py": "",
                    ".gitmodules": '[submodule "vendor"]\n\tpath = vendor/lib\n\turl = x\n',
                    "vendor/lib/package.json": '{"name": "vendored"}\n',
                    "sub/.git": "gitdir: ../.git/modules/sub\n",
                    "sub/package.json": '{"name": "sub"}\n',
                },
            )
            payload = self.init_ok(root)
            self.assertEqual(self.app_names(payload), {"api": "api"})

    def test_CLI_INIT_AC01_node_app_named_from_package_json(self) -> None:
        # CLI-INIT-AC01: package.json `name` as a slug (scope dropped,
        # lowercase, other runs -> `-`); an empty name falls back to the folder.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "web/package.json": '{"name": "@acme/Shop_Web.UI"}\n',
                    "empty/package.json": '{"name": "@x/"}\n',
                    "plain/package.json": "{}\n",
                },
            )
            payload = self.init_ok(root)
            self.assertEqual(
                self.app_names(payload),
                {"shop-web-ui": "web", "empty": "empty", "plain": "plain"},
            )

    def test_CLI_INIT_AC01_stdlib_package_with_tests_is_python_app(self) -> None:
        # CLI-INIT-AC01: no manifest, a package with __init__.py and tests/test_*.py.
        with temp_dir() as tmp:
            root = copy_fixture("python-stdlib", tmp)
            payload = self.init_ok(root)
            self.assertEqual(self.app_names(payload), {"python-stdlib": "."})
            app = payload["apps"][0]
            self.assertEqual(app["language"], "python")
            self.assertTrue(app["commands"]["test"].endswith(" -m unittest"), app)
            self.assertNotIn(("no_apps", None), self.warning_keys(payload))
        with temp_dir() as tmp:
            # A package without tests/test_*.py is not an app.
            root = write_files(tmp / "proj", {"pkg/__init__.py": "", "tests/helper.py": ""})
            self.assertIn(("no_apps", None), self.warning_keys(self.init_ok(root)))

    def test_CLI_INIT_AC01_app_flag_replaces_detection(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root, "--app", "svc=apps/api", "--app", "site=docs-site")
            self.assertEqual(self.app_names(payload), {"svc": "apps/api", "site": "docs-site"})
            names = [a["name"] for a in self.config(root)["apps"]]
            self.assertCountEqual(names, ["svc", "site"])
            self.assertFalse((root / ".specone/knowledge/apps/web").exists())
            self.assertTrue((root / ".specone/knowledge/apps/svc/stack.md").is_file())

    def test_CLI_INIT_AC01_app_flag_missing_path_exit_2(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            code, payload = self.init(root, "--app", "svc=apps/missing")
            self.assertEqual(code, 2, payload)
            self.assertFalse(payload["ok"])
            self.assertFalse((root / ".specone").exists())

    def test_CLI_INIT_AC01_app_flag_bad_values_exit_2(self) -> None:
        # Edge cases from the design: bad form, bad name, duplicate name, outside root.
        cases = (
            ["--app", "no-equals-sign"],
            ["--app", "bad name=apps/api"],
            ["--app", "svc=apps/api", "--app", "svc=apps/web"],
            ["--app", "out=.."],
        )
        for args in cases:
            with self.subTest(args=args), temp_dir() as tmp:
                root = copy_fixture("monorepo", tmp)
                code, payload = self.init(root, *args)
                self.assertEqual(code, 2, payload)
                self.assertFalse((root / ".specone").exists())

    def test_CLI_INIT_AC01_parse_app_args(self) -> None:
        init = init_module()
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.assertIsNone(init.parse_app_args([], root))
            refs = init.parse_app_args(["svc=apps/api", "top=."], root)
            self.assertEqual([(r.name, r.path) for r in refs], [("svc", "apps/api"), ("top", ".")])
            from specone.command import UsageError

            with self.assertRaises(UsageError):
                init.parse_app_args(["svc=apps/nowhere"], root)

    def test_CLI_INIT_AC01_no_apps_warns_and_writes_config(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("empty", tmp)
            payload = self.init_ok(root)
            self.assertEqual(payload["apps"], [])
            self.assertIn(("no_apps", None), self.warning_keys(payload))
            config = self.config(root)
            self.assertNotIn("apps", config)
            self.assertEqual(config["quick"], DEFAULTS["quick"])

    def test_CLI_INIT_AC01_speckit_found_names_specone_adopt(self) -> None:
        # P14-24 (CLI-INIT Constraints): a `.specify/` folder gets a hint to adopt.
        with temp_dir() as tmp:
            root = copy_fixture("empty", tmp)
            (root / ".specify" / "memory").mkdir(parents=True)
            payload = self.init_ok(root, "--dry-run")
            self.assertEqual(check(payload, load_schema("init-1")), [])
            found = [w for w in payload["warnings"] if w["code"] == "speckit_found"]
            self.assertEqual(len(found), 1)
            self.assertIsNone(found[0]["app"])
            self.assertIn("specone adopt", found[0]["message"])
            code, out, _ = run_cli(["--root", str(root), "init", "--dry-run"])
            self.assertEqual(code, 0)
            self.assertIn("warning: speckit_found:", out)
            # The adopt step comes first in the next list (UC3 entry).
            code, out, _ = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0)
            steps = out[out.index("next:") :].splitlines()
            self.assertIn(".specone/bin/specone adopt", steps[1])
            self.assertTrue(steps[1].startswith("  1. "), steps)
            self.assertTrue(steps[-1].startswith("  5. "), steps)
        for kind in ("file", "link"):
            with temp_dir() as tmp, self.subTest(kind):
                root = copy_fixture("empty", tmp)
                if kind == "file":
                    (root / ".specify").write_text("x\n", encoding="utf-8")
                else:
                    (tmp / "elsewhere").mkdir()
                    os.symlink(tmp / "elsewhere", root / ".specify")
                payload = self.init_ok(root, "--dry-run")
                self.assertNotIn("speckit_found", [w["code"] for w in payload["warnings"]])

    def test_CLI_INIT_AC01_broken_manifest_still_an_app(self) -> None:
        # Spec Clarification: an unparsable manifest still makes an app (kind other).
        with temp_dir() as tmp:
            root = copy_fixture("broken-manifests", tmp)
            payload = self.init_ok(root)
            self.assertEqual(self.app_names(payload), {"api": "api", "web": "web"})
            self.assertIn(("manifest_invalid", "web"), self.warning_keys(payload))
            web = next(a for a in payload["apps"] if a["name"] == "web")
            self.assertEqual((web["language"], web["kind"]), ("node", "other"))


class ConfigAndFilesTests(InitTestCase):
    """CLI-INIT-AC02: write config, knowledge files and AGENTS.md."""

    def test_CLI_INIT_AC02_config_defaults_and_apps(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root)
            config = self.config(root)
            for key, value in DEFAULTS.items():
                self.assertEqual(config.get(key), value, key)
            apps = {a["name"]: a for a in config["apps"]}
            self.assertEqual(
                apps["api"],
                {"name": "api", "path": "apps/api", "kind": "backend-api", "test": "pytest"},
            )
            self.assertEqual(
                apps["web"],
                {"name": "web", "path": "apps/web", "kind": "frontend-web", "test": "npm test"},
            )
            self.assertEqual(
                apps["docs-site"], {"name": "docs-site", "path": "docs-site", "kind": "docs"}
            )

    def test_CLI_INIT_AC02_config_has_lint_and_typecheck_when_detected(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("node-pnpm", tmp)
            self.init_ok(root)
            (app,) = self.config(root)["apps"]
            self.assertEqual(
                {k: app[k] for k in ("test", "lint", "typecheck")},
                {
                    "test": "pnpm run test",
                    "lint": "pnpm run lint",
                    "typecheck": "pnpm run typecheck",
                },
            )

    def test_CLI_INIT_AC02_render_config_parses(self) -> None:
        init = init_module()
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            text = init.render_config(detect(root).apps)
            config = tomllib.loads(text)
            self.assertEqual(config["quick"], DEFAULTS["quick"])
            self.assertEqual(len(config["apps"]), 3)
            self.assertNotIn("apps", tomllib.loads(init.render_config(())))

    def test_CLI_INIT_AC02_no_test_command_warning(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            keys = self.warning_keys(payload)
            self.assertEqual(keys.count(("no_test_command", "docs-site")), 1)
            self.assertNotIn(("no_test_command", "api"), keys)
            self.assertNotIn(("no_test_command", "web"), keys)

    def test_CLI_INIT_AC02_configured_test_command_wins(self) -> None:
        # CLI-INIT-AC02: an app whose [[apps]] entry has `test` has a test command,
        # so no `no_test_command`, and init shows the configured command.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root)
            path = root / ".specone" / "config.toml"
            text = path.read_text(encoding="utf-8")
            self.assertIn('name = "docs-site"\n', text)
            text = text.replace('name = "docs-site"\n', 'name = "docs-site"\ntest = "make docs"\n')
            path.write_text(text, encoding="utf-8")
            payload = self.init_ok(root)
            self.assertNotIn(("no_test_command", "docs-site"), self.warning_keys(payload))
            docs = next(a for a in payload["apps"] if a["name"] == "docs-site")
            self.assertEqual(docs["commands"]["test"], "make docs")
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertIn("test: make docs", out)

    def test_CLI_INIT_AC02_runtime_missing_hint_names_the_app_language_file(self) -> None:
        # CLI-INIT-AC02 (warnings from CLI-STACK-AC01): the hint names only the
        # version file of the app's own language.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root, "--dry-run")
            missing = [w for w in payload["warnings"] if w["code"] == "runtime_missing"]
            self.assertTrue(missing, payload)
            code, out, _err = run_cli(["--root", str(root), "init", "--dry-run"])
            self.assertEqual(code, 0, out)
            lines = [line for line in out.splitlines() if "runtime_missing" in line]
            self.assertEqual(len(lines), len(missing), out)
            for line in lines:
                python = "no python version" in line
                self.assertEqual(".python-version" in line, python, line)
                self.assertEqual(".nvmrc" in line, not python, line)

    def test_CLI_INIT_AC02_knowledge_files_folders_agents(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            created = payload["created"]
            for app in ("api", "web", "docs-site"):
                for name in KNOWLEDGE_FILES:
                    rel = f".specone/knowledge/apps/{app}/{name}"
                    with self.subTest(file=rel):
                        self.assertIn(rel, created)
                        text = (root / rel).read_text(encoding="utf-8")
                        match = SOURCE_RE.search(text)
                        self.assertIsNotNone(match, f"{rel} has no source/date comment")
                        assert match is not None
                        self.assertIn(match.group(1), today_dates())
                        self.assertNotIn("{{", text)
                        if name != "stack.md":
                            self.assertIn("<!-- source: specone init, updated: ", text)
            stack_md = (root / ".specone/knowledge/apps/api/stack.md").read_text(encoding="utf-8")
            self.assertIn("pytest", stack_md)
            self.assertTrue(stack_md.rstrip().endswith("status: unconfirmed"))
            for folder in FOLDERS:
                with self.subTest(folder=folder):
                    self.assertTrue((root / folder).is_dir())
                    self.assertIn(folder, created)
            self.assertIn(CONFIG, created)
            self.assertIn("AGENTS.md", created)
            agents = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(agents, (TEMPLATES / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertEqual(payload["skipped"], [])
            self.assertEqual(payload["updated"], [])
            self.assertFalse(payload["dry_run"])

    def test_CLI_INIT_AC02_agents_md_change_goes_through_spec(self) -> None:
        # CLI-INIT-AC02 (recheck round 3): AGENTS.md sends a change of approved
        # behavior to `specone-spec <id>` (it reopens the spec) and names the
        # user skills; no proposal folder that nothing reads.
        text = " ".join((TEMPLATES / "AGENTS.md").read_text(encoding="utf-8").split())
        self.assertIn("run the skill `specone-spec <id>`: it reopens the spec", text)
        self.assertNotIn("changes/proposals", text)
        for name in ("specone-help", "specone-status", "specone-security", "specone-init"):
            self.assertIn(f"`{name}`", text)

    def test_CLI_INIT_AC02_plan_order(self) -> None:
        init = init_module()
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            plan = init.plan_init(
                root, detect(root), "2001-02-03", cli_bin=tmp / "none" / "specone", env={}
            )
            paths = [f.path for f in plan.files]
            knowledge = [f".specone/knowledge/apps/python-flask/{n}" for n in KNOWLEDGE_FILES]
            # CLI-STACK-AC04 (step-1-4 item 23): the dependency list next to stack.md.
            knowledge.append(".specone/knowledge/apps/python-flask/stack-deps.md")
            common = [f"{COMMON}/{n}" for n in COMMON_FILES]
            self.assertEqual(
                paths,
                [
                    CONFIG,
                    *knowledge,
                    *common,
                    *FOLDERS,
                    "AGENTS.md",
                    ".specone/.gitignore",
                    LAUNCHER,
                    f"{LAUNCHER}.cmd",
                ],
            )
            self.assertTrue(all(f.action == "create" for f in plan.files))
            product = next(f for f in plan.files if f.path.endswith("/product.md"))
            self.assertIn("<!-- source: specone init, updated: 2001-02-03 -->", product.content)
            self.assertFalse((root / ".specone").exists(), "plan_init must not write")
            init.apply_plan(root, plan)
            self.assertTrue((root / CONFIG).is_file())
            self.assertTrue((root / LAUNCHER).is_file())

    def test_CLI_INIT_AC02_secret_files_never_leak(self) -> None:
        # Constraint: the secret denylist reaches init through CLI-STACK.
        with temp_dir() as tmp:
            root = copy_fixture("secret-values", tmp)
            code, out, _err = run_cli(["--root", str(root), "init", "--json"])
            self.assertEqual(code, 0, out)
            self.assertNotIn(MARKER, out)
            written = [root / "AGENTS.md", *(root / ".specone").rglob("*")]
            for path in written:
                if path.is_file():
                    self.assertNotIn(MARKER, path.read_text(encoding="utf-8"), str(path))


class NeverOverwriteTests(InitTestCase):
    """CLI-INIT-AC03: never overwrite."""

    def test_CLI_INIT_AC03_existing_files_unchanged_and_skipped(self) -> None:
        existing = {
            # A merged section (INIT-AGENTS-AC03 appends only when it is missing).
            "AGENTS.md": "# Our own agent notes\n\n<!-- specone -->\nWe use specone.\n",
            ".specone/knowledge/apps/api/stack.md": "hand-written stack\n",
            ".specone/knowledge/apps/api/product.md": "our product\n",
            CONFIG: 'autonomy = "careful"\n',
        }
        with temp_dir() as tmp:
            root = write_files(copy_fixture("monorepo", tmp), existing)
            payload = self.init_ok(root)
            for rel, content in existing.items():
                with self.subTest(file=rel):
                    self.assertEqual((root / rel).read_text(encoding="utf-8"), content)
                    self.assertIn(rel, payload["skipped"])
                    self.assertNotIn(rel, payload["created"])
            self.assertIn(".specone/knowledge/apps/api/lessons.md", payload["created"])
            self.assertEqual(payload["updated"], [])

    def test_CLI_INIT_AC03_second_run_creates_nothing(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            first = self.init_ok(root)
            before = snapshot(root)
            second = self.init_ok(root)
            self.assertEqual(snapshot(root), before)
            self.assertEqual(second["created"], [])
            self.assertEqual(second["updated"], [])
            first_files = [p for p in first["created"] if not p.endswith("/")]
            self.assertCountEqual(second["skipped"], first_files)

    def test_CLI_INIT_AC03_clone_with_other_folder_name_creates_nothing(self) -> None:
        # A teammate's clone sits in a folder with another name; the app
        # names come from the committed config, not the folder name.
        with temp_dir() as tmp:
            root = write_files(tmp / "kb", {"pyproject.toml": '[project]\nname = "kb"\n'})
            self.init_ok(root)
            clone = tmp / "kb-clone"
            shutil.copytree(root, clone)
            before = snapshot(clone)
            second = self.init_ok(clone)
            self.assertEqual(snapshot(clone), before)
            self.assertEqual(second["created"], [])
            self.assertFalse((clone / ".specone/knowledge/apps/kb-clone").exists())

    def test_CLI_INIT_AC03_app_flag_appends_app_to_existing_config(self) -> None:
        # CLI-INIT-AC03: `--app` on an existing config appends the missing
        # `[[apps]]` block; every existing byte stays as it was.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root, "--app", "api=apps/api")
            before = (root / CONFIG).read_bytes()
            payload = self.init_ok(root, "--app", "web=apps/web")
            after = (root / CONFIG).read_bytes()
            self.assertTrue(after.startswith(before), after)
            self.assertIn(CONFIG, payload["updated"])
            apps = self.config(root)["apps"]
            self.assertEqual([a["name"] for a in apps], ["api", "web"])
            web = apps[1]
            self.assertEqual((web["path"], web["kind"]), ("apps/web", payload_kind(payload, "web")))
            for name in KNOWLEDGE_FILES:
                with self.subTest(file=name):
                    rel = f".specone/knowledge/apps/web/{name}"
                    self.assertIn(rel, payload["created"])
                    self.assertTrue((root / rel).is_file())

    def test_CLI_INIT_AC03_app_flag_present_app_unchanged(self) -> None:
        # CLI-INIT-AC03: an app already in `[[apps]]` is left as it is, no error.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root, "--app", "api=apps/api")
            before = snapshot(root)
            payload = self.init_ok(root, "--app", "api=apps/web")
            self.assertEqual(snapshot(root), before)
            self.assertEqual(payload["updated"], [])
            self.assertEqual(self.app_names(payload), {"api": "apps/api"})

    def test_CLI_INIT_AC03_app_flag_dry_run_writes_nothing(self) -> None:
        # CLI-INIT-AC03: with --dry-run the append is only listed.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root, "--app", "api=apps/api")
            before = snapshot(root)
            payload = self.init_ok(root, "--app", "web=apps/web", "--dry-run")
            self.assertEqual(snapshot(root), before)
            self.assertIn(CONFIG, payload["updated"])
            self.assertIn(".specone/knowledge/apps/web/stack.md", payload["created"])

    def test_CLI_INIT_AC03_agents_section_shown(self) -> None:
        init = init_module()
        template = (TEMPLATES / "AGENTS.md").read_text(encoding="utf-8")
        with temp_dir() as tmp:
            # INIT-AGENTS-AC03 (amends CLI-INIT-AC03): a dry run shows the section;
            # a real run appends it between comment markers.
            root = write_files(copy_fixture("monorepo", tmp), {"AGENTS.md": "# Ours\n"})
            payload = self.init_ok(root, "--dry-run")
            section = payload["agents_section"]
            self.assertEqual(section, init.agents_section(template))
            self.assertTrue(section.startswith("## specone\n\n"), section)
            self.assertTrue(section.endswith("\n") and not section.endswith("\n\n"))
            lines = section.splitlines()
            self.assertFalse([ln for ln in lines if ln.startswith("# ")])
            self.assertEqual([ln for ln in lines[1:] if ln.startswith("## ")], [])
            self.assertIn("### Rules", lines)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "# Ours\n")
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            text = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(text, f"# Ours\n\n<!-- specone -->\n{section}<!-- /specone -->\n")

    def test_CLI_INIT_AC03_no_agents_section_when_created(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            self.assertIsNone(payload["agents_section"])

    def test_CLI_INIT_AC03_no_agents_section_when_already_present(self) -> None:
        init = init_module()
        template = (TEMPLATES / "AGENTS.md").read_text(encoding="utf-8")
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root)  # writes AGENTS.md from the template
            second = self.init_ok(root)
            self.assertIsNone(second["agents_section"])
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertIn("AGENTS.md already has the specone section", out)
            self.assertNotIn("add this section", out)
            other = write_files(tmp / "other", {"package.json": "{}"})
            (other / "AGENTS.md").write_text("# Ours\n\n" + init.agents_section(template))
            self.assertIsNone(self.init_ok(other)["agents_section"])

    def test_CLI_INIT_AC03_lock_files_are_ignored(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            self.assertIn(".specone/.gitignore", payload["created"])
            self.assertIn("*.lock", (root / ".specone/.gitignore").read_text(encoding="utf-8"))

    def test_CLI_INIT_AC03_review_diff_ignored_and_rerun_adds_line(self) -> None:
        # CLI-INIT Constraints (E2E bug 5): `.specone/.gitignore` also ignores
        # the local `state/` folder (D0045); a re-run adds a missing line and keeps user lines.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root)
            ignore = root / ".specone/.gitignore"
            self.assertIn("state/", ignore.read_text(encoding="utf-8").splitlines())
            ignore.write_text("# mine\n*.lock\nscratch/\n", encoding="utf-8")
            payload = self.init_ok(root)
            self.assertIn(".specone/.gitignore", payload["updated"])
            lines = ignore.read_text(encoding="utf-8").splitlines()
            for line in ("# mine", "*.lock", "scratch/", "state/"):
                with self.subTest(line=line):
                    self.assertIn(line, lines)
            self.assertEqual(lines.count("*.lock"), 1)
            again = self.init_ok(root)
            self.assertNotIn(".specone/.gitignore", again["updated"])

    def test_CLI_INIT_AC03_handoff_ignored_and_proof_files_committed(self) -> None:
        # CLI-INIT-AC03 Constraints (owner-settled 2026-12-02, PROGRESS D.3):
        # `.specone/.gitignore` ignores `*.lock`, the local `state/` folder
        # (D0045: per-spec state.json and metrics.json live in the spec folder)
        # and `*.handoff.md`, but never knowledge or `review.sarif`.
        # FIX-DEPS-INIT-AC07 amends it: generated `reports/` are ignored too;
        # INIT-CONFLICT-HELP-AC02: so are skill backups (`backup/`).
        import fnmatch

        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            self.init_ok(root)
            lines = (root / ".specone/.gitignore").read_text(encoding="utf-8").splitlines()
            patterns = [ln for ln in lines if ln and not ln.startswith("#")]
            self.assertEqual(patterns, ["*.lock", "state/", "*.handoff.md", "reports/", "backup/"])
            ignored = (
                "state/X.lock",
                "state/X.review.diff",
                "state/X.handoff.md",
                "state/X.json",
                "reports/X.sarif",
                "backup/skills/T/.claude__skills/specone-x/SKILL.md",
            )
            kept = ("review.sarif", "knowledge/common/lessons.md")
            for rel in ignored + kept:
                with self.subTest(path=rel):
                    hit = any(
                        rel.startswith(pat)
                        if pat.endswith("/")
                        else fnmatch.fnmatch(rel.rsplit("/", 1)[-1], pat)
                        for pat in patterns
                    )
                    self.assertEqual(hit, rel in ignored)
            (root / ".specone/.gitignore").write_text("*.lock\nstate/\n", "utf-8")
            payload = self.init_ok(root)
            self.assertIn(".specone/.gitignore", payload["updated"])
            self.assertIn(
                "*.handoff.md", (root / ".specone/.gitignore").read_text("utf-8").splitlines()
            )

    def test_CLI_INIT_AC03_text_output_has_facts_and_next_steps(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertIn("apps:", out)
            self.assertIn("knowledge mode: common", out)
            self.assertIn("next:", out)
            self.assertIn("specone stack detect --write --confirmed", out)
            steps = out[out.index("next:") :]
            self.assertIn("  1. write the first spec:", steps)
            self.assertIn("  2. check the detected stack:", steps)
            code, out, _err = run_cli(["--root", str(root), "init", "--dry-run"])
            self.assertIn("dry run: nothing is written", out)

    def test_CLI_INIT_AC03_next_steps_run_as_printed(self) -> None:
        # CLI-INIT-AC03: the next steps use the launcher init wrote (bare `specone` is
        # not on PATH), the git add line names only paths that exist, and the
        # skill hint follows the tools chosen with --tools.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            steps = out[out.index("next:") :]
            self.assertIn("  1. write the first spec:", steps)
            self.assertIn("  2. check the detected stack:", steps)
            self.assertIn(".specone/bin/specone stack detect --write --confirmed", steps)
            self.assertIn('.specone/bin/specone new <ID> --title "<title>"', steps)
            self.assertNotIn(" specone new", steps.replace(".specone/bin/specone new", ""))
            # The launcher is absolute here (specone is outside the project), and the
            # warning says to keep it out of git, so the git add line excludes it.
            self.assertIn("launcher_absolute", out)
            exclude = "':(exclude).specone/bin/specone' ':(exclude).specone/bin/specone.cmd'"
            self.assertIn(f"git add .specone {exclude} AGENTS.md .gitattributes\n", steps + "\n")
            self.assertIn("/specone:init with the Claude Code plugin", steps)
            code, out, _err = run_cli(["--root", str(root), "init", "--tools", "codex,cursor"])
            self.assertEqual(code, 0, out)
            steps = out[out.index("next:") :]
            self.assertIn(f"git add .specone {exclude} AGENTS.md .agents/skills/specone-*", steps)
            self.assertNotIn(".claude", steps)
            # COMMAND-CONSISTENCY-AC02: one skill form per tool (`$specone-<name>` in Codex).
            self.assertIn("$specone-init in Codex; the skill specone-init in cursor", steps)
            self.assertIn("the skill specone-spec", steps)
            self.assertNotIn("/specone:", steps)
            (root / ".gitmodules").write_text("", encoding="utf-8")
            code, out, _err = run_cli(["--root", str(root), "init", "--tools", "claude"])
            steps = out[out.index("next:") :]
            # INIT-NUDGE-AC01: init created CLAUDE.md here, so the git add line names it too.
            add_line = next(line for line in steps.splitlines() if "commit: git add " in line)
            added = add_line.split("commit: git add ", 1)[1]
            self.assertIn("CLAUDE.md", added.split())
            self.assertEqual(
                added.replace(" CLAUDE.md", ""),
                f".specone {exclude} AGENTS.md .claude/skills/specone-* .gitmodules",
            )
            self.assertNotIn(" .claude ", steps)
            self.assertIn("/specone-init in Claude Code", steps)

    def test_CLI_INIT_AC03_next_step_one_follows_existing_specs(self) -> None:
        # CLI-INIT-AC03: with specs already there, step 1 points at `next`, not
        # at writing the first spec.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            spec = root / "specs" / "features" / "demo" / "spec.md"
            spec.parent.mkdir(parents=True)
            spec.write_text("# demo\n", encoding="utf-8")
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            steps = out[out.index("next:") :]
            self.assertIn("  1. .specone/bin/specone next shows the next step;", steps)
            self.assertNotIn("write the first spec", steps)

    def test_CLI_INIT_AC03_next_steps_name_each_stack_md(self) -> None:
        # CLI-INIT-AC03: with several apps the review step names the real files,
        # not a `<app>` placeholder.
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            steps = out[out.index("next:") :]
            self.assertNotIn("<app>", steps)
            self.assertGreater(len(payload["apps"]), 1)
            for app in payload["apps"]:
                self.assertIn(f".specone/knowledge/apps/{app['name']}/stack.md", steps)

    def test_CLI_INIT_AC03_agents_template_names_launcher_and_skills(self) -> None:
        # CLI-INIT-AC03: AGENTS.md says what bare `specone` means and where the
        # specone-<name> skills are, instead of a path inside specone's own repo.
        text = (CLI_DIR / "src" / "specone" / "templates" / "AGENTS.md").read_text("utf-8")
        flat = " ".join(text.split())
        self.assertIn("`specone` below means the project launcher `.specone/bin/specone`", flat)
        self.assertIn("On Windows, use `.specone/bin/specone.cmd`", flat)
        self.assertIn("it tries `py -3` and then `python`", flat)
        self.assertIn("`specone-<name>` in `.agents/skills/` or `.claude/skills/`", flat)
        self.assertNotIn("plugin/skills/<name>", flat)

    def test_CLI_INIT_AC03_dry_run_writes_nothing(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            before = snapshot(root)
            dry = self.init_ok(root, "--dry-run")
            self.assertEqual(snapshot(root), before)
            self.assertTrue(dry["dry_run"])
            self.assertIn(CONFIG, dry["created"])
            self.assertIn(LAUNCHER, dry["created"])
            code, out, _err = run_cli(["--root", str(root), "init", "--dry-run"])
            self.assertEqual(code, 0, out)
            self.assertIn(f"would create {CONFIG}", out)
            self.assertEqual(snapshot(root), before)
            real = self.init_ok(root)
            self.assertEqual(real["created"], dry["created"])

    def test_CLI_INIT_AC03_text_output_lists_paths(self) -> None:
        with temp_dir() as tmp:
            root = write_files(copy_fixture("monorepo", tmp), {"AGENTS.md": "# Ours\n"})
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertIn(f"created {CONFIG}", out)
            self.assertIn("updated AGENTS.md", out)  # INIT-AGENTS-AC03


class SharedKnowledgeTests(InitTestCase):
    """CLI-INIT-AC04: common knowledge starter files ship inside specone (D0035)."""

    def test_CLI_INIT_AC04_packaged_starter_files(self) -> None:
        # CLI-INIT-AC04: the packaged copy is the one source (D0060, FINISH-TOUCHES-AC02).
        packaged = TEMPLATES / "knowledge" / "common"
        self.assertEqual(sorted(p.name for p in packaged.iterdir()), sorted(COMMON_FILES))

    def test_CLI_INIT_AC04_copies_missing_starter_files(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            self.assertNotIn("common_missing", [w["code"] for w in payload["warnings"]])
            for name in COMMON_FILES:
                rel = f"{COMMON}/{name}"
                with self.subTest(file=rel):
                    self.assertIn(rel, payload["created"])
                    self.assertEqual(
                        (root / rel).read_bytes(),
                        (TEMPLATES / "knowledge" / "common" / name).read_bytes(),
                    )
            self.assertEqual(
                sorted(p.name for p in (root / COMMON).iterdir()), sorted(COMMON_FILES)
            )

    def test_CLI_INIT_AC04_existing_files_kept(self) -> None:
        ours = {f"{COMMON}/conventions.md": "our conventions\n", f"{COMMON}/extra.md": "x\n"}
        with temp_dir() as tmp:
            root = write_files(copy_fixture("monorepo", tmp), ours)
            payload = self.init_ok(root)
            for rel, content in ours.items():
                self.assertEqual((root / rel).read_text(encoding="utf-8"), content)
            self.assertIn(f"{COMMON}/conventions.md", payload["skipped"])
            self.assertNotIn(f"{COMMON}/conventions.md", payload["created"])
            self.assertNotIn(f"{COMMON}/extra.md", payload["created"] + payload["skipped"])
            self.assertIn(f"{COMMON}/security.md", payload["created"])

    def test_CLI_INIT_AC04_dry_run_and_second_run(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            dry = self.init_ok(root, "--dry-run")
            self.assertFalse((root / COMMON).exists())
            self.assertIn(f"{COMMON}/README.md", dry["created"])
            code, out, _err = run_cli(["--root", str(root), "init", "--dry-run"])
            self.assertEqual(code, 0, out)
            self.assertIn(f"would create {COMMON}/security.md", out)
            self.init_ok(root)
            before = snapshot(root)
            second = self.init_ok(root)
            self.assertEqual(snapshot(root), before)
            common = [f"{COMMON}/{n}" for n in COMMON_FILES]
            self.assertEqual([p for p in second["created"] if p.startswith(COMMON)], [])
            self.assertEqual([p for p in second["skipped"] if p.startswith(COMMON)], common)


class LauncherTests(InitTestCase):
    """CLI-INIT-AC05: launcher."""

    def test_CLI_INIT_AC05_writes_windows_launcher(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            launcher = root / f"{LAUNCHER}.cmd"
            self.assertTrue(launcher.is_file())
            self.assertIn(f"{LAUNCHER}.cmd", payload["created"])
            text = launcher.read_text(encoding="utf-8")
            self.assertIn('set "SPECONE_LAUNCHER=%~dp0specone"', text)
            self.assertIn("where py >nul 2>nul", text)
            self.assertIn('py -3 "%SPECONE_LAUNCHER%" %*', text)
            self.assertIn("where python >nul 2>nul", text)
            self.assertIn('python "%SPECONE_LAUNCHER%" %*', text)

    @POSIX_ONLY
    def test_CLI_INIT_AC05_launcher_mode_0755(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("monorepo", tmp)
            payload = self.init_ok(root)
            launcher = root / LAUNCHER
            self.assertTrue(launcher.is_file())
            self.assertEqual(stat.S_IMODE(launcher.stat().st_mode), 0o755)
            self.assertIn(LAUNCHER, payload["created"])
            self.assertEqual(payload["launcher"]["path"], LAUNCHER)
            text = launcher.read_text(encoding="utf-8")
            self.assertIn("# specone-launcher: 1", text.splitlines())

    def test_CLI_INIT_AC05_relative_launcher_survives_move(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            cli = copy_cli(root / "tools" / "specone")
            env = clean_env()
            code, out = run_script(cli, ["--root", str(root), "init", "--json"], env, tmp)
            self.assertEqual(code, 0, out)
            launcher = json.loads(out)["launcher"]
            self.assertEqual(launcher["mode"], "relative")
            self.assertEqual(launcher["target"], "../../tools/specone/bin/specone")
            moved = tmp / "moved" / "python-flask"
            moved.parent.mkdir()
            shutil.move(str(root), str(moved))
            code, out = run_script(moved / LAUNCHER, ["--version"], env, tmp)
            self.assertEqual(code, 0, out)
            self.assertIn(f"specone {__version__}", out)

    def test_CLI_INIT_AC05_launcher_finds_its_project_from_any_cwd(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            cli = copy_cli(root / "tools" / "specone")
            env = clean_env()
            code, out = run_script(cli, ["--root", str(root), "init", "--json"], env, tmp)
            self.assertEqual(code, 0, out)
            elsewhere = tmp / "elsewhere"
            elsewhere.mkdir()
            code, out = run_script(root / LAUNCHER, ["--json", "status"], env, elsewhere)
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads(out)["schema"], "specone.status/1")

    def test_CLI_INIT_AC05_missing_cli_reports_hint_and_json(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            cli = copy_cli(root / "tools" / "specone")
            env = clean_env()
            code, out = run_script(cli, ["--root", str(root), "init", "--json"], env, tmp)
            self.assertEqual(code, 0, out)
            shutil.rmtree(root / "tools")
            code, out = run_script(root / LAUNCHER, ["status"], env, root)
            self.assertEqual(code, 2, out)
            self.assertIn("git submodule update --init", out)
            # covers: CLI-INIT-AC05 (a submodule added from a local path needs the file protocol)
            self.assertIn("git -c protocol.file.allow=always submodule update --init", out)
            code, out = run_script(root / LAUNCHER, ["--json", "status"], env, root)
            self.assertEqual(code, 2, out)
            self.assertEqual(json.loads(out)["schema"], "specone.error/1")

    def test_CLI_INIT_AC05_absolute_launcher_warns(self) -> None:
        init = init_module()
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            other_bin = copy_cli(tmp / "elsewhere")
            plan = init.plan_init(root, detect(root), "2001-02-03", cli_bin=other_bin, env={})
            self.assertEqual(plan.launcher.mode, "absolute")
            codes = [w["code"] for w in plan.warnings]
            self.assertIn("launcher_absolute", codes)

    def test_CLI_INIT_AC02_test_command_not_on_path_warns(self) -> None:
        init = init_module()
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            detection = detect(root)
            self.assertTrue(any(a.commands.test for a in detection.apps))
            plan = init.plan_init(
                root, detection, "2001-02-03", cli_bin=tmp / "none", env={"PATH": str(tmp)}
            )
            self.assertIn("test_command_not_found", [w["code"] for w in plan.warnings])

    def test_CLI_INIT_AC05_plugin_launcher_survives_update(self) -> None:
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            config_dir = tmp / "home" / ".claude"
            cache = config_dir / "plugins" / "cache" / "market" / "specone"
            old = cache / "0.0.1"
            cli = copy_cli(old / "cli")
            records = config_dir / "plugins" / "installed_plugins.json"

            def install(path: Path) -> None:
                data = {"version": 2, "plugins": {"specone@market": [{"installPath": str(path)}]}}
                records.write_text(json.dumps(data), encoding="utf-8")

            install(old)
            init_env = clean_env(CLAUDE_CONFIG_DIR=str(config_dir), CLAUDE_PLUGIN_ROOT=str(old))
            code, out = run_script(cli, ["--root", str(root), "init", "--json"], init_env, tmp)
            self.assertEqual(code, 0, out)
            launcher = json.loads(out)["launcher"]
            self.assertEqual(launcher["mode"], "plugin")
            text = (root / LAUNCHER).read_text(encoding="utf-8")
            self.assertNotIn("0.0.1", text, "launcher must not hold a versioned cache path")
            run_env = clean_env(CLAUDE_CONFIG_DIR=str(config_dir))
            code, out = run_script(root / LAUNCHER, ["--version"], run_env, tmp)
            self.assertEqual(code, 0, out)
            # Plugin update: the install path changes and the old one is gone.
            new = cache / "0.0.2"
            shutil.move(str(old), str(new))
            install(new)
            code, out = run_script(root / LAUNCHER, ["--version"], run_env, tmp)
            self.assertEqual(code, 0, out)
            self.assertIn(f"specone {__version__}", out)
            # Without installed_plugins.json the cache glob still finds it.
            records.unlink()
            code, out = run_script(root / LAUNCHER, ["--version"], run_env, tmp)
            self.assertEqual(code, 0, out)

    @POSIX_ONLY
    def test_CLI_INIT_AC05_broken_launcher_updated(self) -> None:
        broken = (
            "#!/usr/bin/env python3\n# specone-launcher: 1\n"
            'MODE = "absolute"\nTARGET = "/nonexistent/specone/bin/specone"\n'
        )
        with temp_dir() as tmp:
            root = write_files(copy_fixture("monorepo", tmp), {LAUNCHER: broken})
            payload = self.init_ok(root)
            self.assertEqual(payload["updated"], [LAUNCHER])
            self.assertNotIn(LAUNCHER, payload["skipped"])
            self.assertNotIn(LAUNCHER, payload["created"])
            text = (root / LAUNCHER).read_text(encoding="utf-8")
            self.assertNotEqual(text, broken)
            self.assertIn("# specone-launcher: 1", text.splitlines())
            self.assertEqual(stat.S_IMODE((root / LAUNCHER).stat().st_mode), 0o755)

    def test_CLI_INIT_AC05_working_or_foreign_launcher_skipped(self) -> None:
        foreign = "#!/bin/sh\necho mine\n"
        with temp_dir() as tmp:
            root = write_files(copy_fixture("monorepo", tmp), {LAUNCHER: foreign})
            payload = self.init_ok(root)
            self.assertIn(LAUNCHER, payload["skipped"])
            self.assertEqual(payload["updated"], [])
            self.assertEqual((root / LAUNCHER).read_text(encoding="utf-8"), foreign)

    def test_CLI_INIT_AC05_launcher_is_broken(self) -> None:
        init = init_module()
        with temp_dir() as tmp:
            target = write_files(tmp, {"cli/bin/specone": ""}) / "cli" / "bin" / "specone"
            bin_dir = tmp / "proj" / ".specone" / "bin"
            head = "#!/usr/bin/env python3\n# specone-launcher: 1\n"

            def text(mode: str, tgt: str) -> str:
                return f"{head}MODE = {json.dumps(mode)}\nTARGET = {json.dumps(tgt)}\n"

            self.assertTrue(init.launcher_is_broken(text("absolute", "/no/such/specone"), bin_dir))
            self.assertFalse(init.launcher_is_broken(text("absolute", str(target)), bin_dir))
            self.assertTrue(
                init.launcher_is_broken(text("relative", "../../gone/specone"), bin_dir)
            )
            rel = os.path.relpath(target, bin_dir)
            self.assertFalse(init.launcher_is_broken(text("relative", rel), bin_dir))
            self.assertFalse(init.launcher_is_broken(text("plugin", "specone"), bin_dir))
            self.assertFalse(init.launcher_is_broken(text("module", "specone"), bin_dir))
            self.assertFalse(init.launcher_is_broken("#!/bin/sh\necho hi\n", bin_dir))

    def test_CLI_INIT_AC05_choose_launcher(self) -> None:
        init = init_module()
        with temp_dir() as tmp:
            root = tmp / "proj"
            inside = (
                write_files(root, {"tools/specone/bin/specone": ""}) / "tools/specone/bin/specone"
            )
            chosen = init.choose_launcher(root, inside, {})
            self.assertEqual(
                (chosen.mode, chosen.target), ("relative", "../../tools/specone/bin/specone")
            )
            plugin_root = tmp / "home" / ".claude" / "plugins" / "cache" / "m" / "specone" / "1.0"
            plugin_bin = write_files(plugin_root, {"cli/bin/specone": ""}) / "cli/bin/specone"
            chosen = init.choose_launcher(root, plugin_bin, {})
            self.assertEqual((chosen.mode, chosen.target), ("plugin", "specone"))
            other_root = tmp / "elsewhere" / "specone-plugin"
            other_bin = write_files(other_root, {"cli/bin/specone": ""}) / "cli/bin/specone"
            chosen = init.choose_launcher(root, other_bin, {"CLAUDE_PLUGIN_ROOT": str(other_root)})
            self.assertEqual(chosen.mode, "plugin")
            chosen = init.choose_launcher(root, other_bin, {})
            self.assertEqual((chosen.mode, chosen.target), ("absolute", str(other_bin.resolve())))
            chosen = init.choose_launcher(root, tmp / "missing" / "specone", {})
            self.assertEqual((chosen.mode, chosen.target), ("module", "specone"))

    def test_CLI_INIT_AC05_plugin_cache_dir_is_plugin_mode(self) -> None:
        # CLI-INIT-AC05: a plugin under a plugins root moved with
        # CLAUDE_CODE_PLUGIN_CACHE_DIR (no `/.claude/plugins/` in the path, and the
        # Bash tool has no CLAUDE_PLUGIN_ROOT) still gives a `plugin` launcher, so
        # the launcher never points into a versioned cache folder.
        init = init_module()
        manifest = '{"name": "specone", "version": "1.0"}'
        with temp_dir() as tmp:
            root = tmp / "proj"
            plugins = tmp / "pcache"
            version = plugins / "cache" / "market" / "specone" / "1.0"
            plugin_bin = (
                write_files(
                    version, {"cli/bin/specone": "", ".claude-plugin/plugin.json": manifest}
                )
                / "cli/bin/specone"
            )
            chosen = init.choose_launcher(root, plugin_bin, {})
            self.assertEqual((chosen.mode, chosen.target), ("plugin", "specone"))
            bare = tmp / "other" / "cache" / "m" / "specone" / "2.0"
            bare_bin = write_files(bare, {"cli/bin/specone": ""}) / "cli/bin/specone"
            env = {"CLAUDE_CODE_PLUGIN_CACHE_DIR": str(tmp / "other")}
            self.assertEqual(init.choose_launcher(root, bare_bin, env).mode, "plugin")
            self.assertEqual(init.choose_launcher(root, bare_bin, {}).mode, "absolute")
            # A source checkout of specone (plugin/ next to the repo files) stays absolute.
            dev_bin = (
                write_files(
                    tmp / "specone",
                    {"plugin/cli/bin/specone": "", "plugin/.claude-plugin/plugin.json": manifest},
                )
                / "plugin/cli/bin/specone"
            )
            self.assertEqual(init.choose_launcher(root, dev_bin, {}).mode, "absolute")

    def test_CLI_INIT_AC05_plugin_launcher_reads_plugin_cache_dir(self) -> None:
        # CLI-INIT-AC05: at run time the plugin launcher looks under
        # CLAUDE_CODE_PLUGIN_CACHE_DIR (installed_plugins.json, then the cache glob).
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            plugins = tmp / "pcache"
            version = plugins / "cache" / "market" / "specone" / "0.0.1"
            cli = copy_cli(version / "cli")
            write_files(version, {".claude-plugin/plugin.json": '{"name": "specone"}'})
            env = clean_env(CLAUDE_CONFIG_DIR=str(tmp / "empty-config"))
            code, out = run_script(cli, ["--root", str(root), "init", "--json"], env, tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads(out)["launcher"]["mode"], "plugin")
            code, out = run_script(root / LAUNCHER, ["--version"], env, tmp)
            self.assertEqual(code, 2, out)
            run_env = clean_env(
                CLAUDE_CONFIG_DIR=str(tmp / "empty-config"),
                CLAUDE_CODE_PLUGIN_CACHE_DIR=str(plugins),
            )
            code, out = run_script(root / LAUNCHER, ["--version"], run_env, tmp)
            self.assertEqual(code, 0, out)
            records = {"plugins": {"specone@market": [{"installPath": str(version)}]}}
            (plugins / "installed_plugins.json").write_text(json.dumps(records), "utf-8")
            code, out = run_script(root / LAUNCHER, ["--version"], run_env, tmp)
            self.assertEqual(code, 0, out)
            self.assertIn(f"specone {__version__}", out)

    @POSIX_ONLY
    def test_CLI_INIT_AC05_launcher_without_python_says_python_311(self) -> None:
        # CLI-INIT-AC05, PLUGIN-BASE-AC02: the project launcher is a sh / Python file
        # like bin/specone: without python3 on PATH it exits 2 naming Python 3.11 and
        # the download link (not an `env` error); `python3 .specone/bin/specone` works.
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            self.init_ok(root)
            launcher = root / LAUNCHER
            self.assertTrue(launcher.read_text(encoding="utf-8").startswith("#!/bin/sh\n"))
            empty = tmp / "empty-path"
            empty.mkdir()
            proc = subprocess.run(
                ["/bin/sh", str(launcher), "--version"],
                capture_output=True,
                text=True,
                env={"PATH": str(empty), "HOME": str(tmp)},
                cwd=root,
                timeout=60,
                check=False,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("Python 3.11", proc.stderr)
            self.assertIn("https://www.python.org/downloads/", proc.stderr)
            proc = subprocess.run(
                [sys.executable, str(launcher), "--version"],
                capture_output=True,
                text=True,
                env=clean_env(),
                cwd=root,
                timeout=60,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    @POSIX_ONLY  # the POSIX shell part of the launcher
    def test_CLI_INIT_AC05_launcher_skips_an_old_python3(self) -> None:
        # CLI-INIT-AC05 (recheck round 2, ease 1): stock macOS `python3` is 3.9; the
        # project launcher, like bin/specone, uses python3.14 down to python3.11 first.
        with temp_dir() as tmp:
            init = init_module()
            root = write_files(tmp / "proj", {".specone/config.toml": "specs_dir = 'specs'\n"})
            launcher = root / LAUNCHER
            launcher.parent.mkdir(parents=True, exist_ok=True)
            cli = CLI_DIR / "bin" / "specone"
            text = init.render_launcher(init.Launcher("absolute", str(cli)))
            launcher.write_text(text, "utf-8")
            launcher.chmod(0o755)
            old = tmp / "old"
            old.mkdir()
            (old / "python3").write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
            (old / "python3").chmod(0o755)
            newer = tmp / "newer"
            newer.mkdir()
            (newer / "python3.12").symlink_to(sys.executable)
            path = os.pathsep.join([str(old), str(newer), "/usr/bin", "/bin"])
            proc = subprocess.run(
                ["/bin/sh", str(launcher), "--version"],
                capture_output=True,
                text=True,
                env=clean_env(PATH=path),
                cwd=tmp,
                timeout=60,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn(f"specone {__version__}", proc.stdout)

    @POSIX_ONLY  # the POSIX shell part of the launcher
    def test_CLI_INIT_AC05_launcher_finds_python_and_py_or_blocks(self) -> None:
        # CLI-INIT-AC05, PLUGIN-BASE-AC02 (owner decision 2026-12-23): like
        # bin/specone, the project launcher also tries `python` and `py -3`;
        # with only an old Python, or none, it exits 2 naming what it found.
        with temp_dir() as tmp:
            init = init_module()
            root = write_files(tmp / "proj", {".specone/config.toml": "specs_dir = 'specs'\n"})
            launcher = root / LAUNCHER
            launcher.parent.mkdir(parents=True, exist_ok=True)
            cli = CLI_DIR / "bin" / "specone"
            launcher.write_text(init.render_launcher(init.Launcher("absolute", str(cli))), "utf-8")
            launcher.chmod(0o755)
            folders = {name: tmp / name for name in ("plain", "pylauncher", "old", "empty")}
            for folder in folders.values():
                folder.mkdir()
            (folders["plain"] / "python").symlink_to(sys.executable)
            scripts = {
                folders["pylauncher"] / "py": (
                    f'#!/bin/sh\n[ "$1" = "-3" ] || exit 9\nshift\nexec "{sys.executable}" "$@"\n'
                ),
                folders["old"] / "python3": "#!/bin/sh\necho 3.9\nexit 1\n",
            }
            for script, body in scripts.items():
                script.write_text(body, encoding="utf-8")
                script.chmod(0o755)
            needs = (
                "specone needs Python 3.11 or newer: install it from "
                "https://www.python.org/downloads/ (found: "
            )
            cases = [
                ("plain", 0, ""),
                ("pylauncher", 0, ""),
                ("old", 2, f"{needs}python3 3.9)\n"),
                ("empty", 2, f"{needs}none)\n"),
            ]
            for name, want_code, want_err in cases:
                with self.subTest(path=name):
                    proc = subprocess.run(
                        [str(launcher), "--version"],
                        capture_output=True,
                        text=True,
                        env=clean_env(PATH=str(folders[name])),
                        cwd=tmp,
                        timeout=60,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, want_code, proc.stdout + proc.stderr)
                    if want_code:
                        self.assertEqual(proc.stderr, want_err)
                    else:
                        self.assertIn(f"specone {__version__}", proc.stdout)

    def test_CLI_INIT_AC05_module_hint_installs_a_tag(self) -> None:
        # CLI-INIT-AC05 (recheck round 2, ease 2; plan F.2): the install hint names
        # the tag of this CLI, never `main`.
        init = init_module()
        text = init.render_launcher(init.Launcher("module", "specone"))
        self.assertIn(f"specone.git@v{__version__}#subdirectory=plugin/cli", text)
        self.assertNotIn("{{VERSION}}", text)

    def module_project(self, tmp: Path) -> Path:
        """Writes a project whose launcher is in `module` mode (a uv or pipx install)."""
        init = init_module()
        root = write_files(tmp / "proj", {".specone/config.toml": "specs_dir = 'specs/features'\n"})
        launcher = root / LAUNCHER
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text(init.render_launcher(init.Launcher("module", "specone")), "utf-8")
        launcher.chmod(0o755)
        return root

    def tool_bin(self, tmp: Path) -> Path:
        """Makes a folder with a `specone` command like uv or pipx put on PATH.

        The command runs the CLI from a private copy of `src` (its own "venv"),
        so a plain `python3 -m specone` cannot import it.
        """
        site = tmp / "tool-venv"
        shutil.copytree(
            CLI_DIR / "src", site, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
        folder = tmp / "tool-bin"
        folder.mkdir()
        shim = folder / "specone"
        shim.write_text(
            f'#!/bin/sh\nPYTHONPATH={site} exec {sys.executable} -m specone "$@"\n', "utf-8"
        )
        shim.chmod(0o755)
        return folder

    @POSIX_ONLY  # a POSIX shell shim
    def test_CLI_INIT_AC05_module_launcher_runs_specone_from_path(self) -> None:
        # CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01 (finding B1): after `uv tool install`
        # or `pipx install`, the `module` launcher runs the `specone` on PATH, not
        # `python3 -m specone` (that Python cannot import the tool's venv).
        with temp_dir() as tmp:
            root = self.module_project(tmp)
            tools = self.tool_bin(tmp)
            path = os.pathsep.join([str(root / ".specone" / "bin"), str(tools), "/usr/bin", "/bin"])
            code, out = run_script(root / LAUNCHER, ["--version"], clean_env(PATH=path), tmp)
            self.assertEqual(code, 0, out)
            self.assertIn(f"specone {__version__}", out)

    def test_CLI_INIT_AC05_module_launcher_falls_back_to_python_module(self) -> None:
        # CLI-INIT-AC05: no `specone` on PATH, but this Python imports specone.
        with temp_dir() as tmp:
            root = self.module_project(tmp)
            empty = tmp / "empty-path"
            empty.mkdir()
            env = clean_env(PATH=str(empty), PYTHONPATH=str(CLI_DIR / "src"))
            code, out = run_script(root / LAUNCHER, ["--version"], env, tmp)
            self.assertEqual(code, 0, out)
            self.assertIn(f"specone {__version__}", out)

    def test_CLI_INIT_AC05_module_launcher_without_cli_names_the_fix(self) -> None:
        # CLI-INIT-AC05: no `specone` anywhere gives exit 2 and the install command,
        # in text and as `specone.error/1` JSON.
        with temp_dir() as tmp:
            root = self.module_project(tmp)
            empty = tmp / "empty-path"
            empty.mkdir()
            env = clean_env(PATH=str(empty))
            code, out = run_script(root / LAUNCHER, ["--version"], env, tmp)
            self.assertEqual(code, 2, out)
            self.assertIn("cannot find the specone CLI on PATH", out)
            self.assertIn("uv tool install", out)
            self.assertIn("SPECONE_CLI", out)
            self.assertNotIn("No module named", out)
            code, out = run_script(root / LAUNCHER, ["--json", "status"], env, tmp)
            self.assertEqual(code, 2, out)
            self.assertEqual(json.loads(out)["schema"], "specone.error/1")

    @POSIX_ONLY  # a POSIX shell shim
    def test_CLI_INIT_AC05_installed_cli_writes_a_launcher_that_works(self) -> None:
        # CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01 (finding B1, end to end): `specone init`
        # run from an installed package (no `bin/specone` next to it) writes a
        # `module` launcher, and that launcher works with a different `python3`.
        with temp_dir() as tmp:
            root = copy_fixture("python-flask", tmp)
            tools = self.tool_bin(tmp)
            path = os.pathsep.join([str(tools), "/usr/bin", "/bin"])
            env = clean_env(PATH=path)
            proc = subprocess.run(
                [str(tools / "specone"), "--root", str(root), "init", "--json"],
                capture_output=True,
                text=True,
                env=env,
                cwd=tmp,
                timeout=60,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["launcher"]["mode"], "module")
            code, out = run_script(root / LAUNCHER, ["--json", "status"], env, tmp)
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads(out)["schema"], "specone.status/1")


SPECONE_SUBMODULE = {"tools/specone/plugin/cli/bin/specone": "", "tools/specone/specone": ""}


class SubmoduleLauncherTests(InitTestCase):
    """CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01: portable launcher (proposal item 2)."""

    def test_CLI_INIT_AC05_submodule_preferred_over_outside_cli(self) -> None:
        # CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01: a running CLI outside the project
        # (own checkout or plugin cache) yields to a specone submodule in the project.
        init = init_module()
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {".gitmodules": '[submodule "specone"]\n\tpath = tools/specone\n\turl = x\n'}
                | SPECONE_SUBMODULE,
            )
            other_bin = write_files(tmp / "elsewhere", {"cli/bin/specone": ""}) / "cli/bin/specone"
            chosen = init.choose_launcher(root, other_bin, {})
            want = ("relative", "../../tools/specone/plugin/cli/bin/specone")
            self.assertEqual((chosen.mode, chosen.target), want)
            cache = tmp / "home" / ".claude" / "plugins" / "cache" / "m" / "specone" / "1.0"
            plugin_bin = write_files(cache, {"cli/bin/specone": ""}) / "cli/bin/specone"
            chosen = init.choose_launcher(root, plugin_bin, {"CLAUDE_PLUGIN_ROOT": str(cache)})
            self.assertEqual((chosen.mode, chosen.target), want)
            self.assertEqual(
                init.submodule_cli(root),
                root / "tools" / "specone" / "plugin" / "cli" / "bin" / "specone",
            )

    def test_CLI_INIT_AC05_running_cli_inside_project_still_wins(self) -> None:
        # CLI-INIT-AC05: the running CLI inside the project comes before a submodule.
        init = init_module()
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {".gitmodules": '[submodule "f"]\n\tpath = tools/specone\n'}
                | SPECONE_SUBMODULE
                | {"vendor/specone/bin/specone": ""},
            )
            chosen = init.choose_launcher(root, root / "vendor/specone/bin/specone", {})
            self.assertEqual(
                (chosen.mode, chosen.target), ("relative", "../../vendor/specone/bin/specone")
            )

    def test_CLI_INIT_AC05_gitmodules_quoted_other_and_malformed(self) -> None:
        # CLI-INIT-AC05: quoted paths work; a non-specone submodule, a path leaving the
        # project and a malformed .gitmodules fall back to the old choice.
        init = init_module()
        cases = {
            '[submodule "f"]\n  path = "tools/specone"\n': True,
            '[submodule "lib"]\n\tpath = lib/other\n[submodule "f"]\npath=tools/specone\n': True,
            '[submodule "lib"]\n\tpath = lib/other\n': False,
            '[submodule "up"]\n\tpath = ../tools/specone\n': False,
            "\x00\xff not a config [[[\n": False,
            "": False,
        }
        for text, found in cases.items():
            with self.subTest(gitmodules=text), temp_dir() as tmp:
                root = write_files(
                    tmp / "proj",
                    SPECONE_SUBMODULE | {"lib/other/README": "", ".gitmodules": text},
                )
                write_files(
                    tmp, {"tools/specone/plugin/cli/bin/specone": "", "tools/specone/specone": ""}
                )
                other_bin = write_files(tmp / "out", {"bin/specone": ""}) / "bin/specone"
                chosen = init.choose_launcher(root, other_bin, {})
                self.assertEqual(chosen.mode, "relative" if found else "absolute")
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", SPECONE_SUBMODULE)
            self.assertIsNone(init.submodule_cli(root))
            (root / ".gitmodules").mkdir()
            self.assertIsNone(init.submodule_cli(root))

    def test_CLI_INIT_AC05_absolute_launcher_rewritten_to_relative(self) -> None:
        # CLI-INIT-AC05 (PLUGIN-BASE design Q2, 2026-12-01): a working absolute
        # launcher specone wrote is rewritten to the relative form once specone is
        # inside the project, and reported as updated; no warning remains.
        init = init_module()
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": "print(1)\n"})
            other_bin = copy_cli(tmp / "elsewhere")
            first = init.plan_init(root, detect(root), "2001-02-03", cli_bin=other_bin, env={})
            self.assertEqual(first.launcher.mode, "absolute")
            init.apply_plan(root, first)
            write_files(
                root,
                {".gitmodules": '[submodule "specone"]\n\tpath = tools/specone\n'}
                | SPECONE_SUBMODULE,
            )
            plan = init.plan_init(root, detect(root), "2001-02-03", cli_bin=other_bin, env={})
            self.assertEqual(plan.launcher.mode, "relative")
            self.assertIn(LAUNCHER, [f.path for f in plan.files if f.action == "update"])
            codes = [w["code"] for w in plan.warnings]
            self.assertNotIn("launcher_not_portable", codes)
            self.assertNotIn("launcher_absolute", codes)
            init.apply_plan(root, plan)
            text = (root / LAUNCHER).read_text(encoding="utf-8")
            self.assertIn('"relative"', text)
            self.assertNotIn(str(tmp), text)
            again = init.plan_init(root, detect(root), "2001-02-03", cli_bin=other_bin, env={})
            self.assertIn(LAUNCHER, [f.path for f in again.files if f.action == "skip"])

    def test_CLI_INIT_AC05_user_launcher_is_never_rewritten(self) -> None:
        # CLI-INIT-AC03/AC05: a launcher specone did not write stays as it is.
        init = init_module()
        from specone.stack.detect import detect

        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {
                    "app.py": "print(1)\n",
                    LAUNCHER: '#!/bin/sh\nexec /opt/specone "$@"\n',
                    ".gitmodules": '[submodule "specone"]\n\tpath = tools/specone\n',
                }
                | SPECONE_SUBMODULE,
            )
            plan = init.plan_init(
                root, detect(root), "2001-02-03", cli_bin=copy_cli(tmp / "x"), env={}
            )
            self.assertIn(LAUNCHER, [f.path for f in plan.files if f.action == "skip"])

    def test_CLI_INIT_AC05_launcher_works_after_clone_recursive(self) -> None:
        # CLI-INIT-AC05, INSTALL-ANY-TOOL-AC05, AC01: specone as a submodule, init from
        # it, commit, `git clone --recursive`: the clone's launcher runs, no absolute path.
        with temp_dir() as tmp:
            env = path_env(tmp)
            source = copy_specone(tmp / "specone-src")
            git(source, "init", "-q")
            commit_all(source, "specone")
            project = copy_fixture("python-flask", tmp)
            git(project, "init", "-q")
            commit_all(project, "app")
            git(project, "submodule", "add", "-q", str(source), "tools/specone")
            code, out = run_cmd(
                ["tools/specone/specone", "--root", str(project), "init", "--json"], project, env
            )
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads(out)["launcher"]["mode"], "relative")
            commit_all(project, "add specone")
            clone = tmp / "clone"
            git(tmp, "clone", "-q", "--recursive", str(project), str(clone))
            text = (clone / LAUNCHER).read_text(encoding="utf-8")
            self.assertNotIn(str(tmp), text)
            self.assertIn('"../../tools/specone/plugin/cli/bin/specone"', text)
            code, out = run_cmd([str(clone / LAUNCHER), "--version"], tmp, env)
            self.assertEqual(code, 0, out)
            self.assertIn(f"specone {__version__}", out)


def module_file(app: str, name: str) -> str:
    """Returns the root-relative path of a module knowledge file (CLI-INIT-AC06).

    Args:
        app: The app name.
        name: The module name.

    Returns:
        `.specone/knowledge/apps/<app>/modules/<name>.md`.
    """
    return f".specone/knowledge/apps/{app}/modules/{name}.md"


DJANGO = {
    "requirements.txt": "Django==5.2.8\n",
    "manage.py": "print(1)\n",
    "shop/__init__.py": "",
    "shop/apps.py": "x = 1\n",
    "blog/apps.py": "x = 1\n",
    "tests/apps.py": "x = 1\n",
    "shop/migrations/apps.py": "x = 1\n",
    ".hidden/apps.py": "x = 1\n",
    "apps.py": "x = 1\n",
}
FASTAPI = {
    "requirements.txt": "fastapi==0.135.1\n",
    "app/__init__.py": "",
    "app/main.py": "app = 1\n",
    "app/api/__init__.py": "",
    "app/services/__init__.py": "",
    "app/services/billing.py": "x = 1\n",
    "app/tests/__init__.py": "",
    "app/migrations/__init__.py": "",
    "app/_private/__init__.py": "",
    "app/agents/x.py": "x = 1\n",
    "app/agents/b.py": "x = 1\n",
    "app/templates/page.html": "x\n",
    "tools/__init__.py": "",
    "alembic/env.py": "x = 1\n",
}
NEXT = {
    "package.json": '{"name": "site", "dependencies": {"next": "16.0.0"}}\n',
    "src/app/layout.tsx": "x\n",
    "src/app/(auth)/login/page.tsx": "x\n",
    "src/app/auth/page.tsx": "x\n",
    "src/app/dashboard/settings/page.tsx": "x\n",
    "src/app/dashboard/layout.tsx": "x\n",
    "src/app/api/hello/route.ts": "x\n",
    "src/app/_components/button.tsx": "x\n",
    "src/app/blog/data.json": "{}\n",
}


class KnowledgeModeTests(InitTestCase):
    """CLI-INIT-AC06: knowledge mode common or app-based (D0036)."""

    def modules(self, payload: dict[str, Any]) -> dict[str, tuple[str, str]]:
        """Maps module names to (path, source).

        Args:
            payload: A `specone.init/1` payload.

        Returns:
            Module name to (path, source).
        """
        return {m["name"]: (m["path"], m["source"]) for m in payload["modules"]}

    def test_CLI_INIT_AC06_pypa_src_layout_and_flat_app(self) -> None:
        # CLI-INIT-AC06 (step-1-4 item 21): `src/<pkg>/` main package; a flat app
        # with main.py at its root uses the top-level packages next to it.
        with temp_dir() as tmp:
            src = write_files(
                tmp / "srcpkg",
                {
                    "pyproject.toml": '[project]\nname = "srcpkg"\n',
                    "src/srcpkg/__init__.py": "",
                    "src/srcpkg/core/__init__.py": "",
                    "src/srcpkg/cli/main.py": "x = 1\n",
                    "src/srcpkg/tests/__init__.py": "",
                },
            )
            payload = self.init_ok(src, "--knowledge", "apps")
            self.assertEqual(
                self.modules(payload),
                {
                    "cli": ("src/srcpkg/cli", "src/srcpkg/cli/main.py"),
                    "core": ("src/srcpkg/core", "src/srcpkg/core/__init__.py"),
                },
            )
            flat = write_files(
                tmp / "flat",
                {
                    "requirements.txt": "fastapi==0.135.1\n",
                    "main.py": "app = 1\n",
                    "routers/__init__.py": "",
                    "routers/users.py": "x = 1\n",
                    "models/user.py": "x = 1\n",
                    "tests/test_main.py": "x = 1\n",
                    "static/site.css": "x\n",
                },
            )
            payload = self.init_ok(flat, "--knowledge", "apps")
            self.assertEqual(
                self.modules(payload),
                {
                    "models": ("models", "models/user.py"),
                    "routers": ("routers", "routers/__init__.py"),
                },
            )
            self.assertNotIn("no_modules", [w["code"] for w in payload["warnings"]])

    def test_CLI_INIT_AC06_node_pages_router(self) -> None:
        # CLI-INIT-AC06 (step-1-4 item 22): `pages/` and `src/pages/` after `app/`.
        with temp_dir() as tmp:
            for base in ("", "src/"):
                with self.subTest(base=base):
                    root = write_files(
                        tmp / f"site{len(base)}",
                        {
                            "package.json": '{"name": "s", "dependencies": {"next": "16.0.0"}}\n',
                            f"{base}pages/index.tsx": "x\n",
                            f"{base}pages/blog/index.tsx": "x\n",
                            f"{base}pages/blog/[slug].tsx": "x\n",
                            f"{base}pages/api/hello.ts": "x\n",
                            f"{base}pages/_app.tsx": "x\n",
                        },
                    )
                    payload = self.init_ok(root, "--knowledge", "apps")
                    self.assertEqual(
                        self.modules(payload),
                        {
                            "api": (f"{base}pages/api", f"{base}pages/api/hello.ts"),
                            "blog": (f"{base}pages/blog", f"{base}pages/blog/index.tsx"),
                        },
                    )

    def test_CLI_INIT_AC03_agents_marker_counts_as_section(self) -> None:
        # CLI-INIT-AC03 (step-1-4 item 26): a `<!-- specone -->` marker line means merged.
        with temp_dir() as tmp:
            root = write_files(
                tmp / "proj",
                {"app.py": "", "AGENTS.md": "# Ours\n\n<!-- specone -->\nWe use specone.\n"},
            )
            payload = self.init_ok(root)
            self.assertIsNone(payload["agents_section"])
            # INIT-AGENTS-AC03: the word alone is not the section; it is appended.
            other = write_files(tmp / "other", {"app.py": "", "AGENTS.md": "# Ours\nspecone\n"})
            self.assertIn("AGENTS.md", self.init_ok(other)["updated"])
            text = (other / "AGENTS.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# Ours\nspecone\n\n<!-- specone -->\n"), text)
        template = (TEMPLATES / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("<!-- specone -->", template)

    def test_CLI_INIT_AC03_knowledge_templates_lists_untouched_files(self) -> None:
        # CLI-INIT Constraints (SKILL-INIT design Q2): files still equal to their template.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            payload = self.init_ok(root, "--knowledge", "apps")
            listed = set(payload["knowledge_templates"])
            app = ".specone/knowledge/apps/proj"
            for name in ("product.md", "domain.md", "architecture.md", "lessons.md"):
                self.assertIn(f"{app}/{name}", listed)
            self.assertIn(module_file("proj", "shop"), listed)
            self.assertIn(".specone/knowledge/common/conventions.md", listed)
            self.assertNotIn(f"{app}/stack.md", listed)
            (root / app / "product.md").write_text("# Product\n\nA shop.\n", encoding="utf-8")
            (root / module_file("proj", "shop")).write_text("edited\n", encoding="utf-8")
            again = set(self.init_ok(root)["knowledge_templates"])
            self.assertNotIn(f"{app}/product.md", again)
            self.assertNotIn(module_file("proj", "shop"), again)
            self.assertIn(f"{app}/domain.md", again)

    def test_CLI_INIT_AC06_default_is_common_without_module_files(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            payload = self.init_ok(root)
            self.assertEqual(payload["knowledge_mode"], "common")
            self.assertEqual(payload["modules"], [])
            self.assertEqual(self.config(root)["knowledge"]["mode"], "common")
            self.assertFalse((root / ".specone/knowledge/apps/proj/modules").exists())
            self.assertNotIn("no_modules", [w["code"] for w in payload["warnings"]])

    def test_CLI_INIT_AC06_django_apps_are_modules(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            payload = self.init_ok(root, "--knowledge", "apps")
            self.assertEqual(payload["knowledge_mode"], "apps")
            self.assertEqual(self.config(root)["knowledge"]["mode"], "apps")
            self.assertEqual(
                self.modules(payload),
                {"blog": ("blog", "blog/apps.py"), "shop": ("shop", "shop/apps.py")},
            )
            self.assertEqual({m["app"] for m in payload["modules"]}, {"proj"})
            rel = module_file("proj", "shop")
            self.assertIn(rel, payload["created"])
            from specone.frontmatter import parse_frontmatter

            text = (root / rel).read_text(encoding="utf-8")
            front = parse_frontmatter(text)
            assert front is not None
            self.assertEqual(front.values["paths"], ["shop/**"])
            self.assertEqual(front.values["source"], "shop/apps.py")
            body = text.split("---", 2)[2]
            headings = [ln for ln in body.splitlines() if ln.startswith("## ")]
            self.assertEqual(headings, ["## Purpose", "## Key files", "## Rules", "## Lessons"])
            prose = [
                ln
                for ln in body.splitlines()
                if ln.strip() and not ln.startswith("#") and not ln.startswith("<!--")
            ]
            self.assertEqual(prose, [], "module stubs must not invent content")

    def test_CLI_INIT_AC06_python_packages_of_the_main_package(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "svc", FASTAPI)
            payload = self.init_ok(root, "--knowledge", "apps")
            self.assertEqual(
                self.modules(payload),
                {
                    "agents": ("app/agents", "app/agents/b.py"),
                    "api": ("app/api", "app/api/__init__.py"),
                    "services": ("app/services", "app/services/__init__.py"),
                },
            )
            single = write_files(
                tmp / "lib",
                {
                    "pyproject.toml": '[project]\nname = "lib"\n',
                    "lib/__init__.py": "",
                    "lib/core/__init__.py": "",
                },
            )
            payload = self.init_ok(single, "--knowledge", "apps")
            self.assertEqual(self.modules(payload), {"core": ("lib/core", "lib/core/__init__.py")})

    def test_CLI_INIT_AC06_node_route_segments_then_features_then_src(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "site", NEXT)
            payload = self.init_ok(root, "--knowledge", "apps")
            self.assertEqual(
                self.modules(payload),
                {
                    "auth": ("src/app/auth", "src/app/auth/page.tsx"),
                    "auth-group": ("src/app/(auth)", "src/app/(auth)/login/page.tsx"),
                    "dashboard": ("src/app/dashboard", "src/app/dashboard/layout.tsx"),
                    "api": ("src/app/api", "src/app/api/hello/route.ts"),
                    "blog": ("src/app/blog", "src/app/blog/data.json"),
                },
            )
            self.assertTrue((root / module_file("site", "auth-group")).is_file())
            package = NEXT["package.json"]
            features = write_files(
                tmp / "feat",
                {
                    "package.json": package,
                    "src/features/cart/index.ts": "x\n",
                    "src/lib/a.ts": "x\n",
                },
            )
            payload = self.init_ok(features, "--knowledge", "apps")
            self.assertEqual(
                self.modules(payload), {"cart": ("src/features/cart", "src/features/cart/index.ts")}
            )
            plain = write_files(
                tmp / "plain",
                {"package.json": package, "src/lib/a.ts": "x\n", "src/ui/b/c.tsx": "x\n"},
            )
            payload = self.init_ok(plain, "--knowledge", "apps")
            self.assertEqual(
                self.modules(payload),
                {"lib": ("src/lib", "src/lib/a.ts"), "ui": ("src/ui", "src/ui/b/c.tsx")},
            )

    def test_CLI_INIT_AC06_nested_app_files_belong_to_that_app(self) -> None:
        files = {
            **DJANGO,
            "web/package.json": NEXT["package.json"],
            "web/app/home/page.tsx": "x\n",
            "web/inner/apps.py": "x = 1\n",
        }
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", files)
            payload = self.init_ok(root, "--knowledge", "apps")
            rows = {(m["app"], m["name"]): m["path"] for m in payload["modules"]}
            self.assertEqual(
                rows,
                {
                    ("proj", "blog"): "blog",
                    ("proj", "shop"): "shop",
                    # CLI-INIT-AC01: the Node app takes its package.json `name`.
                    ("site", "home"): "web/app/home",
                },
            )
            text = (root / module_file("site", "home")).read_text(encoding="utf-8")
            self.assertIn("paths: [web/app/home/**]", text)
            self.assertIn("source: web/app/home/page.tsx", text)

    def test_CLI_INIT_AC06_no_modules_warns(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "empty-py", {"requirements.txt": "flask==3.1.0\n"})
            payload = self.init_ok(root, "--knowledge", "apps")
            self.assertEqual(payload["modules"], [])
            self.assertIn(("no_modules", "empty-py"), self.warning_keys(payload))
            self.assertEqual(self.config(root)["knowledge"]["mode"], "apps")

    def test_CLI_INIT_AC06_more_than_50_modules_capped(self) -> None:
        files: dict[str, str | bytes] = {"requirements.txt": "Django==5.2.8\n"}
        files.update({f"m{n:02d}/apps.py": "" for n in range(60)})
        with temp_dir() as tmp:
            root = write_files(tmp / "big", files)
            payload = self.init_ok(root, "--knowledge", "apps", "--dry-run")
            self.assertEqual(len(payload["modules"]), 50)
            self.assertEqual(payload["modules"][-1]["name"], "m49")
            self.assertIn(("modules_capped", "big"), self.warning_keys(payload))
            planned = [p for p in payload["created"] if "/modules/" in p]
            self.assertEqual(len(planned), 50)

    def test_CLI_INIT_AC06_create_only_dry_run_and_idempotent(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            before = snapshot(root)
            dry = self.init_ok(root, "--knowledge", "apps", "--dry-run")
            self.assertEqual(snapshot(root), before)
            self.assertIn(module_file("proj", "blog"), dry["created"])
            code, out, _err = run_cli(
                ["--root", str(root), "init", "--knowledge", "apps", "--dry-run"]
            )
            self.assertEqual(code, 0, out)
            self.assertIn(f"would create {module_file('proj', 'shop')}", out)
            self.init_ok(root, "--knowledge", "apps")
            (root / module_file("proj", "shop")).write_text("ours\n", encoding="utf-8")
            after = snapshot(root)
            second = self.init_ok(root, "--knowledge", "apps")
            self.assertEqual(snapshot(root), after)
            self.assertEqual(second["created"], [])
            self.assertEqual(second["updated"], [])
            self.assertIn(module_file("proj", "shop"), second["skipped"])
            third = self.init_ok(root)  # no flag: the saved mode is kept
            self.assertEqual(third["knowledge_mode"], "apps")
            self.assertEqual(snapshot(root), after)

    def test_CLI_INIT_AC06_flag_sets_only_the_mode_line_of_an_existing_config(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            self.init_ok(root)
            old = (root / CONFIG).read_text(encoding="utf-8")
            payload = self.init_ok(root, "--knowledge", "apps")
            self.assertEqual(payload["updated"], [CONFIG])
            new = (root / CONFIG).read_text(encoding="utf-8")
            self.assertEqual(new, old.replace('mode = "common"', 'mode = "apps"'))
            self.assertIn(module_file("proj", "blog"), payload["created"])
            back = self.init_ok(root, "--knowledge", "common", "--dry-run")
            self.assertEqual(back["updated"], [CONFIG])
            self.assertEqual(back["modules"], [])
            self.assertEqual((root / CONFIG).read_text(encoding="utf-8"), new)

    def test_CLI_INIT_AC06_set_knowledge_mode(self) -> None:
        init = init_module()
        table = '[knowledge]\ncommon_path = "x"\n\n[agents]\nmax_tool_calls = 1\n'
        self.assertEqual(
            init.set_knowledge_mode(table, "apps"),
            '[knowledge]\nmode = "apps"\ncommon_path = "x"\n\n[agents]\nmax_tool_calls = 1\n',
        )
        self.assertEqual(init.set_knowledge_mode(table, "common"), table)
        self.assertEqual(
            init.set_knowledge_mode('a = 1\n[knowledge]\n  mode="common" # c\n', "apps"),
            'a = 1\n[knowledge]\nmode = "apps"\n',
        )
        self.assertEqual(
            init.set_knowledge_mode('a = 1\n[knowledge]\nmode = "apps"\n', "apps"),
            'a = 1\n[knowledge]\nmode = "apps"\n',
        )
        self.assertEqual(
            init.set_knowledge_mode("a = 1", "apps"), 'a = 1\n\n[knowledge]\nmode = "apps"\n'
        )
        self.assertEqual(
            init.set_knowledge_mode('[other]\nmode = "x"\n', "apps"),
            '[other]\nmode = "x"\n\n[knowledge]\nmode = "apps"\n',
        )
        for text in ('[knowledge]\nmode = "apps"\n', "a = 1\n"):
            self.assertEqual(
                tomllib.loads(init.set_knowledge_mode(text, "apps"))["knowledge"]["mode"], "apps"
            )

    def test_CLI_INIT_AC06_namespace_package_counts_as_module(self) -> None:
        # Owner default (2026-12-01): a folder with .py files but no __init__.py
        # is a PEP 420 package, so it is a module.
        files: dict[str, str | bytes] = {
            "requirements.txt": "fastapi==0.135.1\n",
            "app/main.py": "x = 1\n",
            "app/agents/z.py": "x = 1\n",
            "app/agents/deep/a.py": "x = 1\n",
            "app/widgets/w.js": "x\n",
        }
        with temp_dir() as tmp:
            root = write_files(tmp / "svc", files)
            payload = self.init_ok(root, "--knowledge", "apps")
            self.assertEqual(self.modules(payload), {"agents": ("app/agents", "app/agents/z.py")})

    def test_CLI_INIT_AC06_route_group_clash_is_named_group(self) -> None:
        # Owner default (2026-12-01): `(x)` clashing with folder `x` is `x-group`.
        mod = importlib.import_module("specone.modules")
        names = mod._names([("app", "(auth)"), ("app", "auth"), ("app", "(shop)")])
        self.assertEqual(
            names,
            {("app", "auth"): "auth", ("app", "(auth)"): "auth-group", ("app", "(shop)"): "shop"},
        )

    def test_CLI_INIT_AC06_module_names_stay_stable_on_rerun(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            self.init_ok(root, "--knowledge", "apps")
            write_files(root, {"apps/blog/apps.py": "x = 1\n"})
            second = self.init_ok(root, "--knowledge", "apps")
            rows = {m["name"]: m["path"] for m in second["modules"]}
            self.assertEqual(rows["blog"], "blog")
            self.assertEqual(rows["apps-blog"], "apps/blog")
            self.assertEqual(second["created"], [module_file("proj", "apps-blog")])
            text = (root / module_file("proj", "apps-blog")).read_text(encoding="utf-8")
            self.assertIn("paths: [apps/blog/**]", text)

    def test_CLI_INIT_AC06_unknown_mode_warns(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            self.init_ok(root)
            config = (root / CONFIG).read_text(encoding="utf-8")
            (root / CONFIG).write_text(config.replace('mode = "common"', 'mode = "app"'))
            payload = self.init_ok(root)
            self.assertEqual(payload["knowledge_mode"], "common")
            self.assertIn(("knowledge_mode_invalid", None), self.warning_keys(payload))

    def test_CLI_INIT_AC06_bad_mode_exit_2(self) -> None:
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", DJANGO)
            code, _out, _err = run_cli(["--root", str(root), "init", "--knowledge", "mixed"])
            self.assertEqual(code, 2)
            self.assertFalse((root / ".specone").exists())


class LocalStateFolderTests(InitTestCase):
    """CLI-INIT-AC02 (D0045): `.specone/state/` holds only local working files."""

    def test_CLI_INIT_AC02_gitignore_ignores_local_state_folder(self) -> None:
        # CLI-INIT-AC02 (D0045): `.specone/state/` holds only local working files.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"pyproject.toml": '[project]\nname = "p"\n'})
            self.init_ok(root)
            lines = (root / ".specone/.gitignore").read_text(encoding="utf-8").splitlines()
            self.assertIn("state/", lines)
            self.assertFalse((root / ".specone/metrics").exists())


class ClaudeDenyRulesTests(InitTestCase):
    """SECRET-GUARD-AC04: init adds the secret deny rules for Claude Code."""

    def project(self, tmp: Path) -> Path:
        return write_files(tmp / "proj", {"pyproject.toml": '[project]\nname = "p"\n'})

    def deny(self, root: Path) -> list[str]:
        data = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
        rules: list[str] = data["permissions"]["deny"]
        return rules

    def test_SECRET_GUARD_AC04_tools_claude_writes_read_and_edit_rules(self) -> None:
        from specone.secrets import DENYLIST

        with temp_dir() as tmp:
            root = self.project(tmp)
            payload = self.init_ok(root, "--tools", "claude")
            rules = self.deny(root)
            # SECRET-GUARD-AC04 (amended with SECRET-LIST-AC08): a name pattern as
            # it is, a path pattern under `**/`, a folder pattern as `**/<folder>/**`.
            for pattern in DENYLIST:
                if pattern.endswith("/"):
                    form = f"**/{pattern}**"
                elif "/" in pattern:
                    form = f"**/{pattern}"
                else:
                    form = pattern
                self.assertIn(f"Read({form})", rules)
                self.assertIn(f"Edit({form})", rules)
            for rule in ("Read(.env)", "Read(**/.kube/config)", "Edit(**/.ssh/**)"):
                self.assertIn(rule, rules)
            self.assertEqual(len(rules), 2 * len(DENYLIST))
            self.assertIn(".claude/settings.json", payload["created"])
            again = self.init_ok(root, "--tools", "claude")
            self.assertNotIn(".claude/settings.json", again["created"] + again["updated"])

    def test_SECRET_GUARD_AC04_added_entries_get_rules(self) -> None:
        # SECRET-GUARD-AC04 (amended): each adding `[secrets] files` entry gets its
        # Read and Edit rules after the built-in ones; a `!` entry gets none.
        with temp_dir() as tmp:
            root = self.project(tmp)
            write_files(
                root,
                {".specone/config.toml": '[secrets]\nfiles = ["certs/", "!pip.conf"]\n'},
            )
            self.init_ok(root, "--tools", "claude")
            rules = self.deny(root)
            self.assertEqual(rules[-2:], ["Read(**/certs/**)", "Edit(**/certs/**)"])
            self.assertFalse(any("!" in rule for rule in rules))

    def test_SECRET_GUARD_AC04_existing_settings_are_kept(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            mine = {
                "model": "x",
                "permissions": {"deny": ["Bash(rm:*)"], "allow": ["Read(src/**)"]},
            }
            write_files(root, {".claude/settings.json": json.dumps(mine)})
            payload = self.init_ok(root)
            data = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertEqual(data["model"], "x")
            self.assertEqual(data["permissions"]["allow"], ["Read(src/**)"])
            self.assertEqual(data["permissions"]["deny"][0], "Bash(rm:*)")
            self.assertIn("Read(.env)", data["permissions"]["deny"])
            self.assertIn(".claude/settings.json", payload["updated"])

    def test_SECRET_GUARD_AC04_invalid_settings_left_alone(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            write_files(root, {".claude/settings.json": "{not json"})
            payload = self.init_ok(root)
            self.assertEqual((root / ".claude/settings.json").read_text(), "{not json")
            self.assertIn("claude_settings_invalid", [w["code"] for w in payload["warnings"]])

    def test_SECRET_GUARD_AC04_no_claude_no_file(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            self.init_ok(root, "--tools", "codex")
            self.assertFalse((root / ".claude/settings.json").exists())


class PromptSuggestionTests(InitTestCase):
    """INIT-SUGGEST: init turns Claude Code prompt suggestions on."""

    def project(self, tmp: Path) -> Path:
        return write_files(tmp / "proj", {"pyproject.toml": '[project]\nname = "p"\n'})

    def settings(self, root: Path) -> dict[str, Any]:
        data: dict[str, Any] = json.loads(
            (root / ".claude/settings.json").read_text(encoding="utf-8")
        )
        return data

    def test_INIT_SUGGEST_AC01_new_file_turns_it_on(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            payload = self.init_ok(root, "--tools", "claude")
            self.assertIs(self.settings(root)["promptSuggestionEnabled"], True)
            self.assertIn(".claude/settings.json", payload["created"])

    def test_INIT_SUGGEST_AC01_existing_file_gets_key_and_keeps_others(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            self.init_ok(root, "--tools", "claude")
            data = self.settings(root)
            del data["promptSuggestionEnabled"]
            data["model"] = "x"
            (root / ".claude/settings.json").write_text(json.dumps(data), encoding="utf-8")
            payload = self.init_ok(root, "--tools", "claude")
            after = self.settings(root)
            self.assertIs(after["promptSuggestionEnabled"], True)
            self.assertEqual(after["model"], "x")
            self.assertEqual(after["permissions"], data["permissions"])
            self.assertIn(".claude/settings.json", payload["updated"])

    def test_INIT_SUGGEST_AC01_other_tools_get_no_file(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            self.init_ok(root, "--tools", "codex")
            self.assertFalse((root / ".claude/settings.json").exists())

    def test_INIT_SUGGEST_AC02_existing_choice_is_kept(self) -> None:
        for value in (True, False):
            with temp_dir() as tmp:
                root = self.project(tmp)
                self.init_ok(root, "--tools", "claude")
                data = self.settings(root)
                data["promptSuggestionEnabled"] = value
                text = json.dumps(data)
                (root / ".claude/settings.json").write_text(text, encoding="utf-8")
                payload = self.init_ok(root, "--tools", "claude")
                self.assertEqual((root / ".claude/settings.json").read_text(), text)
                self.assertNotIn(".claude/settings.json", payload["updated"])

    def test_INIT_SUGGEST_AC02_not_object_or_symlink_left_alone(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            write_files(root, {".claude/settings.json": "[1]"})
            payload = self.init_ok(root)
            self.assertEqual((root / ".claude/settings.json").read_text(), "[1]")
            self.assertIn("claude_settings_invalid", [w["code"] for w in payload["warnings"]])
        with temp_dir() as tmp:
            root = self.project(tmp)
            write_files(root, {"real.json": "{}"})
            (root / ".claude").mkdir()
            (root / ".claude/settings.json").symlink_to(root / "real.json")
            self.init_ok(root)
            self.assertEqual((root / "real.json").read_text(), "{}")


class PromptGuidanceTests(InitTestCase):
    """CLI-PROMPT-SUGGESTIONS-AC01: verified native prompt-use guidance."""

    def project(self, tmp: Path) -> Path:
        return write_files(tmp / "proj", {"pyproject.toml": '[project]\nname = "p"\n'})

    def test_CLI_PROMPT_SUGGESTIONS_AC01_selected_tools_have_native_guidance(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            write_files(
                root,
                {
                    ".codex/config.toml": 'model = "x"\n',
                    ".github/copilot-instructions.md": "# Existing instructions\n",
                },
            )
            codex_settings = (root / ".codex/config.toml").read_bytes()
            copilot_settings = (root / ".github/copilot-instructions.md").read_bytes()

            payload = self.init_ok(root, "--tools", "codex,copilot")
            self.assertIn("prompt_guidance", payload)
            guidance = payload["prompt_guidance"]
            self.assertEqual({item["tool"] for item in guidance}, {"codex", "copilot"})
            by_tool = {item["tool"]: item for item in guidance}
            self.assertIn("starter prompts", by_tool["codex"]["guidance"].lower())
            self.assertEqual(
                by_tool["codex"]["docs_url"], "https://developers.openai.com/codex/cli/"
            )
            self.assertIn("interactive", by_tool["copilot"]["guidance"].lower())
            self.assertEqual(
                by_tool["copilot"]["docs_url"],
                "https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli",
            )
            self.assertEqual((root / ".codex/config.toml").read_bytes(), codex_settings)
            self.assertEqual(
                (root / ".github/copilot-instructions.md").read_bytes(), copilot_settings
            )

            code, report, error = run_cli(["--root", str(root), "init", "--tools", "codex,copilot"])
            self.assertEqual(code, 0, error or report)
            self.assertIn(by_tool["codex"]["docs_url"], report)
            self.assertIn(by_tool["copilot"]["docs_url"], report)
            self.assertIn("starter prompts", report.lower())
            self.assertIn("interactive", report.lower())

    def test_CLI_PROMPT_SUGGESTIONS_AC01_recorded_and_explicit_selection(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            self.init_ok(root, "--tools", "codex")
            for args, expected in [
                ((), ["codex"]),
                (("--tools", "copilot"), ["copilot"]),
                (("--tools", "cursor"), []),
            ]:
                with self.subTest(args=args):
                    payload = self.init_ok(root, "--dry-run", *args)
                    self.assertEqual([row["tool"] for row in payload["prompt_guidance"]], expected)

    def test_CLI_PROMPT_SUGGESTIONS_AC01_unselected_tools_and_dry_run(self) -> None:
        with temp_dir() as tmp:
            root = self.project(tmp)
            payload = self.init_ok(root, "--tools", "claude,cursor")
            self.assertIn("prompt_guidance", payload)
            self.assertEqual(payload["prompt_guidance"], [])
            code, report, error = run_cli(["--root", str(root), "init", "--tools", "claude,cursor"])
            self.assertEqual(code, 0, error or report)
            self.assertNotIn("developers.openai.com/codex/cli", report)
            self.assertNotIn("docs.github.com/en/copilot", report)

        with temp_dir() as tmp:
            root = self.project(tmp)
            write_files(
                root,
                {
                    ".codex/config.toml": 'model = "x"\n',
                    ".github/copilot-instructions.md": "# Existing instructions\n",
                },
            )
            before = snapshot(root)
            payload = self.init_ok(root, "--tools", "codex,copilot", "--dry-run")
            self.assertEqual(len(payload["prompt_guidance"]), 2)
            self.assertEqual(snapshot(root), before)


# INIT-UNREAD-SETTINGS-AC01: the config keys the CLI or the skills read, as
# "table.key" (top-level keys alone). `[[apps]]` is listed as "apps".
READ_KEYS = frozenset(
    {
        "specs_dir",
        "tools",
        "apps",
        "quick.max_acs",
        "quick.max_apps",
        "quick.max_files",
        "quick.allow_new_dependencies",
        "reviewers.spec",
        "size.max_acs",
        "size.max_estimated_files",
        "size.max_apps",
        "knowledge.mode",
        "knowledge.common_path",
        "knowledge.file_token_budget",
        "agents.max_context_tokens",
        "agents.max_tool_calls",
        "models.default",
        "models.light",
    }
)
# Not read, but kept in new configs (stable contract, docs/contract.md).
KEPT_UNREAD_KEYS = frozenset({"reviewers.code"})
# The config text `specone init` wrote before INIT-UNREAD-SETTINGS, with the
# four settings nothing reads.
OLD_CONFIG = """\
# specone configuration. Written by `specone init`; see docs/guide.md.
autonomy = "balanced"  # Not read by specone yet; kept for a later version.
specs_dir = "specs/features"

[[apps]]
name = "proj"
path = "."
kind = "backend-api"

[quick]
max_acs = 2
max_apps = 1
max_files = 3
allow_new_dependencies = false

[reviewers]
spec = "self"
code = "self"  # Not read by specone yet; kept for a later version.

[size]
max_acs = 7
max_estimated_files = 15
max_apps = 1

# Not read by specone yet; kept for a later version.
[dependencies]
require_approval = true
min_release_age_days = 14
allowed_licenses = ["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC"]

[knowledge]
mode = "common"
common_path = ".specone/knowledge/common"
file_token_budget = 1500

[agents]
max_context_tokens = 40000
max_tool_calls = 60
max_failed_attempts = 3  # Not read by specone yet; kept for a later version.

[models]
default = "inherit"
light = "sonnet"
"""
# Each unread key and a pattern its warning message must match.
UNREAD_KEY_PATTERNS = {
    "autonomy": r"\bautonomy\b",
    "reviewers.code": r"reviewers\]?\s*\.?\s*code\b",
    "dependencies": r"\bdependencies\b",
    "agents.max_failed_attempts": r"\bmax_failed_attempts\b",
}


def flat_keys(config: Mapping[str, Any]) -> set[str]:
    """Flattens a parsed config to "table.key" names (top-level keys alone).

    Args:
        config: The config parsed with tomllib.

    Returns:
        The key names; an array of tables such as `[[apps]]` is one name.
    """
    keys: set[str] = set()
    for key, value in config.items():
        if isinstance(value, dict):
            keys.update(f"{key}.{sub}" for sub in value)
        else:
            keys.add(key)
    return keys


class UnreadWarningsMixin:
    """Shared helpers for the unread-setting warning tests (not a TestCase)."""

    def project(self, tmp: Path, config: str | None = None, name: str = "proj") -> Path:
        files = {"pyproject.toml": '[project]\nname = "proj"\n'}
        if config is not None:
            files[CONFIG] = config
        return write_files(tmp / name, files)

    def unread(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        return [w for w in payload["warnings"] if w["code"] == "unread_setting"]

    def matching(self, warnings: list[str], key: str) -> list[str]:
        return [m for m in warnings if re.search(UNREAD_KEY_PATTERNS[key], m)]


class UnreadSettingsTests(UnreadWarningsMixin, InitTestCase):
    """INIT-UNREAD-SETTINGS-AC01, AC02: no unread settings written; old ones warned."""

    def test_INIT_UNREAD_SETTINGS_AC01_new_config_holds_only_read_keys(self) -> None:
        # INIT-UNREAD-SETTINGS-AC01: a new config has no autonomy, no
        # [dependencies] and no [agents] max_failed_attempts; every written key
        # is in READ_KEYS (or is the kept [reviewers] code).
        for extra in ((), ("--knowledge", "apps", "--tools", "codex")):
            with self.subTest(args=extra), temp_dir() as tmp:
                root = self.project(tmp)
                self.init_ok(root, *extra)
                config = self.config(root)
                self.assertNotIn("autonomy", config)
                self.assertNotIn("dependencies", config)
                self.assertNotIn("max_failed_attempts", config.get("agents", {}))
                written = flat_keys(config)
                self.assertEqual(written - READ_KEYS - KEPT_UNREAD_KEYS, set())
                self.assertIn("reviewers.code", written)

    def test_INIT_UNREAD_SETTINGS_AC02_old_config_warned_per_key_json(self) -> None:
        # INIT-UNREAD-SETTINGS-AC02 as amended by INIT-DEFAULT-QUIET-AC01 and
        # INIT-DEFAULT-QUIET-AC02: plain init on an old config leaves the file
        # byte-identical and gives one unread_setting warning per key that has
        # no default (autonomy, [dependencies], [agents] max_failed_attempts);
        # OLD_CONFIG's `[reviewers] code = "self"` is init's own value: no warning.
        with temp_dir() as tmp:
            root = self.project(tmp, OLD_CONFIG)
            before = (root / CONFIG).read_bytes()
            payload = self.init_ok(root)
            self.assertEqual((root / CONFIG).read_bytes(), before)
            self.assertIn(CONFIG, payload["skipped"])
            found = self.unread(payload)
            self.assertEqual(len(found), 3, found)
            for warning in found:
                self.assertIsNone(warning["app"])
                self.assertEqual(warning["files"], [CONFIG])
                self.assertIn("no effect", warning["message"].lower())
            messages = [w["message"] for w in found]
            for key in UNREAD_KEY_PATTERNS:
                want = 0 if key == "reviewers.code" else 1
                with self.subTest(key=key):
                    self.assertEqual(len(self.matching(messages, key)), want, messages)

    def test_INIT_UNREAD_SETTINGS_AC02_old_config_warned_in_text_output(self) -> None:
        # INIT-UNREAD-SETTINGS-AC02 as amended by INIT-DEFAULT-QUIET-AC01 and
        # INIT-DEFAULT-QUIET-AC02: the text output names each warned key too,
        # and not the default `[reviewers] code = "self"`.
        with temp_dir() as tmp:
            root = self.project(tmp, OLD_CONFIG)
            before = (root / CONFIG).read_bytes()
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertEqual((root / CONFIG).read_bytes(), before)
            lines = [ln for ln in out.splitlines() if "warning: unread_setting:" in ln]
            self.assertEqual(len(lines), 3, out)
            for key in UNREAD_KEY_PATTERNS:
                want = 0 if key == "reviewers.code" else 1
                with self.subTest(key=key):
                    self.assertEqual(len(self.matching(lines, key)), want, lines)

    def test_INIT_UNREAD_SETTINGS_AC02_only_present_keys_warned(self) -> None:
        # INIT-UNREAD-SETTINGS-AC02: only the unread keys the file has are named.
        partial = (
            'autonomy = "careful"\nspecs_dir = "specs/features"\n\n'
            "[agents]\nmax_tool_calls = 60\nmax_failed_attempts = 3\n"
        )
        with temp_dir() as tmp:
            root = self.project(tmp, partial)
            payload = self.init_ok(root)
            self.assertEqual((root / CONFIG).read_text(encoding="utf-8"), partial)
            messages = [w["message"] for w in self.unread(payload)]
            self.assertEqual(len(messages), 2, messages)
            self.assertEqual(len(self.matching(messages, "autonomy")), 1, messages)
            self.assertEqual(
                len(self.matching(messages, "agents.max_failed_attempts")), 1, messages
            )

    def test_INIT_UNREAD_SETTINGS_AC02_config_without_unread_keys_not_warned(self) -> None:
        # INIT-UNREAD-SETTINGS-AC02: no unread key, no unread_setting warning.
        with temp_dir() as tmp:
            root = self.project(tmp, 'specs_dir = "specs/features"\n')
            payload = self.init_ok(root)
            self.assertEqual(self.unread(payload), [])

    def test_INIT_UNREAD_SETTINGS_AC02_bad_toml_handled_as_today(self) -> None:
        # INIT-UNREAD-SETTINGS-AC02: a config that does not parse still ends
        # init with exit 1 and the invalid TOML error; the file is unchanged.
        with temp_dir() as tmp:
            root = self.project(tmp, "autonomy = [\n")
            code, payload = self.init(root)
            self.assertEqual(code, 1, payload)
            self.assertIs(payload["ok"], False)
            self.assertIn("invalid TOML", payload["error"])
            self.assertEqual((root / CONFIG).read_text(encoding="utf-8"), "autonomy = [\n")


# INIT-DEFAULT-QUIET-AC02: `[reviewers] code` values that differ from init's
# own value in any way, as TOML literals (built from the default where the
# difference is letter case or type).
def changed_code_values(default: str) -> dict[str, str]:
    """Builds TOML values for `[reviewers] code` that are not init's own value.

    Args:
        default: The value init writes for `[reviewers] code`.

    Returns:
        A label for each case and the TOML literal to write.
    """
    upper = default.upper() if default.upper() != default else default.lower()
    title = default[:1].swapcase() + default[1:]
    return {
        "another string": json.dumps("agent" if default != "agent" else "human"),
        "other case (upper)": json.dumps(upper),
        "other case (first letter)": json.dumps(title),
        "integer": "1",
        "boolean": "true",
        "list holding the default": f"[{json.dumps(default)}]",
        "table": f"{{ name = {json.dumps(default)} }}",
    }


# INIT-DEFAULT-QUIET-AC02: the other unread keys, each as a config snippet
# (top-level lines, then tables) that init never writes.
OTHER_UNREAD = {
    "autonomy": ('autonomy = "balanced"\n', ""),
    "dependencies": ("", "\n[dependencies]\nrequire_approval = true\n"),
    "agents.max_failed_attempts": ("", "\n[agents]\nmax_failed_attempts = 3\n"),
}


class InitDefaultQuietTests(UnreadWarningsMixin, InitTestCase):
    """INIT-DEFAULT-QUIET-AC01, AC02: init's own `[reviewers] code` is not warned about."""

    def init_default(self, tmp: Path) -> str:
        """Reads the `[reviewers] code` value init itself writes on a new project.

        Args:
            tmp: A temporary folder.

        Returns:
            The value from the config init wrote (so the tests cannot drift).
        """
        root = self.project(tmp, name="fresh")
        self.init_ok(root)
        value = self.config(root).get("reviewers", {}).get("code")
        self.assertIsInstance(value, str, "init no longer writes [reviewers] code")
        return str(value)

    def config_text(self, code_literal: str | None, *others: str) -> str:
        """Builds a config with the given `[reviewers] code` and other unread keys.

        Args:
            code_literal: The TOML value for `[reviewers] code`, or None to leave it out.
            *others: Keys of OTHER_UNREAD to add.

        Returns:
            The config text.
        """
        top = "".join(OTHER_UNREAD[k][0] for k in others)
        text = top + 'specs_dir = "specs/features"\n\n[reviewers]\nspec = "self"\n'
        if code_literal is not None:
            text += f"code = {code_literal}\n"
        return text + "".join(OTHER_UNREAD[k][1] for k in others)

    def test_INIT_DEFAULT_QUIET_AC01_init_value_not_warned_json(self) -> None:
        # INIT-DEFAULT-QUIET-AC01: a config holding init's own [reviewers] code
        # (read from what init writes) gives no unread_setting in --json; the
        # file stays byte-identical.
        with temp_dir() as tmp:
            default = self.init_default(tmp)
            root = self.project(tmp, self.config_text(json.dumps(default)))
            before = (root / CONFIG).read_bytes()
            payload = self.init_ok(root)
            self.assertEqual((root / CONFIG).read_bytes(), before)
            self.assertEqual(self.unread(payload), [], payload["warnings"])

    def test_INIT_DEFAULT_QUIET_AC01_init_value_not_warned_text(self) -> None:
        # INIT-DEFAULT-QUIET-AC01: the text output has no unread_setting line
        # for init's own [reviewers] code.
        with temp_dir() as tmp:
            default = self.init_default(tmp)
            root = self.project(tmp, self.config_text(json.dumps(default)))
            before = (root / CONFIG).read_bytes()
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertEqual((root / CONFIG).read_bytes(), before)
            lines = [ln for ln in out.splitlines() if "warning: unread_setting:" in ln]
            self.assertEqual(lines, [], out)

    def test_INIT_DEFAULT_QUIET_AC01_rerun_on_own_config_is_quiet(self) -> None:
        # INIT-DEFAULT-QUIET-AC01: init run again on the config it wrote gives
        # no unread_setting warning, in --json and in text.
        with temp_dir() as tmp:
            root = self.project(tmp)
            self.init_ok(root)
            before = (root / CONFIG).read_bytes()
            payload = self.init_ok(root)
            self.assertEqual(self.unread(payload), [], payload["warnings"])
            code, out, _err = run_cli(["--root", str(root), "init"])
            self.assertEqual(code, 0, out)
            self.assertNotIn("warning: unread_setting:", out)
            self.assertEqual((root / CONFIG).read_bytes(), before)

    def test_INIT_DEFAULT_QUIET_AC02_changed_code_warned_once(self) -> None:
        # INIT-DEFAULT-QUIET-AC02: a [reviewers] code that differs in any way
        # (another string, other letter case, not a string) warns once, in
        # --json and in text; the file is never changed.
        with temp_dir() as tmp:
            default = self.init_default(tmp)
            for index, (label, literal) in enumerate(changed_code_values(default).items()):
                with self.subTest(case=label, value=literal):
                    root = self.project(tmp, self.config_text(literal), name=f"p{index}")
                    before = (root / CONFIG).read_bytes()
                    found = self.unread(self.init_ok(root))
                    self.assertEqual(len(found), 1, found)
                    self.assertEqual(found[0]["files"], [CONFIG])
                    self.assertIsNone(found[0]["app"])
                    messages = [w["message"] for w in found]
                    self.assertEqual(len(self.matching(messages, "reviewers.code")), 1, messages)
                    code, out, _err = run_cli(["--root", str(root), "init"])
                    self.assertEqual(code, 0, out)
                    lines = [ln for ln in out.splitlines() if "warning: unread_setting:" in ln]
                    self.assertEqual(len(lines), 1, out)
                    self.assertEqual(len(self.matching(lines, "reviewers.code")), 1, lines)
                    self.assertEqual((root / CONFIG).read_bytes(), before)

    def test_INIT_DEFAULT_QUIET_AC02_default_code_plus_one_key_one_warning(self) -> None:
        # INIT-DEFAULT-QUIET-AC02: the default code plus one other unread key
        # (autonomy, [dependencies] or [agents] max_failed_attempts) gives
        # exactly one warning, for that key, in --json and in text.
        with temp_dir() as tmp:
            default = self.init_default(tmp)
            for index, key in enumerate(OTHER_UNREAD):
                with self.subTest(key=key):
                    text = self.config_text(json.dumps(default), key)
                    root = self.project(tmp, text, name=f"k{index}")
                    before = (root / CONFIG).read_bytes()
                    messages = [w["message"] for w in self.unread(self.init_ok(root))]
                    self.assertEqual(len(messages), 1, messages)
                    self.assertEqual(len(self.matching(messages, key)), 1, messages)
                    self.assertEqual(self.matching(messages, "reviewers.code"), [], messages)
                    code, out, _err = run_cli(["--root", str(root), "init"])
                    self.assertEqual(code, 0, out)
                    lines = [ln for ln in out.splitlines() if "warning: unread_setting:" in ln]
                    self.assertEqual(len(lines), 1, out)
                    self.assertEqual(len(self.matching(lines, key)), 1, lines)
                    self.assertEqual((root / CONFIG).read_bytes(), before)

    def test_INIT_DEFAULT_QUIET_AC02_changed_code_and_other_keys_all_warned(self) -> None:
        # INIT-DEFAULT-QUIET-AC02: a changed code plus the three other keys
        # warns once for each of the four keys, exactly as before.
        with temp_dir() as tmp:
            root = self.project(tmp, self.config_text('"agent"', *OTHER_UNREAD))
            before = (root / CONFIG).read_bytes()
            messages = [w["message"] for w in self.unread(self.init_ok(root))]
            self.assertEqual(len(messages), 4, messages)
            for key in UNREAD_KEY_PATTERNS:
                with self.subTest(key=key):
                    self.assertEqual(len(self.matching(messages, key)), 1, messages)
            self.assertEqual((root / CONFIG).read_bytes(), before)

    def test_INIT_DEFAULT_QUIET_AC01_cli_json_doc_says_default_skipped(self) -> None:
        # INIT-DEFAULT-QUIET-AC01: docs/cli-json.md, in the specone.init/1 row,
        # says the unread_setting warning skips init's own default.
        doc = (REPO / "docs" / "cli-json.md").read_text(encoding="utf-8")
        rows = [ln for ln in doc.splitlines() if ln.startswith("| `specone.init/1`")]
        self.assertEqual(len(rows), 1, "no specone.init/1 row in docs/cli-json.md")
        after = rows[0].split("unread_setting", 1)
        self.assertEqual(len(after), 2, "the specone.init/1 row does not name unread_setting")
        self.assertRegex(
            after[1],
            r"(?i)init's own default",
            "docs/cli-json.md: the unread_setting text must say it skips init's own default",
        )


class CompletionGuidanceTests(InitTestCase):
    def test_selected_commands(self) -> None:
        # covers: CLI-SHELL-COMPLETION-AC01, CLI-SHELL-COMPLETION-AC02, CLI-SHELL-COMPLETION-AC03
        for selection in ("codex", "copilot", "copilot,codex", "claude", "cursor", ""):
            with self.subTest(selection=selection), temp_dir() as tmp:
                root = write_files(tmp / "proj", {"pyproject.toml": "[project]\n"})
                args = ["--tools", selection] if selection else []
                data = self.init_ok(root, *args)
                expected = {name for name in selection.split(",") if name in ("codex", "copilot")}
                rows = data.get("completion_guidance")
                self.assertCountEqual(
                    rows or [],
                    [{"tool": n, "command": f"{n} completion <shell>"} for n in expected],
                )
                self.assertIsInstance(rows, list)
                code, report, err = run_cli(["--root", str(root), "init"])
                self.assertEqual(code, 0, err)
                for name in ("codex", "copilot"):
                    self.assertEqual(
                        report.count(f"{name} completion <shell>"), int(name in expected)
                    )
                if expected:
                    self.assertIn("source", report)
                    self.assertIn("script", report)
                    self.assertEqual(
                        self.init_ok(root, "--tools", "cursor", "--dry-run")["completion_guidance"],
                        [],
                    )

    def test_shell_untouched(self) -> None:
        # covers: CLI-SHELL-COMPLETION-AC04
        from unittest.mock import patch

        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"pyproject.toml": "[project]\n"})
            home = write_files(tmp / "home", {".zshrc": "# mine", ".bashrc": "# bash"})
            before = snapshot(home)
            with (
                patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}),
                patch.object(subprocess, "Popen", wraps=subprocess.Popen) as launch,
            ):
                for args in (["--dry-run"], []):
                    data = self.init_ok(root, "--tools", "codex,copilot", *args)
                    self.assertEqual(snapshot(home), before)
                    self.assertFalse(
                        any("completion" in str(call.args) for call in launch.call_args_list)
                    )
                    self.assertEqual(len(data.get("completion_guidance", [])), 2)


if __name__ == "__main__":
    unittest.main()
