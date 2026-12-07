"""Recorded pull requests: a case as a local git repository with fixed SHAs (EVAL-SUITE-AC01).

`build` makes, inside a folder the caller owns, a bare `origin` and a work
repository: the base commit on `main`, the head commit on `pr`, both pushed.
git runs as an argv list with a timeout, never through a shell, with the
user's and the system's config turned off and fixed author and committer
names, emails and dates, so the same case gives the same SHAs on every
machine. `origin` is a local path: no network is touched (EVAL-SUITE-AC07).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from specone_review.errors import ReviewError
from specone_review.evalsuite.corpus import Case, base_files, head_changes
from specone_review.gitcmd import Git
from specone_review.specone_cli import child_env

TIMEOUT_S: Final = 120.0
BRANCH: Final = "pr"
NAME: Final = "specone-review eval"
EMAIL: Final = "eval@example.invalid"
FIRST_DATE: Final = 1_767_225_600
"""2026-01-01T00:00:00Z; commit n is dated n minutes later."""


@dataclass(frozen=True)
class Repo:
    """A recorded pull request.

    Attributes:
        case: The case it was built from.
        workspace: The work repository, checked out at the latest push of `pr`.
        origin: The bare repository the workspace's `origin` points at.
        base_sha: The base commit (tip of `main`).
        head_sha: The head commit as recorded (before any extra push).
    """

    case: Case
    workspace: Path
    origin: Path
    base_sha: str
    head_sha: str


def _env(home: Path, commit: int) -> dict[str, str]:
    """Returns git's environment: the child allowlist plus a fixed, isolated identity."""
    date = f"@{FIRST_DATE + 60 * commit} +0000"
    return {
        **child_env(),
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": str(home / "gitconfig"),
        "GIT_AUTHOR_NAME": NAME,
        "GIT_AUTHOR_EMAIL": EMAIL,
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_NAME": NAME,
        "GIT_COMMITTER_EMAIL": EMAIL,
        "GIT_COMMITTER_DATE": date,
        "LANG": "C",
        "TZ": "UTC",
    }


def _git(cwd: Path, home: Path, *args: str, commit: int = 0) -> str:
    """Runs git in `cwd` and returns its stdout.

    Raises:
        ReviewError: git is missing, timed out or failed.
    """
    exe = shutil.which("git")
    if exe is None:
        raise ReviewError("git is not installed")
    argv = [
        exe,
        "-c",
        "commit.gpgsign=false",
        "-c",
        f"core.hooksPath={os.devnull}",
        "-c",
        "core.autocrlf=false",
        *args,
    ]
    try:
        done = subprocess.run(  # noqa: S603 - argument list from this module
            argv,
            cwd=cwd,
            env=_env(home, commit),
            capture_output=True,
            text=True,
            check=False,
            timeout=TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        raise ReviewError(f"git {args[0]} timed out") from None
    if done.returncode != 0:
        raise ReviewError(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout


def _write(root: Path, files: Mapping[str, bytes | None]) -> None:
    """Writes (or, for None, deletes) files under `root`."""
    for rel, data in sorted(files.items()):
        path = root / rel
        if data is None:
            path.unlink(missing_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _commit(repo_dir: Path, home: Path, message: str) -> str:
    """Commits every change in the work tree and returns the new SHA."""
    count = int(_git(repo_dir, home, "rev-list", "--count", "--all").strip() or "0")
    _git(repo_dir, home, "add", "--all")
    _git(repo_dir, home, "commit", "--quiet", "--allow-empty", "-m", message, commit=count)
    return _git(repo_dir, home, "rev-parse", "HEAD").strip()


def build(case: Case, dest: Path) -> Repo:
    """Builds the recorded pull request of `case` inside `dest`.

    Args:
        case: The case.
        dest: An existing, empty folder the caller owns (from `tempfile.mkdtemp()`).

    Returns:
        The repository, checked out at head.

    Raises:
        ReviewError: git failed.
    """
    home = dest / "home"
    home.mkdir()
    (home / "gitconfig").write_text("", encoding="utf-8", newline="\n")
    origin = dest / "origin.git"
    work = dest / "work"
    _git(dest, home, "init", "--quiet", "--bare", "--object-format=sha1", str(origin))
    _git(origin, home, "config", "uploadpack.allowAnySHA1InWant", "true")
    _git(dest, home, "init", "--quiet", "--object-format=sha1", "-b", "main", str(work))
    _write(work, base_files(case))
    base_sha = _commit(work, home, "base")
    _git(work, home, "checkout", "--quiet", "-b", BRANCH)
    changes: dict[str, bytes | None] = dict(head_changes(case))
    changes.update(dict.fromkeys(case.deleted))
    _write(work, changes)
    head_sha = _commit(work, home, "head")
    _git(work, home, "remote", "add", "origin", str(origin))
    _git(work, home, "push", "--quiet", "origin", "main", BRANCH)
    return Repo(case=case, workspace=work, origin=origin, base_sha=base_sha, head_sha=head_sha)


def push(repo: Repo, files: Mapping[str, bytes | None], message: str) -> str:
    """Commits `files` on top of the latest push of `pr`, pushes it and returns the new SHA.

    Args:
        repo: The recorded pull request.
        files: Path to new content, or None to delete the file.
        message: The commit message.
    """
    home = repo.workspace.parent / "home"
    _git(repo.workspace, home, "checkout", "--quiet", "--force", BRANCH)
    _write(repo.workspace, files)
    sha = _commit(repo.workspace, home, message)
    _git(repo.workspace, home, "push", "--quiet", "origin", BRANCH)
    return sha


def files_at(repo: Repo, sha: str) -> dict[str, bytes]:
    """Returns every file of a commit (path to bytes), read from git objects."""
    git = Git(repo.workspace)
    entries = [(sha_, path) for mode, sha_, path in git.tree(sha) if mode != "160000"]
    blobs = git.blobs([object_sha for object_sha, _path in entries])
    return {path: data for (_sha, path), data in zip(entries, blobs, strict=True)}


def export(repo: Repo, sha: str, dest: Path) -> dict[str, bytes]:
    """Writes the tree of `sha` as plain files under `dest` and returns them."""
    files = files_at(repo, sha)
    root = dest.resolve()
    for rel, data in files.items():
        path = (root / rel).resolve()
        if not path.is_relative_to(root):
            raise ReviewError("a path in the recorded tree leaves the checkout")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return files
