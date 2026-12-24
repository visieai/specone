"""A clean checkout of HEAD for one test run (CLEAN-RUN).

`clean_checkout` makes a temporary `git worktree` of the HEAD commit in the
system temp folder, links the work tree's git-ignored dependency folders
(`node_modules`, `.venv`, `venv`) into it, and removes it after the run.
When the checkout cannot be made, it yields the reason, and the caller runs
in the work tree as before. Nothing is copied: secret files and other
git-ignored files never reach the checkout.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from specone import secrets

# The git-ignored folders linked into the checkout (CLEAN-RUN-AC01): the
# dependency folders that `HEAVY_FOLDERS` already names.
LINKED_FOLDERS = frozenset({"node_modules", ".venv", "venv"})


@dataclass
class Checkout:
    """A clean checkout, or why there is none.

    Attributes:
        root: The project root inside the checkout, or None when not used.
        head: The checked-out commit.
        reason: Why the checkout is not used ("" when it is).
        cleanup_error: Why the checkout could not be removed, set on exit.
        path: The checkout's own folder (the git top level inside it).
        links: The links made inside the checkout, removed before it.
    """

    root: Path | None = None
    head: str = ""
    reason: str = ""
    cleanup_error: str = ""
    path: Path | None = None
    links: list[Path] = field(default_factory=list)


def linked_folders(top: Path) -> list[str]:
    """Lists the git-ignored dependency folders to link, relative to `top`.

    Args:
        top: The work tree's git top level.

    Returns:
        POSIX paths of ignored `node_modules`, `.venv` and `venv` folders,
        not inside another such folder.
    """
    out = secrets.git(
        top, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"
    )
    found: list[str] = []
    for raw in (out or b"").split(b"\0"):
        name = os.fsdecode(raw)
        # CLEAN-RUN-AC01: git lists a link to a folder without the slash.
        if not name.endswith("/") and not ((top / name).is_symlink() and (top / name).is_dir()):
            continue
        parts = name.rstrip("/").split("/")
        if parts[-1] in LINKED_FOLDERS and not LINKED_FOLDERS & set(parts[:-1]):
            found.append("/".join(parts))
    return sorted(found)


def _unlink(link: Path) -> None:
    """Removes a link to a folder without touching the folder it points to."""
    try:
        link.unlink()
    except FileNotFoundError:
        return  # the run removed it
    except OSError:
        link.rmdir()  # a directory link on Windows


def _remove(top: Path, checkout: Checkout) -> None:
    """Removes the links, then the checkout; records a failure on `checkout`."""
    path = checkout.path
    if path is None:
        return
    try:
        for link in checkout.links:
            _unlink(link)
    except OSError as err:
        checkout.cleanup_error = f"cannot remove a link: {err.strerror or err}"
        return
    checkout.links = []
    if secrets.git(top, "worktree", "remove", "--force", str(path)) is None:
        checkout.cleanup_error = "git worktree remove failed"
        return
    with contextlib.suppress(OSError):
        path.rmdir()  # git removes it; an empty folder left behind goes too


def _prepare(project_root: Path, app_rel: str, checkout: Checkout) -> Path:
    """Makes the checkout and its links, or sets `checkout.reason`.

    Returns:
        The work tree's git top level (to remove the checkout from).
    """
    top_text = secrets.git_text(project_root, "rev-parse", "--show-toplevel")
    if top_text is None:
        checkout.reason = "not a git repository"
        return project_root
    top = Path(top_text)
    head = secrets.git_text(top, "rev-parse", "--verify", "-q", "HEAD")
    if head is None:
        checkout.reason = "no HEAD commit"
        return top
    if secrets.git(top, "cat-file", "-e", f"{head}:.gitmodules") is not None:
        checkout.reason = "HEAD has git submodules (.gitmodules)"
        return top
    path = Path(tempfile.mkdtemp(prefix="specone-run-"))
    if secrets.git(top, "worktree", "add", "--detach", "--quiet", str(path), head) is None:
        with contextlib.suppress(OSError):
            path.rmdir()
        checkout.reason = "git worktree add failed"
        return top
    checkout.path, checkout.head = path, head
    try:
        inner = project_root.resolve().relative_to(top.resolve())
    except ValueError:
        checkout.reason = "the project is not inside the git work tree"
        return top
    root = path / inner
    if not (root / app_rel).is_dir():
        checkout.reason = f"the app folder {app_rel} is not in HEAD"
        return top
    for rel in linked_folders(top):
        link = path / rel
        try:
            link.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(top / rel, link, target_is_directory=True)
        except OSError as err:
            checkout.reason = f"cannot link {rel}: {err.strerror or err}"
            return top
        checkout.links.append(link)
    checkout.root = root
    return top


@contextlib.contextmanager
def clean_checkout(project_root: Path, app_rel: str) -> Iterator[Checkout]:
    """Yields a clean checkout of HEAD and removes it afterwards (CLEAN-RUN-AC01, AC02).

    Args:
        project_root: The project root in the work tree.
        app_rel: The app folder, relative to the project root.

    Yields:
        The checkout; `root` is None and `reason` says why when it cannot
        be used (any half-made checkout is already removed then).
        `cleanup_error` is set after the block when removal failed.
    """
    checkout = Checkout()
    top = _prepare(project_root, app_rel, checkout)
    if checkout.root is None:
        _remove(top, checkout)
    try:
        yield checkout
    finally:
        if checkout.root is not None:
            _remove(top, checkout)
