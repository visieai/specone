"""Tests for the project root, config and secret denylist (spec: CLI-PROJECT).

`specone.project`, `specone.secrets` and the fake commands are imported inside
the tests, so a missing module fails only the tests that need it.
"""

from __future__ import annotations

import builtins
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from tests.schema_check import check, load_schema
from tests.support import POSIX_ONLY, make_project, run_cli

SECRET_NAMES = (
    ".env",
    ".env.local",
    "server.pem",
    "server.key",
    "cert.p12",
    "cert.pfx",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    ".npmrc",
    ".netrc",
    ".pypirc",
)

EXPECTED_DENYLIST = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ed25519*",
    "credentials*",
    ".npmrc",
    ".netrc",
    ".pypirc",
    # CLI-PROJECT-AC03 (amended with SECRET-LIST-AC01): the 15 token files and folders.
    ".yarnrc.yml",
    ".git-credentials",
    "pip.conf",
    "pip.ini",
    "*.tfvars",
    "*.tfstate",
    ".pgpass",
    ".dockercfg",
    ".docker/config.json",
    ".kube/config",
    "*.jks",
    "*.keystore",
    ".ssh/",
    ".aws/",
    "secrets/",
)


@contextlib.contextmanager
def temp_dir() -> Iterator[Path]:
    """Creates a temporary folder.

    Yields:
        The resolved path of the folder.
    """
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp).resolve()


@contextlib.contextmanager
def fake_commands() -> Iterator[None]:
    """Patches the fake commands (`fake`, `fake-config`) into `cli.COMMANDS`.

    Yields:
        Nothing; the patch is active inside the block.
    """
    from specone import cli
    from tests import fake_command

    with mock.patch.object(cli, "COMMANDS", (fake_command.register,)):
        yield


def run_json(argv: list[str]) -> tuple[int, dict[str, Any], str]:
    """Runs the CLI and decodes stdout, which must be exactly one JSON document.

    Args:
        argv: Arguments without the program name.

    Returns:
        The exit code, the decoded stdout and the stderr text.
    """
    code, out, err = run_cli(argv)
    payload: dict[str, Any] = json.loads(out)
    return code, payload, err


class ProjectRootAC01Test(unittest.TestCase):
    def test_CLI_PROJECT_AC01_root_found_from_subfolder(self) -> None:
        from specone.project import load_project

        with temp_dir() as tmp:
            make_project(tmp, {"apps/web/src/main.py": "print('hi')\n"})
            sub = tmp / "apps" / "web" / "src"
            project = load_project(None, cwd=sub)
            self.assertEqual(project.root, tmp)
            self.assertTrue(project.has_config)

    def test_CLI_PROJECT_AC01_find_root(self) -> None:
        from specone.project import CONFIG_PATH, find_root

        self.assertEqual(CONFIG_PATH, Path(".specone") / "config.toml")
        with temp_dir() as tmp:
            make_project(tmp / "proj", {"apps/web/src/x.txt": ""})
            found = find_root(tmp / "proj" / "apps" / "web" / "src")
            self.assertIsNotNone(found)
            assert found is not None
            self.assertEqual(found.resolve(), tmp / "proj")
            (tmp / "elsewhere").mkdir()
            self.assertIsNone(find_root(tmp / "elsewhere"))

    def test_CLI_PROJECT_AC01_nearest_config_wins(self) -> None:
        from specone.project import load_project

        with temp_dir() as tmp:
            make_project(tmp, {})
            make_project(tmp / "apps" / "inner", {"src/x.txt": ""})
            project = load_project(None, cwd=tmp / "apps" / "inner" / "src")
            self.assertEqual(project.root, tmp / "apps" / "inner")

    def test_CLI_PROJECT_AC01_cli_uses_root_from_subfolder(self) -> None:
        with temp_dir() as tmp, fake_commands():
            make_project(tmp, {"apps/web/src/main.py": ""})
            with contextlib.chdir(tmp / "apps" / "web" / "src"):
                code, payload, err = run_json(["fake-config", "--json"])
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["root"], str(tmp))
        self.assertIs(payload["has_config"], True)

    def test_CLI_PROJECT_AC01_root_flag_used_as_given(self) -> None:
        from specone.command import SpeconeError
        from specone.project import load_project

        with temp_dir() as tmp:
            make_project(tmp, {"apps/web/src/x.txt": ""})
            sub = tmp / "apps" / "web"
            self.assertEqual(load_project(str(tmp)).root, tmp)
            # No upward search with --root: the subfolder itself is the root.
            loose = load_project(str(sub), need_config=False)
            self.assertEqual(loose.root, sub)
            self.assertFalse(loose.has_config)
            with self.assertRaises(SpeconeError) as info:
                load_project(str(sub), need_config=True)
            self.assertEqual(info.exception.exit_code, 2)

    def test_CLI_PROJECT_AC01_root_flag_wins_over_current_folder(self) -> None:
        with temp_dir() as tmp, fake_commands():
            make_project(tmp / "a", {})
            make_project(tmp / "b", {})
            with contextlib.chdir(tmp / "a"):
                code, payload, err = run_json(["fake-config", "--json", "--root", str(tmp / "b")])
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["root"], str(tmp / "b"))

    def test_CLI_PROJECT_AC01_root_flag_missing_folder_exits_2(self) -> None:
        from specone.command import SpeconeError
        from specone.project import load_project

        with temp_dir() as tmp:
            missing = tmp / "does-not-exist"
            with self.assertRaises(SpeconeError) as info:
                load_project(str(missing), need_config=False)
            self.assertEqual(info.exception.exit_code, 2)
            with fake_commands():
                code, payload, _err = run_json(["fake", "--json", "--root", str(missing)])
            self.assertEqual(code, 2)
            self.assertEqual(payload["schema"], "specone.error/1")

    def test_CLI_PROJECT_AC01_no_config_needed_uses_current_folder(self) -> None:
        from specone.project import DEFAULT_CONFIG, load_project

        with temp_dir() as tmp:
            project = load_project(None, need_config=False, cwd=tmp)
            self.assertEqual(project.root, tmp)
            self.assertFalse(project.has_config)
            self.assertEqual(project.config, DEFAULT_CONFIG)
            self.assertEqual(project.specs_dir, tmp / "specs" / "features")

    def test_CLI_PROJECT_AC01_cli_no_config_command_uses_current_folder(self) -> None:
        with temp_dir() as tmp, fake_commands(), contextlib.chdir(tmp):
            code, payload, err = run_json(["fake", "--json"])
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["root"], str(tmp))
        self.assertIs(payload["has_config"], False)

    def test_CLI_PROJECT_AC01_defaults_and_file_values_merged(self) -> None:
        from specone.project import DEFAULT_CONFIG, load_project

        self.assertEqual(DEFAULT_CONFIG, {"specs_dir": "specs/features"})
        with temp_dir() as tmp:
            make_project(tmp / "empty", {})
            empty = load_project(str(tmp / "empty"))
            self.assertEqual(empty.config["specs_dir"], "specs/features")
            self.assertEqual(empty.specs_dir, tmp / "empty" / "specs" / "features")
            make_project(
                tmp / "custom",
                {".specone/config.toml": 'specs_dir = "docs/specs"\nother = 1\n'},
            )
            custom = load_project(str(tmp / "custom"))
            self.assertEqual(custom.config["specs_dir"], "docs/specs")
            self.assertEqual(custom.config["other"], 1)
            self.assertEqual(custom.specs_dir, tmp / "custom" / "docs" / "specs")
            # DEFAULT_CONFIG itself is never changed by a load.
            self.assertEqual(DEFAULT_CONFIG, {"specs_dir": "specs/features"})

    def test_CLI_PROJECT_AC01_invalid_toml_exits_1(self) -> None:
        from specone.command import SpeconeError
        from specone.project import load_project

        with temp_dir() as tmp:
            make_project(tmp, {".specone/config.toml": "specs_dir = [unclosed\n"})
            with self.assertRaises(SpeconeError) as info:
                load_project(str(tmp))
            self.assertEqual(info.exception.exit_code, 1)
            self.assertIn("config.toml", str(info.exception))
            with fake_commands():
                code, payload, _err = run_json(["fake-config", "--json", "--root", str(tmp)])
            self.assertEqual(code, 1)
            self.assertIn("config.toml", payload["error"])

    def test_CLI_PROJECT_AC01_bad_specs_dir_exits_1(self) -> None:
        from specone.command import SpeconeError
        from specone.project import load_config

        bad_values = ('specs_dir = "../outside"\n', "specs_dir = 3\n")
        for content in bad_values:
            with self.subTest(content=content), temp_dir() as tmp:
                make_project(tmp, {".specone/config.toml": content})
                with self.assertRaises(SpeconeError) as info:
                    load_config(tmp / ".specone" / "config.toml")
                self.assertEqual(info.exception.exit_code, 1)


class NoConfigAC02Test(unittest.TestCase):
    def test_CLI_PROJECT_AC02_load_project_raises_usage_error(self) -> None:
        from specone.command import UsageError
        from specone.project import load_project

        with temp_dir() as tmp:
            with self.assertRaises(UsageError) as info:
                load_project(None, cwd=tmp)
            self.assertEqual(info.exception.exit_code, 2)
            self.assertIn("specone init", str(info.exception))

    def test_CLI_PROJECT_AC02_no_config_exits_2_with_init_hint(self) -> None:
        with temp_dir() as tmp, fake_commands(), contextlib.chdir(tmp):
            code, out, err = run_cli(["fake-config"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("specone: error:", err)
        self.assertIn("specone init", err)

    def test_CLI_PROJECT_AC02_no_config_json_error_payload(self) -> None:
        with temp_dir() as tmp, fake_commands(), contextlib.chdir(tmp):
            code, payload, _err = run_json(["--json", "fake-config"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["schema"], "specone.error/1")
        self.assertIs(payload["ok"], False)
        self.assertIn("specone init", payload["error"])
        self.assertEqual(check(payload, load_schema("error-1")), [])

    def test_CLI_PROJECT_AC02_root_flag_without_config_exits_2(self) -> None:
        with temp_dir() as tmp, fake_commands():
            code, payload, _err = run_json(["fake-config", "--json", "--root", str(tmp)])
        self.assertEqual(code, 2)
        self.assertIn("specone init", payload["error"])


class SecretsAC03Test(unittest.TestCase):
    def test_CLI_PROJECT_AC03_denylist_is_exact(self) -> None:
        from specone.secrets import DENYLIST

        # SECRET-LIST-MORE-AC01: seven more patterns follow these.
        self.assertEqual(tuple(DENYLIST[: len(EXPECTED_DENYLIST)]), EXPECTED_DENYLIST)

    def test_CLI_PROJECT_AC03_is_secret_names(self) -> None:
        from specone.secrets import is_secret

        for name in SECRET_NAMES:
            with self.subTest(name=name):
                self.assertTrue(is_secret(name))
        for name in ("config.py", "env.py", "environment.ts", "keys.md", "README.md", "pem"):
            with self.subTest(name=name):
                self.assertFalse(is_secret(name))
        # Upper-case names are denied too (case-insensitive file systems).
        self.assertTrue(is_secret(".ENV"))
        self.assertTrue(is_secret("Server.PEM"))

    def test_CLI_PROJECT_AC03_walker_skips_and_never_opens_secrets(self) -> None:
        from specone.secrets import walk_files

        with temp_dir() as tmp:
            files: dict[str, str] = {
                "config.py": "",
                "README.md": "",
                "tests/test_app.py": "",
                "tests/fixtures/data.json": "",
            }
            for name in SECRET_NAMES:
                files[name] = "SECRET"
                files[f"tests/{name}"] = "SECRET"
                files[f"tests/fixtures/{name}"] = "SECRET"
            make_project(tmp, files)

            opened: list[str] = []

            def deny(*args: object, **_kwargs: object) -> None:
                opened.append(repr(args))
                raise AssertionError(f"walker opened a file: {args!r}")

            with (
                mock.patch.object(builtins, "open", deny),
                mock.patch.object(io, "open", deny),
                mock.patch.object(os, "open", deny),
                mock.patch.object(pathlib.Path, "open", deny),
            ):
                found = list(walk_files(tmp))

            self.assertEqual(opened, [])
            for path in found:
                self.assertTrue(path.is_absolute(), path)
            rel = {path.relative_to(tmp).as_posix() for path in found}
            self.assertEqual(
                rel,
                {"config.py", "README.md", "tests/test_app.py", "tests/fixtures/data.json"},
            )

    def test_CLI_PROJECT_AC03_walker_skips_ignored_folders(self) -> None:
        from specone.secrets import IGNORED_DIRS, walk_files

        # CLI-PROJECT-AC03 folders stay ignored; CLI-PROJECT-AC04 may add more.
        self.assertLessEqual(
            {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".specone"},
            set(IGNORED_DIRS),
        )
        with temp_dir() as tmp:
            files = {f"{folder}/inside.py": "" for folder in IGNORED_DIRS}
            files["apps/web/node_modules/lib/index.js"] = ""
            files["apps/web/src/main.py"] = ""
            make_project(tmp, files)
            rel = {path.relative_to(tmp).as_posix() for path in walk_files(tmp)}
            self.assertEqual(rel, {"apps/web/src/main.py"})

    def test_CLI_PROJECT_AC03_walker_does_not_follow_symlinks(self) -> None:
        from specone.secrets import walk_files

        with temp_dir() as tmp:
            make_project(tmp / "outside", {"leak.py": ""})
            make_project(tmp / "proj", {"src/a.py": ""})
            try:
                (tmp / "proj" / "linked").symlink_to(tmp / "outside", target_is_directory=True)
            except OSError as exc:  # pragma: no cover - platform without symlinks
                self.skipTest(f"symlinks not available: {exc}")
            rel = {path.relative_to(tmp / "proj").as_posix() for path in walk_files(tmp / "proj")}
            self.assertEqual(rel, {"src/a.py"})

    def test_CLI_PROJECT_AC03_walker_sorted_per_folder(self) -> None:
        from specone.secrets import walk_files

        with temp_dir() as tmp:
            make_project(tmp, {"c.txt": "", "a.txt": "", "b.txt": ""})
            names = [path.name for path in walk_files(tmp) if path.parent == tmp]
            self.assertEqual(names, ["a.txt", "b.txt", "c.txt"])

    def test_CLI_PROJECT_AC03_walker_skips_symlinked_files(self) -> None:
        from specone.secrets import walk_files

        with temp_dir() as tmp:
            make_project(tmp / "outside", {".env": "SECRET=1\n"})
            make_project(tmp / "proj", {".env": "SECRET=2\n", "tests/test_ok.py": ""})
            proj = tmp / "proj"
            try:
                (proj / "tests" / "test_inside.py").symlink_to(proj / ".env")
                (proj / "tests" / "test_outside.py").symlink_to(tmp / "outside" / ".env")
            except OSError as exc:  # pragma: no cover - platform without symlinks
                self.skipTest(f"symlinks not available: {exc}")
            rel = {path.relative_to(proj).as_posix() for path in walk_files(proj)}
            self.assertEqual(rel, {"tests/test_ok.py"})

    @POSIX_ONLY  # needs os.mkfifo
    def test_CLI_PROJECT_AC03_walker_lists_only_regular_files(self) -> None:
        from specone.secrets import read_bounded, walk_files

        with temp_dir() as tmp:
            make_project(tmp, {"tests/test_ok.py": "x"})
            os.mkfifo(tmp / "tests" / "test_fifo.py")
            rel = {path.relative_to(tmp).as_posix() for path in walk_files(tmp)}
            self.assertEqual(rel, {"tests/test_ok.py"})
            # The bounded reader refuses secrets and special files outright.
            with self.assertRaises(OSError):
                read_bounded(tmp / "tests" / "test_fifo.py", 10)
            (tmp / ".env").write_text("SECRET=1\n")
            with self.assertRaises(OSError):
                read_bounded(tmp / ".env", 10)
            self.assertEqual(read_bounded(tmp / "tests" / "test_ok.py", 10), b"x")


GIT_ENV = {
    # Isolate git from the developer's own config (global excludes, hooks, signing).
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "specone-test",
    "GIT_AUTHOR_EMAIL": "specone-test@example.invalid",
    "GIT_COMMITTER_NAME": "specone-test",
    "GIT_COMMITTER_EMAIL": "specone-test@example.invalid",
}


def write_files(root: Path, files: dict[str, str]) -> None:
    """Writes files under a folder without adding `.specone/config.toml`.

    Args:
        root: The folder to write into.
        files: POSIX paths relative to `root` mapped to their text.
    """
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def git(root: Path, *args: str) -> str:
    """Runs git in a folder with an isolated config.

    Args:
        root: The folder to run git in.
        *args: The git arguments.

    Returns:
        The stdout text.
    """
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=root,
        env={**os.environ, **GIT_ENV},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def make_git_repo(root: Path) -> None:
    """Builds the CLI-PROJECT-AC04 git repository.

    The repository ignores `.next/` and `dist/`, has a committed `src/`, a
    nested worktree at `.claude/worktrees/x/` with its own `src/`, an
    untracked but not ignored `src/new_test.py` and tracked secret files.

    Args:
        root: An empty folder to turn into the repository.
    """
    git(root, "init", "-q")
    write_files(
        root,
        {
            ".gitignore": ".next/\ndist/\n",
            "src/app.py": "",
            "src/.env": "SECRET=1\n",
            "tests/fixtures/server.pem": "SECRET\n",
            ".next/server/page.js": "",
            "dist/bundle.js": "",
        },
    )
    # Secrets are force-added so the walker must drop them, not git.
    git(root, "add", "-A")
    git(root, "add", "-f", "src/.env", "tests/fixtures/server.pem")
    git(root, "commit", "-q", "-m", "init")
    git(root, "worktree", "add", "-q", ".claude/worktrees/x")
    write_files(root, {"src/new_test.py": "", "src/ignored_later.py": ""})


def walk_rel(root: Path) -> set[str]:
    """Walks a folder with the shared walker under the isolated git config.

    Args:
        root: The folder to walk.

    Returns:
        The POSIX paths of the files found, relative to `root`.
    """
    from specone.secrets import walk_files

    with mock.patch.dict(os.environ, GIT_ENV):
        found = list(walk_files(root))
    for path in found:
        assert path.is_absolute(), path
    return {path.relative_to(root).as_posix() for path in found}


NON_GIT_SKIPPED = (
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "out",
    "coverage",
    ".next",
    ".claude",
    ".hidden",
)


@unittest.skipUnless(shutil.which("git"), "needs git")
class GitAwareWalkerAC04Test(unittest.TestCase):
    def test_CLI_PROJECT_AC04_git_repo_returns_tracked_and_untracked_not_ignored(self) -> None:
        with temp_dir() as tmp:
            make_git_repo(tmp)
            # The test's own view of git's list, as the AC states it.
            listed = git(tmp, "ls-files", "--cached", "--others", "--exclude-standard")
            self.assertIn(".claude/worktrees/x/", listed.splitlines())
            rel = walk_rel(tmp)
        self.assertEqual(
            rel,
            {".gitignore", "src/app.py", "src/new_test.py", "src/ignored_later.py"},
        )

    def test_CLI_PROJECT_AC04_git_repo_skips_ignored_and_nested_worktree(self) -> None:
        with temp_dir() as tmp:
            make_git_repo(tmp)
            self.assertTrue((tmp / ".claude/worktrees/x/src/app.py").is_file())
            rel = walk_rel(tmp)
        for path in rel:
            with self.subTest(path=path):
                self.assertFalse(path.startswith((".next/", "dist/", ".claude/")), path)

    def test_CLI_PROJECT_AC04_git_repo_follows_gitignore_not_fixed_list(self) -> None:
        # A folder that is neither hidden nor in the fixed list is still
        # skipped when .gitignore names it; `build/` is returned when tracked.
        with temp_dir() as tmp:
            git(tmp, "init", "-q")
            write_files(
                tmp,
                {
                    ".gitignore": "generated/\n",
                    "generated/out.py": "",
                    "build/tool.py": "",
                    "src/main.py": "",
                },
            )
            git(tmp, "add", "-A")
            rel = walk_rel(tmp)
        self.assertEqual(rel, {".gitignore", "build/tool.py", "src/main.py"})

    def test_CLI_PROJECT_AC04_git_repo_never_returns_secrets(self) -> None:
        # CLI-PROJECT-AC03 also holds in git mode, for tracked and untracked
        # secrets and for symlinks that point at a secret.
        with temp_dir() as tmp:
            make_git_repo(tmp)
            files = {name: "SECRET" for name in SECRET_NAMES}
            files.update({f"tests/{name}": "SECRET" for name in SECRET_NAMES})
            write_files(tmp, files)
            try:
                (tmp / "tests" / "test_link.py").symlink_to(tmp / "src" / ".env")
            except OSError as exc:  # pragma: no cover - platform without symlinks
                self.skipTest(f"symlinks not available: {exc}")
            git(tmp, "add", "-f", "tests/test_link.py", "tests/.npmrc")
            rel = walk_rel(tmp)
        self.assertEqual(
            rel,
            {".gitignore", "src/app.py", "src/new_test.py", "src/ignored_later.py"},
        )

    def test_CLI_PROJECT_AC04_git_walk_never_opens_files(self) -> None:
        # CLI-PROJECT-AC03: listing through git still opens no project file.
        from specone.secrets import walk_files

        with temp_dir() as tmp:
            make_git_repo(tmp)
            real_open = builtins.open
            opened: list[str] = []

            def watch(file: Any, *args: Any, **kwargs: Any) -> Any:
                if isinstance(file, (str, os.PathLike)):
                    target = Path(os.fspath(file))
                    if target.is_absolute() and tmp in target.resolve().parents:
                        opened.append(str(target))
                return real_open(file, *args, **kwargs)

            with mock.patch.dict(os.environ, GIT_ENV), mock.patch.object(builtins, "open", watch):
                found = list(walk_files(tmp))
        self.assertEqual(opened, [])
        self.assertTrue(found)

    def test_CLI_PROJECT_AC04_git_subfolder_root_lists_only_its_files(self) -> None:
        # A project root below the repository root (a monorepo app) lists
        # only its own files, as absolute paths under that root.
        with temp_dir() as tmp:
            git(tmp, "init", "-q")
            write_files(
                tmp,
                {
                    ".gitignore": ".next/\n",
                    "README.md": "",
                    "apps/web/src/page.tsx": "",
                    "apps/web/.next/cache.js": "",
                    "apps/api/main.py": "",
                },
            )
            git(tmp, "add", "-A")
            rel = walk_rel(tmp / "apps" / "web")
        self.assertEqual(rel, {"src/page.tsx"})

    def test_CLI_PROJECT_AC04_non_git_folder_skips_hidden_and_build_folders(self) -> None:
        with temp_dir() as tmp:
            files = {f"{folder}/inside.py": "" for folder in NON_GIT_SKIPPED}
            files.update(
                {
                    "apps/web/.next/cache.js": "",
                    "apps/web/coverage/lcov.info": "",
                    "apps/web/out/index.html": "",
                    "apps/web/src/main.py": "",
                    ".editorconfig": "",
                    "src/.prettierrc": "",
                    ".env": "SECRET=1\n",
                    "src/id_rsa": "SECRET\n",
                }
            )
            write_files(tmp, files)
            rel = walk_rel(tmp)
        # Hidden files are kept; only hidden folders are skipped.
        self.assertEqual(rel, {"apps/web/src/main.py", ".editorconfig", "src/.prettierrc"})

    def test_CLI_PROJECT_AC04_falls_back_when_git_not_installed(self) -> None:
        with temp_dir() as tmp:
            make_git_repo(tmp)
            write_files(tmp, {"coverage/lcov.info": "", "out/index.html": ""})
            empty_bin = tmp / "empty-bin"
            empty_bin.mkdir()
            with mock.patch.dict(os.environ, {"PATH": str(empty_bin)}):
                self.assertIsNone(shutil.which("git"))
                rel = walk_rel(tmp)
        # Fallback walk: .gitignore is not read, so only the fixed folder list
        # and hidden folders are skipped (the nested worktree is under `.claude/`).
        self.assertEqual(
            rel,
            {".gitignore", "src/app.py", "src/new_test.py", "src/ignored_later.py"},
        )

    def test_CLI_PROJECT_AC04_fallback_returns_gitignored_folder_not_in_list(self) -> None:
        # Without git, a folder named only in .gitignore is walked; this tells
        # the fallback apart from the git path.
        with temp_dir() as tmp:
            git(tmp, "init", "-q")
            write_files(tmp, {".gitignore": "generated/\n", "generated/out.py": ""})
            empty_bin = tmp / "empty-bin"
            empty_bin.mkdir()
            with mock.patch.dict(os.environ, {"PATH": str(empty_bin)}):
                rel = walk_rel(tmp)
        self.assertEqual(rel, {".gitignore", "generated/out.py"})


if __name__ == "__main__":
    unittest.main()
