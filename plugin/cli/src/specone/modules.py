"""Module detection for app-based knowledge (spec: CLI-INIT-AC06, D0036).

In `apps` knowledge mode, `specone init` finds the modules of each app from its
real folders, following the framework's standard layout, and records each
module with the file that proves it. Detection works on the file list from
the shared walker only; it never opens a file.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from specone.stack.model import AppStack

MAX_MODULES = 50
SKIPPED_FOLDERS = frozenset(
    {"tests", "test", "migrations", "alembic", "scripts", "venv", "node_modules", "__pycache__"}
)
PYTHON_MAIN_FILES = ("main.py", "app.py")
NODE_ROUTE_ROOTS = (("app",), ("src", "app"), ("pages",), ("src", "pages"))
NODE_PROOF_STEMS = ("page", "layout", "route", "index")
GO_SKIPPED_FOLDERS = frozenset({"vendor", "testdata"})
_UNSAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

Parts = tuple[str, ...]


@dataclass(frozen=True)
class Module:
    """One module of an app (CLI-INIT-AC06).

    Attributes:
        app: The app name.
        name: The module name, safe as a file name and unique in the app.
        path: The module folder, root-relative POSIX.
        source: The file that proves the module, root-relative POSIX.
    """

    app: str
    name: str
    path: str
    source: str

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form used in `specone.init/1`."""
        return {"app": self.app, "name": self.name, "path": self.path, "source": self.source}


@dataclass(frozen=True)
class ModuleScan:
    """The modules of every app, with warnings.

    Attributes:
        modules: Modules grouped by app (in app order), each group sorted by path.
        warnings: `no_modules` and `modules_capped` warnings in their JSON form.
    """

    modules: tuple[Module, ...]
    warnings: tuple[dict[str, Any], ...]


def _is_skipped(name: str) -> bool:
    """Tells whether a folder is never a module or inside one."""
    return name.startswith((".", "_")) or name in SKIPPED_FOLDERS


def app_files(app: AppStack, apps: Sequence[AppStack], files: Iterable[str]) -> set[Parts]:
    """Lists an app's files as path parts relative to the app folder.

    Args:
        app: The app.
        apps: Every app (files of an app nested inside this one are left out).
        files: The project's files, root-relative POSIX.

    Returns:
        The parts of every file below the app folder whose folders are not
        skipped (hidden, `_`, tests, migrations, scripts, vendored).
    """
    base: Parts = () if app.path == "." else tuple(app.path.split("/"))
    nested = [
        tuple(other.path.split("/"))
        for other in apps
        if other.path != app.path and other.path != "."
    ]
    nested = [p for p in nested if p[: len(base)] == base and len(p) > len(base)]
    found: set[Parts] = set()
    for rel in files:
        parts = tuple(rel.split("/"))
        if parts[: len(base)] != base or any(parts[: len(p)] == p for p in nested):
            continue
        local = parts[len(base) :]
        if local and not any(_is_skipped(name) for name in local[:-1]):
            found.add(local)
    return found


def _folders(files: set[Parts], parent: Parts) -> list[Parts]:
    """Returns the direct child folders of `parent` that hold files, sorted."""
    depth = len(parent)
    children = {f[: depth + 1] for f in files if len(f) > depth + 1 and f[:depth] == parent}
    return sorted(children)


def _first_file(files: set[Parts], folder: Parts, stems: Sequence[str] = ()) -> Parts:
    """Returns the shallowest file below a folder, preferring the given stems."""
    below = [f for f in files if f[: len(folder)] == folder and len(f) > len(folder)]
    preferred = [f for f in below if f[-1].split(".")[0] in stems]
    return min(preferred or below, key=lambda f: (len(f), f))


def django_modules(files: set[Parts]) -> list[tuple[Parts, Parts]]:
    """Finds Django apps: every folder with `apps.py`.

    Args:
        files: The app's files as parts relative to the app folder.

    Returns:
        (module folder, proof file) pairs.
    """
    return [(f[:-1], f) for f in files if len(f) > 1 and f[-1] == "apps.py"]


def _packages_below(files: set[Parts], folder: Parts) -> list[tuple[Parts, Parts]]:
    """Lists the packages directly inside a folder, with their proof files.

    A package is a folder with `__init__.py`, or a folder that holds `.py`
    files without one (a PEP 420 namespace package).

    Args:
        files: The app's files as parts relative to the app folder.
        folder: The folder whose child packages are wanted (`()` is the app root).

    Returns:
        (package folder, proof file) pairs; the proof is `__init__.py` when
        present, else the shallowest `.py` file below the folder.
    """
    depth = len(folder)
    below: dict[Parts, list[Parts]] = {}
    for f in files:
        if (
            len(f) >= depth + 2
            and f[:depth] == folder
            and f[-1].endswith(".py")
            and not _is_skipped(f[depth])
        ):
            below.setdefault(f[: depth + 1], []).append(f)
    found: list[tuple[Parts, Parts]] = []
    for package, py_files in below.items():
        init = (*package, "__init__.py")
        found.append((package, init if init in files else min(py_files, key=lambda f: (len(f), f))))
    return found


def _main_package(files: set[Parts]) -> Parts | None:
    """Finds the app's main package, at the app root or under `src/`.

    The main package holds `main.py` or `app.py` (the first by path when
    several do), else it is the only top-level regular package (one with
    `__init__.py`) at the root, or else under `src/` (PyPA src layout).

    Args:
        files: The app's files as parts relative to the app folder.

    Returns:
        The main package folder, or None.
    """
    with_main: list[Parts] = []
    for base in ((), ("src",)):
        depth = len(base)
        with_main += sorted(
            {
                f[: depth + 1]
                for f in files
                if len(f) == depth + 2
                and f[:depth] == base
                and f[-1] in PYTHON_MAIN_FILES
                and not _is_skipped(f[depth])
                and f[: depth + 1] != ("src",)
            }
        )
    if with_main:
        return with_main[0]
    if any(len(f) == 1 and f[0] in PYTHON_MAIN_FILES for f in files):
        return None  # a flat app: its modules are the top-level packages
    for base in ((), ("src",)):
        depth = len(base)
        packages = sorted(
            {
                f[: depth + 1]
                for f in files
                if len(f) == depth + 2 and f[:depth] == base and f[-1] == "__init__.py"
            }
        )
        if len(packages) == 1:
            return packages[0]
        if packages:
            return None
    return None


def python_modules(files: set[Parts]) -> list[tuple[Parts, Parts]]:
    """Finds the modules of a Python app (CLI-INIT-AC06, D0036).

    The modules are the packages inside the main package (`_main_package`,
    at the app root or under `src/`). A flat app with `main.py` or `app.py`
    at its root and no main package uses the top-level packages next to it.

    Args:
        files: The app's files as parts relative to the app folder.

    Returns:
        (module folder, proof file) pairs. Empty without a main package or
        a flat entry point.
    """
    main = _main_package(files)
    if main is not None:
        return _packages_below(files, main)
    if any(len(f) == 1 and f[0] in PYTHON_MAIN_FILES for f in files):
        return [m for m in _packages_below(files, ()) if m[0] != ("src",)]
    return []


def node_modules(files: set[Parts]) -> list[tuple[Parts, Parts]]:
    """Finds Node modules: route folders, else `src/features/`, else `src/`.

    Route folders are looked for under `app/`, `src/app/`, `pages/` and
    `src/pages/`, in that order.

    Args:
        files: The app's files as parts relative to the app folder.

    Returns:
        (module folder, proof file) pairs; route folders prefer a `page`,
        `layout` or `route` file as proof.
    """
    for root in NODE_ROUTE_ROOTS:
        folders = [f for f in _folders(files, root) if not _is_skipped(f[-1])]
        if any(f[: len(root)] == root for f in files):
            return [(f, _first_file(files, f, NODE_PROOF_STEMS)) for f in folders]
    for root in (("src", "features"), ("src",)):
        folders = [f for f in _folders(files, root) if not _is_skipped(f[-1])]
        if folders:
            return [(f, _first_file(files, f)) for f in folders]
    return []


def go_modules(files: set[Parts]) -> list[tuple[Parts, Parts]]:
    """Finds Go modules: every package folder below the app root (GO-STACK-AC01).

    A package folder holds `.go` files directly; folders under `vendor/` or
    `testdata/` are left out.

    Args:
        files: The app's files as parts relative to the app folder.

    Returns:
        (module folder, proof file) pairs; a non-test `.go` file is preferred
        as proof.
    """
    packages: dict[Parts, list[Parts]] = {}
    for f in files:
        if len(f) > 1 and f[-1].endswith(".go") and not GO_SKIPPED_FOLDERS & set(f[:-1]):
            packages.setdefault(f[:-1], []).append(f)
    return [
        (folder, min(sources, key=lambda f: (f[-1].endswith("_test.go"), f)))
        for folder, sources in packages.items()
    ]


def _layout(app: AppStack) -> str:
    """Names the layout rule for an app: `django`, `python`, `node` or `go`."""
    if any(f.name == "django" for f in app.frameworks):
        return "django"
    return app.language


def _join(app: AppStack, parts: Parts) -> str:
    """Turns parts relative to the app folder into a root-relative path."""
    rel = "/".join(parts)
    return rel if app.path == "." else f"{app.path}/{rel}"


def _base_name(part: str) -> str:
    """Makes a folder name file-safe; route group parentheses are dropped."""
    base = _UNSAFE_NAME_RE.sub("-", part.replace("(", "").replace(")", ""))
    return base.strip("-.") or "module"


def _names(
    folders: Sequence[Parts], existing: Mapping[Parts, str] | None = None
) -> dict[Parts, str]:
    """Gives each folder a unique, file-safe module name that stays stable.

    A folder that already has a module file (matched by that file's `paths`)
    keeps its name. Plain folders are named next, shallowest first, by their
    folder name. A route group `(x)` whose name is taken becomes `x-group`;
    another plain folder whose name is taken is named after its path
    (`apps/blog` becomes `apps-blog`). A number is added only when even
    that is taken.

    Args:
        folders: The module folders, relative to the app folder.
        existing: Module folders that already have a module file, mapped to
            that file's name.

    Returns:
        Folder to module name.
    """
    known = dict(existing or {})
    names: dict[Parts, str] = {f: known[f] for f in folders if f in known}
    taken = set(known.values())
    rest = [f for f in folders if f not in names]
    for folder in sorted(rest, key=lambda f: ("(" in f[-1], len(f), f)):
        base = _base_name(folder[-1])
        if base in taken:
            if "(" in folder[-1]:
                base = f"{base}-group"
            else:
                base = "-".join(_base_name(part) for part in folder)
        name, number = base, 1
        while name in taken:
            number += 1
            name = f"{base}-{number}"
        taken.add(name)
        names[folder] = name
    return names


def scan_modules(
    apps: Sequence[AppStack],
    files: Iterable[str],
    existing: Mapping[str, Mapping[str, str]] | None = None,
) -> ModuleScan:
    """Finds the modules of every app (CLI-INIT-AC06).

    Args:
        apps: The detected apps.
        files: The project's files, root-relative POSIX (from the walker).
        existing: Per app, the root-relative folder of each existing module
            file (from its `paths`) mapped to that file's name, so a re-run
            keeps every name (stable names).

    Returns:
        The modules (at most `MAX_MODULES` per app, first by path) and the
        warnings `no_modules` and `modules_capped`.
    """
    listed = list(files)
    modules: list[Module] = []
    warnings: list[dict[str, Any]] = []
    finders = {
        "django": django_modules,
        "python": python_modules,
        "node": node_modules,
        "go": go_modules,
    }
    for app in apps:
        layout = _layout(app)
        found = sorted(finders[layout](app_files(app, apps, listed)))
        if not found:
            message = f"no modules found in {app.name} by the {layout} layout"
            warnings.append(
                {"code": "no_modules", "app": app.name, "files": [], "message": message}
            )
            continue
        if len(found) > MAX_MODULES:
            message = f"{app.name} has {len(found)} modules; kept the first {MAX_MODULES} by path"
            warnings.append(
                {"code": "modules_capped", "app": app.name, "files": [], "message": message}
            )
            found = found[:MAX_MODULES]
        known = (existing or {}).get(app.name, {})
        folders = [folder for folder, _proof in found]
        names = _names(
            folders, {f: known[_join(app, f)] for f in folders if _join(app, f) in known}
        )
        modules += [
            Module(app.name, names[folder], _join(app, folder), _join(app, proof))
            for folder, proof in found
        ]
    return ModuleScan(tuple(modules), tuple(warnings))


def render_module(module: Module, date: str) -> str:
    """Renders a module knowledge stub: front matter and empty headings.

    Args:
        module: The module.
        date: Today's date, `YYYY-MM-DD`.

    Returns:
        The Markdown text; nothing in it is invented.
    """
    return (
        "---\n"
        f"paths: [{module.path}/**]\n"
        f"source: {module.source}\n"
        "---\n\n"
        f"# Module {module.name} ({module.app})\n\n"
        f"<!-- source: {module.source}, updated: {date} -->\n\n"
        "## Purpose\n\n"
        "## Key files\n\n"
        "## Rules\n\n"
        "## Lessons\n"
    )
