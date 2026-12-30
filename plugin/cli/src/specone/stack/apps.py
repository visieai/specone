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
    "."









    name: str
    path: str
    configured: tuple[tuple[str, str], ...] = ()


def is_python_marker(name: str) -> bool:
    "."







    return name in PYTHON_MARKERS or REQUIREMENTS_RE.match(name) is not None


def is_marker(name: str) -> bool:
    "."







    return is_python_marker(name) or name in NODE_MARKERS or name in GO_MARKERS


def submodule_paths(root: Path, files: frozenset[str]) -> set[str]:
    "."









    if ".gitmodules" not in files:
        return set()
    try:
        text = read_text(root / ".gitmodules")
    except ReadError:
        return set()
    found = re.findall(r"^\s*path\s*=\s*(.+?)\s*$", text, flags=re.MULTILINE)
    return {str(PurePosixPath(p.strip("/"))) for p in found}


def is_skipped(root: Path, folder: str, submodules: set[str]) -> bool:
    "."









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
    "."







    found: set[str] = set()
    for rel in files:
        path = PurePosixPath(rel)
        if path.parent.name == "tests" and TEST_FILE_RE.match(path.name):
            found.add(str(path.parent.parent))
    return found


def has_test_folder(files: frozenset[str], folder: str) -> bool:
    "."








    prefix = "tests/" if folder == "." else f"{folder}/tests/"
    return any(
        rel.startswith(prefix)
        and "/" not in rel[len(prefix) :]
        and TEST_FILE_RE.match(rel[len(prefix) :])
        for rel in files
    )


def stdlib_packages(files: frozenset[str]) -> set[str]:
    "."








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
    "."








    return bool(package_inits(files, folder)) and has_test_folder(files, folder)


def package_inits(files: frozenset[str], folder: str) -> list[str]:
    "."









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
    "."









    return SLUG_RE.sub("-", SCOPE_RE.sub("", name.strip()).lower()).strip("-")


def package_name(root: Path, folder: str, files: frozenset[str]) -> str | None:
    "."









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
    "."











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
        )
        if depth <= MAX_DEPTH and not held and not is_skipped(root, folder, submodules):
            folders.add(folder)
    ordered = sorted(folders, key=lambda f: (f != ".", f))
    names = {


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
