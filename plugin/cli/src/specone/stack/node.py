"""Node detection: runtime, package manager, dependencies and commands (spec: CLI-STACK-AC03)."""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

from specone.stack.apps import AppRef
from specone.stack.files import (
    AppFiles,
    ReadError,
    docker_versions,
    find_key_line,
    find_up,
    read_text,
)
from specone.stack.locks import (
    NODE_LOCKS,
    NPM_LOCKS,
    read_bun_lock,
    read_package_lock,
    read_pnpm_lock,
    read_yarn_lock,
    yarn_version,
)
from specone.stack.model import (
    Commands,
    Dependency,
    EcosystemResult,
    Framework,
    PackageManager,
    RuntimeValue,
    invalid_warning,
    is_exact,
)

GROUPS = (
    ("dependencies", "main"),
    ("devDependencies", "dev"),
    ("optionalDependencies", "optional"),
)
EXACT_NPM_RE = re.compile(r"^\d+\.\d+\.\d+([-+].*)?$")
# Each manager's own lockfiles, in lookup order (MORE-LOCKFILES-AC01, AC02).
LOCKS_OF: dict[str, list[str]] = {}
for _lock, _manager in NODE_LOCKS.items():
    LOCKS_OF.setdefault(_manager, []).append(_lock)
SOURCE_SUFFIXES = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
SERVER_RE = re.compile(r"""["']node:http["']|\bhttp\.createServer\s*\(""")
NODE_SERVER = "node:http"
MAX_SOURCE_FILES = 2000


def find_server(root: Path, ref: AppRef, files: frozenset[str]) -> Framework | None:
    """Finds a plain Node HTTP server in the app's own source (CLI-STACK-AC06).

    Args:
        root: The project root.
        ref: The app.
        files: The project's files (the shared walker's list).

    Returns:
        A `node:http` framework entry at the first source line that imports
        `node:http` or calls `http.createServer`, else None. `node_modules`
        is never read; at most `MAX_SOURCE_FILES` files are read.
    """
    prefix = "" if ref.path == "." else f"{ref.path}/"
    sources = sorted(
        rel
        for rel in files
        if rel.startswith(prefix)
        and rel.endswith(SOURCE_SUFFIXES)
        and "node_modules" not in PurePosixPath(rel).parts
    )
    for rel in sources[:MAX_SOURCE_FILES]:
        try:
            text = read_text(root / rel)
        except ReadError:
            continue
        match = SERVER_RE.search(text)
        if match:
            line = text.count("\n", 0, match.start()) + 1
            return Framework(NODE_SERVER, None, rel[len(prefix) :], line)
    return None


def runtime(value: str, source: str, line: int | None) -> RuntimeValue:
    """Builds a Node runtime value.

    Args:
        value: The version as written.
        source: The file, relative to the app folder.
        line: The 1-based line.

    Returns:
        The runtime value, with `exact` set from the value.
    """
    return RuntimeValue("node", value, source, line, is_exact(value))


def version_file(app: AppFiles, name: str) -> RuntimeValue | None:
    """Reads `.nvmrc` or `.node-version`.

    Args:
        app: The app's file reader.
        name: The file name.

    Returns:
        The first non-blank line without a leading `v`, or None.
    """
    text = app.read(name)
    if text is None:
        return None
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return runtime(stripped.removeprefix("v"), name, number)
    return None


def read_manifest(app: AppFiles) -> tuple[dict[str, Any], list[str]]:
    """Reads `package.json`.

    Args:
        app: The app's file reader.

    Returns:
        The decoded object (empty when invalid, with a warning recorded) and
        the file's lines.
    """
    text = app.read("package.json")
    if text is None:
        return {}, []
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        app.fail("package.json", str(exc))
        return {}, []
    if not isinstance(data, dict):
        app.fail("package.json", "not a JSON object")
        return {}, []
    return data, text.splitlines()


def package_manager(
    app: AppFiles, ref: AppRef, data: dict[str, Any], lines: list[str]
) -> tuple[PackageManager | None, tuple[str, str] | None]:
    """Finds the package manager and the lockfile used for resolution.

    Args:
        app: The app's file reader.
        ref: The app.
        data: The decoded package.json.
        lines: The package.json lines.

    Returns:
        The package manager (`npm` when nothing names another) and its lockfile as `(root-relative,
        app-relative)` paths (or None).
    """
    field = data.get("packageManager")
    if isinstance(field, str) and field.strip():
        name, _, version = field.strip().partition("@")
        manager = PackageManager(
            name=name,
            version=version.split("+", 1)[0] or None,
            source="package.json",
            line=find_key_line(lines, "packageManager", None),
        )
        lock_names = LOCKS_OF.get(name)
        lock = find_up(app.files, ref.path, lock_names) if lock_names else None
        return manager, lock
    lock = find_up(app.files, ref.path, list(NODE_LOCKS))
    if lock is None:
        # Nothing names another manager: npm (CLI-STACK-AC03).
        return PackageManager("npm", None, "package.json", None), None
    manager_name = NODE_LOCKS[PurePosixPath(lock[0]).name]
    return PackageManager(manager_name, None, lock[1], None), lock


def _dependency_names(data: dict[str, Any]) -> list[str]:
    """Lists the dependency names of every group in `package.json`."""
    names: list[str] = []
    for key, _group in GROUPS:
        table = data.get(key)
        names += list(table) if isinstance(table, dict) else []
    return names


def app_in_lock_folder(app_path: str, lock_root_rel: str) -> str:
    """Gives the app folder relative to the lockfile's folder.

    Args:
        app_path: The app folder, root-relative (`.` for the root).
        lock_root_rel: The lockfile, root-relative.

    Returns:
        The relative folder, `""` when it is the same folder.
    """
    lock_folder = str(PurePosixPath(lock_root_rel).parent)
    if app_path == lock_folder:
        return ""
    if lock_folder == ".":
        return app_path
    return app_path[len(lock_folder) + 1 :]


def detect_node(root: Path, ref: AppRef, files: frozenset[str]) -> EcosystemResult:
    """Detects the Node runtime, package manager, dependencies and commands.

    Args:
        root: The project root.
        ref: The app.
        files: The project's files.

    Returns:
        What was found; `present` is False when there is no package.json.
    """
    app = AppFiles(root, ref.name, ref.path, files)
    if "package.json" not in app.names:
        return EcosystemResult("node", False)
    candidates: list[RuntimeValue] = []
    docker_extra: list[RuntimeValue] = []
    for name in (".nvmrc", ".node-version"):
        value = version_file(app, name)
        if value:
            candidates.append(value)
    text = app.read("Dockerfile")
    if text is not None:
        versions = [runtime(v, "Dockerfile", n) for v, n in docker_versions(text, "node")]
        candidates += versions[:1]
        docker_extra += versions[1:]
    data, lines = read_manifest(app)
    engines = data.get("engines")
    if isinstance(engines, dict) and isinstance(engines.get("node"), str):
        line = find_key_line(lines, "node", "engines")
        candidates.append(runtime(engines["node"].strip(), "package.json", line))

    manager, lock = package_manager(app, ref, data, lines)
    locked: dict[str, str] = {}
    yarn: dict[str, str] | None = None
    if lock is not None:
        lock_text = app.read(lock[1])
        app_rel = app_in_lock_folder(ref.path, lock[0])
        kind = PurePosixPath(lock[0]).name
        try:
            if lock_text is None:
                lock = None
            elif kind in NPM_LOCKS:
                locked = read_package_lock(lock_text, app_rel)
            elif kind == "bun.lock":
                locked = read_bun_lock(lock_text, app_rel, _dependency_names(data))
            elif kind == "pnpm-lock.yaml":
                locked = read_pnpm_lock(lock_text, app_rel or ".")
            else:
                yarn = read_yarn_lock(lock_text)
        except (ValueError, TypeError, RecursionError) as exc:
            app.fail(lock[1] if lock else kind, str(exc) or type(exc).__name__)
            lock = None

    dependencies: list[Dependency] = []
    for key, group in GROUPS:
        table = data.get(key)
        if not isinstance(table, dict):
            continue
        for name, value in table.items():
            constraint = value.strip() if isinstance(value, str) else ""
            resolved: str | None = None
            resolved_from: str | None = None
            if lock is not None:
                if yarn is not None:
                    found = yarn_version(yarn, name, constraint)
                else:
                    found = locked.get(name)
                if found is not None:
                    # "" marks a locked entry that is not a registry one (FIX-DEPS-INIT-AC02).
                    resolved, resolved_from = found or None, lock[1]
            if resolved_from is None and EXACT_NPM_RE.match(constraint):
                resolved, resolved_from = constraint, "package.json"
            dependencies.append(
                Dependency(
                    name=name,
                    ecosystem="node",
                    group=group,
                    constraint=constraint,
                    resolved=resolved,
                    source="package.json",
                    line=find_key_line(lines, name, key),
                    resolved_from=resolved_from,
                )
            )

    scripts = data.get("scripts")
    scripts = scripts if isinstance(scripts, dict) else {}
    pm = manager.name if manager else "npm"

    def command(script: str) -> str | None:
        if script not in scripts:
            return None
        return "npm test" if pm == "npm" and script == "test" else f"{pm} run {script}"

    return EcosystemResult(
        ecosystem="node",
        present=True,
        candidates=tuple(candidates),
        docker_extra=tuple(docker_extra),
        dependencies=tuple(dependencies),
        package_manager=manager,
        commands=Commands(command("test"), command("lint"), command("typecheck")),
        warnings=tuple(invalid_warning(ref.name, f, r) for f, r in app.invalid),
    )
