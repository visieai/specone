"""Tests for `scripts/dist.py`, the slim `dist` branch builder (D0029).

Spec: INSTALL-ANY-TOOL-AC04 (`make dist`, the slim dist branch; retagged from
AC01 on 2026-12-01, PLUGIN-BASE design Q1), INSTALL-ANY-TOOL-AC05 and AC01
(specone pulled into a repo as a git submodule on the `dist` branch), CLI-INIT-AC05
(the launcher it writes). Every git test
runs in a temporary repository with a throwaway identity; the specone
repository itself is never touched. `scripts/dist.py` is loaded by file
path, so a missing script fails only these tests.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from specone import __version__
from tests.git_support import REPO, commit_all, copy_specone, git, git_env, path_env
from tests.git_support import run as run_cmd
from tests.support import POSIX_ONLY, rmtree_force

DIST_SCRIPT = REPO / "scripts" / "dist.py"
FIRST_COMMIT_HINT = 'git add -A && git commit -m "chore: first commit"'


def dist_module() -> Any:
    """Loads `scripts/dist.py` by path.

    Returns:
        The module (typed `Any` so the tests type-check before it exists).
    """
    name = "specone_dist_script"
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
def git_environment(**extra: str) -> Iterator[None]:
    """Applies `git_env()` to `os.environ` for in-process `dist.main` calls.

    Args:
        **extra: More variables to set.

    Yields:
        Nothing; the old environment is restored afterwards.
    """
    with mock.patch.dict(os.environ, git_env(extra), clear=True):
        yield


def run_dist(repo: Path, **extra: str) -> tuple[int, str]:
    """Runs `dist.main(["--repo", repo])` in-process.

    Args:
        repo: The repository to build from.
        **extra: More environment variables.

    Returns:
        The exit code and stdout + stderr.
    """
    dist = dist_module()
    out = io.StringIO()
    with (
        git_environment(**extra),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(out),
    ):
        code = dist.main(["--repo", str(repo)])
    return int(code), out.getvalue()


def tree_files(folder: Path) -> dict[str, int]:
    """Lists files below a folder with their permission bits.

    Args:
        folder: The folder.

    Returns:
        POSIX relative path to `st_mode & 0o777`.
    """
    return {
        p.relative_to(folder).as_posix(): stat.S_IMODE(p.stat().st_mode)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def ls_tree(repo: Path, ref: str) -> dict[str, str]:
    """Lists the files of a commit with their git modes.

    Args:
        repo: The repository.
        ref: A commit or branch.

    Returns:
        Path to git mode (for example `100755`).
    """
    out = git(repo, "ls-tree", "-r", "--full-tree", ref)
    entries: dict[str, str] = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        entries[path] = meta.split()[0]
    return entries


class DistTestCase(unittest.TestCase):
    """Builds a scratch specone repository with the real source files."""

    def tmp(self) -> Path:
        """Creates a temporary folder removed after the test.

        Returns:
            The resolved folder.
        """
        folder = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(rmtree_force, folder)
        return folder

    def specone_repo(self, *, commit: bool) -> Path:
        """Writes a scratch specone repo with dev files that must stay out of `dist`.

        Args:
            commit: Whether to make a first commit.

        Returns:
            The repository root.
        """
        repo = copy_specone(self.tmp() / "specone", with_tests=True)
        for rel in ("docs/a.md", "specs/x/spec.md", "evals/e.toml", ".github/ci.yml"):
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text("dev\n", encoding="utf-8")
        (repo / "Makefile").write_text("all:\n", encoding="utf-8")
        (repo / "CLAUDE.md").write_text("dev\n", encoding="utf-8")
        (repo / ".gitignore").write_text("/build/\n__pycache__/\n*.pyc\n", encoding="utf-8")
        cache = repo / "plugin" / "cli" / "src" / "specone" / "__pycache__"
        cache.mkdir(exist_ok=True)
        (cache / "x.pyc").write_bytes(b"\0")
        git(repo, "init", "-q")
        if commit:
            commit_all(repo, "main")
        return repo


class DistFileRuleTest(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC04: which files go into `dist`."""

    def test_INSTALL_ANY_TOOL_AC04_dist_file_rule(self) -> None:
        # INSTALL-ANY-TOOL-AC04: allowlist in, dev files out.
        dist = dist_module()
        inside = (
            "specone",
            "LICENSE",
            "README.md",
            ".claude-plugin/marketplace.json",
            "plugin/.claude-plugin/plugin.json",
            "plugin/cli/bin/specone",
            "plugin/cli/src/specone/cli.py",
            "plugin/cli/pyproject.toml",
            "plugin/skills/status/SKILL.md",
            "plugin/templates/design.md",
        )
        outside = (
            "plugin/cli/tests/test_x.py",
            "plugin/cli/ARCHITECTURE.md",
            "plugin/cli/src/specone/__pycache__/cli.cpython-312.pyc",
            "plugin/cli/src/specone/cli.pyc",
            "docs/PROGRESS.md",
            "specs/features/a/spec.md",
            "evals/README.md",
            ".github/workflows/ci.yml",
            "Makefile",
            "CLAUDE.md",
            "scripts/dist.py",
            ".claude-plugin/other.json",
            "specone-other",
            "pluginx/a",
        )
        for path in inside:
            with self.subTest(path=path):
                self.assertTrue(dist.in_dist(path))
        for path in outside:
            with self.subTest(path=path):
                self.assertFalse(dist.in_dist(path))


class DistIntegrationsTest(unittest.TestCase):
    """HOST-SPECKIT-AC01: the Spec Kit extension ships on the `dist` branch."""

    def test_HOST_SPECKIT_AC01_dist_ships_speckit_integration(self) -> None:
        # HOST-SPECKIT-AC01: `specify extension add --dev tools/specone/plugin/integrations/speckit`
        # needs the folder on `dist`; the allowlist keeps every file of it.
        dist = dist_module()
        folder = REPO / "plugin" / "integrations" / "speckit"
        files = sorted(p.relative_to(REPO).as_posix() for p in folder.rglob("*") if p.is_file())
        self.assertIn("plugin/integrations/speckit/extension.yml", files)
        self.assertIn("plugin/integrations/speckit/commands/verify.md", files)
        for path in files:
            with self.subTest(path=path):
                self.assertTrue(dist.in_dist(path))


class DistWithoutCommitTest(DistTestCase):
    """INSTALL-ANY-TOOL-AC04: `make dist` before the first commit."""

    @POSIX_ONLY
    def test_INSTALL_ANY_TOOL_AC04_dist_refused_without_commit(self) -> None:
        # INSTALL-ANY-TOOL-AC04: exit 1 with the exact commit command; build/dist/
        # holds the slim tree; no dist ref; git status unchanged.
        repo = self.specone_repo(commit=False)
        before = git(repo, "status", "--porcelain", "--untracked-files=all")
        code, out = run_dist(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("no commit", out)
        self.assertIn(FIRST_COMMIT_HINT, out)
        self.assertIn("build/dist/", out)
        files = tree_files(repo / "build" / "dist")
        self.assertIn("plugin/cli/bin/specone", files)
        self.assertIn(".claude-plugin/marketplace.json", files)
        self.assertFalse([p for p in files if p.startswith(("docs/", "plugin/cli/tests/"))])
        self.assertFalse([p for p in files if p.endswith(".pyc")])
        self.assertNotIn("Makefile", files)
        self.assertEqual(files["specone"], 0o755)
        self.assertEqual(files["plugin/cli/bin/specone"], 0o755)
        refs = git(repo, "for-each-ref", "--format=%(refname)")
        self.assertNotIn("refs/heads/dist", refs)
        after = git(repo, "status", "--porcelain", "--untracked-files=all")
        self.assertEqual(before, after)

    def test_INSTALL_ANY_TOOL_AC04_dist_outside_git_exits_2(self) -> None:
        # INSTALL-ANY-TOOL-AC04: outside a git repository it is a setup error.
        folder = self.tmp()
        code, out = run_dist(folder, GIT_CEILING_DIRECTORIES=str(folder.parent))
        self.assertEqual(code, 2, out)
        self.assertIn("not a git repository", out)
        self.assertFalse((folder / "build").exists())


class DistWithCommitTest(DistTestCase):
    """INSTALL-ANY-TOOL-AC04: the `dist` branch from `HEAD`."""

    @POSIX_ONLY
    def test_INSTALL_ANY_TOOL_AC04_dist_branch_from_head_names_source(self) -> None:
        # INSTALL-ANY-TOOL-AC04: the dist tree is exactly the filtered HEAD tree with
        # modes kept, and the message names the source commit.
        dist = dist_module()
        repo = self.specone_repo(commit=True)
        head = git(repo, "rev-parse", "HEAD")
        code, out = run_dist(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("created", out)
        self.assertIn("git push", out)
        tree = ls_tree(repo, "dist")
        want = {p: m for p, m in ls_tree(repo, "HEAD").items() if dist.in_dist(p)}
        self.assertEqual(tree, want)
        self.assertEqual(tree["specone"], "100755")
        self.assertEqual(tree["plugin/cli/bin/specone"], "100755")
        message = git(repo, "log", "-1", "--format=%B", "dist")
        self.assertIn(f"Source-Commit: {head}", message)
        self.assertIn(f"dist: build from main {head[:12]}", message)
        self.assertEqual(set(tree_files(repo / "build" / "dist")), set(tree))
        self.assertEqual(tree_files(repo / "build" / "dist")["plugin/cli/bin/specone"], 0o755)

    def test_INSTALL_ANY_TOOL_AC04_dist_rerun_unchanged_then_updated(self) -> None:
        # INSTALL-ANY-TOOL-AC04: same tree, no commit; new main commit, child commit.
        repo = self.specone_repo(commit=True)
        self.assertEqual(run_dist(repo)[0], 0)
        first = git(repo, "rev-parse", "dist")
        source = git(repo, "rev-parse", "HEAD")
        code, out = run_dist(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("unchanged", out)
        self.assertEqual(git(repo, "rev-parse", "dist"), first)
        (repo / "docs" / "a.md").write_text("only docs changed\n", encoding="utf-8")
        newer = commit_all(repo, "docs")
        code, out = run_dist(repo)
        self.assertIn("unchanged", out)
        # The tip still holds the tree of the older source commit, so say that one.
        self.assertIn(f"from {source[:12]}", out)
        self.assertNotIn(newer[:12], out)
        self.assertEqual(git(repo, "rev-parse", "dist"), first)
        (repo / "README.md").write_text("new readme\n", encoding="utf-8")
        head = commit_all(repo, "readme")
        code, out = run_dist(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("updated", out)
        self.assertEqual(git(repo, "rev-parse", "dist^"), first)
        self.assertIn(f"Source-Commit: {head}", git(repo, "log", "-1", "--format=%B", "dist"))

    def test_INSTALL_ANY_TOOL_AC04_dist_never_touches_worktree_index_or_head(self) -> None:
        # INSTALL-ANY-TOOL-AC04: uncommitted edits stay out of dist; HEAD, the index,
        # the working tree and the remotes are unchanged.
        repo = self.specone_repo(commit=True)
        (repo / "README.md").write_text("uncommitted\n", encoding="utf-8")
        (repo / "plugin" / "new-untracked.md").write_text("x\n", encoding="utf-8")
        git(repo, "add", "README.md")
        state = (
            git(repo, "rev-parse", "HEAD"),
            git(repo, "symbolic-ref", "HEAD"),
            git(repo, "diff", "--cached"),
            git(repo, "status", "--porcelain", "--untracked-files=all"),
            git(repo, "remote"),
        )
        code, out = run_dist(repo)
        self.assertEqual(code, 0, out)
        after = (
            git(repo, "rev-parse", "HEAD"),
            git(repo, "symbolic-ref", "HEAD"),
            git(repo, "diff", "--cached"),
            git(repo, "status", "--porcelain", "--untracked-files=all"),
            git(repo, "remote"),
        )
        self.assertEqual(state, after)
        readme = git(repo, "show", "dist:README.md")
        self.assertNotIn("uncommitted", readme)
        self.assertNotIn("plugin/new-untracked.md", ls_tree(repo, "dist"))
        self.assertNotIn("uncommitted", (repo / "build/dist/README.md").read_text("utf-8"))

    def test_INSTALL_ANY_TOOL_AC04_hand_made_dist_branch_refused(self) -> None:
        # INSTALL-ANY-TOOL-AC04: a dist branch without the trailer is never replaced.
        repo = self.specone_repo(commit=True)
        git(repo, "branch", "dist")
        tip = git(repo, "rev-parse", "dist")
        code, out = run_dist(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("Source-Commit", out)
        self.assertEqual(git(repo, "rev-parse", "dist"), tip)

    def test_INSTALL_ANY_TOOL_AC04_dist_without_identity_reports_git_error(self) -> None:
        # INSTALL-ANY-TOOL-AC04: a git failure becomes one message and exit 1.
        repo = self.specone_repo(commit=True)
        dist = dist_module()
        out = io.StringIO()
        env = {k: v for k, v in git_env().items() if not k.startswith(("GIT_AUTHOR", "GIT_COMM"))}
        index = env["GIT_CONFIG_COUNT"]
        env.update(GIT_CONFIG_COUNT=str(int(index) + 1))
        env[f"GIT_CONFIG_KEY_{index}"] = "user.useConfigOnly"
        env[f"GIT_CONFIG_VALUE_{index}"] = "true"
        with (
            mock.patch.dict(os.environ, env, clear=True),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            code = dist.main(["--repo", str(repo)])
        self.assertEqual(code, 1, out.getvalue())
        self.assertIn("git commit-tree", out.getvalue())
        self.assertNotIn("refs/heads/dist", git(repo, "for-each-ref", "--format=%(refname)"))

    def test_INSTALL_ANY_TOOL_AC04_dist_out_dir_must_stay_in_build(self) -> None:
        # INSTALL-ANY-TOOL-AC04: the builder deletes only inside the repo's build/.
        dist = dist_module()
        repo = self.specone_repo(commit=False)
        with self.assertRaises(dist.DistError):
            dist.write_tree(repo, [], repo / "docs", None)
        self.assertTrue((repo / "docs" / "a.md").is_file())

    def test_INSTALL_ANY_TOOL_AC05_dist_submodule_runs_init(self) -> None:
        # INSTALL-ANY-TOOL-AC05, AC01, CLI-INIT-AC05: the dist branch added with -b dist at
        # tools/specone runs init and writes a relative launcher that survives a clone.
        repo = self.specone_repo(commit=True)
        self.assertEqual(run_dist(repo)[0], 0)
        tmp = self.tmp()
        env = path_env(tmp)
        project = tmp / "app"
        project.mkdir()
        (project / "app.py").write_text("print('hi')\n", encoding="utf-8")
        git(project, "init", "-q")
        commit_all(project, "app")
        git(project, "submodule", "add", "-q", "-b", "dist", str(repo), "tools/specone")
        self.assertFalse((project / "tools/specone/docs").exists())
        self.assertFalse((project / "tools/specone/plugin/cli/tests").exists())
        code, out = run_cmd(["tools/specone/specone", "init", "--json"], project, env)
        self.assertEqual(code, 0, out)
        launcher = json.loads(out)["launcher"]
        self.assertEqual(launcher["mode"], "relative")
        self.assertEqual(launcher["target"], "../../tools/specone/plugin/cli/bin/specone")
        commit_all(project, "specone")
        clone = tmp / "clone"
        git(tmp, "clone", "-q", "--recursive", str(project), str(clone))
        code, out = run_cmd([str(clone / ".specone/bin/specone"), "--version"], tmp, env)
        self.assertEqual(code, 0, out)
        self.assertIn(f"specone {__version__}", out)
        rmtree_force(clone)


def run_dist_args(*argv: str) -> tuple[int, str]:
    """Runs `dist.main(argv)` in-process.

    Args:
        *argv: The arguments.

    Returns:
        The exit code and stdout + stderr.
    """
    dist = dist_module()
    out = io.StringIO()
    with git_environment(), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = dist.main(list(argv))
    return int(code), out.getvalue()


PORTABLE = "plugin/cli/src/specone/templates/skills"


class PortableSkillsSyncTest(DistTestCase):
    """INSTALL-ANY-TOOL-AC02, AC04: `make skills` and the stale check in `make dist`."""

    def test_INSTALL_ANY_TOOL_AC02_skills_check_and_regenerate(self) -> None:
        # INSTALL-ANY-TOOL-AC02: `skills --check` passes on a fresh tree, fails and
        # names the skill after an edit, and `skills` writes the render again.
        repo = self.specone_repo(commit=False)
        self.assertEqual(run_dist_args("skills", "--check", "--repo", str(repo))[0], 0)
        skill = repo / "plugin" / "skills" / "status" / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8") + "\nmore\n", encoding="utf-8")
        (repo / PORTABLE / "specone-gone").mkdir()
        (repo / PORTABLE / "specone-gone" / "SKILL.md").write_text("x\n", encoding="utf-8")
        code, out = run_dist_args("skills", "--check", "--repo", str(repo))
        self.assertEqual(code, 1, out)
        self.assertIn("specone-status", out)
        self.assertIn("specone-gone", out)
        self.assertIn("make skills", out)
        code, out = run_dist_args("skills", "--repo", str(repo))
        self.assertEqual(code, 0, out)
        self.assertFalse((repo / PORTABLE / "specone-gone").exists())
        text = (repo / PORTABLE / "specone-status" / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.endswith("\nmore\n"))
        self.assertIn("name: specone-status\n", text)
        self.assertEqual(run_dist_args("skills", "--check", "--repo", str(repo))[0], 0)

    def test_INSTALL_ANY_TOOL_AC04_dist_refused_when_portable_skills_stale(self) -> None:
        # INSTALL-ANY-TOOL-AC04: a commit whose portable skills differ from
        # plugin/skills makes no dist branch and names `make skills`.
        repo = self.specone_repo(commit=False)
        skill = repo / "plugin" / "skills" / "help" / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8")
        commit_all(repo, "main")
        code, out = run_dist(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("specone-help", out)
        self.assertIn("make skills", out)
        self.assertNotIn("refs/heads/dist", git(repo, "for-each-ref", "--format=%(refname)"))

    def test_INSTALL_ANY_TOOL_AC04_dist_ships_portable_skills(self) -> None:
        # INSTALL-ANY-TOOL-AC04, INSTALL-ANY-TOOL-AC02: the dist branch carries the
        # portable skills the links point at.
        repo = self.specone_repo(commit=True)
        self.assertEqual(run_dist(repo)[0], 0)
        files = ls_tree(repo, "dist")
        self.assertIn(f"{PORTABLE}/specone-spec/SKILL.md", files)
        self.assertIn("plugin/skills/spec/SKILL.md", files)


RELEASES = "plugin/cli/src/specone/templates/skill-releases.json"


def release_map(repo: Path, tag: str, skill: str) -> dict[str, str]:
    """Hashes one portable skill's committed files at a tag.

    Args:
        repo: The repository.
        tag: The release tag.
        skill: The skill folder name, for example `specone-help`.

    Returns:
        Path relative to the skill folder to the SHA-256 of its exact blob bytes.
    """
    prefix = f"{PORTABLE}/{skill}/"
    hashes: dict[str, str] = {}
    for path in ls_tree(repo, tag):
        if not path.startswith(prefix):
            continue
        data = subprocess.run(
            ["git", "cat-file", "blob", f"{tag}:{path}"],
            cwd=repo,
            env=git_env(),
            capture_output=True,
            check=True,
        ).stdout
        hashes[path[len(prefix) :]] = hashlib.sha256(data).hexdigest()
    return hashes


class SkillReleasesTest(DistTestCase):
    """SKILL-UPGRADE-AC01: `dist.py releases [--check]` builds the release hash list."""

    def releases(self, repo: Path, *flags: str) -> tuple[int, str]:
        """Runs `dist.py releases [flags] --repo <repo>` in-process.

        Args:
            repo: The repository.
            *flags: Extra options, for example `--check`.

        Returns:
            The exit code and stdout + stderr; argparse's exit 2 for an unknown
            action comes back as the code so the test fails on an assertion.
        """
        try:
            return run_dist_args("releases", *flags, "--repo", str(repo))
        except SystemExit as exc:  # argparse rejects an unknown action
            return (exc.code if isinstance(exc.code, int) else 2), "no releases action"

    def edit_skill(self, repo: Path, skill: str, line: str) -> None:
        """Appends a line to a source skill and regenerates the portable skills.

        Args:
            repo: The repository.
            skill: The source skill name under plugin/skills, for example `help`.
            line: The text to append.
        """
        path = repo / "plugin" / "skills" / skill / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8") + f"\n{line}\n", encoding="utf-8")
        self.assertEqual(run_dist_args("skills", "--repo", str(repo))[0], 0)

    def tagged_repo(self) -> Path:
        """Builds a repo with three tags; specone-help changes at each one.

        v0.1.0 and v0.2.0 are earlier releases; v0.3.0 is at HEAD.

        Returns:
            The repository root.
        """
        repo = self.specone_repo(commit=True)
        git(repo, "tag", "v0.1.0")
        self.edit_skill(repo, "help", "second release")
        commit_all(repo, "second")
        git(repo, "tag", "v0.2.0")
        self.edit_skill(repo, "help", "head release")
        commit_all(repo, "head")
        git(repo, "tag", "v0.3.0")
        return repo

    def load(self, repo: Path) -> dict[str, Any]:
        """Reads the generated hash list.

        Args:
            repo: The repository.

        Returns:
            The parsed JSON.
        """
        path = repo / RELEASES
        self.assertTrue(path.is_file(), f"{RELEASES} was not written")
        data: dict[str, Any] = json.loads(path.read_bytes().decode("utf-8"))
        self.assertIsInstance(data, dict)
        return data

    def past_head_tag(self, repo: Path) -> None:
        """Adds an empty commit so no tag sits at HEAD.

        `--check` compares HEAD's committed list (review F4), and committing the
        list moves HEAD; with no tag at HEAD that commit leaves the tag set alone.

        Args:
            repo: The repository.
        """
        git(repo, "commit", "-q", "--allow-empty", "-m", "after the last tag")

    def commit_list(self, repo: Path) -> bytes:
        """Writes the list with `releases` and commits it.

        Args:
            repo: The repository; no tag may sit at HEAD (see `past_head_tag`).

        Returns:
            The committed bytes.
        """
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        commit_all(repo, "skill releases")
        return (repo / RELEASES).read_bytes()

    def test_SKILL_UPGRADE_AC01_releases_lists_each_earlier_release_per_skill(self) -> None:
        # SKILL-UPGRADE-AC01: two earlier tags with a changed skill give two maps in
        # tag order; an unchanged skill gives one map (duplicates dropped); each map is
        # rel path -> SHA-256 of the exact committed bytes.
        repo = self.tagged_repo()
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        data = self.load(repo)
        first = release_map(repo, "v0.1.0", "specone-help")
        second = release_map(repo, "v0.2.0", "specone-help")
        self.assertIn("SKILL.md", first)
        self.assertNotEqual(first, second)
        self.assertEqual(data.get("specone-help"), [first, second])
        status = release_map(repo, "v0.1.0", "specone-status")
        self.assertEqual(status, release_map(repo, "v0.2.0", "specone-status"))
        self.assertEqual(data.get("specone-status"), [status])
        skills = {p.name for p in (repo / PORTABLE).iterdir() if p.is_dir()}
        self.assertEqual(set(data), skills)

    def test_SKILL_UPGRADE_AC01_releases_leaves_out_a_tag_at_head(self) -> None:
        # SKILL-UPGRADE-AC01: the tag at HEAD is the current release, not an earlier
        # one, so its files are not in the list.
        repo = self.tagged_repo()
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        data = self.load(repo)
        head = release_map(repo, "v0.3.0", "specone-help")
        self.assertNotIn(head, data.get("specone-help", []))
        self.assertEqual(len(data.get("specone-help", [])), 2)

    def test_SKILL_UPGRADE_AC01_releases_rerun_is_byte_identical_and_check_passes(
        self,
    ) -> None:
        # SKILL-UPGRADE-AC01: a rerun writes the same bytes (sorted keys, indent 2,
        # final newline) and `releases --check` then exits 0 without writing.
        # `--check` reads HEAD's committed list (review F4), so the list is committed
        # first.
        repo = self.tagged_repo()
        self.past_head_tag(repo)
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        path = repo / RELEASES
        self.assertTrue(path.is_file(), f"{RELEASES} was not written")
        before = path.read_bytes()
        self.assertEqual(
            before, (json.dumps(self.load(repo), sort_keys=True, indent=2) + "\n").encode("utf-8")
        )
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        self.assertEqual(path.read_bytes(), before)
        commit_all(repo, "skill releases")
        code, out = self.releases(repo, "--check")
        self.assertEqual(code, 0, out)
        self.assertEqual(path.read_bytes(), before)

    def test_SKILL_UPGRADE_AC01_releases_check_fails_on_stale_list(self) -> None:
        # SKILL-UPGRADE-AC01: a stale or missing list makes `--check` exit 1, name
        # `make skill-releases`, and leave the file as it is.
        repo = self.tagged_repo()
        path = repo / RELEASES
        # The scratch repo copies the real plugin/ folder, which commits the list;
        # remove and commit the removal so the "missing" case is real (`--check`
        # reads HEAD's committed list, review F4).
        path.unlink(missing_ok=True)
        commit_all(repo, "drop the list")
        code, out = self.releases(repo, "--check")
        self.assertEqual(code, 1, out)
        self.assertIn("make skill-releases", out)
        self.assertFalse(path.exists())
        path.write_bytes(b"{}\n")
        commit_all(repo, "stale list")
        code, out = self.releases(repo, "--check")
        self.assertEqual(code, 1, out)
        self.assertIn("make skill-releases", out)
        self.assertEqual(path.read_bytes(), b"{}\n")

    def test_SKILL_UPGRADE_AC01_make_skills_keeps_the_releases_file(self) -> None:
        # SKILL-UPGRADE-AC01: the list sits outside the portable skills folder, so
        # `skills` leaves it alone and `skills --check` does not call it stale.
        repo = self.tagged_repo()
        self.past_head_tag(repo)
        before = self.commit_list(repo)
        path = repo / RELEASES
        self.assertEqual(run_dist_args("skills", "--repo", str(repo))[0], 0)
        self.assertEqual(path.read_bytes(), before)
        code, out = run_dist_args("skills", "--check", "--repo", str(repo))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.releases(repo, "--check")[0], 0)

    def test_SKILL_UPGRADE_AC01_releases_check_reads_the_committed_list(self) -> None:
        # SKILL-UPGRADE-AC01 (review F4): `make dist` ships HEAD's blob, so
        # `--check` compares HEAD's committed list. A list regenerated in the work
        # tree but not committed still fails: exit 1, names `make skill-releases`,
        # writes nothing. Once committed, `--check` passes.
        repo = self.tagged_repo()
        path = repo / RELEASES
        path.unlink(missing_ok=True)
        commit_all(repo, "drop the list")
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        self.assertTrue(path.is_file(), f"{RELEASES} was not written")
        fresh = path.read_bytes()
        code, out = self.releases(repo, "--check")
        self.assertEqual(code, 1, "--check passed on a list that is not committed")
        self.assertIn("make skill-releases", out)
        self.assertEqual(path.read_bytes(), fresh)
        self.assertIn(RELEASES, git(repo, "status", "--porcelain", "--untracked-files=all"))
        commit_all(repo, "skill releases")
        code, out = self.releases(repo, "--check")
        self.assertEqual(code, 0, out)
        self.assertEqual(path.read_bytes(), fresh)

    def test_SKILL_UPGRADE_AC01_releases_check_fails_on_stale_committed_list(self) -> None:
        # SKILL-UPGRADE-AC01 (review F4): a committed list that is stale fails
        # `--check` even when the work tree holds the right bytes.
        repo = self.tagged_repo()
        self.past_head_tag(repo)
        path = repo / RELEASES
        path.write_bytes(b"{}\n")
        commit_all(repo, "stale list")
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        fresh = path.read_bytes()
        self.assertNotEqual(fresh, b"{}\n")
        code, out = self.releases(repo, "--check")
        self.assertEqual(code, 1, "--check read the work tree, not HEAD")
        self.assertIn("make skill-releases", out)
        self.assertEqual(path.read_bytes(), fresh)

    @POSIX_ONLY
    def test_SKILL_UPGRADE_AC01_releases_skips_a_skill_with_a_symlink_at_a_tag(
        self,
    ) -> None:
        # SKILL-UPGRADE-AC01 (review F6): a tag whose portable skill folder holds a
        # symlink leaves that skill out of that release; the tag's other skills are
        # still listed.
        repo = self.specone_repo(commit=True)
        link = repo / PORTABLE / "specone-help" / "link.md"
        link.symlink_to("SKILL.md")
        commit_all(repo, "linked skill")
        git(repo, "tag", "v0.1.0")
        link.unlink()
        self.edit_skill(repo, "help", "second release")
        commit_all(repo, "second")
        git(repo, "tag", "v0.2.0")
        self.past_head_tag(repo)
        code, out = self.releases(repo)
        self.assertEqual(code, 0, out)
        data = self.load(repo)
        linked = release_map(repo, "v0.1.0", "specone-help")
        self.assertIn("link.md", linked)
        help_maps = data.get("specone-help", [])
        self.assertEqual(help_maps, [release_map(repo, "v0.2.0", "specone-help")])
        self.assertTrue(all("link.md" not in m for m in help_maps))
        status = release_map(repo, "v0.1.0", "specone-status")
        self.assertIn("SKILL.md", status)
        self.assertEqual(data.get("specone-status"), [status])


class DistReviewFixesTest(DistTestCase):
    """INSTALL-ANY-TOOL-AC04/AC02: fixes from the Step 1.4 reviews."""

    def test_INSTALL_ANY_TOOL_AC04_dist_refuses_committed_symlink(self) -> None:
        # INSTALL-ANY-TOOL-AC04: a symlink in the dist selection is refused with one
        # line naming it (no traceback), and no dist branch is made.
        repo = self.specone_repo(commit=False)
        (repo / "plugin" / "hosts").symlink_to("/etc/hosts")
        (repo / "plugin" / "inside").symlink_to("README.md")
        commit_all(repo, "main")
        code, out = run_dist(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("refusing symlink", out)
        self.assertIn("plugin/hosts", out)
        self.assertIn("plugin/inside", out)
        self.assertNotIn("Traceback", out)
        self.assertNotIn("refs/heads/dist", git(repo, "for-each-ref", "--format=%(refname)"))

    def test_INSTALL_ANY_TOOL_AC04_dist_preview_refuses_symlink(self) -> None:
        # INSTALL-ANY-TOOL-AC04: without a commit the preview refuses a symlink too.
        repo = self.specone_repo(commit=False)
        (repo / "plugin" / "hosts").symlink_to("/etc/hosts")
        code, out = run_dist(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("refusing symlink", out)
        self.assertIn("plugin/hosts", out)

    def test_INSTALL_ANY_TOOL_AC02_skills_refuses_symlinked_file(self) -> None:
        # INSTALL-ANY-TOOL-AC02: `make skills` never follows a symlink in a skill (its
        # target could be a secret): exit 1 naming the file, nothing is written.
        repo = self.specone_repo(commit=False)
        (repo / "fake.env").write_text("SECRET=1\n", encoding="utf-8")
        (repo / "plugin" / "skills" / "spec" / "notes.md").symlink_to("../../../fake.env")
        before = sorted(p.as_posix() for p in (repo / PORTABLE).rglob("*"))
        for args in (("skills",), ("skills", "--check")):
            with self.subTest(args=args):
                code, out = run_dist_args(*args, "--repo", str(repo))
                self.assertEqual(code, 1, out)
                self.assertIn("plugin/skills/spec/notes.md", out)
                self.assertNotIn("SECRET", out)
        self.assertEqual(sorted(p.as_posix() for p in (repo / PORTABLE).rglob("*")), before)
        self.assertFalse((repo / PORTABLE / "specone-spec" / "notes.md").exists())

    def test_INSTALL_ANY_TOOL_AC04_dist_message_names_branch_and_dirty_files(self) -> None:
        # INSTALL-ANY-TOOL-AC04: the commit message names the current branch, and
        # uncommitted changes to shipped files are listed as not included.
        repo = self.specone_repo(commit=False)
        git(repo, "checkout", "-q", "-b", "release")
        head = commit_all(repo, "main")
        (repo / "LICENSE").write_text("changed\n", encoding="utf-8")
        (repo / "docs" / "a.md").write_text("changed\n", encoding="utf-8")
        code, out = run_dist(repo)
        self.assertEqual(code, 0, out)
        message = git(repo, "log", "-1", "--format=%B", "dist")
        self.assertIn(f"dist: build from release {head[:12]}", message)
        self.assertIn("not in dist", out)
        self.assertIn("LICENSE", out)
        self.assertNotIn("docs/a.md", out)

    def test_INSTALL_ANY_TOOL_AC04_dist_readme_has_no_dead_links(self) -> None:
        # INSTALL-ANY-TOOL-AC04: README files on dist keep only links to files that
        # ship; maintainer-only blocks (`dist:skip`) are left out.
        dist = dist_module()
        repo = self.specone_repo(commit=False)
        (repo / "README.md").write_text(
            "# specone\n\nSee [use cases](docs/USE_CASES.md#x), [license](LICENSE), "
            "[web](https://example.com) and [top](#install).\n"
            "<!-- dist:skip -->\nMaintainers run make dist.\n<!-- /dist:skip -->\nEnd.\n",
            encoding="utf-8",
        )
        (repo / "plugin" / "README.md").write_text(
            "See [D0028](../docs/decisions/0028.md) and [README](../README.md#install).\n",
            encoding="utf-8",
        )
        commit_all(repo, "main")
        self.assertEqual(run_dist(repo)[0], 0)
        readme = git(repo, "show", "dist:README.md")
        self.assertIn("See use cases, [license](LICENSE), [web](https://example.com)", readme)
        self.assertIn("[top](#install)", readme)
        self.assertNotIn("Maintainers", readme)
        self.assertNotIn("dist:skip", readme)
        self.assertIn("End.", readme)
        plugin_readme = git(repo, "show", "dist:plugin/README.md")
        self.assertIn("See D0028 and [README](../README.md#install).", plugin_readme)
        self.assertEqual(
            (repo / "build" / "dist" / "README.md").read_text(encoding="utf-8"), readme + "\n"
        )
        self.assertEqual(dist.dist_markdown("README.md", b"[a](b.md)\n", {"b.md"}), b"[a](b.md)\n")

    def test_INSTALL_ANY_TOOL_AC02_dist_ships_skill_references(self) -> None:
        # INSTALL-ANY-TOOL-AC02: the portable skills on dist carry the agent and
        # template files they name, in their own `references/` folder.
        repo = self.specone_repo(commit=True)
        self.assertEqual(run_dist(repo)[0], 0)
        files = ls_tree(repo, "dist")
        self.assertIn(f"{PORTABLE}/specone-init/references/knowledge-curator.md", files)
        self.assertIn(f"{PORTABLE}/specone-spec/references/spec-reviewer.md", files)
        agent = repo / "plugin" / "agents" / "knowledge-curator.md"
        agent.write_text(agent.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8")
        code, out = run_dist_args("skills", "--check", "--repo", str(repo))
        self.assertEqual(code, 1, out)
        self.assertIn("specone-init", out)


WORKFLOWS = REPO / ".github" / "workflows"
PIN_RE = re.compile(r"^\s*-?\s*uses:\s*([\w.-]+/[\w./-]+)@(\S+)(.*)$", re.MULTILINE)
CHANGELOG = """# Changelog

## [Unreleased]

- next thing

## [0.2.0] - 2027-01-10

### Added

- two

## [0.1.0] - 2026-12-02

- one

[0.1.0]: https://example.test/v0.1.0
"""


def yaml_shape(text: str) -> dict[str, list[str]]:
    """Reads the plain block-style YAML this repository writes, line by line.

    No YAML library (no new dependency): it checks the shape a parser needs
    (no tabs, two-space indents) and returns the top-level keys and the step
    names in order.

    Args:
        text: The workflow file.

    Returns:
        `{"keys": [...], "steps": [...]}`.

    Raises:
        AssertionError: When a line has a tab or an odd indent.
    """
    keys: list[str] = []
    steps: list[str] = []
    block = -1
    for number, line in enumerate(text.splitlines(), 1):
        assert "\t" not in line, f"line {number}: tab"
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if block >= 0 and indent > block:
            continue  # inside a `run: |` block scalar
        block = -1
        assert indent % 2 == 0, f"line {number}: odd indent"
        if indent == 0:
            keys.append(line.split(":", 1)[0])
        name = re.match(r"^\s*- name:\s*(.+)$", line)
        if name:
            steps.append(name.group(1).strip())
        if re.search(r":\s*[|>][-+]?\s*$", line):
            block = indent
    return {"keys": keys, "steps": steps}


class ReleaseNotesTest(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC04 (owner plan 2026-12-02, PROGRESS F.3): release notes."""

    def notes(self, *argv: str, text: str = CHANGELOG) -> tuple[int, str]:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "CHANGELOG.md").write_text(text, encoding="utf-8")
        return run_dist_args("notes", *argv, "--repo", str(folder))

    def test_INSTALL_ANY_TOOL_AC04_release_notes_are_the_version_section(self) -> None:
        code, out = self.notes("--version", "0.2.0")
        self.assertEqual((code, out), (0, "### Added\n\n- two\n"))
        code, out = self.notes("--version", "v0.1.0")
        self.assertEqual((code, out), (0, "- one\n"))
        plain = CHANGELOG.replace("## [0.1.0] - 2026-12-02", "## 0.1.0")
        self.assertEqual(self.notes("--version", "0.1.0", text=plain), (0, "- one\n"))
        self.assertEqual(
            self.notes("--version", "3.0.0", text="## 3.0.0\n- last\n"), (0, "- last\n")
        )

    def test_INSTALL_ANY_TOOL_AC04_release_notes_missing_or_empty_section_fails(self) -> None:
        code, out = self.notes("--version", "9.9.9")
        self.assertEqual(code, 1)
        self.assertIn("no section for 9.9.9", out)
        code, out = self.notes("--version", "1.0.0", text="## [1.0.0]\n\n## [0.9.0]\n- x\n")
        self.assertEqual(code, 1)
        self.assertIn("empty", out)
        self.assertEqual(run_dist_args("notes", "--repo", "/nonexistent-specone")[0], 2)

    def test_INSTALL_ANY_TOOL_AC04_repo_changelog_has_an_unreleased_or_version_section(
        self,
    ) -> None:
        text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^## \[(Unreleased|\d+\.\d+\.\d+)\]")


class ReleaseWorkflowTest(unittest.TestCase):
    """INSTALL-ANY-TOOL-AC04 (owner plan 2026-12-02, PROGRESS F.3): release on `v*` tags."""

    def test_INSTALL_ANY_TOOL_AC04_release_workflow_parses_and_names_its_steps(self) -> None:
        text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        shape = yaml_shape(text)
        self.assertEqual(shape["keys"], ["name", "on", "permissions", "concurrency", "jobs"])
        self.assertRegex(text, r"(?m)^  push:\n    tags: \[\"v\*\"\]$")
        self.assertRegex(text, r"(?m)^permissions:\n  contents: read$")
        # RELEASE-GUARD-AC02: named steps in file order. Job dependencies control execution.
        want = [
            "Tag is on main",
            "Tag matches the version",
            "Fetch the previous release tag",
            "Install dev tools",
            "make check",
            "make mass",
            "Release notes from CHANGELOG.md",
            "make dist",
            # DIST-SMOKE-AC03: the built tip is smoke-tested before anything is pushed.
            "Smoke-test the built package",
            "Push the dist branch",
            "Create the GitHub Release",
        ]
        self.assertEqual(shape["steps"], want)
        for needle in (
            "make check BIN=",
            "scripts/dist.py notes",
            "make dist",
            # The dist push runs in scripts/slim_tag.sh since SLIM-TAG-AC01.
            'scripts/slim_tag.sh "$TAG"',
            "gh release create",
            "--notes-file",
            "--verify-tag",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        script = (REPO / "scripts" / "slim_tag.sh").read_text(encoding="utf-8")
        self.assertIn('git push --atomic origin "refs/heads/dist:refs/heads/dist"', script)
        order = [text.index(n) for n in ("make check BIN=", "make dist", "gh release create")]
        self.assertEqual(order, sorted(order))
        # Tag text reaches scripts through env only, never `${{ }}` inside `run:`.
        for line in text.splitlines():
            if "github.ref_name" in line:
                self.assertRegex(line, r"^\s+[A-Z_]+: \$\{\{ github\.ref_name \}\}$")

    def test_INSTALL_ANY_TOOL_AC04_workflow_actions_pinned_to_full_shas(self) -> None:
        ci_pins: dict[str, str] = {}
        for path in sorted(WORKFLOWS.glob("*.yml")):
            for name, ref, comment in PIN_RE.findall(path.read_text(encoding="utf-8")):
                with self.subTest(file=path.name, action=name):
                    self.assertRegex(ref, r"^[0-9a-f]{40}$")
                    self.assertRegex(comment, r"^ # v\d+\.\d+\.\d+$")
                    self.assertEqual(ci_pins.setdefault(name, ref), ref)
        self.assertIn("actions/checkout", ci_pins)

    def test_INSTALL_ANY_TOOL_AC01_ci_runs_on_pr_to_main_and_merge_queue(self) -> None:
        # CI-FAST-AC03: no run on a push to main; the merge queue tests what lands.
        text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
        yaml_shape(text)
        self.assertRegex(
            text,
            r"(?m)^on:\n  pull_request:\n    branches: \[main\]\n  merge_group:$",
        )
        for job in ("check", "mass", "os-tests"):
            with self.subTest(job=job):
                self.assertRegex(text, rf"(?m)^  {job}:$")
        # CLI-WINDOWS ends the D0041 Windows waiver: the os-tests job runs the test
        # suites on macOS and Windows (in the merge queue, CI-SPEED-AC02).
        self.assertIn("- os: macos-latest", text)
        self.assertIn("- os: windows-latest", text)

    def test_DEPENDABOT_PIP_AC01_dependabot_watches_actions_and_pip_dev_tools(self) -> None:
        # DEPENDABOT-PIP-AC01: a pip entry for the root (requirements-dev.txt), weekly with a
        # 14-day cooldown, next to the unchanged github-actions entry for / and /review.
        text = (REPO / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        yaml_shape(text)
        self.assertTrue((REPO / "requirements-dev.txt").is_file())
        entries = re.split(r"(?m)^  - ", text)[1:]
        by_ecosystem: dict[str, list[str]] = {}
        for entry in entries:
            name = re.match(r"package-ecosystem:\s*(\S+)", entry).group(1)  # type: ignore[union-attr]
            by_ecosystem.setdefault(name, []).append(entry)
        self.assertEqual(sorted(by_ecosystem), ["github-actions", "pip"])
        self.assertEqual(len(by_ecosystem["github-actions"]), 1)
        self.assertIn('directories: ["/", "/review"]', by_ecosystem["github-actions"][0])
        # DOCS-SITE-AC05 adds a second pip entry for /docs; the root entry stays.
        roots = [e for e in by_ecosystem["pip"] if re.search(r'(?m)^    directory: "/"\s*$', e)]
        self.assertEqual(len(roots), 1)
        for entry in entries:
            self.assertRegex(entry, r"(?m)^      interval: weekly\s*$")
            self.assertRegex(entry, r"(?m)^      default-days: 14\b")


def section(text: str, heading: str, end: str) -> str:
    """Returns the text from one `## ` heading up to another, whitespace folded.

    Args:
        text: The Markdown file.
        heading: The first heading line.
        end: The heading line that ends the part.

    Returns:
        The part, with runs of whitespace folded to one space.
    """
    start = text.index(heading)
    return " ".join(text[start : text.index(end, start)].split())


class ReleaseGuardTest(DistTestCase):
    """RELEASE-GUARD-AC01..AC03: release only a tag on `main`, after the full checks."""

    def guard_repo(self, *, origin_main: bool = True) -> tuple[Path, list[str]]:
        """Builds a repo with two `main` commits and, optionally, `origin/main`.

        `origin/main` is set with `git update-ref`, so no remote is needed and
        the test runs the same on Linux, macOS and Windows.

        Args:
            origin_main: Whether to create `refs/remotes/origin/main` at the tip.

        Returns:
            The repository and its commit shas, oldest first.
        """
        repo = self.tmp() / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        shas: list[str] = []
        for n in ("one", "two"):
            (repo / "a.txt").write_text(f"{n}\n", encoding="utf-8")
            shas.append(commit_all(repo, n))
        if origin_main:
            git(repo, "update-ref", "refs/remotes/origin/main", shas[-1])
        return repo, shas

    def check_main(self, repo: Path, tag: str) -> tuple[int, str]:
        """Runs `dist.py check-main --tag <tag> --repo <repo>` in-process.

        Args:
            repo: The repository.
            tag: The tag name.

        Returns:
            The exit code and stdout + stderr.
        """
        try:
            return run_dist_args("check-main", "--tag", tag, "--repo", str(repo))
        except SystemExit as exc:  # argparse rejects an unknown action or option
            self.fail(f"dist.py has no check-main action with --tag (exit {exc.code})")

    def test_RELEASE_GUARD_AC01_tag_on_main_tip_passes(self) -> None:
        # RELEASE-GUARD-AC01: a tag on the origin/main tip exits 0.
        repo, shas = self.guard_repo()
        git(repo, "tag", "v1.0.0", shas[-1])
        code, out = self.check_main(repo, "v1.0.0")
        self.assertEqual(code, 0, out)

    def test_RELEASE_GUARD_AC01_tag_on_older_main_commit_passes(self) -> None:
        # RELEASE-GUARD-AC01: lightweight and annotated tags on an older main commit exit 0.
        repo, shas = self.guard_repo()
        git(repo, "tag", "v0.9.0", shas[0])
        git(repo, "tag", "-a", "-m", "release", "v0.9.1", shas[0])
        for tag in ("v0.9.0", "v0.9.1"):
            with self.subTest(tag=tag):
                code, out = self.check_main(repo, tag)
                self.assertEqual(code, 0, out)

    def test_RELEASE_GUARD_AC01_tag_not_on_main_fails_and_names_tag_and_main(self) -> None:
        # RELEASE-GUARD-AC01: a tag on a commit origin/main does not contain exits 1
        # and the error names the tag and `main`.
        repo, shas = self.guard_repo()
        side = git(repo, "commit-tree", f"{shas[-1]}^{{tree}}", "-p", shas[-1], "-m", "side")
        git(repo, "tag", "v2.0.0", side)
        git(repo, "tag", "-a", "-m", "release", "v2.0.1", side)
        for tag in ("v2.0.0", "v2.0.1"):
            with self.subTest(tag=tag):
                code, out = self.check_main(repo, tag)
                self.assertEqual(code, 1, out)
                self.assertIn(tag, out)
                self.assertIn("main", out)

    def test_RELEASE_GUARD_AC01_missing_origin_main_fails(self) -> None:
        # RELEASE-GUARD-AC01: fail closed when origin/main cannot be resolved, even
        # though the tag is on the local `main` branch.
        repo, shas = self.guard_repo(origin_main=False)
        git(repo, "tag", "v1.0.0", shas[-1])
        code, out = self.check_main(repo, "v1.0.0")
        self.assertEqual(code, 1, out)
        self.assertIn("v1.0.0", out)
        self.assertIn("main", out)

    def test_RELEASE_GUARD_AC01_missing_or_empty_tag_fails(self) -> None:
        # RELEASE-GUARD-AC01: a tag that does not exist (only a branch of that name)
        # or an empty --tag exits 1 and names `main`.
        repo, shas = self.guard_repo()
        git(repo, "branch", "v3.0.0", shas[-1])
        code, out = self.check_main(repo, "v3.0.0")
        self.assertEqual(code, 1, out)
        self.assertIn("v3.0.0", out)
        self.assertIn("main", out)
        code, out = self.check_main(repo, "")
        self.assertEqual(code, 1, out)
        self.assertIn("main", out)

    def test_RELEASE_GUARD_AC01_tag_on_a_tree_fails(self) -> None:
        # RELEASE-GUARD-AC01: a tag that does not resolve to a commit exits 1.
        repo, shas = self.guard_repo()
        git(repo, "tag", "vtree", f"{shas[-1]}^{{tree}}")
        code, out = self.check_main(repo, "vtree")
        self.assertEqual(code, 1, out)
        self.assertIn("vtree", out)
        self.assertIn("main", out)

    def test_RELEASE_GUARD_AC02_parallel_checks_gate_publication(self) -> None:
        # covers: RELEASE-GUARD-AC02
        text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        parts = re.split(r"(?m)^  (\w+):\n", text.split("\njobs:\n", 1)[1])
        jobs = dict(zip(parts[1::2], parts[2::2], strict=True))
        self.assertEqual(set(jobs), {"preflight", "check", "mass", "publish"})
        for name, job in jobs.items():
            with self.subTest(job=name):
                self.assertIn("actions/checkout@", job)
                self.assertIn("persist-credentials: false", job)
                self.assertIn("ref: ${{ github.sha }}", job)
                self.assertIn("actions/setup-python@", job)
                self.assertNotRegex(job, r"(?m)^    (if|continue-on-error):")
                self.assertNotIn("continue-on-error: true", job)
                if name != "publish":
                    self.assertNotIn("contents: write", job)
                    self.assertNotIn("github.token", job)
        gate = jobs["preflight"]
        self.assertIn("fetch-depth: 0", gate)
        self.assertEqual(yaml_shape(gate)["steps"], ["Tag is on main", "Tag matches the version"])
        self.assertIn('scripts/dist.py check-main --tag "$TAG"', gate)
        self.assertLess(gate.index("actions/setup-python@"), gate.index("scripts/dist.py"))
        self.assertIn("./specone --version", gate)
        for name, command in (("check", "make check BIN="), ("mass", "make mass PY=python")):
            job = jobs[name]
            self.assertEqual(re.findall(r"(?m)^    needs: (.+)$", job), ["preflight"])
            self.assertIn("run: " + command + "\n", job)
        publish = jobs["publish"]
        self.assertIn("needs: [check, mass]", publish)
        self.assertIn("contents: write", publish)
        self.assertIn("fetch-depth: 0", publish)
        # The dist push runs in scripts/slim_tag.sh since SLIM-TAG-AC01.
        steps = ("make dist PY=python", 'scripts/slim_tag.sh "$TAG"', "gh release create")
        order = [publish.index(command) for command in steps]
        self.assertEqual(order, sorted(order))

    def test_RELEASE_GUARD_AC03_release_rules_say_to_tag_main(self) -> None:
        # RELEASE-GUARD-AC03: the release rules (from "How changes are made" through the
        # release bullets) say to tag the merge commit on main, that the workflow refuses
        # other tags, and that the owner can add a `v*` tag rule and `dist` protection.
        text = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
        rules = section(text, "## How changes are made", "## Security")
        checks = {
            "tag the merge commit on main": r"(?i)merge commit on `?main`?",
            "workflow refuses a tag not on main": r"(?i)refuses[^.]*tag[^.]*not on `?main`?",
            "v* tag rule": r"(?i)tag rule[^.]*`v\*`|`v\*`[^.]*tag rule",
            "dist branch protection": (
                r"(?i)branch protection[^.]*`dist`|`dist`[^.]*branch protection"
            ),
        }
        for what, pattern in checks.items():
            with self.subTest(rule=what):
                self.assertIsNotNone(re.search(pattern, rules), f"CONTRIBUTING.md: {what}")


if __name__ == "__main__":
    unittest.main()
