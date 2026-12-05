"""A real local git repository for tests that must run the real `git` (FORK-SECURITY-AC05).

`make_repo` builds, inside a folder the caller made with
`tempfile.mkdtemp()`, a bare `origin` and a work tree with a base commit
on `main` and a head commit on `pr`, both pushed, and leaves the work tree
checked out at head, as `actions/checkout` does for a pull request. No
network is used: `origin` is a local path. Every git command runs through
the absolute path of the real git found before the test changes `PATH`,
with the user's and the system's git config turned off, so a `git` file in
the pull request is never run by this helper.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path

GIT_EXE = shutil.which("git")
"""The real git, or None when git is not installed (tests then skip)."""


@dataclass(frozen=True)
class RealRepo:
    """The repository `make_repo` built.

    Attributes:
        work: The work tree, checked out at head (`GITHUB_WORKSPACE`).
        origin: The bare repository the work tree's `origin` points at.
        base_sha: The base commit (tip of `main`).
        head_sha: The head commit (tip of `pr`).
    """

    work: Path
    origin: Path
    base_sha: str
    head_sha: str


def _git(cwd: Path, home: Path, *args: str) -> str:
    """Runs the real git with an isolated config and returns its stdout."""
    if GIT_EXE is None:
        raise RuntimeError("git is not installed")
    env = {
        "PATH": os.path.dirname(GIT_EXE),
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "LANG": "C",
    }
    argv = [
        GIT_EXE,
        "-c",
        "user.name=specone-review tests",
        "-c",
        "user.email=tests@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "-c",
        f"core.hooksPath={os.devnull}",
        *args,
    ]
    done = subprocess.run(
        argv, cwd=cwd, env=env, capture_output=True, text=True, check=False, timeout=60
    )
    if done.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout


def _write(root: Path, files: Mapping[str, bytes], executable: Collection[str]) -> None:
    """Writes `files` under `root`; paths in `executable` get the executable bits."""
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        if rel in executable:
            path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def make_repo(
    root: Path,
    base: Mapping[str, bytes],
    head: Mapping[str, bytes],
    *,
    executable: Collection[str] = (),
) -> RealRepo:
    """Builds the repository under `root` (a folder from `tempfile.mkdtemp()`).

    Args:
        root: An empty folder the caller owns and removes.
        base: The base commit's files.
        head: The head commit's files (files missing here are deleted).
        executable: Head paths committed with mode 100755.

    Returns:
        The repository.
    """
    home = root / "home"
    home.mkdir()
    origin = root / "origin.git"
    work = root / "work"
    work.mkdir()
    _git(root, home, "init", "--quiet", "--bare", "-b", "main", str(origin))
    _git(work, home, "init", "--quiet", "-b", "main")
    _git(work, home, "remote", "add", "origin", str(origin))
    _write(work, base, ())
    _git(work, home, "add", "-A")
    _git(work, home, "commit", "--quiet", "-m", "base")
    base_sha = _git(work, home, "rev-parse", "HEAD").strip()
    _git(work, home, "push", "--quiet", "origin", "main")
    _git(work, home, "checkout", "--quiet", "-b", "pr")
    for rel in set(base) - set(head):
        (work / rel).unlink()
    _write(work, head, executable)
    _git(work, home, "add", "-A")
    _git(work, home, "commit", "--quiet", "-m", "head")
    head_sha = _git(work, home, "rev-parse", "HEAD").strip()
    _git(work, home, "push", "--quiet", "origin", "pr")
    return RealRepo(work=work, origin=origin, base_sha=base_sha, head_sha=head_sha)
