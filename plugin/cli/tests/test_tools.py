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
import importlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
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
SKILL_NAMES = tuple(sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file()))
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
        code, out = run_cmd(["tools/specone/specone", "--version"], tmp / "proj", env)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip(), f"specone {__version__}")
        (tmp / "alias").symlink_to(tmp / "proj" / "tools" / "specone", target_is_directory=True)
        (tmp / "bin").mkdir()
        (tmp / "bin" / "specone").symlink_to(tmp / "proj" / "tools" / "specone" / "specone")
        (tmp / "bin" / "rel-specone").symlink_to(Path("../proj/tools/specone/specone"))
        for argv0 in ("alias/specone", "bin/specone", "bin/rel-specone"):
            with self.subTest(argv0=argv0):
                code, out = run_cmd([argv0, "--version"], tmp, path_env(tmp))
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
        code, out = run_cmd([str(copy / "specone"), "--version"], tmp, env)
        self.assertEqual(code, 2, out)
        self.assertIn("Python 3.11", out)
        self.assertIn("https://www.python.org/downloads/", out)


class EndToEndAC01Test(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC01, AC02: dist branch as a submodule, init, clone."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        return Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def dist_project(self) -> tuple[Path, Path, dict[str, str]]:
        """Builds a specone repo with a dist branch and a project that adds it.

        Returns:
            The temp folder, the project (with one commit holding specone and
            the init output) and the environment.
        """
        tmp = self.tmp()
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
            self.assertEqual(dist.main(["--repo", str(source)]), 0, out.getvalue())
        project = write_files(tmp / "proj", {"app.py": "print(1)\n"})
        git(project, "init", "-q")
        commit_all(project, "app")
        git(project, "submodule", "add", "-q", "-b", "dist", str(source), SUBMODULE)
        code, text = run_cmd(
            ["tools/specone/specone", "init", "--tools", "claude,codex", "--json"], project, env
        )
        self.assertEqual(code, 0, text)
        items = json.loads(text)["tools"]
        self.assertEqual({i["method"] for i in items}, {"link"})
        self.assertEqual(len(items), 2 * len(SKILL_NAMES))
        commit_all(project, "add specone")
        return tmp, project, env

    @POSIX_ONLY
    def test_INSTALL_ANY_TOOL_AC01_submodule_init_clone_recursive(self) -> None:
        # INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02: after `git clone --recursive`
        # the launcher runs and every specone-* link resolves to a SKILL.md.
        tmp, project, env = self.dist_project()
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
        tmp, project, env = self.dist_project()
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
        rule = "in this tool always write it as `specone-<name>`."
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
        # INSTALL-ANY-TOOL-AC06: no portable SKILL.md shows a `/specone:` command;
        # the plugin skills still do.
        for name in SKILL_NAMES:
            with self.subTest(skill=name):
                portable = (PORTABLE / f"specone-{name}" / "SKILL.md").read_text(encoding="utf-8")
                self.assertEqual(portable.count("/specone:"), 1)  # only in the rule
                self.assertIn("always write it as `specone-<name>`", " ".join(portable.split()))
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
            self.assertEqual((root / "AGENTS.md").read_text("utf-8"), "# Spec Kit project\n")
            self.assertIsNotNone(payload["agents_section"])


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
