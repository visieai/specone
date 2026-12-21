"""Detect every app's stack and merge the ecosystems (spec: CLI-STACK-AC01, AC03, AC06)."""

from __future__ import annotations

import contextlib
import json
import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from specone.command import SpeconeError, UsageError
from specone.stack.apps import AppRef, find_apps
from specone.stack.files import ReadError, list_files, pep503, read_text, root_rel
from specone.stack.go import detect_go
from specone.stack.model import (
    AppStack,
    Commands,
    Dependency,
    Detection,
    Ecosystem,
    EcosystemResult,
    Framework,
    Kind,
    RuntimeValue,
    StackWarning,
)
from specone.stack.node import detect_node, find_server
from specone.stack.python import detect_python

FRONTEND = ("next", "react", "vue", "nuxt", "svelte", "@angular/core", "astro", "vite")
BACKEND = ("fastapi", "django", "flask", "starlette", "express", "fastify", "@nestjs/core")
DOCS = ("mkdocs", "sphinx", "@docusaurus/core")
KIND_RULES: tuple[tuple[Kind, tuple[str, ...]], ...] = (
    ("frontend-web", FRONTEND),
    ("backend-api", BACKEND),
    ("docs", DOCS),
)


# Dependency groups that are not runtime dependencies (owner plan D2): a
# framework found only there does not decide the kind. Matched per word of
# the group name, so `test`, `tests`, `dev-test` and `extra:docs` all match.
DEV_WORDS = frozenset(
    {
        "dev",
        "develop",
        "development",
        "test",
        "tests",
        "testing",
        "peer",
        "lint",
        "typing",
        "docs",
        "doc",
    }
)
_WORD_RE = re.compile(r"[a-z0-9]+")


def is_runtime(dep: Dependency, private: bool = False) -> bool:
    """Tells whether a dependency counts for the app kind (CLI-STACK-AC06).

    Args:
        dep: The dependency.
        private: Whether the app is a `"private": true` Node package (an app,
            never published, so its `dev` dependencies count too).

    Returns:
        False for a dev, test, peer, lint, typing or docs group.
    """
    words = set(_WORD_RE.findall(dep.group.lower()))
    if private and dep.ecosystem == "node" and dep.group == "dev":
        return True
    return not words & DEV_WORDS


def app_kind(
    deps: Sequence[Dependency], package: PackageInfo | None = None
) -> tuple[Kind, tuple[Framework, ...]]:
    """Finds an app's kind and frameworks (CLI-STACK-AC06).

    Args:
        deps: The app's direct dependencies.
        package: What the app's own manifests say about it, or None.

    Returns:
        The first of `frontend-web`, `backend-api` and `docs` with a match
        (else `other`), and every matched runtime dependency in dependency
        order. A library (it publishes a framework, or has a Python
        `Framework ::` classifier) is `other`.
    """
    package = package or PackageInfo()
    known = set(FRONTEND + BACKEND + DOCS)
    frameworks: list[Framework] = []
    seen: set[str] = set()
    for dep in deps:
        if not is_runtime(dep, package.private):
            continue
        if dep.name in known and dep.name not in seen:
            seen.add(dep.name)
            frameworks.append(Framework(dep.name, dep.resolved, dep.source, dep.line))
    if package.library or package.names & known:
        return "other", tuple(frameworks)
    for kind, names in KIND_RULES:
        if seen.intersection(names):
            return kind, tuple(frameworks)
    return "other", tuple(frameworks)


@dataclass(frozen=True)
class PackageInfo:
    """What an app's own manifests say about it (CLI-STACK-AC06, owner plan D2).

    Attributes:
        names: The names it publishes: package.json `name` as written, and
            the PEP 503 name of pyproject `[project]` or `[tool.poetry]`.
        private: package.json has `"private": true`.
        library: pyproject has a `Framework :: ...` classifier.
    """

    names: frozenset[str] = frozenset()
    private: bool = False
    library: bool = False


def _manifest(root: Path, ref: AppRef, files: frozenset[str], name: str) -> str | None:
    """Reads one manifest of an app folder, or None when missing or unreadable."""
    rel = name if ref.path == "." else f"{ref.path}/{name}"
    if rel not in files:
        return None
    try:
        return read_text(root / rel)
    except ReadError:
        return None


def package_info(root: Path, ref: AppRef, files: frozenset[str]) -> PackageInfo:
    """Reads an app's package name, `private` flag and classifiers.

    Broken manifests give empty values; their warnings come from the
    ecosystem detectors.

    Args:
        root: The project root.
        ref: The app.
        files: The project's files.

    Returns:
        The package facts.
    """
    names: set[str] = set()
    private = library = False
    text = _manifest(root, ref, files, "package.json")
    with contextlib.suppress(ValueError, RecursionError):
        data = json.loads(text) if text is not None else None
        if isinstance(data, dict):
            if isinstance(data.get("name"), str):
                names.add(data["name"].strip())
            private = data.get("private") is True
    text = _manifest(root, ref, files, "pyproject.toml")
    with contextlib.suppress(ValueError, RecursionError):
        data = tomllib.loads(text) if text is not None else None
        if isinstance(data, dict):
            tool = data.get("tool")
            poetry = tool.get("poetry") if isinstance(tool, dict) else None
            for table in (data.get("project"), poetry):
                if not isinstance(table, dict):
                    continue
                if isinstance(table.get("name"), str):
                    names.add(pep503(table["name"]))
                classifiers = table.get("classifiers")
                if isinstance(classifiers, list) and any(
                    isinstance(c, str) and c.startswith("Framework ::") for c in classifiers
                ):
                    library = True
    return PackageInfo(frozenset(names), private, library)


# The version file to suggest per ecosystem (CLI-STACK-AC01, AC03: the first source).
RUNTIME_FILES = {"python": ".python-version", "node": ".nvmrc", "go": "go.mod"}


def major_minor(value: str) -> tuple[str, ...]:
    """Returns the first two parts of an exact version."""
    return tuple(value.split(".")[:2])


def conflict_warnings(app: AppRef, result: EcosystemResult) -> list[StackWarning]:
    """Compares the exact runtime versions of one ecosystem (CLI-STACK-AC01).

    Args:
        app: The app.
        result: The ecosystem's detection result.

    Returns:
        One `runtime_conflict` per exact value whose major.minor differs from
        the first exact candidate's.
    """
    exact = [c for c in result.candidates if c.exact]
    if not exact:
        return []
    first = exact[0]
    others = exact[1:] + [c for c in result.docker_extra if c.exact]
    warnings: list[StackWarning] = []
    for other in others:
        if major_minor(other.value) == major_minor(first.value):
            continue
        files = tuple(dict.fromkeys(root_rel(app.path, c.source) for c in (first, other)))
        message = (
            f"{result.ecosystem} {first.value} in {first.source}:{first.line} disagrees with "
            f"{other.value} in {other.source}:{other.line}"
        )
        warnings.append(StackWarning("runtime_conflict", app.name, files, message))
    return warnings


# FRONTEND-READY-AC01: test runners for a frontend app, as packages and as
# commands in its `test` script.
UI_RUNNERS = frozenset(
    {
        "vitest",
        "jest",
        "@playwright/test",
        "cypress",
        "mocha",
        "karma",
        "jasmine",
        "@web/test-runner",
        "ava",
    }
)
UI_RUNNER_COMMANDS = re.compile(
    r"\b(vitest|jest|playwright test|cypress run|mocha|node --test|ng test|karma)\b"
)


def _package(root: Path, rel: str, files: frozenset[str]) -> dict[str, Any]:
    """Reads one `package.json` as a dict, or {} when missing or broken."""
    if rel not in files:
        return {}
    try:
        data = json.loads(read_text(root / rel))
    except (ReadError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _runner_names(data: dict[str, Any]) -> set[str]:
    """The names in a package.json's dependencies and devDependencies."""
    names: set[str] = set()
    for group in ("dependencies", "devDependencies"):
        value = data.get(group)
        if isinstance(value, dict):
            names.update(str(k) for k in value)
    return names


def ui_runner_missing(
    root: Path, ref: AppRef, files: frozenset[str], dependencies: Sequence[Dependency]
) -> str | None:
    """Returns the app's `package.json` path when it has no UI test runner (AC01).

    A runner package in the dependencies or devDependencies of the app or the
    workspace root, or a runner command in the app's `test` script, counts.
    """
    rel = "package.json" if ref.path == "." else f"{ref.path}/package.json"
    if any(
        d.ecosystem == "node" and d.group in ("main", "dev") and d.name in UI_RUNNERS
        for d in dependencies
    ):
        return None
    app = _package(root, rel, files)
    if _runner_names(app) & UI_RUNNERS:
        return None
    scripts = app.get("scripts")
    test = scripts.get("test") if isinstance(scripts, dict) else None
    if isinstance(test, str) and UI_RUNNER_COMMANDS.search(test):
        return None
    if ref.path != "." and _runner_names(_package(root, "package.json", files)) & UI_RUNNERS:
        return None
    return rel


def detect_app(root: Path, ref: AppRef, files: frozenset[str]) -> AppStack:
    """Detects one app's stack, merging Python, Node and Go.

    Args:
        root: The project root.
        ref: The app.
        files: The project's files.

    Returns:
        The app's stack with its warnings in the order manifest_invalid,
        lock_missing, runtime_missing, runtime_conflict, no_test_command,
        ui_test_runner_missing.
    """
    detected = (
        detect_python(root, ref, files),
        detect_node(root, ref, files),
        detect_go(root, ref, files),
    )
    results = [r for r in detected if r.present]
    go = next((r for r in results if r.ecosystem == "go"), None)
    languages: tuple[Ecosystem, ...] = tuple(r.ecosystem for r in results)
    dependencies = tuple(d for r in results for d in r.dependencies)
    kind, frameworks = app_kind(dependencies, package_info(root, ref, files))
    if kind in ("docs", "other") and "node" in languages:
        # A plain Node server is a backend too (CLI-STACK-AC06).
        server = find_server(root, ref, files)
        if server is not None:
            kind, frameworks = "backend-api", (*frameworks, server)
    configured = dict(ref.configured)
    commands = Commands(
        test=configured.get("test")
        or next((r.commands.test for r in results if r.commands.test), None),
        lint=configured.get("lint")
        or next((r.commands.lint for r in results if r.commands.lint), None),
        typecheck=configured.get("typecheck")
        or next((r.commands.typecheck for r in results if r.commands.typecheck), None),
    )
    invalid = list(dict.fromkeys(w for r in results for w in r.warnings))
    missing = [
        StackWarning(
            "runtime_missing",
            ref.name,
            (),
            f"no {r.ecosystem} version found for {ref.name}; "
            f"pin it in {RUNTIME_FILES[r.ecosystem]}",
        )
        for r in results
        if not r.candidates
    ]
    conflicts = [w for r in results for w in conflict_warnings(ref, r)]
    no_test = []
    if commands.test is None:
        no_test.append(
            StackWarning("no_test_command", ref.name, (), f"no test command found for {ref.name}")
        )
    ui_missing = []
    if kind == "frontend-web" and "node" in languages:
        found = ui_runner_missing(root, ref, files, dependencies)
        if found:
            framework = frameworks[0].name if frameworks else "frontend"
            ui_missing.append(
                StackWarning(
                    "ui_test_runner_missing",
                    ref.name,
                    (found,),
                    f"no UI test runner for {ref.name} ({framework}); suggested: Vitest with "
                    "Testing Library for components, Playwright for end-to-end",
                )
            )
    runtimes: tuple[RuntimeValue, ...] = tuple(r.candidates[0] for r in results if r.candidates)
    return AppStack(
        name=ref.name,
        path=ref.path,
        languages=languages,
        kind=kind,
        frameworks=frameworks,
        runtimes=runtimes,
        candidates=tuple(c for r in results for c in r.candidates),
        package_manager=next((r.package_manager for r in results if r.package_manager), None),
        dependencies=dependencies,
        commands=commands,
        warnings=tuple(invalid + missing + conflicts + no_test + ui_missing),
        interpreter=next((r.interpreter for r in results if r.ecosystem == "python"), None),
        module=go.module if go else None,
        toolchain=go.toolchain if go else None,
        test_files=go.test_files if go else (),
    )


def detect(
    root: Path,
    refs: Sequence[AppRef] | None = None,
    only: str | None = None,
    files: frozenset[str] | None = None,
) -> Detection:
    """Detects the stack of every app (or of one app).

    Args:
        root: The project root.
        refs: The apps to detect; None finds them with `find_apps`.
        only: Keep only the app with this name.
        files: The project's files; None lists them with `list_files`.

    Returns:
        The apps and their warnings; `no_apps` when there is no app.

    Raises:
        UsageError: When `only` names no app (exit 2).
    """
    files = list_files(root) if files is None else files
    apps = list(refs) if refs is not None else find_apps(root, files)
    if only is not None:
        known = [a.name for a in apps]
        apps = [a for a in apps if a.name == only]
        if not apps:
            names = ", ".join(known) or "none"
            raise UsageError(f"unknown app: {only}; known apps: {names}")
    stacks = tuple(detect_app(root, ref, files) for ref in apps)
    warnings: list[StackWarning] = []
    if not stacks:
        warnings.append(StackWarning("no_apps", None, (), "no Python, Node or Go app found"))
    warnings += [w for app in stacks for w in app.warnings]
    return Detection(stacks, tuple(warnings))


COMMAND_KEYS = ("test", "lint", "typecheck")


def apps_from_config(config: dict[str, Any]) -> list[AppRef] | None:
    """Reads the `[[apps]]` entries of `.specone/config.toml`.

    Args:
        config: The loaded config.

    Returns:
        The apps, or None when the config lists none.

    Raises:
        SpeconeError: When an entry has no string `name` or `path`, or its path
            leaves the project (exit 1).
    """
    entries = config.get("apps")
    if not entries:
        return None
    if not isinstance(entries, list):
        raise SpeconeError("config: apps must be an array of tables ([[apps]])")
    refs: list[AppRef] = []
    for index, entry in enumerate(entries, start=1):
        name = entry.get("name") if isinstance(entry, dict) else None
        path = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name or not isinstance(path, str):
            raise SpeconeError(f"config: [[apps]] entry {index} needs a string name and path")
        posix = _app_path(path)
        # A `\`, `:` or drive letter leave the project on Windows (FIX-DEPS-INIT-AC05).
        bad_path = posix.is_absolute() or ".." in posix.parts or "\\" in path
        bad_path = bad_path or bool(re.match(r"\s*[A-Za-z]:", path))
        bad_name = any(c in name for c in "/\\:") or name in (".", "..")
        if bad_path or bad_name:
            raise SpeconeError(f"config: [[apps]] entry {index} has an invalid name or path")
        configured = tuple(
            (key, entry[key].strip())
            for key in COMMAND_KEYS
            if isinstance(entry.get(key), str) and entry[key].strip()
        )
        refs.append(AppRef(name=name, path=str(posix), configured=configured))
    return refs


def _app_path(value: str) -> PurePosixPath:
    """Turns a configured folder into the path form of `[[apps]]` (spec: STACK-DRIFT-AC07).

    Args:
        value: The folder as written in the config.

    Returns:
        The trimmed POSIX path, `.` when empty.
    """
    return PurePosixPath(value.strip() or ".")


def ignored_apps(config: dict[str, Any]) -> tuple[frozenset[str], bool]:
    """Reads the top-level `ignore_apps` list of `.specone/config.toml` (spec: STACK-DRIFT-AC07).

    Args:
        config: The loaded config.

    Returns:
        The ignored folders in the path form of `apps_from_config`, and True
        when the key is set but is not a list of strings (then it is ignored).
    """
    value = config.get("ignore_apps")
    if value is None:
        return frozenset(), False
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        return frozenset(), True
    return frozenset(str(_app_path(v)) for v in value), False


def new_apps(root: Path, config: dict[str, Any], files: frozenset[str]) -> list[AppRef] | None:
    """Finds the app folders no `[[apps]]` or `ignore_apps` entry covers (spec: STACK-DRIFT-AC01).

    Args:
        root: The project root.
        config: The loaded config.
        files: The project's files (from `list_files`).

    Returns:
        The `find_apps` apps not covered, in path order, or None when the
        config lists no app.

    Raises:
        SpeconeError: When an `[[apps]]` entry is invalid (from `apps_from_config`).
    """
    refs = apps_from_config(config)
    if refs is None:
        return None
    covered = {ref.path for ref in refs} | ignored_apps(config)[0]
    return [ref for ref in find_apps(root, files) if ref.path not in covered]
