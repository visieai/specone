"""Lockfile readers (spec: CLI-STACK-AC02, AC03).

Each reader returns `{name: version}` for the packages in a lockfile and
raises `ValueError` (or a subclass) on input it cannot read, except
`read_go_sum` (spec: GO-AUDIT-AC01), which returns a set of `(module,
version)` pairs and never raises: lines it cannot read are skipped.
"""

from __future__ import annotations

import json
import re
import tomllib

from specone.stack.files import pep503

PYTHON_LOCKS = ("uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock")
NODE_LOCKS = {"package-lock.json": "npm", "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn"}
PNPM_SECTIONS = ("dependencies:", "devDependencies:", "optionalDependencies:")
YARN_VERSION_RE = re.compile(r"""^\s+version:?\s+["']?([^"'\s]+)["']?\s*$""")


def read_python_lock(name: str, text: str) -> dict[str, str]:
    """Reads a Python lockfile.

    Args:
        name: The lockfile name (`uv.lock`, `poetry.lock`, `pdm.lock` or
            `Pipfile.lock`).
        text: The lockfile text.

    Returns:
        PEP 503 names mapped to their locked versions.

    Raises:
        ValueError: When the lockfile cannot be parsed or has the wrong shape.
    """
    found: dict[str, str] = {}
    if name == "Pipfile.lock":
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("Pipfile.lock is not a JSON object")
        for section in ("default", "develop"):
            packages = data.get(section, {})
            if not isinstance(packages, dict):
                raise ValueError(f"Pipfile.lock [{section}] is not an object")
            for package, info in packages.items():
                version = info.get("version") if isinstance(info, dict) else None
                if isinstance(version, str):
                    found.setdefault(pep503(package), version.lstrip("="))
        return found
    packages = tomllib.loads(text).get("package", [])
    if not isinstance(packages, list):
        raise ValueError(f"{name}: [[package]] is not an array of tables")
    for item in packages:
        if isinstance(item, dict):
            package, version = item.get("name"), item.get("version")
            if isinstance(package, str) and isinstance(version, str):
                found.setdefault(pep503(package), version)
    return found


def read_go_sum(text: str) -> set[tuple[str, str]]:
    """Reads a Go `go.sum` (spec: GO-AUDIT-AC01).

    Args:
        text: The go.sum text.

    Returns:
        Each `(module, version)` once, versions as written. `/go.mod` lines
        and lines that are not `<module> <version> <hash>` are skipped.
    """
    found: set[tuple[str, str]] = set()
    for line in text.splitlines():
        words = line.split()
        if len(words) == 3 and not words[1].endswith("/go.mod"):
            found.add((words[0], words[1]))
    return found


_NOT_REGISTRY = (
    "git+",
    "git:",
    "github:",
    "gitlab:",
    "bitbucket:",
    "http:",
    "https:",
    "file:",
    "link:",
    "npm:",
    "workspace:",
    "portal:",
)


def registry_value(value: str) -> str | None:
    """Returns a locked version, or None for git URLs, paths and links (D0019).

    Such values can hold tokens or local paths; they are never a registry
    version, so stack output and `specone audit` leave them out.
    """
    value = value.strip()
    if not value or value.startswith(_NOT_REGISTRY) or "/" in value or "://" in value:
        return None
    return value


def read_package_lock(text: str, app_rel: str) -> dict[str, str]:
    """Reads an npm `package-lock.json` (v1, v2 or v3).

    Args:
        text: The lockfile text.
        app_rel: The app folder relative to the lockfile's folder (`""` for
            the same folder).

    Returns:
        Package names mapped to their locked versions; the app's own
        `node_modules` entries win over the lock folder's.

    Raises:
        ValueError: When the lockfile cannot be parsed or has the wrong shape.
    """
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("package-lock.json is not a JSON object")
    found: dict[str, str] = {}
    packages = data.get("packages")
    if isinstance(packages, dict):
        prefixes = ["node_modules/"]
        if app_rel:
            prefixes.append(f"{app_rel}/node_modules/")
        for prefix in prefixes:
            for key, info in packages.items():
                rest = key[len(prefix) :] if key.startswith(prefix) else ""
                if rest and "/node_modules/" not in rest and isinstance(info, dict):
                    version = info.get("version")
                    if isinstance(version, str) and registry_value(version):
                        found[rest] = version
        return found
    dependencies = data.get("dependencies", {})
    if isinstance(dependencies, dict):
        for key, info in dependencies.items():
            version = info.get("version") if isinstance(info, dict) else None
            if isinstance(version, str) and registry_value(version):
                found[key] = version
    return found


def _indent(line: str) -> int:
    """Counts a line's leading spaces."""
    return len(line) - len(line.lstrip(" "))


def _unquote(value: str) -> str:
    """Strips one pair of matching outer quotes."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _pnpm_block(lines: list[str], importer: str) -> tuple[list[str], int]:
    """Selects the lines that hold one importer's dependencies.

    Args:
        lines: The lockfile lines.
        importer: The app folder relative to the lock folder (`.` for the same).

    Returns:
        The block lines and the indent of its section keys.
    """
    if not any(line.rstrip() == "importers:" for line in lines):
        return lines, 0
    start = next(i for i, line in enumerate(lines) if line.rstrip() == "importers:")
    block: list[str] = []
    inside = False
    for line in lines[start + 1 :]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = _indent(line)
        if indent == 0:
            break
        if indent == 2:
            inside = _unquote(line.strip().removesuffix(":")) == importer
        elif inside:
            block.append(line)
    return block, 4


def _pnpm_version(value: str) -> str | None:
    """Cleans a pnpm version value; None for links and local files."""
    value = _unquote(value)
    if not value or registry_value(value) is None:
        return None
    return value.split("(", 1)[0].split("_", 1)[0] or None


def read_pnpm_lock(text: str, importer: str) -> dict[str, str]:
    """Reads a `pnpm-lock.yaml` with a small line parser (v5, v6 and v9).

    Args:
        text: The lockfile text.
        importer: The app folder relative to the lock folder (`.` for the same).

    Returns:
        Direct dependency names of the importer mapped to their versions.
    """
    block, section_indent = _pnpm_block(text.splitlines(), importer)
    found: dict[str, str] = {}
    in_section = False
    package: str | None = None
    for line in block:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = _indent(line)
        if indent <= section_indent:
            in_section = indent == section_indent and stripped in PNPM_SECTIONS
            package = None
        elif in_section and indent == section_indent + 2:
            key, _, value = stripped.partition(":")
            package = _unquote(key)
            version = _pnpm_version(value) if value.strip() else None
            if version:
                found[package] = version
                package = None
        elif in_section and package and indent == section_indent + 4:
            key, _, value = stripped.partition(":")
            version = _pnpm_version(value) if key == "version" else None
            if version:
                found[package] = version
    return found


def read_yarn_lock(text: str) -> dict[str, str]:
    """Reads a `yarn.lock` (v1 or berry) with a small line parser.

    Args:
        text: The lockfile text.

    Returns:
        Specs (`name@range`) mapped to their versions.
    """
    found: dict[str, str] = {}
    specs: list[str] = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if _indent(line) == 0 and line.rstrip().endswith(":"):
            header = line.rstrip()[:-1]
            specs = [s.strip().strip("\"'").replace("@npm:", "@") for s in header.split(",")]
            continue
        match = YARN_VERSION_RE.match(line)
        if match and specs:
            for spec in specs:
                found[spec] = match.group(1)
            specs = []
    return found


def yarn_version(entries: dict[str, str], name: str, constraint: str) -> str | None:
    """Finds a package's version in yarn.lock entries.

    Args:
        entries: The result of `read_yarn_lock`.
        name: The package name.
        constraint: The constraint from package.json.

    Returns:
        The entry for `name@constraint`, else the only version locked for
        `name`, else None.
    """
    exact = entries.get(f"{name}@{constraint}")
    if exact is not None:
        return exact
    versions = {
        version
        for spec, version in entries.items()
        if spec.rfind("@") > 0 and spec[: spec.rfind("@")] == name
    }
    return versions.pop() if len(versions) == 1 else None
