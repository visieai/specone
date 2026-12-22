"""Find the apps in a project (spec: CLI-STACK, shared with CLI-INIT).

An app is a folder at depth 2 or less that holds a Python, Node or Go manifest,
or a stdlib Python package: a package folder with `__init__.py` next to a
`tests/` folder of `test_*.py` files (CLI-INIT-AC01).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from specone.stack.files import ReadError, read_text

PYTHON_MARKERS = ("pyproject.toml", "setup.py", "Pipfile")
NODE_MARKERS = ("package.json",)
GO_MARKERS = ("go.mod",)
REQUIREMENTS_RE = re.compile(r"^requirements(?:[-_.](.+))?\.txt$")
SKIPPED_PARTS = frozenset({"node_modules", ".venv"})
MAX_DEPTH = 2
TEST_FILE_RE = re.compile(r"^test_.*\.py$")
SCOPE_RE = re.compile(r"^@[^/]*/")
SLUG_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class AppRef:
    """An app to detect.

    Attributes:
        name: The app name.
        path: The app folder, root-relative POSIX, `.` for the root.
        configured: The `test`, `lint` and `typecheck` commands set for the
            app under `[[apps]]` in `.specone/config.toml`; they win over the
            detected suggestions.
    """

    name: str
    path: str
    configured: tuple[tuple[str, str], ...] = ()


def is_python_marker(name: str) -> bool:
    """Tells whether a file name marks a Python app.

    Args:
        name: A file name.

    Returns:
        True for `pyproject.toml`, `setup.py`, `Pipfile` and `requirements*.txt`.
    """
    return name in PYTHON_MARKERS or REQUIREMENTS_RE.match(name) is not None


def is_marker(name: str) -> bool:
    """Tells whether a file name marks an app folder.

    Args:
        name: A file name.

    Returns:
        True for a Python, Node or Go manifest name.
    """
    return is_python_marker(name) or name in NODE_MARKERS or name in GO_MARKERS


def submodule_paths(root: Path, files: frozenset[str]) -> set[str]:
    """Reads the submodule paths from `.gitmodules`.

    Args:
        root: The project root.
        files: The project's files.

    Returns:
        Root-relative POSIX submodule paths; empty when there is no readable
        `.gitmodules`.
    """
    if ".gitmodules" not in files:
        return set()
    try:
        text = read_text(root / ".gitmodules")
    except ReadError:
        return set()
    found = re.findall(r"^\s*path\s*=\s*(.+?)\s*$", text, flags=re.MULTILINE)
    return {str(PurePosixPath(p.strip("/"))) for p in found}


def is_skipped(root: Path, folder: str, submodules: set[str]) -> bool:
    """Tells whether an app folder must be skipped.

    Args:
        root: The project root.
        folder: The root-relative POSIX folder (`.` for the root).
        submodules: Submodule paths from `.gitmodules`.

    Returns:
        True for hidden, `node_modules` or `.venv` folders and git submodules.
    """
    if folder == ".":
        return False
    parts = PurePosixPath(folder).parts
    if any(part.startswith(".") or part in SKIPPED_PARTS for part in parts):
        return True
    for depth in range(1, len(parts) + 1):
        prefix = "/".join(parts[:depth])
        if prefix in submodules or os.path.lexists(root / prefix / ".git"):
            return True
    return False


def test_folders(files: frozenset[str]) -> set[str]:
    """Finds the folders that hold a `tests/` folder of `test_*.py` files.

    Args:
        files: The project's files.

    Returns:
        Root-relative POSIX folders (`.` for the root).
    """
    found: set[str] = set()
    for rel in files:
        path = PurePosixPath(rel)
        if path.parent.name == "tests" and TEST_FILE_RE.match(path.name):
            found.add(str(path.parent.parent))
    return found


def has_test_folder(files: frozenset[str], folder: str) -> bool:
    """Tells whether an app folder holds `tests/test_*.py` (CLI-STACK-AC02).

    Args:
        files: The project's files.
        folder: The app folder, root-relative POSIX (`.` for the root).

    Returns:
        True when `<folder>/tests/` holds at least one `test_*.py` file.
    """
    prefix = "tests/" if folder == "." else f"{folder}/tests/"
    return any(
        rel.startswith(prefix)
        and "/" not in rel[len(prefix) :]
        and TEST_FILE_RE.match(rel[len(prefix) :])
        for rel in files
    )


def stdlib_packages(files: frozenset[str]) -> set[str]:
    """Finds stdlib Python package folders (CLI-INIT-AC01).

    Args:
        files: The project's files.

    Returns:
        Folders that hold a package folder with `__init__.py` (other than
        `tests/`) and a `tests/` folder of `test_*.py` files.
    """
    tests = test_folders(files)
    found: set[str] = set()
    for rel in files:
        path = PurePosixPath(rel)
        if path.name != "__init__.py" or path.parent.name in ("tests", ""):
            continue
        folder = str(path.parent.parent)
        if folder in tests:
            found.add(folder)
    return found


def is_stdlib_package(files: frozenset[str], folder: str) -> bool:
    """Tells whether a folder is a stdlib Python package app (CLI-INIT-AC01).

    Args:
        files: The project's files.
        folder: The folder, root-relative POSIX (`.` for the root).

    Returns:
        True when it holds a package with `__init__.py` and `tests/test_*.py`.
    """
    return bool(package_inits(files, folder)) and has_test_folder(files, folder)


def package_inits(files: frozenset[str], folder: str) -> list[str]:
    """Lists the `__init__.py` files that make a folder a stdlib package (CLI-INIT-AC01).

    Args:
        files: The project's files.
        folder: The folder, root-relative POSIX (`.` for the root).

    Returns:
        The root-relative paths of `<folder>/<package>/__init__.py`, outside
        `tests/`.
    """
    prefix = "" if folder == "." else f"{folder}/"
    return [
        rel
        for rel in files
        if rel.startswith(prefix)
        and rel.endswith("/__init__.py")
        and rel[len(prefix) :].count("/") == 1
        and not rel[len(prefix) :].startswith("tests/")
    ]


def slug(name: str) -> str:
    """Turns a package.json `name` into an app name (CLI-INIT-AC01).

    Args:
        name: The `name` value.

    Returns:
        The name without an `@scope/`, lowercase, with each run of other
        characters than letters and digits turned into `-`; empty when
        nothing is left.
    """
    return SLUG_RE.sub("-", SCOPE_RE.sub("", name.strip()).lower()).strip("-")


def package_name(root: Path, folder: str, files: frozenset[str]) -> str | None:
    """Reads the slug of a folder's package.json `name` (CLI-INIT-AC01).

    Args:
        root: The project root.
        folder: The folder, root-relative POSIX (`.` for the root).
        files: The project's files.

    Returns:
        The slug, or None without a readable, non-empty `name`.
    """
    rel = "package.json" if folder == "." else f"{folder}/package.json"
    if rel not in files:
        return None
    try:
        data = json.loads(read_text(root / rel))
    except (ReadError, ValueError, RecursionError):
        return None
    name = data.get("name") if isinstance(data, dict) else None
    return (slug(name) or None) if isinstance(name, str) else None


def find_apps(root: Path, files: frozenset[str]) -> list[AppRef]:
    """Finds the app folders of a project.

    Args:
        root: The project root.
        files: The project's files (from `list_files`).

    Returns:
        The apps, sorted by path with the root first. An app is named after
        its folder (the root after the project folder), or in a sub-folder
        after its package.json `name` (as a slug); when names clash, every
        clashing app is named after its path with `/` turned into `-`.
    """
    submodules = submodule_paths(root, files)
    folders: set[str] = set()
    python_apps: set[str] = set()
    for rel in files:
        path = PurePosixPath(rel)
        if not is_marker(path.name):
            continue
        folder = str(path.parent)
        depth = 0 if folder == "." else len(path.parent.parts)
        if depth <= MAX_DEPTH and not is_skipped(root, folder, submodules):
            folders.add(folder)
            if is_python_marker(path.name):
                python_apps.add(folder)
    for folder in stdlib_packages(files):
        depth = 0 if folder == "." else len(PurePosixPath(folder).parts)
        held = folder not in folders and any(
            app == "." or PurePosixPath(folder).is_relative_to(app) for app in python_apps
        )  # CLI-INIT-AC08: a package folder inside a Python app is part of that app
        if depth <= MAX_DEPTH and not held and not is_skipped(root, folder, submodules):
            folders.add(folder)
    ordered = sorted(folders, key=lambda f: (f != ".", f))
    names = {
        # CLI-INIT-AC01: the root app takes the project folder's name, never a
        # root package.json `name` (often a template default such as `my-app`).
        f: root.name if f == "." else (package_name(root, f, files) or PurePosixPath(f).name)
        for f in ordered
    }
    counts: dict[str, int] = {}
    for name in names.values():
        counts[name] = counts.get(name, 0) + 1
    return [
        AppRef(name=f.replace("/", "-") if counts[names[f]] > 1 else names[f], path=f)
        for f in ordered
    ]
