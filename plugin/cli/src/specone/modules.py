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
    "."








    app: str
    name: str
    path: str
    source: str

    def to_dict(self) -> dict[str, Any]:
        "."
        return {"app": self.app, "name": self.name, "path": self.path, "source": self.source}


@dataclass(frozen=True)
class ModuleScan:
    "."






    modules: tuple[Module, ...]
    warnings: tuple[dict[str, Any], ...]


def _is_skipped(name: str) -> bool:
    "."
    return name.startswith((".", "_")) or name in SKIPPED_FOLDERS


def app_files(app: AppStack, apps: Sequence[AppStack], files: Iterable[str]) -> set[Parts]:
    "."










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
    "."
    depth = len(parent)
    children = {f[: depth + 1] for f in files if len(f) > depth + 1 and f[:depth] == parent}
    return sorted(children)


def _first_file(files: set[Parts], folder: Parts, stems: Sequence[str] = ()) -> Parts:
    "."
    below = [f for f in files if f[: len(folder)] == folder and len(f) > len(folder)]
    preferred = [f for f in below if f[-1].split(".")[0] in stems]
    return min(preferred or below, key=lambda f: (len(f), f))


def django_modules(files: set[Parts]) -> list[tuple[Parts, Parts]]:
    "."







    return [(f[:-1], f) for f in files if len(f) > 1 and f[-1] == "apps.py"]


def _packages_below(files: set[Parts], folder: Parts) -> list[tuple[Parts, Parts]]:
    "."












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
    "."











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
        return None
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
    "."












    main = _main_package(files)
    if main is not None:
        return _packages_below(files, main)
    if any(len(f) == 1 and f[0] in PYTHON_MAIN_FILES for f in files):
        return [m for m in _packages_below(files, ()) if m[0] != ("src",)]
    return []


def node_modules(files: set[Parts]) -> list[tuple[Parts, Parts]]:
    "."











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
    "."











    packages: dict[Parts, list[Parts]] = {}
    for f in files:
        if len(f) > 1 and f[-1].endswith(".go") and not GO_SKIPPED_FOLDERS & set(f[:-1]):
            packages.setdefault(f[:-1], []).append(f)
    return [
        (folder, min(sources, key=lambda f: (f[-1].endswith("_test.go"), f)))
        for folder, sources in packages.items()
    ]


def _layout(app: AppStack) -> str:
    "."
    if any(f.name == "django" for f in app.frameworks):
        return "django"
    return app.language


def _join(app: AppStack, parts: Parts) -> str:
    "."
    rel = "/".join(parts)
    return rel if app.path == "." else f"{app.path}/{rel}"


def _base_name(part: str) -> str:
    "."
    base = _UNSAFE_NAME_RE.sub("-", part.replace("(", "").replace(")", ""))
    return base.strip("-.") or "module"


def _names(
    folders: Sequence[Parts], existing: Mapping[Parts, str] | None = None
) -> dict[Parts, str]:
    "."
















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
    "."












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
    "."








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
