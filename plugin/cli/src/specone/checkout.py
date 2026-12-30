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
import sys
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from specone import secrets



LINKED_FOLDERS = frozenset({"node_modules", ".venv", "venv"})


PREFIX = "specone-run-"



STALE_SECONDS = 24 * 60 * 60




_KEPT_LOCKS: list[contextlib.ExitStack] = []


@dataclass
class Checkout:
    "."












    root: Path | None = None
    head: str = ""
    reason: str = ""
    cleanup_error: str = ""
    path: Path | None = None
    links: list[Path] = field(default_factory=list)
    lock: contextlib.ExitStack | None = None
    lock_path: Path | None = None


def _lock_dir(top: Path) -> Path | None:
    "."
    common = secrets.git_text(top, "rev-parse", "--git-common-dir")
    if common is None:
        return None
    return (top / common) / "specone" / "clean-runs"


def _take_lock(path: Path) -> contextlib.ExitStack:
    "."







    from specone.command import SpeconeError
    from specone.state import locked

    stack = contextlib.ExitStack()
    try:
        stack.enter_context(locked(path.with_name(path.name[: -len(".lock")]), wait=False))
    except SpeconeError as err:
        raise OSError(str(err)) from err
    return stack


def _drop_lock(lock: contextlib.ExitStack, path: Path, *, delete: bool = True) -> None:
    "."






    if sys.platform != "win32":
        _delete_lock_file(path, delete)
    lock.close()
    if sys.platform == "win32":
        _delete_lock_file(path, delete)


def _delete_lock_file(path: Path, delete: bool) -> None:
    "."
    if delete:
        with contextlib.suppress(OSError):
            path.unlink()


def _own_lock(path: Path) -> contextlib.ExitStack:
    "."








    lock = _take_lock(path)
    if not path.exists():
        lock.close()
        raise OSError("the lock file was deleted")
    return lock


def _is_gone(path: Path, lock: Path) -> tuple[bool, contextlib.ExitStack | None]:
    "."




    if lock.exists() or lock.is_symlink():
        try:
            return True, _take_lock(lock)
        except OSError:
            return False, None
    try:
        return time.time() - path.stat().st_mtime > STALE_SECONDS, None
    except OSError as err:
        return isinstance(err, FileNotFoundError), None


def _remove_killed(top: Path) -> None:
    "."



    lock_dir = _lock_dir(top)
    out = secrets.git(top, "worktree", "list", "--porcelain")
    if lock_dir is None or out is None:
        return
    temp = Path(tempfile.gettempdir()).resolve()
    listed = [
        Path(line[len("worktree ") :])
        for line in os.fsdecode(out).splitlines()
        if line.startswith("worktree ")
    ]
    names: set[str] = set()
    for path in listed[1:]:
        names.add(path.name)
        if not path.name.startswith(PREFIX) or path.parent.resolve() != temp:
            continue
        lock = lock_dir / f"{path.name}.lock"
        gone, held = _is_gone(path, lock)
        if not gone:
            continue
        removed = secrets.git(top, "worktree", "remove", "--force", str(path)) is not None
        if held is not None:
            _drop_lock(held, lock, delete=removed)
    if not lock_dir.is_dir():
        return
    for lock in lock_dir.glob(f"{PREFIX}*.lock"):
        if lock.name[: -len(".lock")] in names:
            continue
        try:
            held = _take_lock(lock)
        except OSError:
            continue
        _drop_lock(held, lock)


def linked_folders(top: Path) -> list[str]:
    "."








    out = secrets.git(
        top, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"
    )
    found: list[str] = []
    for raw in (out or b"").split(b"\0"):
        name = os.fsdecode(raw)

        if not name.endswith("/") and not ((top / name).is_symlink() and (top / name).is_dir()):
            continue
        parts = name.rstrip("/").split("/")
        if parts[-1] in LINKED_FOLDERS and not LINKED_FOLDERS & set(parts[:-1]):
            found.append("/".join(parts))
    return sorted(found)


def _unlink(link: Path) -> None:
    "."
    try:
        link.unlink()
    except FileNotFoundError:
        return
    except OSError:
        link.rmdir()


def _remove(top: Path, checkout: Checkout) -> None:
    "."
    path = checkout.path
    if path is None:
        return
    try:
        for link in checkout.links:
            _unlink(link)
    except OSError as err:
        checkout.cleanup_error = f"cannot remove a link: {err.strerror or err}"
        _keep(checkout)
        return
    checkout.links = []
    if secrets.git(top, "worktree", "remove", "--force", str(path)) is None:
        checkout.cleanup_error = "git worktree remove failed"
        _keep(checkout)
        return
    with contextlib.suppress(OSError):
        path.rmdir()
    _release(checkout)


def _release(checkout: Checkout) -> None:
    "."
    if checkout.lock is not None and checkout.lock_path is not None:
        _drop_lock(checkout.lock, checkout.lock_path)
    checkout.lock = None


def _keep(checkout: Checkout) -> None:
    "."




    if checkout.lock is not None:
        _KEPT_LOCKS.append(checkout.lock)
    checkout.lock = None


def _prepare(project_root: Path, app_rel: str, checkout: Checkout) -> Path:
    "."




    top_text = secrets.git_text(project_root, "rev-parse", "--show-toplevel")
    if top_text is None:
        checkout.reason = "not a git repository"
        return project_root
    top = Path(top_text)
    head = secrets.git_text(top, "rev-parse", "--verify", "-q", "HEAD")
    if head is None:
        checkout.reason = "no HEAD commit"
        return top
    _remove_killed(top)
    if secrets.git(top, "cat-file", "-e", f"{head}:.gitmodules") is not None:
        checkout.reason = "HEAD has git submodules (.gitmodules)"
        return top
    path = Path(tempfile.mkdtemp(prefix=PREFIX))
    lock_dir = _lock_dir(top)
    try:
        if lock_dir is None:
            raise OSError("no git common folder")
        lock_dir.mkdir(parents=True, exist_ok=True)
        checkout.lock_path = lock_dir / f"{path.name}.lock"
        checkout.lock = _own_lock(checkout.lock_path)
    except OSError as err:
        with contextlib.suppress(OSError):
            path.rmdir()
        checkout.reason = f"cannot lock the clean checkout: {err.strerror or err}"
        return top
    if secrets.git(top, "worktree", "add", "--detach", "--quiet", str(path), head) is None:
        with contextlib.suppress(OSError):
            path.rmdir()
        _release(checkout)
        checkout.reason = "git worktree add failed"
        return top
    checkout.path, checkout.head = path, head
    try:
        root: Path | None = path / project_root.resolve().relative_to(top.resolve())
    except ValueError:


        root = None
    if root is None or not (root / app_rel).is_dir():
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
    "."













    checkout = Checkout()
    top = _prepare(project_root, app_rel, checkout)
    if checkout.root is None:
        _remove(top, checkout)
    try:
        yield checkout
    finally:
        if checkout.root is not None:
            _remove(top, checkout)
