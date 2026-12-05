"""Write a commit's tree as plain files from git objects (no checkout)."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from specone_review.gitcmd import Git

REGULAR_MODES = ("100644", "100755")


def _unsafe(path: str) -> bool:
    """Whether a tree path must never be written (FORK-SECURITY-AC05).

    A `..` part could leave the destination; a `.git` part in any letter
    case (`sub/.GIT/config`) could become a git config, hook or object
    store that git or specone reads.
    """
    return any(part == ".." or part.lower() == ".git" for part in PurePosixPath(path).parts)


def materialize(git: Git, sha: str, dest: Path) -> Path:
    """Writes every regular file of commit `sha` under `dest`.

    Symlinks, submodules and unsafe paths (`_unsafe`) are skipped, and files
    are written without the executable bit, so nothing from the pull request
    can be run by accident.

    Args:
        git: The repository.
        sha: The commit.
        dest: The directory to fill (created if missing).

    Returns:
        `dest`.
    """
    entries = [
        (blob, path)
        for mode, blob, path in git.tree(sha)
        if mode in REGULAR_MODES and not _unsafe(path)
    ]
    dest.mkdir(parents=True, exist_ok=True)
    for (_blob, path), content in zip(entries, git.blobs([b for b, _ in entries]), strict=True):
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return dest
