"""Tests for the plugin's skill files (spec: PLUGIN-BASE).

Every test name carries the AC it covers. The shared skill blocks are
defined once, as fenced `text shared:<name>` blocks in the PLUGIN-BASE spec;
each `SKILL.md` keeps an exact copy (Agent Skills stand alone). Copies are
compared with all whitespace collapsed, so line breaks may differ.
"""

from __future__ import annotations

import io
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from specone import __version__
from specone.frontmatter import parse_frontmatter
from specone.secrets import DENYLIST
from tests.flow_support import with_parts
from tests.support import POSIX_ONLY, script_argv

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
SKILLS = REPO / "plugin" / "skills"
SPEC = REPO / "specs" / "features" / "plugin-base" / "spec.md"
PLUGIN = REPO / "plugin"
MANIFEST = PLUGIN / ".claude-plugin" / "plugin.json"
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"
PLUGIN_BIN = PLUGIN / "cli" / "bin" / "specone"
ROOT_LAUNCHER = REPO / "specone"
PYTHON_LINK = "https://www.python.org/downloads/"
NEEDS_PYTHON = (
    "specone needs Python 3.11 or newer: install it from https://www.python.org/downloads/ (found: "
)
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
AGENT_SKILLS_FIELDS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}
CLAUDE_CODE_FIELDS = {"argument-hint", "user-invocable", "disable-model-invocation"}
COPY_IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", ".ruff_cache", ".mypy_cache", ".coverage", ".coverage.*", "tests"
)

BLOCK_RE = re.compile(r"^[ \t]*```text shared:(\S+)\n(.*?)^[ \t]*```", re.MULTILINE | re.DOTALL)
FRONT_MATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
EVERY_SKILL = ("find-cli", "python-check", "secret-files")
# OWNER-COMMANDS-AC02: the owner's skills only run one command when they load.
OWNER_SKILLS = ("approve", "waive", "accept")
# Skills that ask the user a question about a spec (PLUGIN-BASE-AC06). Init
# has no spec ID yet; help and status ask nothing.
ASKS_ABOUT_SPEC = (
    "spec",
    "plan",
    "implement",
    "review",
    "verify",
    "done",
    "fix",
    "security",
)


SECRET_LIST_RE = re.compile(
    r"`\.env`, `\.env\.\*`,.*?the `\[secrets\] files` entries in `\.specone/config\.toml`",
    re.DOTALL,
)


def without_list(text: str) -> str:
    """Replaces the secret-file list with one word (amended by SECRET-RULE-ONE-AC01).

    The list part of the `secret-files` block is checked against
    `scripts/blocks/secret-files.md` (SECRET-RULE-ONE-AC03), not against the
    PLUGIN-BASE spec block; the words around it still match the block.
    """
    return SECRET_LIST_RE.sub("<secret-list>", text)


def normalize(text: str) -> str:
    """Collapses every run of whitespace into one space.

    Args:
        text: Any text.

    Returns:
        The text with whitespace collapsed and the ends stripped.
    """
    return " ".join(text.split())


def shared_blocks() -> dict[str, str]:
    """Reads the shared skill blocks from the PLUGIN-BASE spec.

    Returns:
        Block name to its normalized text.
    """
    text = SPEC.read_text(encoding="utf-8")
    return {name: normalize(body) for name, body in BLOCK_RE.findall(text)}


def skill_files() -> dict[str, str]:
    """Reads every plugin skill but the owner's (checked in test_owner_commands_skills).

    Returns:
        Skill folder name to the full text of its `SKILL.md`.
    """
    return {
        path.parent.name: path.read_text(encoding="utf-8")
        for path in sorted(SKILLS.glob("*/SKILL.md"))
        if path.parent.name not in OWNER_SKILLS
    }


def is_internal(text: str) -> bool:
    """Tells whether a skill is an internal step.

    Args:
        text: The full `SKILL.md` text.

    Returns:
        True when the front matter sets `user-invocable: false`.
    """
    match = FRONT_MATTER_RE.match(text)
    front = match.group(1) if match else ""
    return re.search(r"^user-invocable:\s*false\s*$", front, re.MULTILINE) is not None


def yaml_problems(text: str) -> list[str]:
    """Finds front matter values that a strict YAML parser rejects or cuts.

    Hosts such as Copilot CLI use a real YAML parser and do not load a skill
    that fails it; `parse_frontmatter` is more lenient. A plain (unquoted)
    value must hold no `: ` and no ` #`, must not end in `:` and must not
    start with a YAML indicator; a quoted value must end at its closing quote.

    Args:
        text: The full file text.

    Returns:
        One `<line number>: <problem>` per bad value; empty when all are fine.
    """
    match = FRONT_MATTER_RE.match(text)
    if match is None:
        return ["1: no front matter"]
    problems = []
    for number, line in enumerate(match.group(1).split("\n"), start=2):
        value = line.partition(":")[2].strip()
        if not value or value.startswith("["):
            continue
        if value[0] == '"':
            if not re.fullmatch(r'"(?:[^"\\]|\\.)*"', value):
                problems.append(f"{number}: broken double-quoted value")
        elif value[0] == "'":
            if not re.fullmatch(r"'(?:[^']|'')*'", value):
                problems.append(f"{number}: broken single-quoted value")
        elif re.search(r":\s|:$|\s#", value) or re.match(r"[,\]{}#&*!|>%@`]|[-?:](?:\s|$)", value):
            problems.append(f"{number}: quote this value for YAML: {value}")
    return problems


def skill_fields(text: str) -> tuple[dict[str, Any], dict[str, str]]:
    """Reads a skill's front matter with the CLI's own parser.

    `specone.frontmatter` has no nested mappings, so the one-level `metadata:`
    block (Agent Skills: string to string) is read here and the rest goes
    to `parse_frontmatter`.

    Args:
        text: The full `SKILL.md` text.

    Returns:
        The top-level fields and the `metadata` mapping.

    Raises:
        AssertionError: When the file has no front matter.
    """
    lines = text.splitlines()
    metadata: dict[str, str] = {}
    kept: list[str] = []
    in_metadata = False
    for line in lines:
        if in_metadata and line.startswith((" ", "\t")):
            key, _, value = line.strip().partition(":")
            metadata[key.strip()] = value.strip().strip("\"'")
            continue
        in_metadata = line.rstrip() == "metadata:"
        kept.append("metadata: _" if in_metadata else line)
    front = parse_frontmatter("\n".join(kept) + "\n")
    if front is None:
        raise AssertionError("no front matter")
    return dict(front.values), metadata


def string_values(value: Any) -> Iterator[str]:
    """Yields every string inside a JSON value.

    Args:
        value: A parsed JSON value.

    Yields:
        Each string, at any depth.
    """
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from string_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from string_values(item)


def python_path_dir(tmp: Path) -> Path:
    """Makes a folder that holds only a `python3` link to this Python.

    Args:
        tmp: A temporary folder.

    Returns:
        The folder, for use as `PATH`.
    """
    folder = tmp / "pybin"
    folder.mkdir()
    (folder / "python3").symlink_to(sys.executable)
    return folder


def run_with_path(
    argv: list[str], path: str, cwd: Path, *, as_given: bool = False
) -> subprocess.CompletedProcess[str]:
    """Runs a command with only the given `PATH` and no specone variables.

    Args:
        argv: The command.
        path: The `PATH` value.
        cwd: The working folder.
        as_given: Start `argv` exactly as given, not through Python: the
            POSIX tests of the launcher's shell part need the shell to run it.

    Returns:
        The finished process (text output).
    """
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"PYTHONPATH", "SPECONE_CLI", "CLAUDE_PLUGIN_ROOT", "PATH"}
    }
    env["PATH"] = path
    return subprocess.run(
        list(argv) if as_given else script_argv(argv, cwd),
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        timeout=60,
        check=False,
    )


class PluginFilesAC01Test(unittest.TestCase):
    """PLUGIN-BASE-AC01: marketplace and manifest follow the Claude Code docs."""

    def test_PLUGIN_BASE_AC01_marketplace_lists_specone_from_plugin_folder(self) -> None:
        # PLUGIN-BASE-AC01: name, owner.name and one entry specone with source ./plugin.
        data = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
        self.assertEqual(data["name"], "specone")
        self.assertTrue(data["owner"]["name"])
        self.assertEqual(len(data["plugins"]), 1)
        entry = data["plugins"][0]
        self.assertEqual((entry["name"], entry["source"]), ("specone", "./plugin"))

    def test_PLUGIN_BASE_AC01_manifest_fields_and_paths(self) -> None:
        # PLUGIN-BASE-AC01: name equals the entry; version, description, author.name;
        # no `..` or absolute paths; no engines; no bin/ folder; no CLAUDE.md.
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        entry = json.loads(MARKETPLACE.read_text(encoding="utf-8"))["plugins"][0]
        self.assertEqual(manifest["name"], entry["name"])
        self.assertTrue(NAME_RE.match(manifest["name"]))
        for key in ("version", "description"):
            self.assertTrue(manifest.get(key), key)
        self.assertTrue(manifest["author"]["name"])
        # A pinned `version` keeps git-marketplace users on that copy until it
        # changes, so it must move with the CLI (release rule in CONTRIBUTING).
        self.assertEqual(manifest["version"], __version__)
        project = tomllib.loads((CLI_DIR / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(project["project"]["version"], __version__)
        self.assertNotIn("engines", manifest)
        for value in string_values(manifest):
            with self.subTest(value=value):
                self.assertFalse(value.startswith("/"))
                self.assertNotIn("..", value.replace("\\", "/").split("/"))
        self.assertFalse((PLUGIN / "bin").exists(), "claude.ai and Cowork refuse a bin/ folder")
        self.assertFalse((PLUGIN / "CLAUDE.md").exists())
        # HOST-SUPERPOWERS-AC04, amended by NEXT-SUGGEST-AC05: hooks/ holds the
        # Superpowers companion hook and the next-step suggestion hook.
        self.assertEqual(
            sorted(p.name for p in (PLUGIN / "hooks").iterdir()),
            ["hooks.json", "next-suggest.js", "superpowers-plan.sh"],
        )

    @unittest.skipUnless(shutil.which("claude"), "claude CLI not on PATH")
    def test_PLUGIN_BASE_AC01_claude_plugin_validate_strict(self) -> None:
        # PLUGIN-BASE-AC01: Claude Code's own validator passes for both files.
        for target in (PLUGIN, REPO):
            with self.subTest(target=str(target)):
                proc = subprocess.run(
                    ["claude", "plugin", "validate", str(target), "--strict"],
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class BundledCliAC02Test(unittest.TestCase):
    """PLUGIN-BASE-AC02: the CLI ships inside the plugin; Python is checked first."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    @POSIX_ONLY
    def test_PLUGIN_BASE_AC02_missing_python_names_311_and_link(self) -> None:
        # PLUGIN-BASE-AC02: without python3 on PATH both launchers exit 2, name
        # Python 3.11 and the download link, and write no file.
        for script in (PLUGIN_BIN, ROOT_LAUNCHER):
            with self.subTest(script=script.name):
                work = self.tmp()
                empty = work / "empty-path"
                empty.mkdir()
                proc = run_with_path(
                    ["/bin/sh", str(script), "--version"], str(empty), work, as_given=True
                )
                out = proc.stdout + proc.stderr
                self.assertEqual(proc.returncode, 2, out)
                self.assertIn("Python 3.11", out)
                self.assertIn(PYTHON_LINK, out)
                self.assertEqual(sorted(p.name for p in work.iterdir()), ["empty-path"])

    def test_PLUGIN_BASE_AC02_old_python_names_311_and_link(self) -> None:
        # PLUGIN-BASE-AC02: Python older than 3.11 gets the CLI-CORE-AC01 message
        # plus the download link, before any specone code runs.
        # Owner decision 2026-12-23: exit 2, so the guard hook blocks.
        err = io.StringIO()
        with (
            mock.patch.object(sys, "version_info", (3, 10, 12, "final", 0)),
            mock.patch.object(sys, "stderr", err),
            self.assertRaises(SystemExit) as exit_info,
        ):
            runpy.run_path(str(PLUGIN_BIN), run_name="__main__")
        self.assertEqual(exit_info.exception.code, 2)
        self.assertEqual(err.getvalue(), NEEDS_PYTHON + "3.10)\n")

    @POSIX_ONLY
    def test_PLUGIN_BASE_AC02_old_python3_falls_back_to_newer_or_installed(self) -> None:
        # PLUGIN-BASE-AC02 (recheck round 1): stock macOS `python3` is 3.9; the plugin
        # CLI then uses `python3.11` (or newer) on PATH, else a `specone` on PATH
        # (a uv or pipx install), before it gives the version message.
        work = self.tmp()
        old = work / "old"
        old.mkdir()
        fake = old / "python3"
        fake.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        fake.chmod(0o755)
        newer = work / "newer"
        newer.mkdir()
        (newer / "python3.11").symlink_to(sys.executable)
        proc = run_with_path([str(PLUGIN_BIN), "--version"], f"{old}:{newer}", work, as_given=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), f"specone {__version__}")
        tool = work / "tool"
        tool.mkdir()
        (tool / "specone").write_text("#!/bin/sh\necho from-uv-tool\n", encoding="utf-8")
        (tool / "specone").chmod(0o755)
        proc = run_with_path([str(PLUGIN_BIN), "--version"], f"{old}:{tool}", work, as_given=True)
        self.assertEqual(proc.stdout.strip(), "from-uv-tool", proc.stderr)

    @POSIX_ONLY
    def test_PLUGIN_BASE_AC02_project_launcher_falls_back_to_specone_on_path(self) -> None:
        # PLUGIN-BASE-AC02 (v0.32 end review F1): the project launcher, like the
        # plugin launcher, uses a `specone` on PATH when it finds no Python 3.11+.
        work = self.tmp()
        launcher = work / "launcher"
        shutil.copyfile(CLI_DIR / "src" / "specone" / "templates" / "launcher.tmpl", launcher)
        old = work / "old"
        old.mkdir()
        (old / "python3").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (old / "python3").chmod(0o755)
        tool = work / "tool"
        tool.mkdir()
        (tool / "specone").write_text("#!/bin/sh\necho from-uv-tool\n", encoding="utf-8")
        (tool / "specone").chmod(0o755)
        proc = run_with_path(
            ["/bin/sh", str(launcher), "--version"], f"{old}:{tool}", work, as_given=True
        )
        self.assertEqual(proc.stdout.strip(), "from-uv-tool", proc.stderr)

    @POSIX_ONLY
    def test_PLUGIN_BASE_AC02_root_launcher_searches_like_plugin(self) -> None:
        # PLUGIN-BASE-AC02 (v0.32 final re-audit): the root launcher finds the same
        # Pythons as plugin/cli/bin/specone: with python3 3.9 and a good `python`
        # it runs, and with only an old one it names what it found.
        work = self.tmp()
        old = work / "old"
        old.mkdir()
        fake = old / "python3"
        fake.write_text("#!/bin/sh\necho 3.9\nexit 1\n", encoding="utf-8")
        fake.chmod(0o755)
        plain = work / "plain"
        plain.mkdir()
        (plain / "python").symlink_to(sys.executable)
        proc = run_with_path(
            [str(ROOT_LAUNCHER), "--version"], f"{old}:{plain}", work, as_given=True
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), f"specone {__version__}")
        proc = run_with_path([str(ROOT_LAUNCHER), "guard"], str(old), work, as_given=True)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, f"{NEEDS_PYTHON}python3 3.9)\n")

    @POSIX_ONLY
    def test_PLUGIN_BASE_AC02_finds_python_and_py_launcher(self) -> None:
        # PLUGIN-BASE-AC02 (owner decision 2026-12-23): with no python3.x, the
        # plugin CLI also tries `python` and `py -3` (python.org on Windows).
        work = self.tmp()
        plain = work / "plain"
        plain.mkdir()
        (plain / "python").symlink_to(sys.executable)
        launcher = work / "launcher"
        launcher.mkdir()
        fake_py = launcher / "py"
        fake_py.write_text(
            f'#!/bin/sh\n[ "$1" = "-3" ] || exit 9\nshift\nexec "{sys.executable}" "$@"\n',
            encoding="utf-8",
        )
        fake_py.chmod(0o755)
        for folder in (plain, launcher):
            with self.subTest(folder=folder.name):
                proc = run_with_path(
                    [str(PLUGIN_BIN), "--version"], str(folder), work, as_given=True
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stdout.strip(), f"specone {__version__}")

    @POSIX_ONLY
    def test_PLUGIN_BASE_AC02_old_or_no_python_blocks_the_guard(self) -> None:
        # PLUGIN-BASE-AC02 (owner decision 2026-12-23): only an old Python, or
        # none, exits 2 (the guard hook blocks) with one message naming what was found.
        work = self.tmp()
        old = work / "old"
        old.mkdir()
        fake = old / "python3"
        fake.write_text("#!/bin/sh\necho 3.9\nexit 1\n", encoding="utf-8")
        fake.chmod(0o755)
        empty = work / "empty"
        empty.mkdir()
        for folder, found in ((old, "python3 3.9"), (empty, "none")):
            with self.subTest(found=found):
                proc = run_with_path([str(PLUGIN_BIN), "guard"], str(folder), work, as_given=True)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertEqual(proc.stderr, f"{NEEDS_PYTHON}{found})\n")
                self.assertEqual(proc.stdout, "")

    @POSIX_ONLY
    def test_PLUGIN_BASE_AC02_launcher_still_runs_under_python(self) -> None:
        # PLUGIN-BASE-AC02: `python3 bin/specone` (project launcher, mass runner) and
        # the shell form both run the CLI.
        work = self.tmp()
        proc = run_with_path([sys.executable, str(PLUGIN_BIN), "--version"], "", work)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), f"specone {__version__}")
        path = str(python_path_dir(work))
        # `python3 tools/specone/specone` is the documented Windows-friendly form, so
        # the root launcher must also run under Python (Step 1.7 tools E2E, B1).
        for argv in (
            [str(PLUGIN_BIN)],
            ["/bin/sh", str(ROOT_LAUNCHER)],
            [str(ROOT_LAUNCHER)],
            [sys.executable, str(ROOT_LAUNCHER)],
        ):
            with self.subTest(argv=argv):
                proc = run_with_path([*argv, "--version"], path, work, as_given=True)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stdout.strip(), f"specone {__version__}")

    def test_PLUGIN_BASE_AC02_cli_runs_from_copied_plugin_folder(self) -> None:
        # PLUGIN-BASE-AC02: a copy of plugin/ (like the plugin cache) runs its own CLI,
        # with no checkout on PATH.
        work = self.tmp()
        copy = work / "cache" / "specone" / "specone" / "0.0.1"
        shutil.copytree(PLUGIN, copy, ignore=COPY_IGNORE)
        init_py = copy / "cli" / "src" / "specone" / "__init__.py"
        text = init_py.read_text(encoding="utf-8")
        init_py.write_text(text.replace(__version__, "9.9.9"), encoding="utf-8")
        self.assertTrue(os.access(copy / "cli" / "bin" / "specone", os.X_OK))
        proc = run_with_path(
            [str(copy / "cli" / "bin" / "specone"), "--version"], str(python_path_dir(work)), work
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), "specone 9.9.9")


class PortableSkillsAC03Test(unittest.TestCase):
    """PLUGIN-BASE-AC03: every skill follows the Agent Skills field rules."""

    def test_PLUGIN_BASE_AC03_skill_fields_follow_agent_skills(self) -> None:
        # PLUGIN-BASE-AC03: name, description, optional fields and their limits.
        skills = skill_files()
        self.assertEqual(len(skills), 11)  # owner plan 2026-12-02 (B): 6 commands, 5 steps
        for folder, text in skills.items():
            with self.subTest(skill=folder):
                fields, metadata = skill_fields(text)
                unknown = set(fields) - AGENT_SKILLS_FIELDS - CLAUDE_CODE_FIELDS
                self.assertEqual(unknown, set())
                name = fields.get("name")
                self.assertIsInstance(name, str)
                assert isinstance(name, str)
                self.assertTrue(1 <= len(name) <= 64)
                self.assertRegex(name, NAME_RE)
                self.assertEqual(name, folder)
                description = fields.get("description")
                self.assertIsInstance(description, str)
                assert isinstance(description, str)
                self.assertTrue(1 <= len(description) <= 1024)
                if "compatibility" in fields:
                    self.assertTrue(1 <= len(str(fields["compatibility"])) <= 500)
                for key, value in metadata.items():
                    self.assertTrue(key and value, (key, value))
                if "user-invocable" in fields:
                    self.assertIn(fields["user-invocable"], ("true", "false"))

    def test_PLUGIN_BASE_AC03_front_matter_is_strict_yaml(self) -> None:
        # PLUGIN-BASE-AC03: every skill, agent and portable copy has front matter
        # that a strict YAML parser reads, else a host such as Copilot CLI does
        # not load it.
        portable = CLI_DIR / "src" / "specone" / "templates" / "skills"
        groups = {
            "skills": sorted(SKILLS.glob("*/SKILL.md")),
            "agents": sorted((PLUGIN / "agents").glob("*.md")),
            "copies": sorted(portable.glob("*/SKILL.md")),
            "copied agents": [
                path
                for path in sorted(portable.glob("*/references/*.md"))
                if (PLUGIN / "agents" / path.name).is_file()
            ],
        }
        for group, paths in groups.items():
            self.assertTrue(paths, f"no {group} found")
            for path in paths:
                with self.subTest(file=str(path.relative_to(REPO))):
                    self.assertEqual(yaml_problems(path.read_text(encoding="utf-8")), [])

    def test_PLUGIN_BASE_AC03_strict_yaml_check_finds_bad_values(self) -> None:
        # PLUGIN-BASE-AC03: the check above refuses what YAML refuses or cuts, and
        # the CLI's own parser drops the quotes of a quoted description.
        for bad in ("a: b", "a #b", "a:", "@a", "`a`", "- a", '"a" b', '"a', "'it's'"):
            with self.subTest(bad=bad):
                self.assertEqual(len(yaml_problems(f"---\ndescription: {bad}\n---\n")), 1)
        for good in ("a b", "/a:b c#d", '"a: b #c"', "'it''s: a'", "[a, b]"):
            with self.subTest(good=good):
                self.assertEqual(yaml_problems(f"---\ndescription: {good}\n---\n"), [])
        for name in ("spec", "fix"):
            with self.subTest(skill=name):
                fields, _metadata = skill_fields(skill_files()[name])
                self.assertRegex(str(fields["description"]), r"^[A-Z].*: .*\.$")

    def test_PLUGIN_BASE_AC03_portable_copy_names_commands_as_skills(self) -> None:
        # PLUGIN-BASE-AC03: outside the plugin the command `/specone:<name>` does not
        # exist (specone next prints it), so every skill says how its portable copy
        # `specone-<skill>` names commands, outside the shared blocks.
        for name, text in skill_files().items():
            with self.subTest(skill=name):
                line = (
                    f"If this skill is named `specone-{name}`, write each `/specone:<name>` "
                    "command as the skill `specone-<name>`."
                )
                self.assertIn(normalize(line), normalize(text))

    def test_PLUGIN_BASE_AC03_name_rule_rejects_bad_names(self) -> None:
        # PLUGIN-BASE-AC03: the name rule refuses uppercase, `--`, edges and length.
        for bad in ("Status", "my--skill", "-status", "status-", "", "a" * 65, "st_atus"):
            with self.subTest(name=bad):
                self.assertFalse(NAME_RE.match(bad) and len(bad) <= 64)
        self.assertTrue(NAME_RE.match("spec-review"))

    def test_PLUGIN_BASE_AC03_every_skill_works_without_subagents_or_hooks(self) -> None:
        # PLUGIN-BASE-AC03: each skill says what it does without subagents or hooks.
        for name, text in skill_files().items():
            with self.subTest(skill=name):
                self.assertRegex(text, r"(?m)^## Without subagents or hooks$")


class StatusSkillAC04Test(unittest.TestCase):
    """PLUGIN-BASE-AC04: the `/specone:status` skill text."""

    def test_PLUGIN_BASE_AC04_status_skill_uses_cli_and_finishes(self) -> None:
        # PLUGIN-BASE-AC04: runs the CLI, shows the columns, keeps the CLI's order,
        # says "No specs yet", ends with finish-command, and is no longer a draft.
        text = skill_files()["status"]
        flat = normalize(text)
        for needle in (
            "specone status --open --json",
            "No specs yet",
            "`tested_acs`/`acs`",
            "`waiting_for`",
            "ID, state, lane",
            "Keep the CLI's order",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, flat)
        self.assertNotIn("DRAFT", text)
        self.assertNotIn("sorted by ID", flat)
        self.assertTrue(flat.endswith(shared_blocks()["finish-command"]))


class InstallEvalAC05Test(unittest.TestCase):
    """PLUGIN-BASE-AC05: the install eval scenario is defined (the live run is manual)."""

    def test_PLUGIN_BASE_AC05_install_eval_scenario_defined(self) -> None:
        # PLUGIN-BASE-AC05: this checks only the scenario file. The live run needs
        # Claude Code, SKILL-INIT and SKILL-SPEC; it is a manual step (design 6.2).
        path = REPO / "evals" / "install" / "05-first-spec-budget.toml"
        scenario = tomllib.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(scenario["covers"], ["PLUGIN-BASE-AC05"])
        self.assertEqual(scenario["host"]["plugin"], "none")
        say = scenario["user_script"]["say"]
        self.assertEqual(say[0], "/plugin marketplace add {specone_git_url}")
        before_spec = [i for i, line in enumerate(say) if line.startswith("/specone:spec")]
        # Owner plan 2026-12-02 (B.2): no `/specone:init` first; spec sets it up.
        self.assertEqual(before_spec, [2], "the first /specone:spec is the 3rd message")
        budget = next(c for c in scenario["checks"] if c["kind"] == "install_budget")
        self.assertEqual((budget["max_commands"], budget["max_seconds"]), (3, 300))


class SharedBlocksAC06Test(unittest.TestCase):
    """PLUGIN-BASE-AC06: shared skill blocks are exact copies."""

    def test_PLUGIN_BASE_AC06_spec_defines_every_block(self) -> None:
        # PLUGIN-BASE-AC06: the six shared blocks are defined in the spec.
        self.assertEqual(
            set(shared_blocks()),
            {*EVERY_SKILL, "finish-command", "finish-step", "record-question"},
        )

    def test_PLUGIN_BASE_AC06_record_question_in_every_asking_skill(self) -> None:
        # PLUGIN-BASE-AC06: every skill that asks about a spec records the question.
        block = shared_blocks()["record-question"]
        skills = skill_files()
        for name in ASKS_ABOUT_SPEC:
            with self.subTest(skill=name):
                self.assertIn(block, normalize(skills[name]))
        for name in ("init", "help", "status"):
            with self.subTest(skill=name):
                self.assertNotIn(block, normalize(skills[name]))

    def test_PLUGIN_BASE_AC06_every_skill_has_the_common_blocks(self) -> None:
        # PLUGIN-BASE-AC06: find-cli, python-check and secret-files in every skill.
        blocks = shared_blocks()
        skills = skill_files()
        self.assertTrue(skills)
        for name, text in skills.items():
            for block in EVERY_SKILL:
                with self.subTest(skill=name, block=block):
                    self.assertIn(without_list(blocks[block]), without_list(normalize(text)))

    def test_PLUGIN_BASE_AC06_finish_block_matches_skill_kind(self) -> None:
        # PLUGIN-BASE-AC06: user commands (except help) and internal steps finish alike.
        blocks = shared_blocks()
        for name, text in skill_files().items():
            with self.subTest(skill=name):
                if is_internal(text):
                    self.assertIn(blocks["finish-step"], normalize(text))
                elif name != "help":
                    self.assertIn(blocks["finish-command"], normalize(text))

    def test_PLUGIN_BASE_AC06_secret_list_equals_cli_denylist(self) -> None:
        # PLUGIN-BASE-AC06: the secret-files list copies CLI-PROJECT-AC03 exactly.
        # SECRET-LIST-AC09: the patterns come first, then the allowed example
        # env files and the project's `[secrets] files` setting.
        # Amended by SECRET-RULE-ONE-AC01: the list part comes from the source
        # file `scripts/blocks/secret-files.md`, not from the spec block.
        source = (REPO / "scripts" / "blocks" / "secret-files.md").read_text(encoding="utf-8")
        patterns = re.findall(r"`([^`]+)`", source)
        self.assertEqual(patterns[: len(DENYLIST)], list(DENYLIST))


INTERPRETER_RULE = (
    "for Python `<interpreter> -m pytest` when `<interpreter> -m pytest --version` "
    "exits 0, else `<interpreter> -m unittest`, with `interpreter` from "
    "`specone stack detect --app <app> --json`; when it is null, propose no Python command"
)
MAIN_COMMIT = (
    "When this step changes `.specone/config.toml` (for example the test command), tell "
    "the user to commit that change on the main branch too (or in a separate small "
    "pull request), so other branches get it."
)


class TestCommandSkillTextTest(unittest.TestCase):
    """Step 1.7b items 2, 12, 13: test command rules in implement, verify, secure."""

    def check(self, skill: str) -> None:
        text = normalize(with_parts(SKILLS / skill / "SKILL.md"))
        self.assertIn(INTERPRETER_RULE, text)
        self.assertIn(MAIN_COMMIT, text)
        self.assertNotIn("`python -m", text)
        self.assertNotIn("test_command.previous", text)

    def test_SKILL_IMPLEMENT_AC01_test_command_interpreter_and_main(self) -> None:
        # SKILL-IMPLEMENT-AC01 + Constraints: CLI-picked interpreter; config change on main.
        self.check("implement")
        self.assertIn(
            "`test_command.command`", normalize(with_parts(SKILLS / "implement" / "SKILL.md"))
        )

    def test_SKILL_VERIFY_AC01_test_command_interpreter_and_main(self) -> None:
        # SKILL-VERIFY-AC01 + Constraints: CLI-picked interpreter; config change on main.
        self.check("verify")

    def test_SKILL_SECURE_AC05_test_command_interpreter_and_main(self) -> None:
        # SKILL-SECURE-AC05 + Constraints: CLI-picked interpreter; config change on main.
        self.check("security")


class FixSkillOrderTest(unittest.TestCase):
    """SKILL-FIX-AC04: the quick-lane check runs while the limits can apply."""

    def test_SKILL_FIX_AC04_lane_check_before_spec_review_and_approve(self) -> None:
        # SKILL-FIX-AC04 with CLI-WORKFLOW-AC02: `lane quick` counts the ACs changed
        # since the last approval, so after a new approval it would always pass.
        text = " ".join((SKILLS / "fix" / "SKILL.md").read_text(encoding="utf-8").split())
        lane = text.index("specone lane <ID> quick --estimated-files <n> --json")
        # APPROVE-BY-DEFAULT-AC01, OWNER-COMMANDS-AC04: the approve step shows the
        # `owner_command` from `specone next` (`/specone:approve <ID>` in Claude Code).
        approve = "ask the owner to approve: show the `owner_command`"
        self.assertIn(approve, text)
        self.assertLess(lane, text.index(approve))
        self.assertLess(
            lane,
            text.index(
                "specone state set <ID> spec_review --by specone "
                '--note "fix: AC ready for approval"'
            ),
        )


if __name__ == "__main__":
    unittest.main()
