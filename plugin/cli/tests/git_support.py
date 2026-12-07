"""Git helpers for tests that need real repositories (INSTALL-ANY-TOOL-AC01).

Every git command runs in a temporary folder with a throwaway identity, no
global or system config, and `protocol.file.allow=always` so local
submodules work. Nothing here touches the specone repository itself.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from tests.support import script_argv

CLI_DIR = Path(__file__).resolve().parents[1]
REPO = CLI_DIR.parents[1]
COPY_IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", ".ruff_cache", ".mypy_cache", ".coverage", ".coverage.*"
)


def git_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """Builds an environment for git and specone subprocesses.

    Args:
        extra: Variables to add or replace.

    Returns:
        A copy of `os.environ` with a throwaway git identity, no global or
        system git config, and no specone or plugin variables.
    """
    drop = {"SPECONE_CLI", "CLAUDE_PLUGIN_ROOT", "CLAUDE_CONFIG_DIR", "PYTHONPATH"}
    env = {k: v for k, v in os.environ.items() if k not in drop and not k.startswith("GIT_")}
    env.update(
        {
            "GIT_AUTHOR_NAME": "specone test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "specone test",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "protocol.file.allow",
            "GIT_CONFIG_VALUE_0": "always",
            "GIT_CONFIG_KEY_1": "init.defaultBranch",
            "GIT_CONFIG_VALUE_1": "main",
        }
    )
    env.update(extra or {})
    return env


def git(cwd: Path, *args: str, env: Mapping[str, str] | None = None) -> str:
    """Runs one git command and fails loudly.

    Args:
        cwd: The working folder.
        *args: Arguments after `git`.
        env: The environment; `git_env()` by default.

    Returns:
        Stdout, stripped.

    Raises:
        AssertionError: When git exits non-zero.
    """
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=dict(env) if env is not None else git_env(),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stdout}{proc.stderr}")
    return proc.stdout.strip()


def python_dir(tmp: Path) -> Path:
    """Makes a folder that holds a `python3` link to this Python.

    Args:
        tmp: A temporary folder.

    Returns:
        The folder, to put first on `PATH`.
    """
    folder = tmp / "pybin"
    if not folder.exists():
        folder.mkdir()
        (folder / "python3").symlink_to(sys.executable)
    return folder


def path_env(tmp: Path) -> dict[str, str]:
    """Returns `git_env()` with this Python first on `PATH` as `python3`.

    Args:
        tmp: A temporary folder for the `python3` link.

    Returns:
        The environment.
    """
    env = git_env()
    env["PATH"] = os.pathsep.join([str(python_dir(tmp)), env.get("PATH", "")])
    return env


def copy_specone(dest: Path, *, with_tests: bool = False) -> Path:
    """Copies the files of a specone checkout that a user of specone needs.

    Args:
        dest: The new folder.
        with_tests: Also copy `plugin/cli/tests` (as a source checkout has).

    Returns:
        `dest`, holding `specone`, `LICENSE`, `README.md`,
        `.claude-plugin/marketplace.json` and `plugin/`.
    """
    dest.mkdir(parents=True)
    for name in ("specone", "LICENSE", "README.md"):
        shutil.copy2(REPO / name, dest / name)
    (dest / ".claude-plugin").mkdir()
    shutil.copy2(REPO / ".claude-plugin" / "marketplace.json", dest / ".claude-plugin")

    def ignore(folder: str, names: list[str]) -> set[str]:
        skipped = set(COPY_IGNORE(folder, names))
        if not with_tests and Path(folder).name == "cli":
            skipped.add("tests")
        return skipped

    shutil.copytree(REPO / "plugin", dest / "plugin", ignore=ignore)
    return dest


def commit_all(repo: Path, message: str) -> str:
    """Stages everything and commits.

    Args:
        repo: The repository.
        message: The commit message.

    Returns:
        The new commit sha.
    """
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def run(argv: list[str], cwd: Path, env: Mapping[str, str]) -> tuple[int, str]:
    """Runs a command and returns its exit code and combined output.

    Args:
        argv: The command.
        cwd: The working folder.
        env: The environment.

    Returns:
        The exit code and stdout + stderr.
    """
    proc = subprocess.run(
        script_argv(argv, cwd),
        cwd=cwd,
        env=dict(env),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr
