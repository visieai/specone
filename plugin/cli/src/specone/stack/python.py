"""Python detection: runtime, dependencies and commands (spec: CLI-STACK-AC01, AC02)."""

from __future__ import annotations

import functools
import os
import posixpath
import re
import subprocess
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from specone.secrets import find_program, is_secret
from specone.stack.apps import (
    REQUIREMENTS_RE,
    AppRef,
    has_test_folder,
    is_python_marker,
    is_stdlib_package,
)
from specone.stack.files import (
    AppFiles,
    ReadError,
    docker_versions,
    find_key_line,
    find_line,
    find_up,
    header_line,
    pep503,
    read_text,
    root_rel,
)
from specone.stack.locks import PYTHON_LOCKS, read_python_lock
from specone.stack.model import (
    Commands,
    Dependency,
    EcosystemResult,
    RuntimeValue,
    StackWarning,
    invalid_warning,
    is_exact,
)

INTERPRETERS = ("python3", "python")
WINDOWS_INTERPRETERS = ("py", "python")
VERSION_TIMEOUT = 5.0
REQUIREMENT_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$")
PIN_RE = re.compile(r"^===?([^,*\s]+)$")
COMMENT_RE = re.compile(r"(?:^|\s)#.*$")
INCLUDE_RE = re.compile(r"^(?:-r\s*|--requirement(?:\s*=\s*|\s+))(\S+)$")
EDITABLE_RE = re.compile(r"^(?:-e\s*|--editable(?:\s*=\s*|\s+))(\S+)$")
DIRECT_REF_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*@\s*\S")
EGG_RE = re.compile(r"[#&]egg=([A-Za-z0-9][A-Za-z0-9._-]*)")
VCS_PREFIXES = ("git+", "hg+", "svn+", "bzr+")
ARCHIVE_SUFFIXES = (".whl", ".zip", ".tar.gz", ".tgz", ".tar.bz2")


@dataclass(frozen=True)
class Declared:
    """A dependency as declared, before resolution.

    Attributes:
        name: The PEP 503 name.
        group: The dependency group.
        constraint: The declared constraint.
        source: The declaring file, relative to the app folder.
        line: The 1-based declaration line, or None.
        extras: The PEP 503 extras a PEP 508 requirement requests.
    """

    name: str
    group: str
    constraint: str
    source: str
    line: int | None
    extras: frozenset[str] = frozenset()
    direct_url: bool = False


def runtime(value: str, source: str, line: int | None) -> RuntimeValue:
    """Builds a Python runtime value.

    Args:
        value: The version as written.
        source: The file, relative to the app folder.
        line: The 1-based line.

    Returns:
        The runtime value, with `exact` set from the value.
    """
    return RuntimeValue("python", value, source, line, is_exact(value))


def first_line(text: str, *, skip_comments: bool) -> tuple[str, int] | None:
    """Finds the first non-blank line of a text.

    Args:
        text: The text.
        skip_comments: Also skip lines starting with `#`.

    Returns:
        The stripped line and its 1-based number, or None.
    """
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped and not (skip_comments and stripped.startswith("#")):
            return stripped, number
    return None


def parse_requirement(text: str) -> tuple[str, str] | None:
    """Splits a requirement string into a PEP 503 name and its constraint.

    Args:
        text: A requirement such as `uvicorn[standard] >= 0.30 ; python_version > '3.8'`.

    Returns:
        `(name, constraint without spaces)`, or None when it is not a plain
        named requirement.
    """
    parsed = parse_requirement_extras(text)
    return (parsed[0], parsed[1]) if parsed else None


def parse_requirement_extras(text: str) -> tuple[str, str, frozenset[str]] | None:
    """Splits a requirement string as `parse_requirement` does, with its extras.

    Args:
        text: A requirement such as `uvicorn[standard] >= 0.30`.

    Returns:
        `(name, constraint, PEP 503 extras)`, or None when it is not a plain
        named requirement.
    """
    text = text.split(";", 1)[0].strip()
    match = REQUIREMENT_RE.match(text)
    if not match or "://" in text:
        return None
    named = (match.group(2) or "[]")[1:-1].split(",")
    extras = frozenset(pep503(e.strip()) for e in named if e.strip())
    return pep503(match.group(1)), re.sub(r"\s+", "", match.group(3)), extras


def requirements_files(names: Iterable[str]) -> list[tuple[str, str]]:
    """Orders the requirements files of an app folder and names their groups.

    Args:
        names: File names in the app folder.

    Returns:
        `(file name, group)` with `requirements.txt` first, then the others sorted.
    """
    found: list[tuple[str, str]] = []
    for name in sorted(names, key=lambda n: (n != "requirements.txt", n)):
        match = REQUIREMENTS_RE.match(name)
        if match:
            found.append((name, match.group(1) or "main"))
    return found


def logical_lines(text: str) -> list[tuple[int, str]]:
    """Joins lines that end in a backslash (FIX-DEPS-INIT-AC01).

    Args:
        text: The file text.

    Returns:
        `(first line number, joined line)` pairs, in file order.
    """
    joined: list[tuple[int, str]] = []
    start = 0
    parts: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not parts:
            start = number
        if line.endswith("\\"):
            parts.append(line[:-1])
            continue
        joined.append((start, " ".join([*parts, line])))
        parts = []
    if parts:
        joined.append((start, " ".join(parts)))
    return joined


def _remote(value: str) -> bool:
    """Tells whether a requirement value is a URL or VCS reference (not `file:`)."""
    lowered = value.lower()
    return not lowered.startswith("file:") and ("://" in value or lowered.startswith(VCS_PREFIXES))


def _local_path(value: str) -> bool:
    """Tells whether a requirement value is a local path or archive (AUDIT-INPUTS-AC03)."""
    first = value.split()[0]
    return (
        first.startswith((".", "/", "~", "file:"))
        or "/" in first
        or "\\" in first
        or first.lower().endswith(ARCHIVE_SUFFIXES)
    )


def read_requirements(
    text: str, source: str, group: str, unnamed: list[int] | None = None
) -> list[Declared]:
    """Reads the dependencies of one requirements file.

    A `name @ <url>` line and a URL or VCS line with `#egg=<name>` give a
    `direct_url` dependency with no constraint; a URL or VCS line with no
    name adds its line number to `unnamed`; local paths are skipped
    (AUDIT-INPUTS-AC03). Includes and other options are skipped here.

    Args:
        text: The file text.
        source: The file name.
        group: The group of every dependency in it.
        unnamed: Gets the line numbers of unnamed URL or VCS lines.

    Returns:
        The declared dependencies, in file order.
    """
    found: list[Declared] = []
    for number, raw in logical_lines(text):
        line = COMMENT_RE.sub("", raw).split(" --", 1)[0].split(";", 1)[0].strip()
        if not line:
            continue
        editable = EDITABLE_RE.match(line)
        if line.startswith("-") and editable is None:
            continue
        target = editable.group(1) if editable else line
        direct = None if editable else DIRECT_REF_RE.match(line)
        if direct is not None:
            found.append(
                Declared(pep503(direct.group(1)), group, "", source, number, direct_url=True)
            )
            continue
        if _remote(target):
            egg = EGG_RE.search(target)
            if egg is not None:
                found.append(
                    Declared(pep503(egg.group(1)), group, "", source, number, direct_url=True)
                )
            elif unnamed is not None:
                unnamed.append(number)
            continue
        if editable or _local_path(target):
            continue
        parsed = parse_requirement(line)
        if parsed:
            found.append(Declared(parsed[0], group, parsed[1], source, number))
    return found


DENIED_INCLUDE = "the name matches the secret denylist; not opened"


def _include_problem(folder: str, include: str) -> tuple[str | None, str | None]:
    """Resolves an include from the including file's root-relative folder.

    Returns:
        `(root-relative target, None)`; `(None, reason)` when the include
        is a URL or leaves the project root; `(target, DENIED_INCLUDE)` when
        its name or path is on the secret list (never opened).
    """
    if "://" in include or include.lower().startswith(("file:", *VCS_PREFIXES)):
        return None, "a URL include is never fetched"
    if include.startswith("/") or "\\" in include or re.match(r"[A-Za-z]:", include):
        return None, "outside the project root"
    target = posixpath.normpath(posixpath.join(folder, include))
    if target == ".." or target.startswith("../"):
        return None, "outside the project root"
    if is_secret(posixpath.basename(target)) or is_secret(target):
        return target, DENIED_INCLUDE
    return target, None


def requirement_files(app: AppFiles) -> tuple[list[tuple[str, str, str]], list[StackWarning]]:
    """Reads an app's requirements files and the files they include (AUDIT-INPUTS-AC02).

    The top-level files come in `requirements_files` order, each followed by
    the files it includes with `-r` or `--requirement`, resolved from the
    including file's folder as pip does. Each file is read once (the
    top-level files only by themselves), so a cycle ends. An include that is
    a URL, leaves the project root, has a secret name, is missing or cannot
    be read is never opened or fetched and gives a
    `requirements_include_unread` warning; one with a secret name, or that
    exists but cannot be read, is also kept in `app.unread_includes`, so
    audit treats the app as private (AUDIT-INPUTS-AC02, amended).

    Args:
        app: The app's file reader (top-level read errors go to `invalid`).

    Returns:
        `(app-relative path, group, text)` per file read, and the warnings.
    """
    tops = requirements_files(app.names)
    seen = {root_rel(app.app_path, name) for name, _group in tops}
    read: list[tuple[str, str, str]] = []
    warnings: list[StackWarning] = []
    for name, group in tops:
        text = app.read(name)
        stack = [] if text is None else [(root_rel(app.app_path, name), text)]
        while stack:
            path, body = stack.pop()
            base = "." if app.app_path == "." else app.app_path
            read.append((posixpath.relpath(path, base), group, body))
            found: list[tuple[str, str]] = []
            for number, raw in logical_lines(body):
                match = INCLUDE_RE.match(COMMENT_RE.sub("", raw).strip())
                if match is None:
                    continue
                include = match.group(1)
                target, reason = _include_problem(posixpath.dirname(path), include)
                if target is not None and target in seen:
                    continue
                if reason == DENIED_INCLUDE and target is not None:
                    # Never opened; counts as unreadable, so the app is private.
                    seen.add(target)
                    app.unread_includes.append(target)
                elif target is not None:
                    seen.add(target)
                    if target not in app.files:
                        reason = "not found"
                    else:
                        try:
                            found.append((target, read_text(app.root / target)))
                            continue
                        except ReadError as exc:
                            reason = str(exc)
                            app.unread_includes.append(target)
                shown = "<URL>" if reason == "a URL include is never fetched" else include
                warnings.append(
                    StackWarning(
                        "requirements_include_unread",
                        app.app,
                        (path,),
                        f"{path}:{number}: the include {shown} was not read: {reason}",
                    )
                )
            stack += reversed(found)
    return read, warnings


def as_table(value: Any, where: str) -> dict[str, Any]:
    """Checks that a TOML value is a table.

    Args:
        value: The value (None counts as an empty table).
        where: A label for the error message.

    Returns:
        The table.

    Raises:
        ValueError: When the value is not a table.
    """
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{where} is not a table")
    return value


def pep508_items(
    items: Any, group: str, lines: list[str], header: str, source: str
) -> list[Declared]:
    """Reads a TOML array of PEP 508 strings.

    Args:
        items: The array (non-string items such as include-group tables are skipped).
        group: The group of every dependency.
        lines: The file's lines.
        header: The table holding the array, used to find lines.
        source: The file name.

    Returns:
        The declared dependencies.

    Raises:
        ValueError: When `items` is not an array.
    """
    if items is None:
        return []
    if not isinstance(items, list):
        raise ValueError(f"[{header}] dependencies are not an array")
    start = (header_line(lines, header) or 1) - 1
    found: list[Declared] = []
    for item in items:
        if not isinstance(item, str):
            continue
        parsed = parse_requirement_extras(item)
        if parsed:
            line = find_line(lines, rf"""["']{re.escape(item)}["']""", start)
            found.append(Declared(parsed[0], group, parsed[1], source, line, parsed[2]))
    return found


def table_items(
    table: Any, group: str, lines: list[str], header: str, source: str
) -> list[Declared]:
    """Reads a Poetry or Pipfile dependency table.

    Args:
        table: The table (`name = "constraint"` or `name = {version = ...}`).
        group: The group of every dependency.
        lines: The file's lines.
        header: The table name, used to find lines.
        source: The file name.

    Returns:
        The declared dependencies, without `python`.
    """
    found: list[Declared] = []
    for key, value in as_table(table, header).items():
        if key.lower() == "python":
            continue
        if isinstance(value, dict):
            version = value.get("version")
            constraint = version if isinstance(version, str) else ""
        else:
            constraint = value if isinstance(value, str) else ""
        line = find_key_line(lines, key, header)
        found.append(Declared(pep503(key), group, constraint.strip(), source, line))
    return found


def read_pyproject(text: str) -> tuple[list[RuntimeValue], list[Declared]]:
    """Reads runtime values and dependencies from `pyproject.toml`.

    Args:
        text: The file text.

    Returns:
        Runtime candidates (requires-python, then Poetry python) and declared
        dependencies.

    Raises:
        ValueError: When the TOML is invalid or a value has the wrong type.
    """
    data = tomllib.loads(text)
    lines = text.splitlines()
    source = "pyproject.toml"
    runtimes: list[RuntimeValue] = []
    deps: list[Declared] = []
    project = as_table(data.get("project"), "[project]")
    requires = project.get("requires-python")
    if isinstance(requires, str):
        line = find_key_line(lines, "requires-python", "project")
        runtimes.append(runtime(requires.strip(), source, line))
    deps += pep508_items(project.get("dependencies"), "main", lines, "project", source)
    extras = as_table(project.get("optional-dependencies"), "[project.optional-dependencies]")
    for extra, items in extras.items():
        deps += pep508_items(
            items, f"extra:{extra}", lines, "project.optional-dependencies", source
        )
    groups = as_table(data.get("dependency-groups"), "[dependency-groups]")
    for name, items in groups.items():
        deps += pep508_items(items, name, lines, "dependency-groups", source)
    poetry = as_table(as_table(data.get("tool"), "[tool]").get("poetry"), "[tool.poetry]")
    main = as_table(poetry.get("dependencies"), "[tool.poetry.dependencies]")
    python = main.get("python")
    if isinstance(python, dict):
        python = python.get("version")
    if isinstance(python, str):
        line = find_key_line(lines, "python", "tool.poetry.dependencies")
        runtimes.append(runtime(python.strip(), source, line))
    deps += table_items(main, "main", lines, "tool.poetry.dependencies", source)
    for name, group in as_table(poetry.get("group"), "[tool.poetry.group]").items():
        header = f"tool.poetry.group.{name}.dependencies"
        deps += table_items(
            as_table(group, header).get("dependencies"), name, lines, header, source
        )
    deps += table_items(
        poetry.get("dev-dependencies"), "dev", lines, "tool.poetry.dev-dependencies", source
    )
    return runtimes, deps


def read_pipfile(text: str) -> tuple[list[RuntimeValue], list[Declared]]:
    """Reads the runtime and dependencies from a `Pipfile` (D0022).

    Args:
        text: The file text.

    Returns:
        The `[requires]` runtime (if any) and the declared dependencies.

    Raises:
        ValueError: When the TOML is invalid or a value has the wrong type.
    """
    data = tomllib.loads(text)
    lines = text.splitlines()
    runtimes: list[RuntimeValue] = []
    requires = as_table(data.get("requires"), "[requires]")
    for key in ("python_version", "python_full_version"):
        value = requires.get(key)
        if isinstance(value, str):
            line = find_key_line(lines, key, "requires")
            runtimes.append(runtime(value.strip(), "Pipfile", line))
            break
    deps = table_items(data.get("packages"), "main", lines, "packages", "Pipfile")
    deps += table_items(data.get("dev-packages"), "dev", lines, "dev-packages", "Pipfile")
    return runtimes, deps


def read_lock(app: AppFiles, ref: AppRef) -> tuple[dict[str, str], str | None]:
    """Reads the nearest Python lockfile, from the app folder up to the root.

    Args:
        app: The app's file reader.
        ref: The app.

    Returns:
        Locked versions and the lockfile path relative to the app folder
        (None when there is no usable lockfile).
    """
    found = find_up(app.files, ref.path, PYTHON_LOCKS)
    if found is None:
        return {}, None
    rel = found[1]
    text = app.read(rel)
    if text is None:
        return {}, None
    try:
        return read_python_lock(rel.rsplit("/", 1)[-1], text), rel
    except (ValueError, TypeError, RecursionError) as exc:
        app.fail(rel, str(exc) or type(exc).__name__)
        return {}, None


def resolve(declared: Declared, locked: dict[str, str], lock: str | None) -> Dependency:
    """Resolves one dependency: lockfile first, else an exact pin, else null.

    Args:
        declared: The declared dependency.
        locked: Locked versions by PEP 503 name.
        lock: The lockfile path relative to the app folder.

    Returns:
        The dependency with its resolved version.
    """
    resolved: str | None = None
    resolved_from: str | None = None
    if declared.direct_url:
        pass  # a URL or VCS line has no registry version (AUDIT-INPUTS-AC03)
    elif lock is not None and declared.name in locked:
        # "" marks a locked entry that is not a registry one (FIX-DEPS-INIT-AC02).
        resolved, resolved_from = locked[declared.name] or None, lock
    else:
        pin = PIN_RE.match(declared.constraint)
        if pin:
            resolved, resolved_from = pin.group(1), declared.source
    return Dependency(
        name=declared.name,
        ecosystem="python",
        group=declared.group,
        constraint=declared.constraint,
        resolved=resolved,
        source=declared.source,
        line=declared.line,
        resolved_from=resolved_from,
        direct_url=declared.direct_url,
    )


@functools.cache
def find_interpreter(path: str | None, *, windows: bool) -> str | None:
    """Finds the Python interpreter that answers `--version` (CLI-STACK-AC02).

    Args:
        path: The PATH to search (None: the process PATH).
        windows: Whether to try the Windows names (`py`, then `python`).

    Returns:
        The first of `python3` and `python` (Windows: `py`, `python`) that
        exits 0 on `--version`, else None. Cached per PATH for one run.
    """
    for name in WINDOWS_INTERPRETERS if windows else INTERPRETERS:
        program = find_program(name, path=path, windows=windows)
        if program is None:
            continue
        try:
            done = subprocess.run(  # noqa: S603 - fixed argv: a PATH program and --version
                [program, "--version"],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=VERSION_TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if done.returncode == 0:
            return name
    return None


def python_commands(
    deps: Iterable[Dependency], unittest_interpreter: str | None = None
) -> Commands:
    """Suggests commands for the Python tools that are dependencies (CLI-STACK-AC02).

    Args:
        deps: The app's Python dependencies.
        unittest_interpreter: The interpreter for `-m unittest` when the app
            has `tests/test_*.py`, else None.

    Returns:
        `pytest`, `ruff check .` and `mypy .` for the tools present; without
        pytest, `<interpreter> -m unittest` when an interpreter is given.
    """
    names = {d.name for d in deps}
    unittest = f"{unittest_interpreter} -m unittest" if unittest_interpreter else None
    return Commands(
        test="pytest" if "pytest" in names else unittest,
        lint="ruff check ." if "ruff" in names else None,
        typecheck="mypy ." if "mypy" in names else None,
    )


def detect_python(root: Path, ref: AppRef, files: frozenset[str]) -> EcosystemResult:
    """Detects the Python runtime, dependencies and commands of an app.

    Args:
        root: The project root.
        ref: The app.
        files: The project's files.

    Returns:
        What was found; `present` is False when the folder has no Python manifest.
    """
    app = AppFiles(root, ref.name, ref.path, files)
    if not any(is_python_marker(name) for name in app.names) and not is_stdlib_package(
        files, ref.path
    ):
        return EcosystemResult("python", False)
    interpreter = find_interpreter(os.environ.get("PATH"), windows=os.name == "nt")
    candidates: list[RuntimeValue] = []
    docker_extra: list[RuntimeValue] = []
    declared: list[Declared] = []

    text = app.read(".python-version")
    found = first_line(text, skip_comments=True) if text is not None else None
    if found:
        candidates.append(runtime(found[0], ".python-version", found[1]))
    text = app.read("runtime.txt")
    found = first_line(text, skip_comments=False) if text is not None else None
    if found:
        value = found[0].removeprefix("python-")
        candidates.append(runtime(value, "runtime.txt", found[1]))
    text = app.read("Dockerfile")
    if text is not None:
        versions = [runtime(v, "Dockerfile", n) for v, n in docker_versions(text, "python")]
        candidates += versions[:1]
        docker_extra += versions[1:]

    files_read, extra_warnings = requirement_files(app)
    for name, group, text in files_read:
        unnamed: list[int] = []
        declared += read_requirements(text, name, group, unnamed)
        path = root_rel(ref.path, name)
        extra_warnings += [
            StackWarning(
                "requirement_unnamed",
                ref.name,
                (path,),
                f"{path}:{number}: a URL or VCS requirement names no package; it was not checked",
            )
            for number in unnamed
        ]
    for name, reader in (("pyproject.toml", read_pyproject), ("Pipfile", read_pipfile)):
        text = app.read(name)
        if text is None:
            continue
        try:
            values, deps = reader(text)
        except (ValueError, TypeError, AttributeError, RecursionError) as exc:
            app.fail(name, str(exc) or type(exc).__name__)
            continue
        candidates += values
        declared += deps

    locked, lock = read_lock(app, ref)
    seen: set[tuple[str, str]] = set()
    dependencies: list[Dependency] = []
    for item in declared:
        if (item.name, item.group) not in seen:
            seen.add((item.name, item.group))
            dependencies.append(resolve(item, locked, lock))
    return EcosystemResult(
        ecosystem="python",
        present=True,
        candidates=tuple(candidates),
        docker_extra=tuple(docker_extra),
        dependencies=tuple(dependencies),
        commands=python_commands(
            dependencies, interpreter if has_test_folder(files, ref.path) else None
        ),
        warnings=(
            *(invalid_warning(ref.name, f, r) for f, r in app.invalid),
            *extra_warnings,
        ),
        interpreter=interpreter,
    )
