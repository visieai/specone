"""Tests for using specone from any AI tool (spec: INSTALL-ANY-TOOL).

Covers the root launcher (AC01), placing the portable `specone-*` skills in
each tool's skills folder with `specone init --tools` (AC02) and safe re-runs
(AC03). `specone.tools` is imported inside the tests (through
`tools_module`), so a missing module fails only the tests that need it.
Git tests run in temporary folders only, with a throwaway identity; the
specone repository itself is never touched.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import unittest
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any
from unittest import mock

from specone import __version__
from specone.command import UsageError
from tests.git_support import REPO, commit_all, copy_specone, git, git_env, path_env
from tests.git_support import run as run_cmd
from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, run_cli

SKILLS = REPO / "plugin" / "skills"
PORTABLE = REPO / "plugin" / "cli" / "src" / "specone" / "templates" / "skills"
PORTABLE_REL = "plugin/cli/src/specone/templates/skills"
DIST_SCRIPT = REPO / "scripts" / "dist.py"
ALL_TOOLS = (
    "claude",
    "codex",
    "cursor",
    "gemini",
    "antigravity",
    "copilot",
    "windsurf",
    "cline",
    "opencode",
    "zed",
)
CLAUDE_DIR = ".claude/skills"
AGENTS_DIR = ".agents/skills"
# OWNER-COMMANDS-AC02: the owner's skills (approve, waive, accept) have no portable copy.
OWNER_SKILLS = ("approve", "waive", "accept")
SKILL_NAMES = tuple(
    sorted(
        p.name
        for p in SKILLS.iterdir()
        if (p / "SKILL.md").is_file() and p.name not in OWNER_SKILLS
    )
)
SUBMODULE = "tools/specone"
GITMODULES = '[submodule "specone"]\n\tpath = tools/specone\n\turl = ../specone.git\n'


def tools_module() -> Any:
    """Imports `specone.tools` at test time.

    Returns:
        The module (typed `Any` so the tests type-check before it exists).
    """
    return importlib.import_module("specone.tools")


def dist_module() -> Any:
    """Loads `scripts/dist.py` by path.

    Returns:
        The module.
    """
    name = "specone_dist_for_tools"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, DIST_SCRIPT)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        # Python 3.11 dataclasses look the module up in sys.modules.
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module


@contextlib.contextmanager
def temp_dir() -> Iterator[Path]:
    """Creates a temporary folder.

    Yields:
        The resolved path of a new, empty folder.
    """
    with tempfile.TemporaryDirectory() as name:
        yield Path(name).resolve()


def write_files(root: Path, files: Mapping[str, str]) -> Path:
    """Writes text files below a folder.

    Args:
        root: The folder; created when missing.
        files: POSIX paths relative to `root` mapped to their content.

    Returns:
        `root`.
    """
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def snapshot(root: Path) -> dict[str, tuple[str, bytes | str, int]]:
    """Records every entry below a folder without following links.

    Args:
        root: The folder.

    Returns:
        Relative path to (kind, bytes or link text, mtime in ns).
    """
    found: dict[str, tuple[str, bytes | str, int]] = {}
    for folder, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            info = path.lstat()
            if path.is_symlink():
                found[rel] = ("link", os.readlink(path), info.st_mtime_ns)
            elif path.is_dir():
                found[rel] = ("dir", b"", info.st_mtime_ns)
            else:
                found[rel] = ("file", path.read_bytes(), info.st_mtime_ns)
    return found


def folder_files(folder: Path) -> dict[str, bytes]:
    """Reads every file below a folder (following links).

    Args:
        folder: The folder.

    Returns:
        Relative POSIX path to bytes.
    """
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def project_with_submodule(tmp: Path) -> Path:
    """Builds a project with a specone copy at `tools/specone` named in `.gitmodules`.

    Args:
        tmp: A temporary folder.

    Returns:
        The project root.
    """
    root = write_files(tmp / "proj", {"app.py": "print(1)\n", ".gitmodules": GITMODULES})
    copy_specone(root / SUBMODULE)
    return root


class ToolsTestCase(unittest.TestCase):
    """Runs `specone init` in-process."""

    def init(self, root: Path, *extra: str) -> tuple[int, dict[str, Any], str]:
        """Runs `specone --root <root> init --json <extra>`.

        Args:
            root: The project root.
            *extra: Extra arguments.

        Returns:
            The exit code, the decoded payload and stderr.
        """
        code, out, err = run_cli(["--root", str(root), "init", "--json", *extra])
        return code, json.loads(out), err

    def init_ok(self, root: Path, *extra: str) -> dict[str, Any]:
        """Runs init, asserts exit 0 and a valid `specone.init/1` payload.

        Args:
            root: The project root.
            *extra: Extra arguments.

        Returns:
            The payload.
        """
        code, payload, err = self.init(root, *extra)
        self.assertEqual(code, 0, (payload, err))
        self.assertEqual(check(payload, load_schema("init-1")), [])
        return payload

    def init_text(self, root: Path, *extra: str) -> str:
        """Runs init without `--json` and returns stdout.

        Args:
            root: The project root.
            *extra: Extra arguments.

        Returns:
            The text report.
        """
        code, out, err = run_cli(["--root", str(root), "init", *extra])
        self.assertEqual(code, 0, out + err)
        return out


class RootLauncherAC01Test(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC01: the launcher at the specone repo root."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_INSTALL_ANY_TOOL_AC01_root_launcher_runs_cli_from_any_cwd(self) -> None:
        # INSTALL-ANY-TOOL-AC01: tools/specone/specone runs the bundled CLI from any cwd.
        tmp = self.tmp()
        copy = copy_specone(tmp / "proj" / "tools" / "specone")
        env = path_env(tmp)
        for cwd, argv0 in ((tmp / "proj", "tools/specone/specone"), (tmp, str(copy / "specone"))):
            with self.subTest(cwd=str(cwd)):
                code, out = run_cmd([argv0, "--version"], cwd, env)
                self.assertEqual(code, 0, out)
                self.assertEqual(out.strip(), f"specone {__version__}")

    @POSIX_ONLY
    def test_INSTALL_ANY_TOOL_AC01_root_launcher_ignores_cdpath_and_symlinked_path(
        self,
    ) -> None:
        # INSTALL-ANY-TOOL-AC01: a set CDPATH, a symlinked folder and a symlink to the
        # launcher file itself still find the bundled CLI.
        tmp = self.tmp()
        copy_specone(tmp / "proj" / "tools" / "specone")
        decoy = tmp / "decoy" / "tools" / "specone"
        decoy.mkdir(parents=True)
        env = path_env(tmp) | {"CDPATH": str(tmp / "decoy")}
        code, out = run_cmd(
            ["tools/specone/specone", "--version"], tmp / "proj", env, as_given=True
        )
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip(), f"specone {__version__}")
        (tmp / "alias").symlink_to(tmp / "proj" / "tools" / "specone", target_is_directory=True)
        (tmp / "bin").mkdir()
        (tmp / "bin" / "specone").symlink_to(tmp / "proj" / "tools" / "specone" / "specone")
        (tmp / "bin" / "rel-specone").symlink_to(Path("../proj/tools/specone/specone"))
        for argv0 in ("alias/specone", "bin/specone", "bin/rel-specone"):
            with self.subTest(argv0=argv0):
                code, out = run_cmd([argv0, "--version"], tmp, path_env(tmp), as_given=True)
                self.assertEqual(code, 0, out)
                self.assertEqual(out.strip(), f"specone {__version__}")

    @POSIX_ONLY
    def test_INSTALL_ANY_TOOL_AC01_root_launcher_without_python_exits_2(self) -> None:
        # INSTALL-ANY-TOOL-AC01: no python3 on PATH gives a clear message and exit 2.
        tmp = self.tmp()
        copy = copy_specone(tmp / "specone")
        empty = tmp / "empty"
        empty.mkdir()
        env = git_env({"PATH": str(empty)})
        code, out = run_cmd([str(copy / "specone"), "--version"], tmp, env, as_given=True)
        self.assertEqual(code, 2, out)
        self.assertIn("Python 3.11", out)
        self.assertIn("https://www.python.org/downloads/", out)


class EndToEndAC01Test(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC01, AC02: dist branch as a submodule, init, clone.

    The source repo and the project that adds it are built once for the
    class (CI-DEDUP-AC03); each test clones the project into its own folder.
    """

    tmp: Path
    project: Path
    env: dict[str, str]

    @classmethod
    def setUpClass(cls) -> None:
        """Builds the source repo and the project once, in a temporary folder."""
        super().setUpClass()
        cls.tmp = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        cls.project, cls.env = cls.dist_project(cls.tmp)

    @staticmethod
    def dist_project(tmp: Path) -> tuple[Path, dict[str, str]]:
        """Builds a specone repo with a dist branch and a project that adds it.

        Args:
            tmp: The temporary folder to build in.

        Returns:
            The project (with one commit holding specone and the init output)
            and the environment.
        """
        check = unittest.TestCase()
        env = path_env(tmp)
        source = copy_specone(tmp / "specone-src")
        (source / ".gitignore").write_text("/build/\n", encoding="utf-8")
        git(source, "init", "-q")
        commit_all(source, "specone")
        dist = dist_module()
        out = io.StringIO()
        with (
            mock.patch.dict(os.environ, git_env(), clear=True),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            check.assertEqual(dist.main(["--repo", str(source)]), 0, out.getvalue())
        project = write_files(tmp / "proj", {"app.py": "print(1)\n"})
        git(project, "init", "-q")
        commit_all(project, "app")
        git(project, "submodule", "add", "-q", "-b", "dist", str(source), SUBMODULE)
        code, text = run_cmd(
            ["tools/specone/specone", "init", "--tools", "claude,codex", "--json"], project, env
        )
        check.assertEqual(code, 0, text)
        items = json.loads(text)["tools"]
        check.assertEqual({i["method"] for i in items}, {"link"})
        check.assertEqual(len(items), 2 * len(SKILL_NAMES))
        commit_all(project, "add specone")
        return project, env

    @POSIX_ONLY
    def test_INSTALL_ANY_TOOL_AC01_submodule_init_clone_recursive(self) -> None:
        # INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02: after `git clone --recursive`
        # the launcher runs and every specone-* link resolves to a SKILL.md.
        tmp, project, env = self.tmp, self.project, self.env
        clone = tmp / "clone"
        git(tmp, "clone", "-q", "--recursive", str(project), str(clone))
        code, out = run_cmd([str(clone / ".specone/bin/specone"), "--version"], tmp, env)
        self.assertEqual(code, 0, out)
        self.assertIn(f"specone {__version__}", out)
        for folder in (CLAUDE_DIR, AGENTS_DIR):
            for name in SKILL_NAMES:
                link = clone / folder / f"specone-{name}"
                with self.subTest(link=str(link)):
                    self.assertTrue(link.is_symlink())
                    self.assertFalse(os.path.isabs(os.readlink(link)))
                    self.assertTrue((link / "SKILL.md").is_file())

    def test_INSTALL_ANY_TOOL_AC01_clone_without_recursive_gives_hint(self) -> None:
        # INSTALL-ANY-TOOL-AC01: a clone without --recursive gets exit 2 and the hint.
        tmp, project, env = self.tmp, self.project, self.env
        clone = tmp / "flat"
        git(tmp, "clone", "-q", str(project), str(clone))
        code, out = run_cmd([str(clone / ".specone/bin/specone"), "--version"], tmp, env)
        self.assertEqual(code, 2, out)
        self.assertIn("git submodule update --init", out)


class PortableSkillsAC02Test(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC02: the generated portable skills."""

    def test_INSTALL_ANY_TOOL_AC02_portable_name_rewritten_only(self) -> None:
        # INSTALL-ANY-TOOL-AC02: only the front matter `name:` line changes, every
        # other byte and every file of the folder is kept.
        tools = tools_module()
        with temp_dir() as tmp:
            skill = write_files(
                tmp / "spec",
                {
                    "SKILL.md": "---\nname: spec\ndescription: x\n---\n\nname: spec in body\n",
                    "references/notes.md": "name: spec\n",
                },
            )
            (skill / "scripts").mkdir()
            (skill / "scripts" / "run.sh").write_bytes(b"#!/bin/sh\r\necho hi\r\n")
            rendered = tools.render_portable(skill)
        self.assertEqual(
            rendered,
            {
                "SKILL.md": b"---\nname: specone-spec\ndescription: x\n---\n\nname: spec in body\n",
                "references/notes.md": b"name: spec\n",
                "scripts/run.sh": b"#!/bin/sh\r\necho hi\r\n",
            },
        )

    def test_INSTALL_ANY_TOOL_AC06_portable_copy_names_its_own_commands(self) -> None:
        # INSTALL-ANY-TOOL-AC06: `/specone:<name>` becomes `specone-<name>`, the
        # convert-the-names sentence is left out, agent names stay.
        tools = tools_module()
        with tempfile.TemporaryDirectory() as tmp:
            body = (
                "---\nname: spec\ndescription: x\n---\n\n"
                "If this skill is named `specone-spec`, write each `/specone:<name>` command as\n"
                "the skill `specone-<name>`.\n\n"
                "Run `/specone:fix <bug>` or /specone:spec <ID>; start `specone:spec-reviewer`.\n"
            )
            skill = write_files(Path(tmp) / "spec", {"SKILL.md": body})
            text = tools.render_portable(skill)["SKILL.md"].decode()
        rule = "in this tool always write it as `specone-<name>` with this tool's prefix:"
        self.assertIn(rule, " ".join(text.split()))
        self.assertNotIn("If this skill is named", text)
        self.assertEqual(text.count("/specone:"), 1)  # only in the rule itself
        self.assertIn("Run `specone-fix <bug>` or specone-spec <ID>", text)
        self.assertIn("`specone:spec-reviewer`", text)

    def test_INSTALL_ANY_TOOL_AC06_on_demand_parts_name_their_own_commands(self) -> None:
        # INSTALL-ANY-TOOL-AC06 (v0.8.0): a skill's own Markdown parts read on
        # demand (such as `new-spec.md`) get the same command names.
        tools = tools_module()
        with tempfile.TemporaryDirectory() as tmp:
            skill = write_files(
                Path(tmp) / "spec",
                {
                    "SKILL.md": "---\nname: spec\ndescription: x\n---\n\nSee [part](part.md).\n",
                    "part.md": "Then run `/specone:fix <bug>`.\n",
                },
            )
            rendered = tools.render_portable(skill)
        self.assertEqual(rendered["part.md"].decode(), "Then run `specone-fix <bug>`.\n")
        for name in SKILL_NAMES:
            for part in sorted((PORTABLE / f"specone-{name}").glob("*.md")):
                if part.name != "SKILL.md":
                    with self.subTest(part=f"{name}/{part.name}"):
                        self.assertNotIn("/specone:", part.read_text(encoding="utf-8"))

    def test_INSTALL_ANY_TOOL_AC06_shipped_copies_have_no_plugin_commands(self) -> None:
        # INSTALL-ANY-TOOL-AC06: no portable SKILL.md shows a `/specone:` command
        # except an owner-only one with no portable copy; the plugin skills still do.
        tools = tools_module()
        owner = {p.parent.name for p in SKILLS.glob("*/SKILL.md") if tools.owner_only(p)}
        for name in SKILL_NAMES:
            with self.subTest(skill=name):
                portable = (PORTABLE / f"specone-{name}" / "SKILL.md").read_text(encoding="utf-8")
                kept = re.findall(r"/specone:([a-z][a-z-]*)", portable)
                self.assertEqual(portable.count("/specone:<name>"), 1)  # the rule
                self.assertLessEqual(set(kept), owner)  # only owner-only commands stay
                self.assertIn("always write it as `specone-<name>`", " ".join(portable.split()))
        # The exception: the security skill keeps the owner's `/specone:waive`.
        security = (PORTABLE / "specone-security" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("`/specone:waive <ID>", security)
        self.assertNotIn("specone-waive", security)
        plugin = "".join(p.read_text(encoding="utf-8") for p in (SKILLS / "spec").glob("*.md"))
        self.assertIn("/specone:spec", plugin)

    def test_INSTALL_ANY_TOOL_AC02_portable_tree_matches_plugin_skills(self) -> None:
        # INSTALL-ANY-TOOL-AC02: templates/skills/specone-<x>/ equals the render of
        # plugin/skills/<x>/ (run `make skills` after editing a skill), and every
        # portable name meets the Agent Skills rule and equals its folder.
        tools = tools_module()
        self.assertEqual(len(SKILL_NAMES), 11)  # owner plan 2026-12-02 (B): 6 commands, 5 steps
        self.assertEqual(
            sorted(p.name for p in PORTABLE.iterdir()),
            [f"specone-{n}" for n in SKILL_NAMES],
        )
        for name in SKILL_NAMES:
            with self.subTest(skill=name):
                self.assertEqual(
                    folder_files(PORTABLE / f"specone-{name}"),
                    tools.render_portable(SKILLS / name),
                )
                text = (PORTABLE / f"specone-{name}" / "SKILL.md").read_text(encoding="utf-8")
                self.assertRegex(text, rf"\A---\n(?:.*\n)*?name: specone-{name}\n")
                self.assertRegex(f"specone-{name}", r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertLessEqual(len(f"specone-{name}"), 64)
        self.assertEqual(tools.portable_skills_dir().resolve(), PORTABLE.resolve())


class ParseToolsAC02Test(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC02: `--tools` names."""

    def test_INSTALL_ANY_TOOL_AC02_parse_tools_names_and_duplicates(self) -> None:
        # INSTALL-ANY-TOOL-AC02: valid names in input order, duplicates dropped; an
        # unknown, empty or wrongly cased name raises UsageError listing all five.
        tools = tools_module()
        self.assertEqual(tools.parse_tools("codex,claude,codex"), ("codex", "claude"))
        self.assertEqual(tools.parse_tools(",".join(ALL_TOOLS)), ALL_TOOLS)
        self.assertEqual(tools.parse_tools("codex, cursor "), ("codex", "cursor"))
        for bad in ("vim", "", "claude,,codex", "Claude", "claude, ,codex", ","):
            with self.subTest(value=bad):
                with self.assertRaises(UsageError) as ctx:
                    tools.parse_tools(bad)
                self.assertEqual(ctx.exception.exit_code, 2)
                message = str(ctx.exception)
                for name in ALL_TOOLS:
                    self.assertIn(name, message)

    def test_INSTALL_ANY_TOOL_AC02_each_tool_gets_documented_folder(self) -> None:
        # INSTALL-ANY-TOOL-AC02: the tool table names each tool's documented project
        # skills folder, the docs URL and the date it was checked (spec Constraints).
        tools = tools_module()
        table = {t.name: t for t in tools.TOOLS}
        self.assertEqual(tuple(table), ALL_TOOLS)
        self.assertEqual(table["claude"].folder, CLAUDE_DIR)
        for name in ("codex", "cursor", "gemini", "antigravity", "copilot"):
            self.assertEqual(table[name].folder, AGENTS_DIR)
        # easy-on-every-platform item 3 (docs read 2026-12-01).
        for name in ("windsurf", "opencode", "zed"):
            self.assertEqual(table[name].folder, AGENTS_DIR)
        self.assertEqual(table["cline"].folder, ".cline/skills")
        self.assertNotIn("aider", table)
        for target in tools.TOOLS:
            with self.subTest(tool=target.name):
                self.assertTrue(target.source.startswith("https://"))
                self.assertRegex(target.checked, r"^\d{4}-\d{2}-\d{2}$")


class PlaceSkillsAC02Test(ToolsTestCase):
    """INSTALL-ANY-TOOL-AC02: placing skills with `plan_tools` / `apply_tools`."""

    def test_CODEX_SPEC_WORKFLOW_AC01_selected_tool_gets_loadable_spec_skill(self) -> None:
        # CODEX-SPEC-WORKFLOW-AC01: init installs the portable spec skill for the selected tool.
        with temp_dir() as tmp:
            for tool, folder in (("claude", CLAUDE_DIR), ("codex", AGENTS_DIR)):
                with self.subTest(tool=tool):
                    root = write_files(tmp / tool, {"app.py": "print(1)\n"})
                    self.init_ok(root, "--tools", tool)

                    installed = root / folder / "specone-spec" / "SKILL.md"
                    self.assertTrue(installed.is_file())
                    self.assertEqual(
                        installed.read_bytes(),
                        (PORTABLE / "specone-spec" / "SKILL.md").read_bytes(),
                    )

    @POSIX_ONLY
    def test_INSTALL_ANY_TOOL_AC02_links_relative_inside_project(self) -> None:
        # INSTALL-ANY-TOOL-AC02: a source inside the project gives relative links.
        tools = tools_module()
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            items = tools.apply_tools(root, tools.plan_tools(root, ["claude"], source))
            self.assertEqual({i.method for i in items}, {"link"})
            for name in SKILL_NAMES:
                link = root / CLAUDE_DIR / f"specone-{name}"
                self.assertEqual(
                    os.readlink(link), f"../../{SUBMODULE}/{PORTABLE_REL}/specone-{name}"
                )
                self.assertTrue((link / "SKILL.md").is_file())

    def test_INSTALL_ANY_TOOL_AC02_symlink_failure_copies(self) -> None:
        # INSTALL-ANY-TOOL-AC02: when os.symlink raises OSError, the folder is copied.
        tools = tools_module()

        def no_links(*_args: object, **_kwargs: object) -> None:
            raise OSError("symlinks not allowed")

        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            planned = tools.plan_tools(root, ["codex"], source)
            self.assertEqual({i.method for i in planned}, {"link"})
            items = tools.apply_tools(root, planned, symlink=no_links)
            self.assertEqual({i.method for i in items}, {"copy"})
            for name in SKILL_NAMES:
                target = root / AGENTS_DIR / f"specone-{name}"
                self.assertFalse(target.is_symlink())
                self.assertEqual(folder_files(target), folder_files(source / f"specone-{name}"))
            again = tools.plan_tools(root, ["codex"], source)
            self.assertEqual({i.method for i in again}, {"unchanged"})

    def test_INSTALL_ANY_TOOL_AC02_source_outside_project_copies(self) -> None:
        # INSTALL-ANY-TOOL-AC02: specone outside the project (own checkout, plugin cache)
        # is copied, since an absolute link breaks for every teammate.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": "print(1)\n"})
            payload = self.init_ok(root, "--tools", "claude")
            self.assertEqual({i["method"] for i in payload["tools"]}, {"copy"})
            target = root / CLAUDE_DIR / "specone-spec"
            self.assertFalse(target.is_symlink())
            self.assertEqual(folder_files(target), folder_files(PORTABLE / "specone-spec"))

    def test_INSTALL_ANY_TOOL_AC02_shared_folder_written_once(self) -> None:
        # INSTALL-ANY-TOOL-AC02: codex, cursor, gemini and copilot share .agents/skills;
        # each path is written once and every tool still gets its own item.
        tools = tools_module()
        calls: list[str] = []

        def counting(src: str, dst: str, target_is_directory: bool = False) -> None:
            calls.append(dst)
            os.symlink(src, dst, target_is_directory=target_is_directory)

        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            names = ["codex", "cursor", "gemini", "copilot", "claude"]
            items = tools.apply_tools(root, tools.plan_tools(root, names, source), counting)
            self.assertEqual(len(calls), 2 * len(SKILL_NAMES))
            self.assertEqual(len(calls), len(set(calls)))
            self.assertEqual(len(items), len(names) * len(SKILL_NAMES))
            self.assertEqual([i.tool for i in items[:: len(SKILL_NAMES)]], names)
            per_tool = [i.path for i in items if i.tool == "codex"]
            self.assertEqual(per_tool, [f"{AGENTS_DIR}/specone-{n}" for n in SKILL_NAMES])
            self.assertEqual({i.method for i in items}, {"link"})

    def test_INSTALL_ANY_TOOL_AC02_json_items_match_schema(self) -> None:
        # INSTALL-ANY-TOOL-AC02: `init --tools <all six> --json` lists {tool, path,
        # method} per item and the payload matches specone.init/1.
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            payload = self.init_ok(root, "--tools", ",".join(ALL_TOOLS))
            items = payload["tools"]
            self.assertEqual(len(items), len(ALL_TOOLS) * len(SKILL_NAMES))
            for item in items:
                self.assertEqual(set(item), {"tool", "path", "method"})
                self.assertIn(item["method"], ("link", "copy"))
            folders = {"claude": CLAUDE_DIR, "cline": ".cline/skills"}
            self.assertEqual(
                {(i["tool"], i["path"].rsplit("/", 1)[0]) for i in items},
                {(t, folders.get(t, AGENTS_DIR)) for t in ALL_TOOLS},
            )
            self.assertEqual(payload["launcher"]["mode"], "relative")
            plain = self.init_ok(write_files(tmp / "plain", {"a.py": ""}))
            self.assertEqual(plain["tools"], [])
            self.assertFalse((tmp / "plain" / ".claude").exists())

    def test_INSTALL_ANY_TOOL_AC02_unknown_tool_exits_2_writes_nothing(self) -> None:
        # INSTALL-ANY-TOOL-AC02: `--tools vim` exits 2 with specone.error/1 naming the
        # five valid names, and writes no file at all.
        for value in ("vim", "claude,vim", ""):
            with self.subTest(value=value), temp_dir() as tmp:
                root = write_files(tmp / "proj", {"app.py": "print(1)\n"})
                before = snapshot(root)
                code, out, _err = run_cli(["--root", str(root), "init", "--json", "--tools", value])
                self.assertEqual(code, 2, out)
                payload = json.loads(out)
                self.assertEqual(payload["schema"], "specone.error/1")
                for name in ALL_TOOLS:
                    self.assertIn(name, payload["error"])
                self.assertEqual(snapshot(root), before)

    def test_INSTALL_ANY_TOOL_AC02_dry_run_writes_nothing(self) -> None:
        # INSTALL-ANY-TOOL-AC02: with --dry-run items are reported, nothing is written.
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            before = snapshot(root)
            payload = self.init_ok(root, "--tools", "claude,cursor", "--dry-run")
            self.assertEqual(len(payload["tools"]), 2 * len(SKILL_NAMES))
            self.assertEqual({i["method"] for i in payload["tools"]}, {"link"})
            self.assertEqual(snapshot(root), before)
            text = self.init_text(root, "--tools", "claude", "--dry-run")
            self.assertIn(f"would link {CLAUDE_DIR}/specone-spec (claude)", text)

    def test_INSTALL_ANY_TOOL_AC02_text_report_and_tool_notes(self) -> None:
        # INSTALL-ANY-TOOL-AC02: the text report lists each path once with its tools,
        # then notes for tools that need a setting to read AGENTS.md.
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            text = self.init_text(root, "--tools", "claude,codex,gemini,copilot")
            self.assertIn(f"linked {CLAUDE_DIR}/specone-spec (claude)", text)
            self.assertIn(f"linked {AGENTS_DIR}/specone-spec (codex, gemini, copilot)", text)
            self.assertIn("context.fileName", text)
            self.assertIn("chat.useAgentsMdFile", text)
            again = self.init_text(root, "--tools", "codex")
            self.assertIn(f"unchanged {AGENTS_DIR}/specone-spec (codex)", again)
            self.assertNotIn("context.fileName", again)
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": ""})
            text = self.init_text(root, "--tools", "cursor")
            self.assertIn(f"copied {AGENTS_DIR}/specone-spec (cursor)", text)


class RerunAC03Test(ToolsTestCase):
    """INSTALL-ANY-TOOL-AC03: running `init --tools` again is safe."""

    def test_INSTALL_ANY_TOOL_AC03_rerun_reports_unchanged(self) -> None:
        # INSTALL-ANY-TOOL-AC03: links and copies already in place are `unchanged`,
        # and the second run modifies no file.
        with temp_dir() as tmp:
            linked = project_with_submodule(tmp)
            copied = write_files(tmp / "plain", {"app.py": ""})
            for root, first in ((linked, "link"), (copied, "copy")):
                with self.subTest(method=first):
                    payload = self.init_ok(root, "--tools", "claude,codex")
                    self.assertEqual({i["method"] for i in payload["tools"]}, {first})
                    before = snapshot(root)
                    again = self.init_ok(root, "--tools", "claude,codex")
                    self.assertEqual({i["method"] for i in again["tools"]}, {"unchanged"})
                    self.assertEqual(snapshot(root), before)

    def test_INSTALL_ANY_TOOL_AC03_changed_target_is_conflict_and_untouched(self) -> None:
        # INSTALL-ANY-TOOL-AC03: an edited copy, an extra file in a copy and a plain
        # file at a target path are `conflict`, left as they are; others `unchanged`.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": ""})
            self.init_ok(root, "--tools", "claude")
            (root / CLAUDE_DIR / "specone-status" / "SKILL.md").write_text("team\n", "utf-8")
            (root / CLAUDE_DIR / "specone-help" / "extra.md").write_text("x\n", "utf-8")
            shutil.rmtree(root / CLAUDE_DIR / "specone-spec")
            (root / CLAUDE_DIR / "specone-spec").write_text("a plain file\n", "utf-8")
            before = snapshot(root)
            payload = self.init_ok(root, "--tools", "claude")
            methods = {i["path"]: i["method"] for i in payload["tools"]}
            conflicts = {f"{CLAUDE_DIR}/specone-{n}" for n in ("status", "help", "spec")}
            self.assertEqual({p for p, m in methods.items() if m == "conflict"}, conflicts)
            self.assertEqual(set(methods.values()), {"conflict", "unchanged"})
            self.assertEqual(snapshot(root), before)
            text = self.init_text(root, "--tools", "claude")
            self.assertIn(f"conflict {CLAUDE_DIR}/specone-status (claude)", text)
            self.assertIn("remove it", text)
            self.assertEqual(snapshot(root), before)

    def test_INSTALL_ANY_TOOL_AC03_link_written_as_file_is_replaced_by_copy(self) -> None:
        # INSTALL-ANY-TOOL-AC03: a clone without symlinks (git core.symlinks=false,
        # Windows) turns each link into a small file holding the link text. That is
        # the link init wrote, not a different file: it is replaced by a copy. A
        # file with other text stays a conflict.
        tools = tools_module()
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            skills = root / AGENTS_DIR
            skills.mkdir(parents=True)
            link_text = f"../../{SUBMODULE}/{PORTABLE_REL}/specone-spec"
            (skills / "specone-spec").write_bytes(link_text.encode())
            (skills / "specone-plan").write_text("my notes\n", encoding="utf-8")
            items = tools.apply_tools(root, tools.plan_tools(root, ["codex"], source))
            methods = {i.path: i.method for i in items}
            self.assertEqual(methods[f"{AGENTS_DIR}/specone-spec"], "copy")
            self.assertEqual(methods[f"{AGENTS_DIR}/specone-plan"], "conflict")
            target = skills / "specone-spec"
            self.assertFalse(target.is_symlink())
            self.assertEqual(folder_files(target), folder_files(source / "specone-spec"))
            self.assertEqual((skills / "specone-plan").read_text("utf-8"), "my notes\n")
            again = tools.plan_tools(root, ["codex"], source)
            self.assertEqual(
                {i.method for i in again if i.path == f"{AGENTS_DIR}/specone-spec"}, {"unchanged"}
            )

    def test_INSTALL_ANY_TOOL_AC03_foreign_or_broken_link_is_conflict(self) -> None:
        # INSTALL-ANY-TOOL-AC03: a broken link and a link to another specone location
        # are `conflict` and keep their link text.
        tools = tools_module()
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            skills = root / AGENTS_DIR
            skills.mkdir(parents=True)
            (skills / "specone-spec").symlink_to("../../gone/specone-spec")
            other = copy_specone(tmp / "other")
            (skills / "specone-plan").symlink_to(other / PORTABLE_REL / "specone-plan")
            before = snapshot(root)
            items = tools.apply_tools(root, tools.plan_tools(root, ["copilot"], source))
            methods = {i.path: i.method for i in items}
            self.assertEqual(methods[f"{AGENTS_DIR}/specone-spec"], "conflict")
            self.assertEqual(methods[f"{AGENTS_DIR}/specone-plan"], "conflict")
            self.assertEqual(os.readlink(skills / "specone-spec"), "../../gone/specone-spec")
            after = snapshot(root)
            for rel in (f"{AGENTS_DIR}/specone-spec", f"{AGENTS_DIR}/specone-plan"):
                self.assertEqual(after[rel], before[rel])

    def test_INSTALL_ANY_TOOL_AC03_host_tool_siblings_untouched(self) -> None:
        # INSTALL-ANY-TOOL-AC03: Spec Kit's speckit-* skills, a Superpowers link and team
        # skills next to specone's are never read, changed or reported.
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            write_files(
                root,
                {
                    f"{CLAUDE_DIR}/speckit-specify/SKILL.md": "---\nname: speckit-specify\n---\n",
                    f"{AGENTS_DIR}/speckit-plan/SKILL.md": "---\nname: speckit-plan\n---\n",
                    f"{CLAUDE_DIR}/team-deploy/SKILL.md": "---\nname: team-deploy\n---\n",
                    "AGENTS.md": "# Spec Kit project\n",
                    ".specify/memory/constitution.md": "rules\n",
                },
            )
            (root / AGENTS_DIR / "superpowers").symlink_to(tmp / "nowhere")
            siblings = {
                rel: entry
                for rel, entry in snapshot(root).items()
                if "speckit" in rel or "superpowers" in rel or "team-" in rel
            }
            siblings |= {
                rel: entry for rel, entry in snapshot(root).items() if rel.startswith(".specify")
            }
            payload = self.init_ok(root, "--tools", ",".join(ALL_TOOLS))
            self.assertTrue(all("/specone-" in i["path"] for i in payload["tools"]))
            after = snapshot(root)
            for rel, entry in siblings.items():
                self.assertEqual(after[rel], entry, rel)
            # INIT-AGENTS-AC03: the team's lines stay; the specone block is added after them.
            agents = (root / "AGENTS.md").read_text("utf-8")
            self.assertTrue(agents.startswith("# Spec Kit project\n\n<!-- specone -->\n"), agents)


class AcceptedToolsTest(ToolsTestCase):
    """Owner-accepted recommendations of 2026-12-01 (INSTALL-ANY-TOOL AC02, AC03)."""

    def test_INSTALL_ANY_TOOL_AC02_antigravity_is_a_second_name(self) -> None:
        # INSTALL-ANY-TOOL-AC02 (step-1-4 item 7): antigravity uses gemini's folder.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": ""})
            payload = self.init_ok(root, "--tools", "antigravity")
            self.assertEqual({i["tool"] for i in payload["tools"]}, {"antigravity"})
            self.assertTrue((root / AGENTS_DIR / "specone-spec" / "SKILL.md").is_file())
            again = self.init_ok(root, "--tools", "gemini")
            self.assertEqual({i["method"] for i in again["tools"]}, {"unchanged"})

    def test_INSTALL_ANY_TOOL_AC03_tools_recorded_and_rechecked(self) -> None:
        # INSTALL-ANY-TOOL-AC03 (step-1-4 items 9 and 25): `tools` line in the config;
        # init without --tools re-checks them; a conflict is named in skills_conflict.
        import tomllib

        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": ""})
            self.init_ok(root, "--tools", "codex,claude")
            config = root / ".specone" / "config.toml"
            self.assertEqual(tomllib.loads(config.read_text("utf-8"))["tools"], ["claude", "codex"])
            (root / CLAUDE_DIR / "specone-status" / "SKILL.md").write_text("team\n", "utf-8")
            before = snapshot(root)
            code, payload, _err = self.init(root)
            self.assertEqual(code, 0, payload)
            self.assertEqual(check(payload, load_schema("init-1")), [])
            methods = {i["path"]: i["method"] for i in payload["tools"]}
            self.assertEqual(methods[f"{CLAUDE_DIR}/specone-status"], "conflict")
            self.assertEqual(methods[f"{AGENTS_DIR}/specone-spec"], "unchanged")
            conflict = [w for w in payload["warnings"] if w["code"] == "skills_conflict"]
            self.assertEqual(conflict[0]["files"], [f"{CLAUDE_DIR}/specone-status"])
            self.assertEqual(snapshot(root), before)
            self.init_ok(root, "--tools", "cursor")
            self.assertEqual(
                tomllib.loads(config.read_text("utf-8"))["tools"], ["claude", "codex", "cursor"]
            )

    def test_INSTALL_ANY_TOOL_AC03_no_recorded_tools_no_check(self) -> None:
        # INSTALL-ANY-TOOL-AC03: without a recorded `tools` line nothing is placed.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": ""})
            payload = self.init_ok(root)
            self.assertEqual(payload["tools"], [])
            self.assertNotIn("tools", (root / ".specone" / "config.toml").read_text("utf-8"))

    def test_INSTALL_ANY_TOOL_AC02_more_tools_and_duplicates(self) -> None:
        # INSTALL-ANY-TOOL-AC02 and Constraints (easy-on-every-platform item 3): cline,
        # opencode also read .claude/skills, so with claude they warn skills_duplicated.
        tools = tools_module()
        for other in ("cline", "opencode"):
            with self.subTest(tool=other):
                items = [
                    tools.ToolItem("claude", f"{CLAUDE_DIR}/specone-spec", "link", Path(".")),
                    tools.ToolItem(other, f"{AGENTS_DIR}/specone-spec", "link", Path(".")),
                ]
                warning = tools.duplicate_warning(items)
                self.assertIsNotNone(warning)
                self.assertIn(other, warning["message"])


if __name__ == "__main__":
    unittest.main()


class ReviewFixesAC02Test(ToolsTestCase):
    """INSTALL-ANY-TOOL-AC02/AC03: fixes from the Step 1.4 reviews."""

    def test_INSTALL_ANY_TOOL_AC02_symlinked_tool_folder_outside_project_is_conflict(
        self,
    ) -> None:
        # INSTALL-ANY-TOOL-AC02, AC03: `.agents -> ../outside` would place skills
        # outside the project; every item is `conflict` and nothing is written there.
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            (tmp / "outside").mkdir()
            (root / ".agents").symlink_to("../outside")
            payload = self.init_ok(root, "--tools", "codex,claude")
            methods = {i["path"]: i["method"] for i in payload["tools"]}
            self.assertEqual(
                {m for p, m in methods.items() if p.startswith(AGENTS_DIR)}, {"conflict"}
            )
            self.assertEqual({m for p, m in methods.items() if p.startswith(CLAUDE_DIR)}, {"link"})
            self.assertEqual(list((tmp / "outside").iterdir()), [])

    def test_INSTALL_ANY_TOOL_AC02_write_refuses_folder_outside_project(self) -> None:
        # INSTALL-ANY-TOOL-AC02: a folder that turns into an outside link after the
        # plan is refused at write time (SpeconeError), nothing written outside.
        tools = tools_module()
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            planned = tools.plan_tools(root, ["codex"], source)
            (tmp / "outside").mkdir()
            (root / ".agents").symlink_to("../outside")
            with self.assertRaises(tools.SpeconeError):
                tools.apply_tools(root, planned)
            self.assertEqual(list((tmp / "outside").iterdir()), [])

    def test_INSTALL_ANY_TOOL_AC03_dangling_link_with_right_text_is_conflict(self) -> None:
        # INSTALL-ANY-TOOL-AC03: a link with specone's link text that no longer resolves
        # (submodule not checked out) is `conflict`, not `unchanged`.
        tools = tools_module()
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            tools.apply_tools(root, tools.plan_tools(root, ["codex"], source))
            gone = source / "specone-gone"
            rel = f"{AGENTS_DIR}/specone-gone"
            (root / rel).symlink_to(os.path.relpath(gone, root / AGENTS_DIR))
            self.assertEqual(tools._plan_one(root, rel, gone, True), "conflict")
            spec = f"{AGENTS_DIR}/specone-spec"
            self.assertEqual(
                tools._plan_one(root, spec, source / "specone-spec", True), "unchanged"
            )

    def test_INSTALL_ANY_TOOL_AC03_other_drive_link_is_conflict(self) -> None:
        # INSTALL-ANY-TOOL-AC03: on Windows relpath raises ValueError across drives;
        # an existing link is then `conflict`, and a new item still plans a copy.
        tools = tools_module()
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            source = root / SUBMODULE / PORTABLE_REL
            tools.apply_tools(root, tools.plan_tools(root, ["codex"], source))
            with mock.patch.object(tools.os.path, "relpath", side_effect=ValueError("drive")):
                items = tools.plan_tools(root, ["codex"], source)
                self.assertEqual({i.method for i in items}, {"conflict"})
                fresh = tools.plan_tools(write_files(tmp / "p2", {"a.py": ""}), ["codex"], source)
                self.assertEqual({i.method for i in fresh}, {"copy"})

    def test_INSTALL_ANY_TOOL_AC02_ignored_skill_folders_warn(self) -> None:
        # INSTALL-ANY-TOOL-AC02: a .gitignore rule such as `skills/` hides the placed
        # skills from `git add`; init names the path and the rule.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": "", ".gitignore": "# x\nskills/\n"})
            git(root, "init", "-q")
            payload = self.init_ok(root, "--tools", "codex,claude")
            ignored = [w for w in payload["warnings"] if w["code"] == "tools_ignored"]
            self.assertEqual(len(ignored), 1, payload["warnings"])
            message = ignored[0]["message"]
            self.assertIn(f"{AGENTS_DIR}/specone-*", message)
            self.assertIn(f"{CLAUDE_DIR}/specone-*", message)
            self.assertIn(".gitignore:2", message)
            self.assertIn("skills/", message)
            self.assertNotIn("AGENTS.md", message)
            self.assertEqual(ignored[0]["files"], [".gitignore"])
            text = self.init_text(root, "--tools", "codex")
            self.assertIn("warning: tools_ignored", text)

    def test_INSTALL_ANY_TOOL_AC02_not_ignored_or_no_git_gives_no_warning(self) -> None:
        # INSTALL-ANY-TOOL-AC02: no warning outside git, without git, or with no rule.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": "", ".gitignore": "skills/\n"})
            payload = self.init_ok(root, "--tools", "codex")
            self.assertNotIn("tools_ignored", [w["code"] for w in payload["warnings"]])
            git(root, "init", "-q")
            with mock.patch.dict(os.environ, {"PATH": str(tmp / "empty")}):
                payload = self.init_ok(root, "--tools", "codex")
            self.assertNotIn("tools_ignored", [w["code"] for w in payload["warnings"]])
            (root / ".gitignore").write_text("build/\n", encoding="utf-8")
            payload = self.init_ok(root, "--tools", "codex")
            self.assertNotIn("tools_ignored", [w["code"] for w in payload["warnings"]])

    def test_INSTALL_ANY_TOOL_AC02_ignored_specone_and_agents_md_warn(self) -> None:
        # INSTALL-ANY-TOOL-AC02: `.specone` and AGENTS.md are checked too.
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": "", ".gitignore": ".specone\n*.md\n"})
            git(root, "init", "-q")
            payload = self.init_ok(root, "--tools", "codex")
            ignored = [w for w in payload["warnings"] if w["code"] == "tools_ignored"]
            self.assertEqual(len(ignored), 1, payload["warnings"])
            self.assertIn(".specone (.gitignore:1: .specone)", ignored[0]["message"])
            self.assertIn("AGENTS.md (.gitignore:2: *.md)", ignored[0]["message"])

    def test_INSTALL_ANY_TOOL_AC02_symlinks_disabled_warns(self) -> None:
        # INSTALL-ANY-TOOL Constraints (step-1-7 item 26): with core.symlinks=false
        # and linked skills, init warns `symlinks_disabled`; copies never do.
        from specone import tools

        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": ""})
            source = tmp / "skills" / "specone-spec"
            linked = (tools.ToolItem("codex", ".agents/skills/specone-spec", "link", source),)
            copied = (tools.ToolItem("codex", ".agents/skills/specone-spec", "copy", source),)
            self.assertIsNone(tools.symlinks_warning(root, linked))  # outside git
            git(root, "init", "-q")
            git(root, "config", "core.symlinks", "true")
            self.assertIsNone(tools.symlinks_warning(root, linked))
            git(root, "config", "core.symlinks", "false")
            warning = tools.symlinks_warning(root, linked)
            assert warning is not None
            self.assertEqual(warning["code"], "symlinks_disabled")
            self.assertEqual(warning["files"], [".agents/skills/specone-spec"])
            self.assertIn("core.symlinks", warning["message"])
            self.assertIn("git add -A", warning["message"])
            self.assertIsNone(tools.symlinks_warning(root, copied))
            schema = load_schema("init-1")
            codes = schema["properties"]["warnings"]["items"]["properties"]["code"]["enum"]
            self.assertIn("symlinks_disabled", codes)

    def test_INSTALL_ANY_TOOL_AC02_claude_with_cursor_or_copilot_warns(self) -> None:
        # INSTALL-ANY-TOOL-AC02: Cursor and Copilot also read .claude/skills/, so
        # claude plus either gives the `skills_duplicated` warning; others do not.
        with temp_dir() as tmp:
            root = project_with_submodule(tmp)
            payload = self.init_ok(root, "--tools", "claude,cursor", "--dry-run")
            codes = [w["code"] for w in payload["warnings"]]
            self.assertIn("skills_duplicated", codes)
            warning = next(w for w in payload["warnings"] if w["code"] == "skills_duplicated")
            self.assertIn("cursor", warning["message"])
            for value in ("claude,codex", "cursor,copilot"):
                with self.subTest(value=value):
                    other = self.init_ok(root, "--tools", value, "--dry-run")
                    self.assertNotIn("skills_duplicated", [w["code"] for w in other["warnings"]])
            text = self.init_text(root, "--tools", "claude,copilot", "--dry-run")
            self.assertIn("warning: skills_duplicated", text)

    def test_INSTALL_ANY_TOOL_AC02_symlinked_file_in_skill_refused(self) -> None:
        # INSTALL-ANY-TOOL-AC02: a symlink inside a plugin skill is never followed
        # (it could point at a secret): the render refuses it, naming the file.
        tools = tools_module()
        with temp_dir() as tmp:
            (tmp / "fake.env").write_text("SECRET=1\n", encoding="utf-8")
            skill = write_files(
                tmp / "plugin" / "skills" / "spec", {"SKILL.md": "---\nname: spec\n---\n"}
            )
            (skill / "notes.md").symlink_to(tmp / "fake.env")
            with self.assertRaises(tools.SpeconeError) as ctx:
                tools.render_portable(skill)
            self.assertIn("notes.md", str(ctx.exception))
            self.assertNotIn("SECRET", str(ctx.exception))

    def test_INSTALL_ANY_TOOL_AC03_copy_with_symlink_is_conflict_and_copy_keeps_links(
        self,
    ) -> None:
        # INSTALL-ANY-TOOL-AC03: a placed copy that holds a symlink differs from the
        # source (`conflict`), and the copy step never follows a link in the source.
        tools = tools_module()
        with temp_dir() as tmp:
            root = write_files(tmp / "proj", {"app.py": ""})
            self.init_ok(root, "--tools", "codex")
            target = root / AGENTS_DIR / "specone-spec"
            (target / "SKILL.md").unlink()
            (target / "SKILL.md").symlink_to(PORTABLE / "specone-spec" / "SKILL.md")
            methods = {
                i["path"]: i["method"] for i in self.init_ok(root, "--tools", "codex")["tools"]
            }
            self.assertEqual(methods[f"{AGENTS_DIR}/specone-spec"], "conflict")
            source = write_files(tmp / "src" / "specone-x", {"SKILL.md": "x\n"})
            (source / "secret.md").symlink_to(tmp / "nowhere.env")
            item = tools.ToolItem("codex", f"{AGENTS_DIR}/specone-x", "copy", source)
            tools.apply_tools(root, [item])
            self.assertTrue((root / AGENTS_DIR / "specone-x" / "secret.md").is_symlink())

    def test_INSTALL_ANY_TOOL_AC02_portable_skill_ships_named_plugin_files(self) -> None:
        # INSTALL-ANY-TOOL-AC02: every `${CLAUDE_PLUGIN_ROOT}/agents|templates/<f>` a
        # skill names is shipped as `references/<f>` in its portable copy, equal to
        # the plugin file; a named file that is missing is refused.
        tools = tools_module()
        for name in SKILL_NAMES:
            text = (SKILLS / name / "SKILL.md").read_bytes()
            for rel in tools.PLUGIN_FILE_RE.findall(text):
                with self.subTest(skill=name, file=rel.decode()):
                    ref = PORTABLE / f"specone-{name}" / "references" / Path(rel.decode()).name
                    self.assertEqual(
                        ref.read_bytes(), (REPO / "plugin" / rel.decode()).read_bytes()
                    )
                    self.assertIn(f"references/{Path(rel.decode()).name}".encode(), text)
        init_refs = PORTABLE / "specone-init" / "references" / "knowledge-curator.md"
        self.assertTrue(init_refs.is_file())
        with temp_dir() as tmp:
            skill = write_files(
                tmp / "plugin" / "skills" / "x",
                {"SKILL.md": "---\nname: x\n---\nRead `${CLAUDE_PLUGIN_ROOT}/agents/gone.md`.\n"},
            )
            with self.assertRaises(tools.SpeconeError) as ctx:
                tools.render_portable(skill)
            self.assertIn("agents/gone.md", str(ctx.exception))
            write_files(
                tmp / "plugin", {"agents/gone.md": "a\n", "skills/x/references/gone.md": "b\n"}
            )
            with self.assertRaises(tools.SpeconeError):
                tools.render_portable(skill)


# SKILL-UPGRADE: three releases of two made-up skills. `alpha` changed in both
# files between V1 and V2; the current skill (CURRENT) is a third version.
ALPHA_V1 = {"SKILL.md": b"---\nname: specone-alpha\n---\nalpha one\n", "references/r.md": b"r1\n"}
ALPHA_V2 = {"SKILL.md": b"---\nname: specone-alpha\n---\nalpha two\n", "references/r.md": b"r2\n"}
ALPHA_NOW = {"SKILL.md": b"---\nname: specone-alpha\n---\nalpha now\n", "references/r.md": b"r3\n"}
BETA_V1 = {"SKILL.md": b"---\nname: specone-beta\n---\nbeta one\n"}
BETA_NOW = {"SKILL.md": b"---\nname: specone-beta\n---\nbeta now\n"}
ALPHA = f"{AGENTS_DIR}/specone-alpha"
BETA = f"{AGENTS_DIR}/specone-beta"


def write_bytes(folder: Path, files: Mapping[str, bytes]) -> Path:
    """Writes files with exact bytes below a folder (no newline translation).

    Args:
        folder: The folder; created when missing.
        files: POSIX paths relative to `folder` mapped to their bytes.

    Returns:
        `folder`.
    """
    folder.mkdir(parents=True, exist_ok=True)
    for rel, data in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return folder


def release_map(files: Mapping[str, bytes]) -> dict[str, str]:
    """Hashes one release of a skill the way the release hash list does.

    Args:
        files: Relative POSIX path to bytes.

    Returns:
        Relative path to the SHA-256 hex digest of its exact bytes.
    """
    return {rel: hashlib.sha256(data).hexdigest() for rel, data in files.items()}


RELEASES = {
    "specone-alpha": [release_map(ALPHA_V1), release_map(ALPHA_V2)],
    "specone-beta": [release_map(BETA_V1)],
}


def try_symlink(link: Path, target: Path) -> bool:
    """Makes a symlink, or tells that this platform or account cannot.

    Args:
        link: The link to create.
        target: What it points to.

    Returns:
        True when the link was made.
    """
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        return False
    return True


class SkillUpgradeTestCase(ToolsTestCase):
    """SKILL-UPGRADE: init against a temporary skills folder and release list."""

    def setUp(self) -> None:
        """Builds a project and a temporary specone skills folder outside it.

        `specone.tools.portable_skills_dir` is patched to return the temporary
        folder, so the tests never depend on the real generated list.
        """
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name).resolve()
        self.addCleanup(self._tmp.cleanup)
        self.skills = tmp / "specone" / "templates" / "skills"
        write_bytes(self.skills / "specone-alpha", ALPHA_NOW)
        write_bytes(self.skills / "specone-beta", BETA_NOW)
        self.releases = self.skills.parent / "skill-releases.json"
        self.write_releases(RELEASES)
        self.root = write_files(tmp / "proj", {"app.py": "print(1)\n"})
        patcher = mock.patch("specone.tools.portable_skills_dir", return_value=self.skills)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_releases(self, data: object) -> None:
        """Writes the release hash list next to the skills folder."""
        self.releases.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", "utf-8")

    def place(self, rel: str, files: Mapping[str, bytes]) -> Path:
        """Places a skill copy at a root-relative path, replacing what is there."""
        target = self.root / rel
        if target.exists():
            shutil.rmtree(target)
        return write_bytes(target, files)

    def methods(self, payload: Mapping[str, Any]) -> dict[str, str]:
        """Maps each path in the payload to its method."""
        return {i["path"]: i["method"] for i in payload["tools"]}

    def conflicts(self, payload: Mapping[str, Any]) -> list[str]:
        """Lists the paths the `skills_conflict` warning names."""
        found = [w for w in payload["warnings"] if w["code"] == "skills_conflict"]
        return found[0]["files"] if found else []

    def hidden_entries(self) -> list[str]:
        """Lists hidden entries left in the project's `.agents/skills` folder."""
        return sorted(p.name for p in (self.root / AGENTS_DIR).iterdir() if p.name.startswith("."))

    def assert_conflict_untouched(self, *extra: str) -> None:
        """Runs `init --tools codex` and asserts alpha is a conflict left as it is."""
        before = snapshot(self.root / ALPHA)
        payload = self.init_ok(self.root, "--tools", "codex", *extra)
        self.assertEqual(self.methods(payload)[ALPHA], "conflict")
        self.assertIn(ALPHA, self.conflicts(payload))
        self.assertEqual(snapshot(self.root / ALPHA), before)


class SkillUpgradeAC01Test(SkillUpgradeTestCase):
    """SKILL-UPGRADE-AC01: untouched old copies are updated."""

    def test_SKILL_UPGRADE_AC01_old_release_copy_is_updated(self) -> None:
        # SKILL-UPGRADE-AC01: a copy equal to an earlier release (not the current one)
        # gets method `update`, then equals the current skill, is not in
        # skills_conflict, exit 0, the payload matches init-1; a current copy stays
        # `unchanged` and is not rewritten.
        self.place(ALPHA, ALPHA_V1)
        self.place(BETA, BETA_NOW)
        beta_before = snapshot(self.root / BETA)
        payload = self.init_ok(self.root, "--tools", "codex")
        methods = self.methods(payload)
        self.assertEqual(methods[ALPHA], "update")
        self.assertEqual(methods[BETA], "unchanged")
        self.assertNotIn(ALPHA, self.conflicts(payload))
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertEqual(snapshot(self.root / BETA), beta_before)
        self.assertEqual(self.hidden_entries(), [])
        again = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(set(self.methods(again).values()), {"unchanged"})

    def test_SKILL_UPGRADE_AC01_second_older_release_and_text_report(self) -> None:
        # SKILL-UPGRADE-AC01: a copy of any earlier release (here the later one) is
        # updated, and the text report says "updated".
        self.place(ALPHA, ALPHA_V2)
        self.place(BETA, BETA_V1)
        text = self.init_text(self.root, "--tools", "codex")
        self.assertIn(f"updated {ALPHA} (codex)", text)
        self.assertIn(f"updated {BETA} (codex)", text)
        self.assertNotIn("conflict", text)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertEqual(folder_files(self.root / BETA), BETA_NOW)

    def test_SKILL_UPGRADE_AC01_plain_init_rechecks_and_updates(self) -> None:
        # SKILL-UPGRADE-AC01: a plain `specone init` re-checks the recorded tools and
        # updates an untouched old copy too.
        self.init_ok(self.root, "--tools", "codex")
        self.place(ALPHA, ALPHA_V1)
        code, payload, err = self.init(self.root)
        self.assertEqual(code, 0, (payload, err))
        self.assertEqual(check(payload, load_schema("init-1")), [])
        self.assertEqual(self.methods(payload)[ALPHA], "update")
        self.assertNotIn(ALPHA, self.conflicts(payload))
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)

    def test_SKILL_UPGRADE_AC01_dry_run_says_would_update_and_writes_nothing(self) -> None:
        # SKILL-UPGRADE-AC01: with --dry-run the item is `update`, the text says
        # "would update", and nothing is written.
        self.place(ALPHA, ALPHA_V1)
        self.place(BETA, BETA_NOW)
        before = snapshot(self.root)
        payload = self.init_ok(self.root, "--tools", "codex", "--dry-run")
        self.assertEqual(self.methods(payload)[ALPHA], "update")
        self.assertNotIn(ALPHA, self.conflicts(payload))
        self.assertEqual(snapshot(self.root), before)
        text = self.init_text(self.root, "--tools", "codex", "--dry-run")
        self.assertIn(f"would update {ALPHA} (codex)", text)
        self.assertEqual(snapshot(self.root), before)

    def test_SKILL_UPGRADE_AC01_shared_path_updated_once(self) -> None:
        # SKILL-UPGRADE-AC01 (Constraints): codex and cursor share .agents/skills; the
        # path is planned and updated once, and each tool gets an `update` item.
        self.place(ALPHA, ALPHA_V1)
        self.place(BETA, BETA_NOW)
        real_copytree = shutil.copytree
        sources: list[str] = []

        def counting(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
            sources.append(Path(src).name)
            return real_copytree(src, dst, *args, **kwargs)

        with mock.patch("specone.tools.shutil.copytree", side_effect=counting):
            payload = self.init_ok(self.root, "--tools", "codex,cursor")
        alpha = [i for i in payload["tools"] if i["path"] == ALPHA]
        self.assertEqual(
            [(i["tool"], i["method"]) for i in alpha], [("codex", "update"), ("cursor", "update")]
        )
        self.assertLessEqual(sources.count("specone-alpha"), 1)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        self.assertEqual(self.hidden_entries(), [])

    def test_SKILL_UPGRADE_AC01_copy_failure_keeps_old_copy(self) -> None:
        # SKILL-UPGRADE-AC01 (Constraints): when copying the new skill fails, the old
        # copy stays as it was, no hidden folder is left and init exits 1.
        self.place(ALPHA, ALPHA_V1)
        self.place(BETA, BETA_NOW)
        before = snapshot(self.root / ALPHA)

        def failing(*_args: Any, **_kwargs: Any) -> Any:
            raise OSError("disk full")

        with mock.patch("specone.tools.shutil.copytree", side_effect=failing):
            code, out, err = run_cli(["--root", str(self.root), "init", "--tools", "codex"])
        self.assertEqual(code, 1, out + err)
        self.assertEqual(snapshot(self.root / ALPHA), before)
        self.assertEqual(self.hidden_entries(), [])

    def test_SKILL_UPGRADE_AC01_swap_failure_keeps_old_copy(self) -> None:
        # SKILL-UPGRADE-AC01 (Constraints): when moving the new folder into place
        # fails, the old copy is put back, no hidden folder is left, init exits 1.
        self.place(ALPHA, ALPHA_V1)
        self.place(BETA, BETA_NOW)
        target = str(self.root / ALPHA)
        real_rename, real_replace = os.rename, os.replace
        failed: list[str] = []

        def guard(real: Any) -> Any:
            # The first move into the target (the new folder) fails; the move
            # that puts the old copy back is allowed.
            def move(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
                if os.fspath(dst) == target and not failed:
                    failed.append(os.fspath(src))
                    raise OSError("rename failed")
                return real(src, dst, *args, **kwargs)

            return move

        with (
            mock.patch("os.rename", side_effect=guard(real_rename)),
            mock.patch("os.replace", side_effect=guard(real_replace)),
        ):
            code, out, err = run_cli(["--root", str(self.root), "init", "--tools", "codex"])
        self.assertEqual(code, 1, out + err)
        self.assertTrue(failed, "the new folder was never moved into place")
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_V1)
        self.assertEqual(self.hidden_entries(), [])

    def test_SKILL_UPGRADE_AC01_old_copy_left_over_fails_and_names_folder(self) -> None:
        # SKILL-UPGRADE-AC01 (Constraints): when the old copy cannot be removed after
        # the swap, the new skill stays in place but init exits 1 and names the
        # hidden folder left behind, so it is never silently left there.
        self.place(ALPHA, ALPHA_V1)
        self.place(BETA, BETA_NOW)
        agents = self.root / AGENTS_DIR
        real_rmtree = shutil.rmtree

        def failing(path: Any, *args: Any, **kwargs: Any) -> Any:
            # Removing a hidden folder in .agents/skills fails like a locked file:
            # ignore_errors=True leaves it in place silently, otherwise it raises.
            where = Path(path)
            if where.parent == agents and where.name.startswith("."):
                if kwargs.get("ignore_errors") or (args and args[0]):
                    return None
                raise OSError("cannot remove")
            return real_rmtree(path, *args, **kwargs)

        with mock.patch("specone.tools.shutil.rmtree", side_effect=failing):
            code, out, err = run_cli(["--root", str(self.root), "init", "--tools", "codex"])
        self.assertEqual(code, 1, out + err)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        left = self.hidden_entries()
        self.assertTrue(left, "the hidden folder holding the old copy was not left in place")
        for name in left:
            self.assertIn(name, out + err)


class SkillUpgradeAC02Test(SkillUpgradeTestCase):
    """SKILL-UPGRADE-AC02: edited copies are still left alone."""

    def setUp(self) -> None:
        super().setUp()
        self.place(BETA, BETA_V1)  # an untouched old copy next to each edited one

    def assert_beta_updated_alpha_conflict(self, *extra: str) -> None:
        """Asserts alpha is a conflict left as it is while beta is updated."""
        before = snapshot(self.root / ALPHA)
        payload = self.init_ok(self.root, "--tools", "codex", *extra)
        methods = self.methods(payload)
        self.assertEqual(methods[BETA], "update")
        self.assertEqual(methods[ALPHA], "conflict")
        self.assertEqual(self.conflicts(payload), [ALPHA])
        self.assertEqual(snapshot(self.root / ALPHA), before)

    def test_SKILL_UPGRADE_AC02_changed_added_removed_and_mixed_are_conflicts(self) -> None:
        # SKILL-UPGRADE-AC02: a changed file, an added file, a removed file and files
        # mixed from two releases are `conflict`, named in skills_conflict, unchanged.
        cases = {
            "changed": {**ALPHA_V1, "SKILL.md": ALPHA_V1["SKILL.md"] + b"team edit\n"},
            "added": {**ALPHA_V1, "notes.md": b"ours\n"},
            "removed": {"SKILL.md": ALPHA_V1["SKILL.md"]},
            "mixed": {
                "SKILL.md": ALPHA_V1["SKILL.md"],
                "references/r.md": ALPHA_V2["references/r.md"],
            },
        }
        for name, files in cases.items():
            with self.subTest(case=name):
                self.place(ALPHA, files)
                self.place(BETA, BETA_V1)
                self.assert_beta_updated_alpha_conflict()

    def test_SKILL_UPGRADE_AC02_crlf_only_change_is_conflict(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): exact bytes, no newline normalisation; a
        # copy that differs from a release only in CRLF line ends is a conflict.
        crlf = {rel: data.replace(b"\n", b"\r\n") for rel, data in ALPHA_V1.items()}
        self.place(ALPHA, crlf)
        self.assert_beta_updated_alpha_conflict()

    def test_SKILL_UPGRADE_AC02_symlink_in_copy_is_conflict(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): a copy holding a link, even to a file with
        # the release's exact bytes, is a conflict and the link is kept.
        self.place(ALPHA, ALPHA_V1)
        outside = write_bytes(self.root.parent / "elsewhere", {"r.md": ALPHA_V1["references/r.md"]})
        ref = self.root / ALPHA / "references" / "r.md"
        ref.unlink()
        if not try_symlink(ref, outside / "r.md"):
            self.skipTest("symlinks not supported here")
        self.assert_beta_updated_alpha_conflict()
        self.assertTrue(ref.is_symlink())

    @POSIX_ONLY
    def test_SKILL_UPGRADE_AC02_fifo_in_copy_is_conflict(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): a copy holding a non-regular file (a FIFO)
        # next to the release's files is a conflict and is never read.
        # Opening a FIFO for reading blocks, so the plan runs in a thread with a
        # timeout: a hang fails as an assertion instead of stalling the run.
        if not hasattr(os, "mkfifo"):
            self.skipTest("no FIFOs here")
        tools = tools_module()
        self.place(ALPHA, ALPHA_V1)
        pipe = self.root / ALPHA / "pipe"
        os.mkfifo(pipe)
        result: list[Any] = []

        def plan() -> None:
            result.append(tools.plan_tools(self.root, ["codex"], self.skills))

        worker = threading.Thread(target=plan, daemon=True)
        worker.start()
        worker.join(timeout=5)
        if worker.is_alive():
            # Unblock the reader stuck on the FIFO, so the thread can end.
            with contextlib.suppress(OSError):
                fd = os.open(pipe, os.O_WRONLY | os.O_NONBLOCK)
                os.close(fd)
            worker.join(timeout=5)
            self.fail("planning a copy that holds a FIFO blocked on reading it")
        methods = {i.path: i.method for i in result[0]}
        self.assertEqual(methods[ALPHA], "conflict")
        self.assertEqual(methods[BETA], "update")
        self.assertTrue(stat.S_ISFIFO(os.lstat(pipe).st_mode))
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_V1)

    def lock_folder(self, folder: Path) -> None:
        """Makes a folder unlistable (mode 0) and restores it in cleanup.

        Skips when the folder can still be listed (root ignores modes).
        """
        folder.chmod(0)

        def restore() -> None:
            # An update may have moved the folder; the temporary folder cleanup
            # then handles it.
            with contextlib.suppress(FileNotFoundError):
                folder.chmod(stat.S_IRWXU)

        self.addCleanup(restore)
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root can list any folder")
        try:
            os.listdir(folder)
        except OSError:
            return
        self.skipTest("folder modes do not stop listing here")

    @POSIX_ONLY
    def test_SKILL_UPGRADE_AC02_unlistable_subfolder_is_conflict(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): a copy equal to an older release plus an
        # added subfolder that cannot be listed cannot be proven untouched: it is a
        # `conflict`, named in skills_conflict, and no file changes.
        self.place(ALPHA, ALPHA_V1)
        locked = self.root / ALPHA / "locked"
        write_bytes(locked, {"ours.md": b"ours\n"})
        before = snapshot(self.root / ALPHA)
        self.lock_folder(locked)
        payload = self.init_ok(self.root, "--tools", "codex")
        methods = self.methods(payload)
        self.assertEqual(methods[ALPHA], "conflict")
        self.assertEqual(methods[BETA], "update")
        self.assertEqual(self.conflicts(payload), [ALPHA])
        locked.chmod(stat.S_IRWXU)
        self.assertEqual(snapshot(self.root / ALPHA), before)

    @POSIX_ONLY
    def test_SKILL_UPGRADE_AC02_release_hashes_none_for_unlistable_subfolder(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): hashing a folder that holds a subfolder
        # which cannot be listed gives no map (None), never a partial one.
        tools = tools_module()
        self.place(ALPHA, ALPHA_V1)
        locked = self.root / ALPHA / "locked"
        write_bytes(locked, {"ours.md": b"ours\n"})
        self.lock_folder(locked)
        self.assertIsNone(tools._release_hashes(self.root / ALPHA))

    def test_SKILL_UPGRADE_AC02_bad_release_list_means_conflict(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): a missing, unreadable, invalid or
        # wrong-shape list means no copy counts as untouched: old copies stay
        # conflicts and init exits 0.
        bad: dict[str, str | None] = {
            "missing": None,
            "invalid json": "{not json",
            "not utf-8": "",  # written as raw bytes below
            "a list": "[]",
            "skill not a list": json.dumps({"specone-alpha": release_map(ALPHA_V1)}),
            "map not a map": json.dumps({"specone-alpha": [["SKILL.md"]]}),
            "hash not a string": json.dumps({"specone-alpha": [{"SKILL.md": 5}]}),
        }
        for name, text in bad.items():
            with self.subTest(case=name):
                if text is None:
                    self.releases.unlink(missing_ok=True)
                elif name == "not utf-8":
                    self.releases.write_bytes(b"\xff\xfe{")
                else:
                    self.releases.write_text(text, "utf-8")
                self.place(ALPHA, ALPHA_V1)
                self.assert_conflict_untouched()

    def test_SKILL_UPGRADE_AC02_skill_with_no_entry_is_conflict(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): a skill with no entry in the list has no
        # untouched copy; another skill's entry still updates its copy.
        self.write_releases({"specone-beta": [release_map(BETA_V1)]})
        self.place(ALPHA, ALPHA_V1)
        self.assert_beta_updated_alpha_conflict()

    def test_SKILL_UPGRADE_AC02_old_release_plus_cache_file_is_conflict(self) -> None:
        # SKILL-UPGRADE-AC02 (Constraints): a copy equal to an older release plus an
        # added cache file (`.DS_Store`, or `__pycache__/x.pyc`) is not provably
        # untouched: it is a `conflict`, named in skills_conflict, and the added file
        # is still there (end-review F7/F11).
        cases = {
            ".DS_Store": {**ALPHA_V1, ".DS_Store": b"finder\n"},
            "__pycache__/x.pyc": {**ALPHA_V1, "__pycache__/x.pyc": b"\x00pyc\n"},
        }
        for added, files in cases.items():
            with self.subTest(added=added):
                self.place(ALPHA, files)
                self.place(BETA, BETA_V1)
                self.assert_beta_updated_alpha_conflict()
                self.assertEqual((self.root / ALPHA / added).read_bytes(), files[added])

    def test_SKILL_UPGRADE_AC02_current_copy_plus_ds_store_stays_unchanged(self) -> None:
        # SKILL-UPGRADE-AC02 guard: the `unchanged` rule is not changed; a copy equal
        # to the CURRENT skill plus a `.DS_Store` stays `unchanged` and is not touched.
        self.place(ALPHA, {**ALPHA_NOW, ".DS_Store": b"finder\n"})
        before = snapshot(self.root / ALPHA)
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(self.methods(payload)[ALPHA], "unchanged")
        self.assertNotIn(ALPHA, self.conflicts(payload))
        self.assertEqual(snapshot(self.root / ALPHA), before)

    @POSIX_ONLY
    def test_SKILL_UPGRADE_AC02_current_copy_plus_unlistable_subfolder_stays_unchanged(
        self,
    ) -> None:
        # SKILL-UPGRADE-AC02 guard / INSTALL-ANY-TOOL-AC03: the `unchanged` rule is not
        # changed; a copy equal to the CURRENT skill plus an added subfolder that
        # cannot be listed stays `unchanged` (as before), is not a conflict, and no
        # file changes.
        self.place(ALPHA, ALPHA_NOW)
        locked = self.root / ALPHA / "locked"
        write_bytes(locked, {"ours.md": b"ours\n"})
        before = snapshot(self.root / ALPHA)
        self.lock_folder(locked)
        payload = self.init_ok(self.root, "--tools", "codex")
        self.assertEqual(self.methods(payload)[ALPHA], "unchanged")
        self.assertNotIn(ALPHA, self.conflicts(payload))
        locked.chmod(stat.S_IRWXU)
        self.assertEqual(snapshot(self.root / ALPHA), before)

    def test_SKILL_UPGRADE_AC02_copy_edited_after_planning_is_not_replaced(self) -> None:
        # SKILL-UPGRADE-AC01 failure path / SKILL-UPGRADE-AC02: when the copy is edited
        # between planning and applying, apply_tools re-checks it before the swap,
        # does not replace it, raises SpeconeError naming the path (init exit 1) and
        # leaves no hidden staging folder (end-review F10).
        tools = tools_module()
        self.place(ALPHA, ALPHA_V1)
        items = tools.plan_tools(self.root, ["codex"], self.skills)
        self.assertEqual({i.path: i.method for i in items}[ALPHA], "update")
        edited = self.root / ALPHA / "SKILL.md"
        edited.write_bytes(ALPHA_V1["SKILL.md"] + b"team edit\n")
        before = snapshot(self.root / ALPHA)
        with self.assertRaises(tools.SpeconeError) as ctx:
            tools.apply_tools(self.root, items)
        self.assertIn(ALPHA, str(ctx.exception))
        self.assertEqual(snapshot(self.root / ALPHA), before)
        self.assertEqual(edited.read_bytes(), ALPHA_V1["SKILL.md"] + b"team edit\n")
        self.assertEqual(self.hidden_entries(), [])

    def test_SKILL_UPGRADE_AC01_copy_changed_to_other_release_after_planning_is_not_replaced(
        self,
    ) -> None:
        # SKILL-UPGRADE-AC01 Constraint: just before replacing a copy init checks it
        # again; a copy that changed since planning, even to another release's
        # files, is left alone and init exits 1 (SpeconeError naming the path).
        tools = tools_module()
        self.place(ALPHA, ALPHA_V1)
        items = tools.plan_tools(self.root, ["codex"], self.skills)
        self.assertEqual({i.path: i.method for i in items}[ALPHA], "update")
        self.place(ALPHA, ALPHA_V2)
        before = snapshot(self.root / ALPHA)
        with self.assertRaises(tools.SpeconeError) as ctx:
            tools.apply_tools(self.root, items)
        self.assertIn(ALPHA, str(ctx.exception))
        self.assertEqual(snapshot(self.root / ALPHA), before)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_V2)
        self.assertEqual(self.hidden_entries(), [])


class SwapRollbackFailTestCase(SkillUpgradeTestCase):
    """SWAP-ROLLBACK-FAIL: the swap of a skill copy and its undo both fail."""

    def staging_folders(self) -> list[str]:
        """Lists beta's hidden staging folders in `.agents/skills`."""
        return [n for n in self.hidden_entries() if n.startswith(".specone-beta-")]

    def assert_names_restore(self, message: str, staging_rel: str) -> None:
        """Asserts a message names the staging folder, the old copy and the restore move.

        The restore move is a line naming `<staging>/old` and then the skill
        path it goes back to. Paths are compared in POSIX form.
        """
        text = message.replace("\\", "/")
        old_rel = f"{staging_rel}/old"
        self.assertIn(staging_rel, text)
        self.assertIn(old_rel, text)
        moves = [
            line
            for line in text.splitlines()
            if old_rel in line and BETA in line[line.index(old_rel) + len(old_rel) :]
        ]
        self.assertTrue(moves, f"no restore move from {old_rel} to {BETA} in: {message}")


class SwapRollbackFailAC01Test(SwapRollbackFailTestCase):
    """SWAP-ROLLBACK-FAIL-AC01: a double failure says how to restore."""

    def run_double_failure(self, *extra: str) -> tuple[int, str, str, list[str]]:
        """Runs init with every move into beta's folder failing.

        Alpha (first in skill order) is updated as usual; for beta both the
        swap (new -> target) and the undo (old -> target) fail.

        Returns:
            The exit code, stdout, stderr and the sources of the failed moves.
        """
        self.place(ALPHA, ALPHA_V1)
        self.place(BETA, BETA_V1)
        target = str(self.root / BETA)
        real_rename, real_replace = os.rename, os.replace
        failed: list[str] = []

        def guard(real: Any) -> Any:
            def move(src: Any, dst: Any, *args: Any, **kwargs: Any) -> Any:
                if os.fspath(dst) == target:
                    failed.append(os.fspath(src))
                    raise OSError("rename failed")
                return real(src, dst, *args, **kwargs)

            return move

        with (
            mock.patch("os.rename", side_effect=guard(real_rename)),
            mock.patch("os.replace", side_effect=guard(real_replace)),
        ):
            code, out, err = run_cli(["--root", str(self.root), "init", "--tools", "codex", *extra])
        return code, out, err, failed

    def assert_state_kept(self, failed: list[str]) -> str:
        """Asserts both moves were tried, alpha is updated and beta's staging is kept.

        Returns:
            The staging folder relative to the project, in POSIX form.
        """
        self.assertGreaterEqual(len(failed), 2, f"swap and undo were not both tried: {failed}")
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        staging = self.staging_folders()
        self.assertEqual(len(staging), 1, f"beta's staging folder was not kept: {staging}")
        folder = self.root / AGENTS_DIR / staging[0]
        self.assertEqual(folder_files(folder / "old"), BETA_V1)
        self.assertEqual(folder_files(folder / "new"), BETA_NOW)
        return f"{AGENTS_DIR}/{staging[0]}"

    def assert_error(self, message: str, staging_rel: str) -> None:
        """Asserts the error says how to restore the skill.

        It names the skill, uses paths relative to the project, names the
        restore move and the skill already updated in this run.
        """
        self.assertIn(BETA, message.replace("\\", "/"))
        self.assertNotIn(str(self.root), message, "paths must be relative to the project")
        self.assert_names_restore(message, staging_rel)
        self.assertIn(ALPHA, message.replace("\\", "/"), "the skill updated earlier is not named")

    def test_SWAP_ROLLBACK_FAIL_AC01_text_error_says_how_to_restore(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC01: text output; exit 1, staging folder kept with old
        # and new, the error names the skill, the staging folder (relative), the old
        # copy's folder, the restore move and the skill updated earlier (alpha).
        code, out, err, failed = self.run_double_failure()
        self.assertEqual(code, 1, out + err)
        staging_rel = self.assert_state_kept(failed)
        self.assert_error(err, staging_rel)

    def test_SWAP_ROLLBACK_FAIL_AC01_json_error_says_how_to_restore(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC01: --json output; exit 1, one specone.error/1
        # document whose error carries the same facts as the text.
        code, out, err, failed = self.run_double_failure("--json")
        self.assertEqual(code, 1, out + err)
        payload = json.loads(out)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertFalse(payload["ok"])
        staging_rel = self.assert_state_kept(failed)
        self.assert_error(payload["error"], staging_rel)


class SwapRollbackFailAC02Test(SwapRollbackFailTestCase):
    """SWAP-ROLLBACK-FAIL-AC02: the broken skill is never silently recreated."""

    STAGING = ".specone-beta-k3x9q2"

    def leave_double_failure(self, *, empty_folder: bool) -> Path:
        """Builds the state a double failure leaves for beta.

        Alpha is an untouched old copy (to be updated as usual); beta's folder
        is missing or empty and its staging folder holds `old` and `new`.

        Returns:
            The staging folder.
        """
        self.place(ALPHA, ALPHA_V1)
        staging = self.root / AGENTS_DIR / self.STAGING
        write_bytes(staging / "old", BETA_V1)
        write_bytes(staging / "new", BETA_NOW)
        if empty_folder:
            (self.root / BETA).mkdir(parents=True)
        return staging

    def check_rerun(self, *, empty_folder: bool) -> None:
        """Reruns init and asserts beta is a conflict naming the restore step."""
        staging = self.leave_double_failure(empty_folder=empty_folder)
        staging_before = snapshot(staging)
        payload = self.init_ok(self.root, "--tools", "codex")
        methods = self.methods(payload)
        self.assertEqual(methods[BETA], "conflict")
        self.assertIn(BETA, self.conflicts(payload))
        if empty_folder:
            self.assertEqual(os.listdir(self.root / BETA), [], "beta was written")
        else:
            self.assertFalse(os.path.lexists(self.root / BETA), "beta was recreated")
        self.assertEqual(snapshot(staging), staging_before)
        staging_rel = f"{AGENTS_DIR}/{self.STAGING}"
        named = [
            w
            for w in payload["warnings"]
            if staging_rel in (w["message"] + " ".join(w["files"])).replace("\\", "/")
        ]
        self.assertTrue(named, f"no warning names the leftover {staging_rel}")
        self.assert_names_restore(
            "\n".join(w["message"] + " " + " ".join(w["files"]) for w in named), staging_rel
        )
        # Other skills are handled as usual.
        self.assertEqual(methods[ALPHA], "update")
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)

    def test_SWAP_ROLLBACK_FAIL_AC02_missing_folder_is_not_recreated(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02: beta's folder is missing and its staging folder is
        # left; rerunning init does not write beta, reports a conflict naming the
        # staging folder and the restore step, and alpha is updated as usual.
        self.check_rerun(empty_folder=False)

    def test_SWAP_ROLLBACK_FAIL_AC02_empty_folder_is_not_filled(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02: beta's folder is empty and its staging folder is
        # left; same as the missing case.
        self.check_rerun(empty_folder=True)

    def test_SWAP_ROLLBACK_FAIL_AC02_text_report_names_restore_step(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02: the text report also names the leftover staging
        # folder and the restore step, and beta is still not written.
        self.leave_double_failure(empty_folder=False)
        text = self.init_text(self.root, "--tools", "codex")
        self.assert_names_restore(text, f"{AGENTS_DIR}/{self.STAGING}")
        self.assertFalse(os.path.lexists(self.root / BETA), "beta was recreated")
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)

    def leave_foreign_folders(self, *names: str) -> None:
        """Leaves beta missing and hidden folders with `old` that are not beta's staging.

        Alpha is an untouched old copy (to be updated as usual).
        """
        self.place(ALPHA, ALPHA_V1)
        for name in names:
            write_bytes(self.root / AGENTS_DIR / name / "old", BETA_V1)

    def assert_beta_written(self, payload: Mapping[str, Any], err: str, *names: str) -> None:
        """Asserts beta is written as usual and no output names the given folders."""
        self.assertEqual(self.methods(payload)[BETA], "copy", payload)
        self.assertNotIn(BETA, self.conflicts(payload))
        self.assertEqual(folder_files(self.root / BETA), BETA_NOW)
        self.assertEqual(folder_files(self.root / ALPHA), ALPHA_NOW)
        output = json.dumps(payload) + err
        for name in names:
            self.assertNotIn(name, output, f"{name} was named in the output")

    def run_foreign(self, *names: str) -> None:
        """Runs init with --json against foreign folders and checks beta and the output."""
        self.leave_foreign_folders(*names)
        code, payload, err = self.init(self.root, "--tools", "codex")
        self.assertEqual(code, 0, (payload, err))
        self.assert_beta_written(payload, err, *names)

    def run_foreign_text(self, *names: str) -> None:
        """Runs init with text output against foreign folders and checks beta and the output."""
        self.leave_foreign_folders(*names)
        code, out, err = run_cli(["--root", str(self.root), "init", "--tools", "codex"])
        self.assertEqual(code, 0, out + err)
        for name in names:
            self.assertNotIn(name, out + err, f"{name} was named in the output")
        self.assertEqual(folder_files(self.root / BETA), BETA_NOW)

    OTHER_SKILL = ".specone-beta-extra-abc12345"
    SHELL_NAMES = (".specone-beta-$(touch x)", ".specone-beta-a;b")

    def test_SWAP_ROLLBACK_FAIL_AC02_other_skill_staging_is_not_a_leftover(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02: a staging folder of another skill (specone-beta-extra,
        # its suffix holds '-') is not beta's leftover; beta is written as usual.
        self.run_foreign(self.OTHER_SKILL)

    def test_SWAP_ROLLBACK_FAIL_AC02_other_skill_staging_text_not_named(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02: same in the text report; the folder is not named.
        self.run_foreign_text(self.OTHER_SKILL)

    def test_SWAP_ROLLBACK_FAIL_AC02_shell_syntax_name_is_not_a_leftover(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02 (security): a folder whose name has shell syntax is
        # never taken as a leftover nor printed in a restore command.
        self.run_foreign(*self.SHELL_NAMES)
        self.assertFalse(os.path.lexists(self.root / "x"))

    def test_SWAP_ROLLBACK_FAIL_AC02_shell_syntax_name_text_not_named(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02 (security): same in the text report.
        self.run_foreign_text(*self.SHELL_NAMES)

    def test_SWAP_ROLLBACK_FAIL_AC02_leftover_only_warning_does_not_say_differ(self) -> None:
        # SWAP-ROLLBACK-FAIL-AC02: when the only conflict is a leftover, the warning
        # does not say the folder exists and differs, nor that rerunning init replaces
        # it; it still names the staging folder and the restore step.
        self.leave_double_failure(empty_folder=False)
        payload = self.init_ok(self.root, "--tools", "codex")
        found = [w for w in payload["warnings"] if w["code"] == "skills_conflict"]
        self.assertEqual(len(found), 1, payload["warnings"])
        message = found[0]["message"]
        self.assertNotIn("exist and differ", message)
        self.assertNotIn("run init again", message)
        self.assert_names_restore(message, f"{AGENTS_DIR}/{self.STAGING}")
