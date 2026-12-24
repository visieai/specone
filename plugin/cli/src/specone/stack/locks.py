"""Lockfile readers (spec: CLI-STACK-AC02, AC03).

Each reader returns `{name: version}` for the packages in a lockfile and
raises `ValueError` (or a subclass) on input it cannot read, except
`read_go_sum` (spec: GO-AUDIT-AC01), which returns a set of `(module,
version)` pairs and never raises: lines it cannot read are skipped.
`transitive_packages` (spec: AUDIT-TRANSITIVE-AC01, AC04, AC05) walks the
dependency tree of an npm v2/v3 (or `npm-shrinkwrap.json`), pnpm v6+, yarn,
`bun.lock`, uv, Poetry or PDM lockfile and lists a `Pipfile.lock` or
`pylock.toml` (MORE-LOCKFILES); `go_graph_via` (AC06) reads `go mod graph`.
"""

from __future__ import annotations

import functools
import json
import posixpath
import re
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from typing import Any
from urllib.parse import urlsplit

from specone.frontmatter import _unquote
from specone.stack.files import pep503

# Lockfile names in lookup order per folder: a tool's own lock wins over an
# exported `pylock.toml`, and `npm-shrinkwrap.json` over `package-lock.json`
# (npm's rule) (MORE-LOCKFILES).
PYTHON_LOCKS = ("uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock", "pylock.toml")
NODE_LOCKS = {
    "npm-shrinkwrap.json": "npm",
    "package-lock.json": "npm",
    "pnpm-lock.yaml": "pnpm",
    "yarn.lock": "yarn",
    "bun.lock": "bun",
}
# npm-format lockfiles, read alike (MORE-LOCKFILES-AC01).
NPM_LOCKS = ("npm-shrinkwrap.json", "package-lock.json")
# Lockfiles `specone audit` does not read; matched by name only, never opened
# (AUDIT-SAFE-INSTALL-AC01). PEP 751 also names `pylock.<name>.toml`.
UNREAD_NODE_LOCKS = ("bun.lockb",)
PYLOCK_RE = re.compile(r"^pylock\.[^.]+\.toml$")
PNPM_SECTIONS = ("dependencies:", "devDependencies:", "optionalDependencies:")
# Dependency edges one lockfile walk may visit; more raises ValueError, so the
# app stays direct-only with a `lock_tree_unreadable` warning (AUDIT-TRANSITIVE-AC01).
LOCK_TREE_MAX_EDGES = 200_000


def read_python_lock(name: str, text: str) -> dict[str, str]:
    """Reads a Python lockfile.

    Args:
        name: The lockfile name (`uv.lock`, `poetry.lock`, `pdm.lock`,
            `Pipfile.lock` or `pylock.toml`).
        text: The lockfile text.

    Returns:
        PEP 503 names mapped to their locked versions; "" for an entry that
        is not a registry one (git, path, file or URL: FIX-DEPS-INIT-AC02).
        A `pylock.toml` name takes its first registry entry in file order
        (MORE-LOCKFILES-AC03).

    Raises:
        ValueError: When the lockfile cannot be parsed or has the wrong shape.
    """
    found: dict[str, str] = {}
    if name == "Pipfile.lock":
        for package, info in _pipfile_entries(text):
            if not isinstance(info, dict):
                continue
            version = info.get("version")
            private = any(info.get(k) for k in PIPFILE_NOT_REGISTRY)
            if private or isinstance(version, str):
                found.setdefault(pep503(package), "" if private else str(version).lstrip("="))
        return found
    if name == "pylock.toml":
        for item in _pylock_packages(text):
            key = _pylock_key(item)
            package = pep503(item["name"])
            if key is not None and not found.get(package):
                found[package] = key[1]
            else:
                found.setdefault(package, "")
        return found
    for item in _toml_packages(name, text):
        if name == "pdm.lock":
            private = _pdm_key(item) is None
        else:
            private = _toml_registry_entry(name, item) is None
        found.setdefault(pep503(item["name"]), "" if private else item["version"])
    return found


def _toml_packages(name: str, text: str) -> list[dict[str, Any]]:
    """Gives a TOML lockfile's `[[package]]` tables that have a string name and version.

    Raises:
        ValueError: When the text is not TOML or `[[package]]` is not an array.
    """
    packages = tomllib.loads(text).get("package", [])
    if not isinstance(packages, list):
        raise ValueError(f"{name}: [[package]] is not an array of tables")
    return [
        p
        for p in packages
        if isinstance(p, dict)
        and isinstance(p.get("name"), str)
        and isinstance(p.get("version"), str)
    ]


def _pipfile_entries(text: str) -> list[tuple[str, Any]]:
    """Gives a `Pipfile.lock`'s `(name, info)` pairs, `default` then `develop`.

    Raises:
        ValueError: When the text is not JSON or a section is not an object.
    """
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Pipfile.lock is not a JSON object")
    found: list[tuple[str, Any]] = []
    for section in ("default", "develop"):
        packages = data.get(section, {})
        if not isinstance(packages, dict):
            raise ValueError(f"Pipfile.lock [{section}] is not an object")
        found += packages.items()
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
    "exec:",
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
        `node_modules` entries win over the lock folder's. "" marks an entry
        that is not a registry one (link, file or git: FIX-DEPS-INIT-AC02).

    Raises:
        ValueError: When the lockfile cannot be parsed or has the wrong shape.
    """
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("npm lockfile is not a JSON object")
    found: dict[str, str] = {}
    packages = data.get("packages")
    if isinstance(packages, dict):
        prefixes = ["node_modules/"]
        if app_rel:
            prefixes.append(f"{app_rel}/node_modules/")
        for prefix in prefixes:
            for key, info in packages.items():
                rest = key[len(prefix) :] if key.startswith(prefix) else ""
                usable = rest and "/node_modules/" not in rest and isinstance(info, dict)
                if usable:
                    registry = _npm_registry_entry(key, info) is not None
                    found[rest] = info["version"] if registry else ""
        return found
    dependencies = data.get("dependencies", {})
    if isinstance(dependencies, dict):
        for key, info in dependencies.items():
            version = info.get("version") if isinstance(info, dict) else None
            if isinstance(version, str):
                # A v1 entry that is not a registry one is marked "" so the
                # package.json pin is not used for it (FIX-DEPS-INIT-AC02).
                found[key] = version if registry_value(version) else ""
    return found


def package_lock_aliases(text: str, app_rel: str) -> dict[str, str]:
    """Maps each top-level npm alias folder of a v2/v3 `package-lock.json` to its real name.

    Spec: AUDIT-INPUTS-AC01. Only a registry entry whose `name` differs
    from its folder counts; the app's own entries win over the lock
    folder's, as in `read_package_lock`. A v1 lockfile gives none.

    Raises:
        ValueError: When the lockfile cannot be parsed.
    """
    data = json.loads(text)
    packages = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, dict):
        return {}
    found: dict[str, str] = {}
    for prefix in ["node_modules/", *([f"{app_rel}/node_modules/"] if app_rel else [])]:
        for key, info in packages.items():
            folder = key[len(prefix) :] if key.startswith(prefix) else ""
            if not folder or "/node_modules/" in folder or not isinstance(info, dict):
                continue
            found.pop(folder, None)
            entry = _npm_registry_entry(key, info)
            if entry is not None and entry[0] != folder:
                found[folder] = entry[0]
    return found


def _indent(line: str) -> int:
    """Counts a line's leading spaces."""
    return len(line) - len(line.lstrip(" "))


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
        Direct dependency names of the importer mapped to their versions;
        "" for a link or local file (FIX-DEPS-INIT-AC02).
    """
    raw = _pnpm_importer(text.splitlines(), importer)
    return {name: _pnpm_version(value) or "" for name, value in raw.items()}


def _pnpm_importer(lines: list[str], importer: str) -> dict[str, str]:
    """Gives one importer's dependency names mapped to their raw lock values.

    Args:
        lines: The lockfile lines.
        importer: The app folder relative to the lock folder (`.` for the same).

    Returns:
        Names mapped to the unquoted values as written (peer suffix kept).
    """
    block, section_indent = _pnpm_block(lines, importer)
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
            if value.strip():
                found[package] = _unquote(value)
                package = None
        elif in_section and package and indent == section_indent + 4:
            key, _, value = stripped.partition(":")
            if key == "version":
                found[package] = _unquote(value)
    return found


def read_yarn_lock(text: str) -> dict[str, str]:
    """Reads a `yarn.lock` (v1 or berry) with a small line parser.

    Args:
        text: The lockfile text.

    Returns:
        Specs (`name@range`) mapped to their versions; "" for an entry that
        is not a registry one (file or git: FIX-DEPS-INIT-AC02).
    """
    found: dict[str, str] = {}
    for entry in _yarn_entries(text):
        if entry.version is not None:
            version = entry.version if _yarn_key(entry) is not None else ""
            found.update(dict.fromkeys(entry.specs, version))  # one key per entry: linear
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


# ---------------------------------------------------------------- private registries

# The public registry hosts; packages from any other host stay out of OSV
# queries (PRIVATE-REGISTRY-AC01, AC02). `[audit] public_registries` adds hosts.
PUBLIC_HOSTS = frozenset(
    {"registry.npmjs.org", "registry.yarnpkg.com", "pypi.org", "files.pythonhosted.org"}
)


def url_host(value: str) -> str | None:
    """Gives a URL's host, lower-cased, without `user@` or a port; None without a host.

    A local path (`../wheels`, `file:///x`) has no host.
    """
    if "\\" in value:  # read as `/` by some clients: never trust the host
        return None
    try:
        parts = urlsplit(value.strip())
        host = parts.hostname
    except ValueError:
        return None
    return host.lower() if parts.scheme in ("http", "https") and host else None


def _private_url(value: object, public: frozenset[str]) -> bool:
    """Tells whether a lockfile source value points outside the public hosts."""
    return isinstance(value, str) and url_host(value) not in public


@dataclass(frozen=True)
class PrivateEntries:
    """A lockfile's private registry keys.

    `walk` holds each entry's own `(name, version)`, which the tree walk
    skips. `direct` adds the folder name of an npm `npm:` alias, which only
    a direct dependency is read by, so a public package with that name and
    version elsewhere in the tree is still walked and checked.
    """

    walk: frozenset[tuple[str, str]] = frozenset()
    direct: frozenset[tuple[str, str]] = frozenset()


def private_entries(
    name: str, text: str, public: frozenset[str], app_rel: str = ""
) -> PrivateEntries:
    """Lists the `(name, version)` keys a lockfile resolves from a private registry.

    Spec: PRIVATE-REGISTRY-AC01, AC02. The host comes from npm and yarn v1
    `resolved`, uv `source.registry` (a path is private), a Poetry `legacy`
    source `url`, a Pipfile entry's `index` (else the first `_meta.sources`
    entry), a `bun.lock` entry's registry item and a `pylock.toml` entry's
    `index`, else its `sdist` and `wheels` URLs (MORE-LOCKFILES-AC02, AC03).
    An entry with no URL is public. Other lockfiles record no registry and
    give no keys.

    Args:
        name: The lockfile name.
        text: The lockfile text.
        public: The public hosts, lower-cased.
        app_rel: The app folder relative to the lockfile's folder (`""` for
            the same folder); only its own top-level `node_modules` entries
            give alias keys.

    Returns:
        The private keys (PEP 503 names for Python): `walk` for the tree
        walk, `direct` (plus top-level `npm:` alias folder names) for the
        app's direct dependencies.

    Raises:
        ValueError: When the lockfile cannot be parsed.
    """
    found: set[tuple[str, str]] = set()
    aliases: set[tuple[str, str]] = set()
    if name in NPM_LOCKS:
        data = json.loads(text)
        packages = data.get("packages") if isinstance(data, dict) else None
        if isinstance(packages, dict):
            for path, info in packages.items():
                if isinstance(info, dict) and _private_url(info.get("resolved"), public):
                    key = _npm_registry_entry(path, info)
                    if key is not None:
                        found.add(key)
                        # The direct reader names an `npm:` alias by its folder,
                        # and reads only the app's top-level entries.
                        folder = path.rpartition("node_modules/")[2]
                        # The app's own entry wins over the root one, as there.
                        own = f"{app_rel}/node_modules/{folder}"
                        tops = (
                            {own}
                            if app_rel and isinstance(packages.get(own), dict)
                            else {own, f"node_modules/{folder}"}
                        )
                        if "node_modules/" not in folder and path in tops:
                            aliases.add((folder, key[1]))
        elif isinstance(data, dict):
            _npm_v1_private(data.get("dependencies"), public, found)
    elif name == "yarn.lock":
        for entry in _yarn_entries(text):
            key = _yarn_key(entry)
            resolved = (entry.source or "").partition("#")[0]
            web = resolved.startswith(("http://", "https://"))  # berry: no host recorded
            if key is not None and web and _private_url(resolved, public):
                found.add(key)
    elif name in ("uv.lock", "poetry.lock"):
        for item in _toml_packages(name, text):
            source = item.get("source")
            if not isinstance(source, dict):
                continue
            if name == "uv.lock":
                private = "registry" in source and _private_url(source["registry"], public)
            else:
                private = source.get("type") == "legacy" and _private_url(source.get("url"), public)
            key = _toml_registry_entry(name, item)
            if private and key is not None:
                found.add(key)
    elif name == "Pipfile.lock":
        found |= _pipfile_private(text, public)
    elif name == "bun.lock":
        found, aliases = _bun_private(text, public, app_rel)
    elif name == "pylock.toml":
        for item in _pylock_packages(text):
            key = _pylock_key(item)
            if key is not None and any(_private_url(u, public) for u in _pylock_sources(item)):
                found.add(key)
    return PrivateEntries(frozenset(found), frozenset(found | aliases))


def _npm_v1_private(deps: object, public: frozenset[str], found: set[tuple[str, str]]) -> None:
    """Adds the private entries of an npm v1 `dependencies` tree, nested ones too.

    Walks with a stack, not recursion, so a deep tree cannot make the scan
    fail while the direct reader still sends the entries.
    """
    stack = [deps]
    while stack:
        level = stack.pop()
        if not isinstance(level, dict):
            continue
        for package, info in level.items():
            if not isinstance(info, dict):
                continue
            version = info.get("version")
            if (
                isinstance(version, str)
                and registry_value(version)
                and _private_url(info.get("resolved"), public)
            ):
                found.add((package, version))
            stack.append(info.get("dependencies"))


def _pipfile_private(text: str, public: frozenset[str]) -> set[tuple[str, str]]:
    """Gives a `Pipfile.lock`'s entries whose index host is not public."""
    data = json.loads(text)
    meta = data.get("_meta") if isinstance(data, dict) else None
    sources = meta.get("sources") if isinstance(meta, dict) else None
    urls: dict[str, object] = {}
    first: object = None
    if isinstance(sources, list):
        for source in sources:
            if isinstance(source, dict):
                urls.setdefault(str(source.get("name")), source.get("url"))
                first = source.get("url") if first is None else first
    found: set[tuple[str, str]] = set()
    for package, info in _pipfile_entries(text):
        if not isinstance(info, dict) or any(info.get(k) for k in PIPFILE_NOT_REGISTRY):
            continue
        index = info.get("index")
        url = urls.get(str(index)) if index is not None else first
        locked = info.get("version")
        version = registry_value(locked.lstrip("=")) if isinstance(locked, str) else None
        # An index with no known URL is private, unless it is PyPI by name.
        unknown = index is not None and not isinstance(url, str) and index != "pypi"
        if version and (unknown or (url is not None and _private_url(url, public))):
            found.add((pep503(package), version))
    return found


# ---------------------------------------------------------------- transitive tree

LockTree = dict[tuple[str, str], set[str]]
NPM_DEPENDENCY_LISTS = ("dependencies", "optionalDependencies", "peerDependencies")
POETRY_NOT_REGISTRY = frozenset({"git", "directory", "file", "url"})


def transitive_packages(
    name: str,
    text: str,
    app_rel: str,
    direct: set[str],
    *,
    resolved: Mapping[str, str] | None = None,
    extras: Mapping[str, set[str]] | None = None,
    private: frozenset[tuple[str, str]] = frozenset(),
) -> LockTree | None:
    """Lists the locked registry packages an app's direct dependencies pull in.

    Spec: AUDIT-TRANSITIVE-AC01, AC02, AC04, AC05. The walk starts at each
    direct dependency and follows the lockfile's own dependency lists. The
    project, workspace members and non-registry entries (git, path, URL,
    link) are never listed nor walked through; entries no direct dependency
    reaches are left out. `Pipfile.lock` and `pylock.toml` record no links
    specone reads: every registry entry the app does not name is listed
    with no parents.

    Args:
        name: The lockfile name (`npm-shrinkwrap.json`, `package-lock.json`,
            `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `uv.lock`,
            `poetry.lock`, `pdm.lock`, `Pipfile.lock` or `pylock.toml`).
        text: The lockfile text.
        app_rel: The app folder relative to the lockfile's folder (`""` for
            the same folder); used for npm, pnpm, bun and uv.
        direct: The app's direct dependency names.
        resolved: The direct dependencies' resolved versions; yarn starts at
            the entries with these versions.
        extras: The extras the app requests per PEP 503 name; PDM starts at
            the entries locked for these extras too.
        private: `(name, version)` keys from a private registry
            (`private_entries`); they are neither listed nor walked through.

    Returns:
        `(name, version)` of each reachable package (PEP 503 names for
        Python) mapped to the direct dependencies that reach it, or None for
        an npm v1 lock, a pnpm `lockfileVersion` below 6 or another lockfile.

    Raises:
        ValueError: When the lockfile cannot be parsed or has the wrong shape.
    """
    if name in NPM_LOCKS:
        return _npm_tree(text, app_rel, direct, private)
    if name == "bun.lock":
        return _bun_tree(text, app_rel, direct, private)
    if name == "pylock.toml":
        return _pylock_tree(text, direct, private)
    if name == "pnpm-lock.yaml":
        return _pnpm_tree(text, app_rel, direct, private)
    if name == "yarn.lock":
        return _yarn_tree(text, resolved or {}, private)
    if name in ("uv.lock", "poetry.lock"):
        return _toml_tree(name, text, app_rel, direct, private)
    if name == "pdm.lock":
        return _pdm_tree(text, direct, extras or {}, private)
    if name == "Pipfile.lock":
        return _pipfile_tree(text, direct, private)
    return None


def _walk(
    starts: dict[str, list[str]],
    children: Callable[[str], list[str]],
    key: Callable[[str], tuple[str, str] | None],
    private: frozenset[tuple[str, str]] = frozenset(),
) -> LockTree:
    """Walks a lock graph from each direct dependency's entries.

    Each entry's children and key are read once; the edges visited across
    the whole walk are counted against `LOCK_TREE_MAX_EDGES`.

    Args:
        starts: Each direct dependency mapped to its own entries.
        children: The entries one entry depends on.
        key: An entry's `(name, version)`, or None for a non-registry entry.
        private: Keys from a private registry, walked like non-registry
            entries: never listed nor passed (PRIVATE-REGISTRY-AC01, AC02).

    Returns:
        Each reached registry entry's key mapped to the direct dependencies
        that reach it; the direct entries themselves are not listed.

    Raises:
        ValueError: When the walk visits more than `LOCK_TREE_MAX_EDGES` edges.
    """
    keys: dict[str, tuple[str, str] | None] = {}

    def key_of(node: str) -> tuple[str, str] | None:
        if node not in keys:
            found = key(node)
            keys[node] = None if found in private else found
        return keys[node]

    direct_keys = {k for nodes in starts.values() for n in nodes if (k := key_of(n)) is not None}
    cache: dict[str, list[str]] = {}
    edges = 0
    found: LockTree = {}
    for parent, nodes in starts.items():
        seen = set(nodes)
        queue = [node for node in nodes if key_of(node) is not None]
        while queue:
            node = queue.pop()
            if node not in cache:
                cache[node] = children(node)
            edges += len(cache[node])
            if edges > LOCK_TREE_MAX_EDGES:
                raise ValueError(f"more than {LOCK_TREE_MAX_EDGES} dependency edges")
            for child in cache[node]:
                if child in seen:
                    continue
                child_key = key_of(child)
                if child_key is None:
                    continue
                seen.add(child)
                queue.append(child)
                if child_key not in direct_keys:
                    found.setdefault(child_key, set()).add(parent)
    return found


def _npm_registry_entry(path: str, info: dict[str, Any]) -> tuple[str, str] | None:
    """Gives a `package-lock.json` entry's `(name, version)`, or None when not a registry one."""
    version, resolved = info.get("version"), info.get("resolved")
    if info.get("link") or not isinstance(version, str) or registry_value(version) is None:
        return None
    if resolved is not None and not (
        isinstance(resolved, str)
        and resolved.startswith(("https://", "http://"))
        and "/-/" in resolved
        and resolved.endswith(".tgz")
    ):
        return None
    name = info.get("name")
    return (name if isinstance(name, str) else path.rpartition("node_modules/")[2]), version


def _npm_tree(
    text: str, app_rel: str, direct: set[str], private: frozenset[tuple[str, str]] = frozenset()
) -> LockTree | None:
    """Walks a v2/v3 `package-lock.json` with npm's `node_modules` resolution."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("npm lockfile is not a JSON object")
    packages, lock_version = data.get("packages"), data.get("lockfileVersion")
    if not isinstance(packages, dict) or not isinstance(lock_version, int) or lock_version < 2:
        return None
    entries: dict[str, dict[str, Any]] = {k: v for k, v in packages.items() if isinstance(v, dict)}

    def resolve(location: str, package: str) -> str | None:
        while True:
            path = f"{location}/node_modules/{package}" if location else f"node_modules/{package}"
            if path in entries:
                return path
            if not location:
                return None
            location = location.rpartition("/")[0]

    def children(path: str) -> list[str]:
        names: set[str] = set()
        for field in NPM_DEPENDENCY_LISTS:
            table = entries[path].get(field)
            if isinstance(table, dict):
                names.update(table)
        return [found for n in sorted(names) if (found := resolve(path, n)) is not None]

    starts = {d: [found] for d in direct if (found := resolve(app_rel, d)) is not None}
    return _walk(starts, children, lambda path: _npm_registry_entry(path, entries[path]), private)


def _toml_registry_entry(name: str, item: dict[str, Any]) -> tuple[str, str] | None:
    """Gives a uv or Poetry entry's `(name, version)`, or None when not a registry one."""
    source = item.get("source")
    if name == "uv.lock":
        registry = not isinstance(source, dict) or "registry" in source
    else:
        registry = not isinstance(source, dict) or source.get("type") not in POETRY_NOT_REGISTRY
    version = str(item["version"])
    if not registry or registry_value(version) is None:
        return None
    return pep503(str(item["name"])), version


def _toml_dependencies(deps: object) -> list[tuple[str, str | None, list[str]]]:
    """Lists dependencies as `(PEP 503 name, version or None, extras)`.

    uv writes a list of `{name, version?, extra?}` tables; Poetry a
    `[package.dependencies]` table keyed by name (no extras followed).
    """
    if isinstance(deps, dict):
        return [(pep503(dep), None, []) for dep in deps]
    found: list[tuple[str, str | None, list[str]]] = []
    for dep in deps if isinstance(deps, list) else []:
        if isinstance(dep, dict) and isinstance(dep.get("name"), str):
            version, extras = dep.get("version"), dep.get("extra")
            found.append(
                (
                    pep503(dep["name"]),
                    version if isinstance(version, str) else None,
                    [e for e in extras if isinstance(e, str)] if isinstance(extras, list) else [],
                )
            )
    return found


def _folder(path: str) -> str:
    """Normalizes a relative folder path; `""` for the lockfile's own folder."""
    folder = posixpath.normpath(path or ".")
    return "" if folder == "." else folder


def _uv_project_extras(items: list[dict[str, Any]], app_rel: str) -> dict[str, set[str]]:
    """Gives the extras the app's own `uv.lock` entry requests per name.

    Only the project or workspace entry whose `virtual` or `editable` path is
    the app's folder counts, so one member's extras never reach another's tree.
    """
    requested: dict[str, set[str]] = {}
    for item in items:
        source = item.get("source")
        if not isinstance(source, dict):
            continue
        path = source.get("virtual", source.get("editable"))
        if not isinstance(path, str) or _folder(path) != _folder(app_rel):
            continue
        lists = [item.get("dependencies")]
        for field in ("optional-dependencies", "dev-dependencies"):
            table = item.get(field)
            lists += list(table.values()) if isinstance(table, dict) else []
        for deps in lists:
            for dep, _version, extras in _toml_dependencies(deps):
                requested.setdefault(dep, set()).update(extras)
    return requested


def _toml_tree(
    name: str,
    text: str,
    app_rel: str,
    direct: set[str],
    private: frozenset[tuple[str, str]] = frozenset(),
) -> LockTree:
    """Walks a `uv.lock` or `poetry.lock` from its `[[package]]` dependency lists.

    A node is an entry's index, or `index[extra]` for a uv entry's requested
    extra, whose children are that `[package.optional-dependencies]` list.
    """
    items = _toml_packages(name, text)
    by_name: dict[str, list[str]] = {}
    for index, item in enumerate(items):
        by_name.setdefault(pep503(item["name"]), []).append(str(index))

    def children(node: str) -> list[str]:
        index, _, extra = node.partition("[")
        item = items[int(index)]
        deps = item.get("dependencies")
        if extra:
            optional = item.get("optional-dependencies")
            deps = optional.get(extra[:-1]) if isinstance(optional, dict) else None
        found: dict[str, None] = {}
        for dep, version, extras in _toml_dependencies(deps):
            for n in by_name.get(dep, []):
                if version in (None, items[int(n)]["version"]):
                    found.update(dict.fromkeys([n, *(f"{n}[{e}]" for e in extras)]))
                    if len(found) > LOCK_TREE_MAX_EDGES:
                        raise ValueError(f"more than {LOCK_TREE_MAX_EDGES} dependency edges")
        return list(found)

    requested = _uv_project_extras(items, app_rel) if name == "uv.lock" else {}
    starts: dict[str, list[str]] = {}
    for d in direct:
        nodes = by_name.get(pep503(d), [])
        extras = sorted(requested.get(pep503(d), ()))
        starts[d] = [*nodes, *(f"{n}[{e}]" for n in nodes for e in extras)]
    return _walk(
        starts,
        children,
        lambda node: _toml_registry_entry(name, items[int(node.partition("[")[0])]),
        private,
    )


# ---------------------------------------------------------------- pnpm, yarn, PDM, Pipfile

PNPM_DEPENDENCY_LISTS = ("dependencies:", "optionalDependencies:")
YARN_DEPENDENCY_LISTS = ("dependencies:", "optionalDependencies:")
YARN_PAIR_RE = re.compile(r"""^("[^"]+"|'[^']+'|[^\s:"']+):?\s+(.+)$""")
PDM_NOT_REGISTRY = ("git", "path", "url", "editable")
PIPFILE_NOT_REGISTRY = ("git", "path", "file", "editable")


def _pnpm_lock_version_text(lines: list[str]) -> str | None:
    """Gives a `pnpm-lock.yaml` `lockfileVersion` as written, or None when it has none."""
    for line in lines:
        if line.startswith("lockfileVersion:"):
            return _unquote(line.partition(":")[2])
    return None


def _pnpm_lock_version(lines: list[str]) -> float | None:
    """Gives a `pnpm-lock.yaml` `lockfileVersion`, or None when it has none."""
    text = _pnpm_lock_version_text(lines)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError("pnpm-lock.yaml: lockfileVersion is not a number") from None


def direct_only_reason(name: str, text: str) -> str | None:
    """Says why a supported lockfile gave no tree (AUDIT-SAFE-INSTALL-AC02).

    Args:
        name: The lockfile name.
        text: The lockfile text, for which `transitive_packages` gave None.

    Returns:
        The reason for an npm lock with no v2 `packages` tree or a pnpm lock
        below v6 or with no `lockfileVersion`; None for another lockfile.
    """
    if name in NPM_LOCKS:
        return "npm lockfile has no v2 packages tree"
    if name != "pnpm-lock.yaml":
        return None
    version = _pnpm_lock_version_text(text.splitlines())
    if version is None:
        return "pnpm lockfileVersion unknown"
    return f"pnpm lockfileVersion {version} (below 6)"


def _pnpm_entries(lines: list[str], section: str) -> dict[str, dict[str, str]]:
    """Reads the `packages:` (v6) or `snapshots:` (v9) entries.

    Returns:
        Each entry key mapped to its `dependencies` and
        `optionalDependencies` names and raw values.
    """
    entries: dict[str, dict[str, str]] = {}
    inside = in_lists = False
    entry: dict[str, str] | None = None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = _indent(line)
        if indent == 0:
            inside, entry = stripped == section, None
        elif inside and indent == 2:
            key = stripped.removesuffix("{}").rstrip().removesuffix(":")
            entry, in_lists = entries.setdefault(_unquote(key), {}), False
        elif entry is not None and indent == 4:
            in_lists = stripped in PNPM_DEPENDENCY_LISTS
        elif entry is not None and in_lists and indent == 6:
            package, _, value = stripped.partition(":")
            entry[_unquote(package)] = _unquote(value)
    return entries


def _pnpm_key(node: str) -> tuple[str, str] | None:
    """Gives a pnpm entry key's `(name, version)`, or None for a non-registry one."""
    spec = node.removeprefix("/").split("(", 1)[0]
    at = spec.rfind("@")
    version = registry_value(spec[at + 1 :]) if at > 0 else None
    return (spec[:at], version) if version else None


def _pnpm_tree(
    text: str, app_rel: str, direct: set[str], private: frozenset[tuple[str, str]] = frozenset()
) -> LockTree | None:
    """Walks a `pnpm-lock.yaml` v6 or later; None below v6 (AUDIT-TRANSITIVE-AC02, AC04).

    `private` keys are neither listed nor walked through (AUDIT-PRIVATE-AC01, AC02).
    """
    lines = text.splitlines()
    version = _pnpm_lock_version(lines)
    if version is None or version < 6:
        return None
    snapshots = any(line.rstrip() == "snapshots:" for line in lines)
    entries = _pnpm_entries(lines, "snapshots:" if snapshots else "packages:")
    prefix = "" if snapshots else "/"

    def node(package: str, value: str) -> str:
        return value if value in entries else f"{prefix}{package}@{value}"

    importer = _pnpm_importer(lines, app_rel or ".")
    starts = {d: [node(d, importer[d])] for d in direct if d in importer}
    return _walk(
        starts,
        lambda n: [node(p, v) for p, v in sorted(entries[n].items())],
        lambda n: _pnpm_key(n) if n in entries else None,
        private,
    )


@dataclass
class _YarnEntry:
    """One `yarn.lock` entry: its header specs, version, source and child specs."""

    specs: list[str]
    version: str | None = None
    source: str | None = None
    children: list[str] = dataclass_field(default_factory=list)


def _yarn_spec(spec: str) -> str:
    """Normalizes a yarn spec as `read_yarn_lock` does (`name@npm:range` -> `name@range`)."""
    return spec.strip().strip("\"'").replace("@npm:", "@")


def _yarn_pair(text: str) -> tuple[str, str] | None:
    """Splits a v1 (`name "value"`) or berry (`name: value`) line."""
    match = YARN_PAIR_RE.match(text)
    return (_unquote(match.group(1)), _unquote(match.group(2))) if match else None


def _yarn_child(package: str, value: str) -> str:
    """Gives the spec a dependency line resolves to; a `patch:` goes to its npm package."""
    if value.startswith("patch:"):
        return _yarn_spec(value.removeprefix("patch:").split("#", 1)[0].replace("%3A", ":"))
    return _yarn_spec(f"{package}@{value}")


def _yarn_entries(text: str) -> list[_YarnEntry]:
    """Reads the entries of a `yarn.lock` (v1 or berry) with a line parser."""
    entries: list[_YarnEntry] = []
    entry: _YarnEntry | None = None
    in_lists = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = _indent(line)
        if indent == 0:
            entry = None
            if stripped.endswith(":") and stripped != "__metadata:":
                entry = _YarnEntry([_yarn_spec(s) for s in stripped[:-1].split(",")])
                entries.append(entry)
        elif entry is not None and indent == 2:
            in_lists = stripped in YARN_DEPENDENCY_LISTS
            pair = _yarn_pair(stripped)
            if pair and pair[0] == "version":
                entry.version = pair[1]
            elif pair and pair[0] in ("resolved", "resolution"):
                entry.source = pair[1]
        elif entry is not None and in_lists and indent == 4 and (pair := _yarn_pair(stripped)):
            entry.children.append(_yarn_child(*pair))
    return entries


def _yarn_name(spec: str) -> str:
    """Gives the package name of a normalized `name@range` spec."""
    return spec[: spec.find("@", 1)] if spec.find("@", 1) > 0 else spec


def _yarn_key(entry: _YarnEntry) -> tuple[str, str] | None:
    """Gives a yarn entry's `(name, version)`, or None when not a registry one."""
    version = registry_value(entry.version or "")
    ranges = [spec[spec.find("@", 1) + 1 :] for spec in entry.specs if spec.find("@", 1) > 0]
    source = entry.source
    if not version or len(ranges) != len(entry.specs) or not all(map(registry_value, ranges)):
        return None
    if source is not None and "/-/" not in source and "@npm:" not in source:
        return None
    name = source[: source.find("@npm:")] if source and "@npm:" in source else ""
    return (name or _yarn_name(entry.specs[0])), version


def _yarn_tree(
    text: str, resolved: Mapping[str, str], private: frozenset[tuple[str, str]] = frozenset()
) -> LockTree:
    """Walks a `yarn.lock` from the entries of each direct dependency's resolved version."""
    entries = _yarn_entries(text)
    by_spec = {spec: str(i) for i, entry in enumerate(entries) for spec in entry.specs}
    by_version: dict[tuple[str, str | None], list[str]] = {}
    for i, entry in enumerate(entries):
        for name in dict.fromkeys(map(_yarn_name, entry.specs)):
            by_version.setdefault((name, entry.version), []).append(str(i))
    starts = {name: by_version.get((name, version), []) for name, version in resolved.items()}
    return _walk(
        starts,
        lambda n: list(dict.fromkeys(by_spec[s] for s in entries[int(n)].children if s in by_spec)),
        lambda n: _yarn_key(entries[int(n)]),
        private,
    )


def _pdm_key(item: dict[str, Any]) -> tuple[str, str] | None:
    """Gives a `pdm.lock` entry's `(name, version)`, or None when not a registry one."""
    version = registry_value(str(item["version"]))
    if any(item.get(k) for k in PDM_NOT_REGISTRY) or not version:
        return None
    return pep503(str(item["name"])), version


def _pdm_extras(item: dict[str, Any]) -> set[str]:
    """Gives the extras a `pdm.lock` entry is locked for (empty for the plain entry)."""
    extras = item.get("extras")
    return {pep503(e) for e in extras if isinstance(e, str)} if isinstance(extras, list) else set()


def _pdm_tree(
    text: str,
    direct: set[str],
    extras: Mapping[str, set[str]],
    private: frozenset[tuple[str, str]] = frozenset(),
) -> LockTree:
    """Walks a `pdm.lock` from its PEP 508 `dependencies` lists.

    A requirement reaches the plain entries of its name and the entries
    locked for one of the extras it requests.
    """
    from specone.stack.python import parse_requirement_extras  # lazy: python imports this module

    items = _toml_packages("pdm.lock", text)
    by_name: dict[str, list[int]] = {}
    for index, item in enumerate(items):
        by_name.setdefault(pep503(item["name"]), []).append(index)

    entry_extras = [_pdm_extras(item) for item in items]
    cache: dict[tuple[str, frozenset[str]], list[str]] = {}

    def matches(name: str, wanted: frozenset[str]) -> list[str]:
        # Each (name, extras) pair is matched once, so repeated dependency
        # strings cost no extra scans (AUDIT-TRANSITIVE review F25).
        if (name, wanted) not in cache:
            cache[name, wanted] = [
                str(i)
                for i in by_name.get(name, [])
                if not entry_extras[i] or entry_extras[i] & wanted
            ]
        return cache[name, wanted]

    def children(node: str) -> list[str]:
        deps = items[int(node)].get("dependencies")
        pairs: dict[tuple[str, frozenset[str]], None] = {}
        for dep in (
            dict.fromkeys(d for d in deps if isinstance(d, str)) if isinstance(deps, list) else ()
        ):
            parsed = parse_requirement_extras(dep)
            if parsed:
                pairs[parsed[0], frozenset(parsed[2])] = None
        found: dict[str, None] = {}
        for name, wanted in pairs:
            found.update(dict.fromkeys(matches(name, wanted)))
        return list(found)

    starts = {d: matches(pep503(d), frozenset(extras.get(pep503(d), ()))) for d in direct}
    return _walk(starts, children, lambda node: _pdm_key(items[int(node)]), private)


def _pipfile_tree(
    text: str, direct: set[str], private: frozenset[tuple[str, str]] = frozenset()
) -> LockTree:
    """Lists a `Pipfile.lock`'s registry entries the Pipfile does not name, with no parents.

    Spec: AUDIT-TRANSITIVE-AC05. The file records no dependency links.
    """
    named = {pep503(d) for d in direct}
    found: LockTree = {}
    for package, info in _pipfile_entries(text):
        if not isinstance(info, dict) or any(info.get(k) for k in PIPFILE_NOT_REGISTRY):
            continue
        locked = info.get("version")
        version = registry_value(locked.lstrip("=")) if isinstance(locked, str) else None
        key = (pep503(package), version or "")
        if version and pep503(package) not in named and key not in private:
            found.setdefault(key, set())
    return found


# ---------------------------------------------------------------- bun.lock, pylock.toml

# `bun.lock` is JSON with `//` and `/* */` comments and trailing commas; both
# are dropped outside strings before `json` reads it (MORE-LOCKFILES-AC02).
# An unclosed string or comment is taken to its line or file end, so each
# start is scanned once (linear time); `json` then refuses the text.
JSONC_COMMENT_RE = re.compile(r'("(?:[^"\\\n]|\\.)*"?)|//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)')
JSONC_COMMA_RE = re.compile(r'("(?:[^"\\\n]|\\.)*"?)|,(?=\s*[}\]])')
BUN_LOCK_VERSIONS = (0, 1)
PYLOCK_NOT_REGISTRY = ("vcs", "directory", "archive")


@functools.lru_cache(maxsize=2)
def _bun_data(text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Gives a `bun.lock`'s `workspaces` and `packages` objects.

    Cached by text, so an audit's readers parse one lockfile once; callers
    only read the result (MORE-LOCKFILES-AC02).

    Raises:
        ValueError: When the text is not JSON even with trailing commas and
            comments allowed, `lockfileVersion` is not 0 or 1, or
            `workspaces` or `packages` is not an object (MORE-LOCKFILES-AC04).
    """
    plain = JSONC_COMMENT_RE.sub(lambda m: m.group(1) or "", text)
    plain = JSONC_COMMA_RE.sub(lambda m: m.group(1) or "", plain)
    data = json.loads(plain)
    if not isinstance(data, dict):
        raise ValueError("bun.lock is not a JSON object")
    version = data.get("lockfileVersion")
    if isinstance(version, bool) or version not in BUN_LOCK_VERSIONS:
        raise ValueError(f"bun.lock: unknown lockfileVersion {version!r}")
    workspaces, packages = data.get("workspaces", {}), data.get("packages", {})
    if not isinstance(workspaces, dict) or not isinstance(packages, dict):
        raise ValueError("bun.lock: workspaces or packages is not an object")
    return workspaces, packages


def _bun_segments(key: str) -> list[str]:
    """Splits a `bun.lock` package key into names; `@scope/name` is one."""
    parts = key.split("/")
    found: list[str] = []
    while parts:
        part = parts.pop(0)
        if part.startswith("@") and parts:
            part = f"{part}/{parts.pop(0)}"
        found.append(part)
    return found


def _bun_key(entry: object) -> tuple[str, str] | None:
    """Gives a `bun.lock` entry's `(name, version)`, or None when not a registry one."""
    spec = entry[0] if isinstance(entry, list) and entry else None
    if not isinstance(spec, str):
        return None
    at = spec.rfind("@")
    version = registry_value(spec[at + 1 :]) if at > 0 else None
    return (spec[:at], version) if version else None


def _bun_workspace(workspaces: dict[str, Any], app_rel: str) -> str | None:
    """Gives the name of the workspace at the app folder, or None."""
    workspace = workspaces.get(app_rel)
    name = workspace.get("name") if isinstance(workspace, dict) else None
    return name if isinstance(name, str) and name else None


def _bun_direct_key(packages: dict[str, Any], workspace: str | None, name: str) -> str | None:
    """Gives the key a direct dependency reads: `<workspace>/<name>`, else `<name>`."""
    if workspace is not None and f"{workspace}/{name}" in packages:
        return f"{workspace}/{name}"
    return name if name in packages else None


def read_bun_lock(text: str, app_rel: str, names: Sequence[str]) -> dict[str, str]:
    """Reads the direct versions of one app from a `bun.lock`.

    Spec: MORE-LOCKFILES-AC02. A dependency reads the key
    `<workspace name>/<name>` when it exists, else `<name>`; an app folder
    missing from `workspaces` reads top-level keys only.

    Args:
        text: The lockfile text.
        app_rel: The app folder relative to the lockfile's folder.
        names: The app's dependency names.

    Returns:
        Names mapped to their locked versions; "" for an entry that is not a
        registry one (FIX-DEPS-INIT-AC02).

    Raises:
        ValueError: When the lockfile cannot be parsed.
    """
    workspaces, packages = _bun_data(text)
    workspace = _bun_workspace(workspaces, app_rel)
    found: dict[str, str] = {}
    for name in names:
        key = _bun_direct_key(packages, workspace, name)
        if key is not None:
            entry = _bun_key(packages[key])
            found[name] = entry[1] if entry else ""
    return found


def bun_aliases(text: str, app_rel: str) -> dict[str, str]:
    """Maps each npm alias key the app reads in a `bun.lock` to its real name.

    Spec: AUDIT-INPUTS-AC01, MORE-LOCKFILES-AC02. The workspace's own key
    wins over the top-level one, as in `read_bun_lock`.

    Raises:
        ValueError: When the lockfile cannot be parsed.
    """
    workspaces, packages = _bun_data(text)
    workspace = _bun_workspace(workspaces, app_rel)
    found: dict[str, str] = {}
    for key in packages:
        segments = _bun_segments(key)
        alias = segments[-1]
        if _bun_direct_key(packages, workspace, alias) != key:
            continue
        entry = _bun_key(packages[key])
        if entry is not None and entry[0] != alias:
            found[alias] = entry[0]
    return found


def _bun_private(
    text: str, public: frozenset[str], app_rel: str
) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """Gives a `bun.lock`'s private keys and the alias keys the app reads.

    The second item of a registry entry is its registry: `""` records none.
    """
    workspaces, packages = _bun_data(text)
    workspace = _bun_workspace(workspaces, app_rel)
    found: set[tuple[str, str]] = set()
    aliases: set[tuple[str, str]] = set()
    for key, value in packages.items():
        entry = _bun_key(value)  # a list when not None
        registry = value[1] if entry is not None and len(value) > 1 else None
        if entry is None or not (isinstance(registry, str) and registry):
            continue
        if _private_url(registry, public):
            found.add(entry)
            alias = _bun_segments(key)[-1]
            if _bun_direct_key(packages, workspace, alias) == key:
                aliases.add((alias, entry[1]))
    return found, aliases


def _bun_tree(
    text: str, app_rel: str, direct: set[str], private: frozenset[tuple[str, str]] = frozenset()
) -> LockTree:
    """Walks a `bun.lock` from each direct dependency's key (MORE-LOCKFILES-AC02).

    A child `c` of key `a/b` resolves at `a/b/c`, then `a/c`, then `c`.
    """
    workspaces, packages = _bun_data(text)
    workspace = _bun_workspace(workspaces, app_rel)

    def resolve(key: str, child: str) -> str | None:
        segments = _bun_segments(key)
        for depth in range(len(segments), -1, -1):
            path = "/".join([*segments[:depth], child])
            if path in packages:
                return path
        return None

    def children(key: str) -> list[str]:
        entry = packages[key]  # a registry entry: a list
        info = entry[2] if len(entry) > 2 and isinstance(entry[2], dict) else {}
        names: set[str] = set()
        for field in NPM_DEPENDENCY_LISTS:
            table = info.get(field)
            if isinstance(table, dict):
                names.update(table)
        return [found for n in sorted(names) if (found := resolve(key, n)) is not None]

    starts = {
        d: [key] for d in direct if (key := _bun_direct_key(packages, workspace, d)) is not None
    }
    return _walk(starts, children, lambda key: _bun_key(packages[key]), private)


def _pylock_packages(text: str) -> list[dict[str, Any]]:
    """Gives a `pylock.toml`'s `[[packages]]` tables that have a string name.

    Raises:
        ValueError: When the text is not TOML, has no string `lock-version`,
            its major `lock-version` is not 1 (PEP 751) or `packages` is not
            an array (MORE-LOCKFILES-AC04).
    """
    data = tomllib.loads(text)
    version = data.get("lock-version")
    if not isinstance(version, str):
        raise ValueError("pylock.toml: no lock-version")
    if version.split(".", 1)[0].strip() != "1":
        raise ValueError(f"pylock.toml: unknown lock-version {version}")
    packages = data.get("packages", [])
    if not isinstance(packages, list):
        raise ValueError("pylock.toml: [[packages]] is not an array of tables")
    return [p for p in packages if isinstance(p, dict) and isinstance(p.get("name"), str)]


def _pylock_key(item: dict[str, Any]) -> tuple[str, str] | None:
    """Gives a `pylock.toml` entry's `(name, version)`, or None when not a registry one."""
    version = item.get("version")
    if any(k in item for k in PYLOCK_NOT_REGISTRY) or not isinstance(version, str):
        return None
    if "index" not in item and any("path" in f for f in _pylock_files(item)):
        return None  # a local sdist or wheel file, not from a registry
    return (pep503(item["name"]), version) if registry_value(version) else None


def _pylock_files(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Gives a `pylock.toml` entry's `sdist` and `wheels` tables."""
    sdist, wheels = item.get("sdist"), item.get("wheels")
    files = [sdist, *(wheels if isinstance(wheels, list) else [])]
    return [f for f in files if isinstance(f, dict)]


def _pylock_sources(item: dict[str, Any]) -> list[object]:
    """Gives a `pylock.toml` entry's recorded sources: `index`, else its file URLs."""
    if "index" in item:
        return [item["index"]]
    return [f["url"] for f in _pylock_files(item) if "url" in f]


def _pylock_tree(
    text: str, direct: set[str], private: frozenset[tuple[str, str]] = frozenset()
) -> LockTree:
    """Lists a `pylock.toml`'s registry entries the app does not name, with no parents.

    Spec: MORE-LOCKFILES-AC03. Markers are not evaluated: every version is listed.
    """
    named = {pep503(d) for d in direct}
    found: LockTree = {}
    for item in _pylock_packages(text):
        key = _pylock_key(item)
        if key is not None and key[0] not in named and key not in private:
            found.setdefault(key, set())
    return found


# ---------------------------------------------------------------- Go module graph


def _go_node(node: str) -> tuple[str, str] | None:
    """Gives a `go mod graph` node's `(path, version)`; None for the main module."""
    path, at, version = node.rpartition("@")
    return (path, version) if at and path else None


def go_graph_via(text: str, direct: Mapping[str, str], indirect: set[str]) -> dict[str, list[str]]:
    """Names the direct requirements that pull in each `// indirect` module.

    Spec: AUDIT-TRANSITIVE-AC06. The walk starts at each direct module's
    `path@<go.mod version>` node and follows the graph edges node by node.

    Args:
        text: The `go mod graph` output (`<from> <to>` per line).
        direct: The direct module paths mapped to their go.mod versions.
        indirect: The `// indirect` module paths.

    Returns:
        Each indirect module mapped to the sorted direct paths whose node
        reaches a node of that module's path (`[]` when none does).

    Raises:
        ValueError: When the output has more than `LOCK_TREE_MAX_EDGES` lines
            or the walk visits more than that many edges.
    """
    edges: dict[str, list[str]] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if number > LOCK_TREE_MAX_EDGES:
            raise ValueError(f"more than {LOCK_TREE_MAX_EDGES} graph lines")
        words = line.split()
        if len(words) == 2:
            edges.setdefault(words[0], []).append(words[1])
    starts = {path: [f"{path}@{version}"] for path, version in direct.items()}
    tree = _walk(starts, lambda node: edges.get(node, []), _go_node)
    via: dict[str, set[str]] = {module: set() for module in indirect}
    for (path, _version), parents in tree.items():
        if path in via:
            via[path] |= parents
    return {module: sorted(parents) for module, parents in via.items()}
