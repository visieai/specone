"""`specone audit`: dependency vulnerabilities and the security report (spec: CLI-AUDIT).

The deterministic half of `/specone:security`. `specone audit` checks every
resolved dependency version from stack detection (CLI-STACK) against the
OSV database (AC01). `specone audit --sarif PATH --input FILE` checks the
security reviewer's code findings and the user's waivers and writes one
SARIF 2.1.0 report with the code findings and the advisories (AC02); the
finding checks and the SARIF mapping are CLI-FINDINGS' own.

Network access goes only through `http_fetch`, only to `OSV_API`, with the
standard library (D0003, D0019 amendment). Tests pass a fake transport.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import tomllib
import urllib.parse
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import specone.findings as findings
from specone import __version__
from specone.audit_checks import CHECK_ID_RE, Checks, run_checks
from specone.command import (
    Result,
    SpeconeError,
    Subparsers,
    UsageError,
    add_command,
    global_flags,
)
from specone.findings import FieldError
from specone.metrics import METRICS_FILE
from specone.project import Project, load_toml, skill_ref
from specone.secrets import (
    config_warning,
    current_rules,
    find_program,
    is_secret,
    mask_secret_values,
    read_bounded,
)
from specone.spec import SARIF_NAME
from specone.stack import locks
from specone.stack.detect import apps_from_config, detect
from specone.stack.files import (
    AppFiles,
    ReadError,
    find_up,
    list_files,
    pep503,
    read_text,
    root_rel,
)
from specone.stack.go import GO_MOD, GO_VERSION_MAX, directives
from specone.stack.locks import LockTree, go_graph_via, transitive_packages
from specone.stack.model import AppStack, Dependency, Detection
from specone.stack.node import app_in_lock_folder
from specone.stack.python import (
    as_table,
    logical_lines,
    pep508_items,
    read_pyproject,
    requirement_files,
)
from specone.state import STATE_FILE, local_file, locked, write_json_atomic, write_text_atomic

SCHEMA = "specone.audit/1"
OSV_API = "https://api.osv.dev/v1"
OSV_HOST = "https://api.osv.dev"
OSV_VULN_URL = "https://osv.dev/vulnerability/"
ECOSYSTEMS: dict[str, str] = {"python": "PyPI", "node": "npm", "go": "Go"}
BATCH_MAX = 1000
MAX_PAGES = 50  # pages per query; more is an unexpected answer, never a hang
# A version a registry publishes: starts with a digit (an optional `v`), no `:`
# `/` or `@`, so git URLs, `file:`/`link:` paths and aliases are never sent (D0019).
REGISTRY_VERSION_RE = re.compile(r"^v?\d[0-9A-Za-z.+!_-]*$")
URL_USERINFO_RE = re.compile(r"(?<=://)[^/@\s]+@")
WORKERS = 8
# The files in a spec folder that `--sarif` must never overwrite (CLI-HARDENING-AC01).
SPEC_FILE_NAMES = frozenset({SARIF_NAME, STATE_FILE, METRICS_FILE, "spec.md"})
TIMEOUT_SECONDS = 30
MAX_BODY = 16 * 1024 * 1024
LEVELS = ("critical", "high", "medium", "low", "unknown")
MALICIOUS_PREFIX = "MAL-"  # an OSV record of a known malicious package version
DATABASE_LEVELS: dict[str, str] = {
    "critical": "critical",
    "high": "high",
    "moderate": "medium",
    "medium": "medium",
    "low": "low",
}
FINDING_SEVERITY: dict[str, str] = {
    "critical": "blocker",
    "high": "major",
    "medium": "minor",
    "low": "nit",
    "unknown": "major",  # an unrated advisory is never shown as harmless (design Q1)
}
WAIVER_FIELDS = ("id", "by", "reason")
# WAIVER-STORE: advisory waivers kept between runs, each until an expiry date.
WAIVER_FILE = ".specone/audit-waivers.toml"
WAIVER_HEADER = "# Written by specone audit; edit until or delete entries by hand."
WAIVER_KEYS = ("id", "by", "reason", "at", "until")
WAIVER_DAYS = 30
WAIVER_MAX = 1024 * 1024
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
WAIVER_HEAD_RE = re.compile(r"^\s*\[\[\s*waivers\s*\]\]")
# WAIVER-HUMAN: `specone audit waive`, run only by the owner, stores one advisory waiver.
WAIVE_SCHEMA = "specone.audit-waive/1"
# An OSV advisory ID of an audited ecosystem: a known prefix, then at least one letter or digit.
ADVISORY_ID_RE = re.compile(
    r"(?:GHSA|CVE|PYSEC|GO|RUSTSEC|MAL|OSV)-(?=[A-Za-z0-9._:-]*[A-Za-z0-9])[A-Za-z0-9._:-]+"
)
PLACEHOLDER_RE = re.compile(r"<[^<>\s][^<>]*>")  # a `<reason>` left in the typed words
VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+)*)(?:[-.]?(a|alpha|b|beta|c|rc|pre|preview)[.-]?(\d*))?$")
PRE_RANK: dict[str, int] = {"a": 0, "alpha": 0, "b": 1, "beta": 1}

Fetch = Callable[[str, str, object], object]
# (app name, `node` or `python`) -> (root-relative lockfile, its tree) (AUDIT-TRANSITIVE-AC01)
Trees = dict[tuple[str, str], tuple[str, LockTree]]
TREE_LOCKS = (
    "npm-shrinkwrap.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lock",
    "uv.lock",
    "poetry.lock",
    "pdm.lock",
    "Pipfile.lock",
    "pylock.toml",
)
# Lockfiles that record npm aliases (AUDIT-INPUTS-AC01, MORE-LOCKFILES-AC01, AC02).
ALIAS_LOCKS = (*locks.NPM_LOCKS, "bun.lock")
# `go mod graph` runs offline, with no workspace, no toolchain switch, no user
# `go env -w` file, no VCS fetch and no private or insecure module patterns
# (AUDIT-TRANSITIVE-AC06).
GO_GRAPH_ENV = {
    "GOPROXY": "off",
    "GOWORK": "off",
    "GOFLAGS": "",
    "GOTOOLCHAIN": "local",
    "GOENV": "off",
    "GOVCS": "*:off",
    "GOPRIVATE": "",
    "GONOPROXY": "",
    "GONOSUMDB": "",
    "GOINSECURE": "",
}
GO_GRAPH_TIMEOUT = 30
# The most `go mod graph` output read; more counts as unavailable (AUDIT-TRANSITIVE-AC07).
GO_GRAPH_MAX_BYTES = 16 * 1024 * 1024
GO_GRAPH_CHUNK = 64 * 1024
# The most of the time limit kept for waiting for a killed `go`, so it leaves no
# process behind and the wait stays inside the limit (AUDIT-TRANSITIVE-AC08).
GO_REAP_TIMEOUT = 1
# The longest error text a `lock_tree_unreadable` warning repeats.
TREE_REASON_MAX = 200


class OsvError(Exception):
    """The OSV database could not be reached or gave an unexpected answer."""


@dataclass(frozen=True, order=True)
class Query:
    """One package version to check.

    Attributes:
        ecosystem: The OSV ecosystem (`PyPI`, `npm` or `Go`).
        name: The package name (PEP 503 normalized for PyPI; the module path
            for Go).
        version: The resolved version.
    """

    ecosystem: str
    name: str
    version: str


# ---------------------------------------------------------------- collect


def registry_version(version: str) -> bool:
    """Tells whether a resolved version is a registry version OSV can check (D0019)."""
    return bool(REGISTRY_VERSION_RE.match(version))


def _masked(value: object) -> object:
    """Strips URL user info and known secret values from a shown value."""
    if not isinstance(value, str):
        return value
    return mask_secret_values(URL_USERINFO_RE.sub("***@", value))


PRIVATE_REASON = "private registry"
PUBLIC_REGISTRIES_ERROR = (
    "[audit] public_registries must be a list of host names, such as"
    ' ["npm.example.com"] (no scheme, path, port, `@`, `*` or spaces)'
)
HOST_FORBIDDEN = re.compile(r"[/:@*\s]")
PrivateKeys = dict[tuple[str, str], frozenset[tuple[str, str]]]


def public_hosts(config: Mapping[str, Any]) -> frozenset[str]:
    """Gives the public registry hosts: the built-in ones plus `[audit] public_registries`.

    Spec: PRIVATE-REGISTRY-AC03. Entries are lower-cased.

    Raises:
        SpeconeError: When the value is not a list of plain host names.
    """
    table = config.get("audit")
    value = table.get("public_registries") if isinstance(table, dict) else None
    if value is None:
        return locks.PUBLIC_HOSTS
    if not isinstance(value, list) or not all(
        isinstance(h, str) and h and not HOST_FORBIDDEN.search(h) for h in value
    ):
        raise SpeconeError(PUBLIC_REGISTRIES_ERROR)
    return locks.PUBLIC_HOSTS | {h.lower() for h in value}


PRIVATE_PACKAGES_ERROR = (
    "[audit] private_packages must be a list of package names, such as"
    ' ["@acme/*", "acme-core"] (no empty name, space or `,`; `*` only as the last'
    " character and never alone)"
)
NAME_FORBIDDEN = re.compile(r"[\s,]")


def private_packages(config: Mapping[str, Any]) -> tuple[str, ...]:
    """Reads `[audit] private_packages`: names never sent to OSV (AUDIT-PRIVATE-AC01).

    Raises:
        SpeconeError: When the value is not a list of names, or a name is
            empty, holds whitespace or a `,`, or has a `*` that is not its
            last character (or is `*` alone).
    """
    table = config.get("audit")
    value = table.get("private_packages") if isinstance(table, dict) else None
    if value is None:
        return ()
    if not isinstance(value, list) or not all(
        isinstance(name, str)
        and name not in ("", "*")
        and not NAME_FORBIDDEN.search(name)
        and "*" not in name[:-1]
        for name in value
    ):
        raise SpeconeError(PRIVATE_PACKAGES_ERROR)
    return tuple(value)


def named_private(name: str, ecosystem: str, entries: Sequence[str]) -> bool:
    """Tells whether a package name matches an `[audit] private_packages` entry.

    Spec: AUDIT-PRIVATE-AC01. An entry ending in `*` matches every name that
    starts with the text before it; any other entry matches one exact name.
    npm and Go names match as written; Python names after PEP 503
    normalization of both sides.
    """
    for entry in entries:
        prefix = entry.endswith("*")
        want = entry[:-1] if prefix else entry
        have = name
        if ecosystem == "python":
            have, want = pep503(name), pep503(want)
        if have.startswith(want) if prefix else have == want:
            return True
    return False


# The project files whose registry or index settings `specone audit` reads
# (AUDIT-PRIVATE-AC02); secret files such as `.npmrc` are never among them.
PNPM_WORKSPACE = "pnpm-workspace.yaml"
PYPROJECT = "pyproject.toml"
# `-i` also takes its value attached (`-ihttps://...`), as pip's short options do.
INDEX_OPTION_RE = re.compile(
    r"(?:-i(?:\s*=\s*|\s*)|(?:--index-url|--extra-index-url)(?:\s*=\s*|\s+))(\S+)"
)


def _unquote(value: str) -> str:
    """Strips one pair of YAML quotes."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _pnpm_urls(text: str) -> list[str]:
    """Reads the top-level `registry` and `registries` values of `pnpm-workspace.yaml`.

    Raises:
        ValueError: For a `registries` value this small line reader does not
            know (a flow map, or a line with no `key: value`).
    """
    urls: list[str] = []
    block = False
    for raw in text.splitlines():
        line = "" if raw.lstrip().startswith("#") else raw.split(" #", 1)[0].rstrip()
        if not line.strip():
            continue
        if line[0] not in " \t":
            block = False
            key, _sep, value = line.partition(":")
            key = _unquote(key)
            if key == "registry" and value.strip():
                urls.append(_unquote(value))
            elif key == "registries":
                if value.strip():
                    raise ValueError("registries is not a block of `name: url` lines")
                block = True
        elif block:
            _name, sep, value = line.strip().partition(": ")
            if not sep:
                raise ValueError("registries holds a line with no `name: url`")
            urls.append(_unquote(value))
    return urls


def _requirement_urls(text: str) -> list[str]:
    """Reads the `-i`, `--index-url` and `--extra-index-url` values of a requirements file."""
    urls: list[str] = []
    for _number, raw in logical_lines(text):
        match = INDEX_OPTION_RE.match(raw.split(" #", 1)[0].strip())
        if match:
            urls.append(match.group(1))
    return urls


def _pyproject_urls(text: str) -> list[str]:
    """Reads the `[[tool.uv.index]]` and `[[tool.pdm.source]]` `url` values.

    Raises:
        ValueError: When the file is not TOML or a table has the wrong shape.
    """
    tool = tomllib.loads(text).get("tool", {})
    if not isinstance(tool, dict):
        raise ValueError("tool is not a table")
    urls: list[str] = []
    for name, key in (("uv", "index"), ("pdm", "source")):
        section = tool.get(name, {})
        items = section.get(key, []) if isinstance(section, dict) else None
        if not isinstance(items, list):
            raise ValueError(f"tool.{name}.{key} is not a list of tables")
        for item in items:
            if not isinstance(item, dict):
                raise ValueError(f"tool.{name}.{key} is not a list of tables")
            if "url" in item:
                urls.append(str(item["url"]))
    return urls


Settings = dict[tuple[str, str], tuple[list[str], list[str]]]


def private_settings(
    root: Path, files: frozenset[str], detection: Detection, public: frozenset[str]
) -> Settings:
    """Finds each app and ecosystem whose project config names a private registry or index.

    Spec: AUDIT-PRIVATE-AC02. Read in the app's folder and in the folder of
    the lockfile it uses: `pnpm-workspace.yaml` (node), the requirements
    files the stack reads and `pyproject.toml` (python). A URL is private
    when it has no `http`/`https` host or its host is not public. A file
    that exists but cannot be read or parsed counts as private (fail
    closed). Only hosts are looked at; no URL is kept or shown.

    Returns:
        `(app, ecosystem)` to (the files that named a private setting, the
        files that could not be read), for the private ones only.
    """
    found: Settings = {}
    for app in detection.apps:
        for ecosystem in ("node", "python"):
            deps = [d for d in app.dependencies if d.ecosystem == ecosystem]
            if not deps:
                continue
            folders = [app.path]
            lock = _used_lock(app, deps)
            folder = lock.rpartition("/")[0] or "." if lock else app.path
            if folder not in folders:
                folders.append(folder)
            named: list[str] = []
            unread: list[str] = []
            for where in folders:
                prefix = "" if where == "." else f"{where}/"
                names = {f[len(prefix) :] for f in files if f.startswith(prefix)}
                names = {n for n in names if "/" not in n} | _hidden_names(root, prefix)
                if ecosystem == "node":
                    candidates = [PNPM_WORKSPACE] if PNPM_WORKSPACE in names else []
                else:
                    # Included files too (AUDIT-INPUTS-AC02): every file the stack reads.
                    reader = AppFiles(root, app.name, where, files)
                    for rel, _group, text in requirement_files(reader)[0]:
                        if any(locks.url_host(u) not in public for u in _requirement_urls(text)):
                            named.append(root_rel(where, rel))
                    unread += [path for path, _reason in reader.invalid]
                    unread += reader.unread_includes
                    candidates = [PYPROJECT] if PYPROJECT in names else []
                for name in candidates:
                    rel = f"{prefix}{name}"
                    try:
                        text = read_text(root / rel)
                        reader_of = _pnpm_urls if name == PNPM_WORKSPACE else _pyproject_urls
                        urls = reader_of(text)
                    except (ReadError, ValueError):
                        unread.append(rel)
                        continue
                    if any(locks.url_host(url) not in public for url in urls):
                        named.append(rel)
            if named or unread:
                found[(app.name, ecosystem)] = (sorted({*named, *unread}), unread)
    return found


def _hidden_names(root: Path, prefix: str) -> set[str]:
    """The setting files in a folder that `[secrets] files` hides (SECRET-LIST-AC07).

    They are never opened: `read_text` refuses them, so each counts as
    unreadable and its ecosystem's packages are withheld (fail closed).
    Only the folder's names are listed; no file is opened.
    """
    wanted = (PNPM_WORKSPACE, PYPROJECT)
    try:
        listed = os.listdir(root / prefix) if prefix else os.listdir(root)
    except OSError:
        return set()
    return {
        name
        for name in listed
        if (name in wanted or name.lower().startswith("requirements"))
        and is_secret(f"{prefix}{name}")
    }


GO_ENV_TIMEOUT = 10
GO_ENV_MAX_BYTES = 64 * 1024
GO_ENV_NOT_FOUND = "go not found; GOPRIVATE set with go env -w was not read"
GO_ENV_FAILED = (
    "GOPRIVATE could not be read from go env; no Go module was sent; set GOPRIVATE in the "
    "environment"
)


def go_env_private() -> tuple[str | None, str | None]:
    """Reads `GOPRIVATE` with `go env GOPRIVATE` (AUDIT-PRIVATE-AC03).

    `go` comes from `find_program`, runs with list arguments and no shell in
    the system temp folder (no `go.mod` toolchain line applies), with
    `GOTOOLCHAIN=local` and `GOFLAGS=` added to the environment, stdin
    closed, stderr discarded, stdout capped at 64 KiB and a 10-second limit.

    Returns:
        `(value, None)` on success (trailing line end trimmed); `(None,
        GO_ENV_NOT_FOUND)` when `go` is not on `PATH`; `(None,
        GO_ENV_FAILED)` when the run fails, times out, prints too much or
        prints text that is not UTF-8.
    """
    program = find_program("go")
    if program is None:
        return None, GO_ENV_NOT_FOUND
    try:
        proc = subprocess.Popen(  # noqa: S603 - fixed argv: the PATH `go` and `env GOPRIVATE`
            [program, "env", "GOPRIVATE"],
            cwd=tempfile.gettempdir(),
            env={**os.environ, "GOTOOLCHAIN": "local", "GOFLAGS": ""},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, ValueError):
        return None, GO_ENV_FAILED
    deadline = time.monotonic() + GO_ENV_TIMEOUT
    found: list[bytes | None] = []
    reader = threading.Thread(
        target=lambda: found.append(_read_capped(proc, deadline, GO_ENV_MAX_BYTES)), daemon=True
    )
    reader.start()
    reader.join(max(0.0, deadline - GO_REAP_TIMEOUT - time.monotonic()))
    if reader.is_alive() or not found or found[0] is None:
        _end(proc, deadline)
        return None, GO_ENV_FAILED
    try:
        code = proc.wait(max(0.0, deadline - GO_REAP_TIMEOUT - time.monotonic()))
    except subprocess.TimeoutExpired:
        _end(proc, deadline)
        return None, GO_ENV_FAILED
    if proc.stdout is not None:
        proc.stdout.close()
    data = found[0]
    if code != 0:
        return None, GO_ENV_FAILED
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, GO_ENV_FAILED
    return text.removesuffix("\n").removesuffix("\r"), None


def _go_escape(pattern: str, index: int) -> tuple[str, int]:
    """Reads one character of a `[...]` class, as Go's `getEsc` does.

    Raises:
        ValueError: For a class character that is `-` or `]`, a trailing
            backslash, or a class that does not end.
    """
    if index >= len(pattern) or pattern[index] in "-]":
        raise ValueError("bad character class")
    if pattern[index] == "\\":
        index += 1
        if index >= len(pattern):
            raise ValueError("trailing backslash")
    if index + 1 >= len(pattern):
        raise ValueError("open character class")
    return pattern[index], index + 1


def _go_class(pattern: str, index: int) -> tuple[str, int]:
    """Turns the `[...]` class after `pattern[index - 1]` into a regular expression."""
    negate = index < len(pattern) and pattern[index] == "^"
    index += negate
    ranges: list[tuple[str, str]] = []
    while not (ranges and pattern[index] == "]"):
        low, index = _go_escape(pattern, index)
        high = low
        if pattern[index] == "-":
            high, index = _go_escape(pattern, index + 1)
        ranges.append((low, high))
    # A reversed range matches nothing in Go; it is not an error there.
    body = "".join(f"{re.escape(lo)}-{re.escape(hi)}" for lo, hi in ranges if lo <= hi)
    if negate:
        return (f"[^{body}]" if body else "(?s:.)"), index + 1
    return (f"[{body}]" if body else "(?!)"), index + 1


def _go_pattern(pattern: str) -> re.Pattern[str]:
    """Turns one Go `path.Match` pattern into a regular expression.

    Raises:
        ValueError: For a pattern Go's `path.Match` calls malformed.
    """
    out: list[str] = []
    index = 0
    while index < len(pattern):
        char = pattern[index]
        index += 1
        if char == "*":
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        elif char == "[":
            regex, index = _go_class(pattern, index)
            out.append(regex)
        elif char == "\\":
            if index >= len(pattern):
                raise ValueError("trailing backslash")
            out.append(re.escape(pattern[index]))
            index += 1
        else:
            out.append(re.escape(char))
    return re.compile("".join(out))


def go_private(
    environ: Mapping[str, str], origin: str = ""
) -> tuple[tuple[int, re.Pattern[str]], ...]:
    """Reads `GOPRIVATE`: each pattern with the number of path elements it covers.

    Spec: PRIVATE-REGISTRY-AC04 (`go help private`). Empty items are ignored.

    Args:
        environ: Where `GOPRIVATE` is read.
        origin: `"go env"` when the value came from `go env GOPRIVATE`
            (AUDIT-PRIVATE-AC03), named in the error.

    Raises:
        SpeconeError: When a pattern is malformed.
    """
    found: list[tuple[int, re.Pattern[str]]] = []
    # Go trims one trailing `/` from each item (`module.MatchPrefixPatterns`).
    items = [item.strip().removesuffix("/") for item in environ.get("GOPRIVATE", "").split(",")]
    for number, item in enumerate(items, start=1):
        if not item:
            continue
        try:
            found.append((item.count("/") + 1, _go_pattern(item)))
        except (ValueError, re.error) as err:
            where = " (from go env)" if origin else ""
            fix = "fix it with go env -w or set GOPRIVATE" if origin else "fix or unset GOPRIVATE"
            raise SpeconeError(
                f"GOPRIVATE item {number}{where} is not a valid pattern ({err}); {fix}"
            ) from err
    return tuple(found)


def _go_matches(path: str, patterns: Sequence[tuple[int, re.Pattern[str]]]) -> bool:
    """Tells whether a module path's leading elements match a `GOPRIVATE` pattern."""
    parts = path.split("/")
    return any(
        len(parts) >= size and regex.fullmatch("/".join(parts[:size])) is not None
        for size, regex in patterns
    )


def _withheld(
    keys: set[tuple[str, str]],
    ecosystem: str,
    setting: bool,
    recorded: frozenset[tuple[str, str]],
    named: Sequence[str],
) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """Splits the keys never sent: by a private setting with no recorded source, by name.

    Spec: AUDIT-PRIVATE-AC01, AC02.
    """
    by_setting = {key for key in keys if setting and key not in recorded}
    by_name = {key for key in keys if named_private(key[0], ecosystem, named)}
    return by_setting, by_name


def _trees(
    root: Path,
    detection: Detection,
    public: frozenset[str] = locks.PUBLIC_HOSTS,
    settings: Settings | None = None,
    named: Sequence[str] = (),
    unrecorded: list[dict[str, Any]] | None = None,
) -> tuple[Trees, list[dict[str, Any]], PrivateKeys]:
    """Reads the dependency tree of each app's lockfile in `TREE_LOCKS`.

    Spec: AUDIT-TRANSITIVE-AC01, AC02, AC04, AC05. The lockfile is the one the app's
    direct versions came from. Another lockfile gives no tree. A supported
    lockfile whose tree cannot be read, parsed or walked (or needs more than
    `LOCK_TREE_MAX_EDGES` edges) gives no tree and a `lock_tree_unreadable`
    warning: that app stays direct-only.

    Args:
        root: The project root.
        detection: The stack detection result.
        public: The public registry hosts (`public_hosts`).
        settings: The private settings per app and ecosystem
            (`private_settings`): every package with no recorded source is
            withheld, and the walk stops at it (AUDIT-PRIVATE-AC02).
        named: The `[audit] private_packages` entries: each match is
            withheld, and the walk stops at it (AUDIT-PRIVATE-AC01).
        unrecorded: When given, gets one `registry_unrecorded` warning per
            app and ecosystem with a withheld package, sorted by app path
            and ecosystem (AUDIT-PRIVATE-AC02).

    Returns:
        The trees by app and ecosystem, the `lock_tree_unreadable` warnings
        in the `warnings` shape, and the private registry keys per app and
        ecosystem (PRIVATE-REGISTRY-AC01, AC02), read from the same lockfile
        and never walked through.
    """
    trees: Trees = {}
    warnings: list[dict[str, Any]] = []
    private: PrivateKeys = {}
    settings = settings or {}
    counts: list[tuple[tuple[str, int], str, str | None, int]] = []
    for app in detection.apps:
        for ecosystem in ("node", "python"):
            deps = [d for d in app.dependencies if d.ecosystem == ecosystem]
            setting = (app.name, ecosystem) in settings
            direct_keys = {(d.name, d.resolved) for d in deps if d.resolved}
            lock_files = sorted(
                {
                    d.resolved_from
                    for d in deps
                    if d.resolved_from and d.resolved_from.rsplit("/", 1)[-1] in TREE_LOCKS
                }
            )
            if not lock_files:
                by_setting, by_name = _withheld(direct_keys, ecosystem, setting, frozenset(), named)
                if by_setting or by_name:
                    private[(app.name, ecosystem)] = frozenset(by_setting | by_name)
                if by_setting:
                    counts.append(
                        ((app.path, ecosystem == "python"), app.name, None, len(by_setting))
                    )
                continue
            lock = root_rel(app.path, lock_files[0])
            name = lock.rsplit("/", 1)[-1]
            app_rel = app_in_lock_folder(app.path, lock)
            by_setting = set()
            try:
                text = read_text(root / lock)
                entries = locks.private_entries(name, text, public, app_rel)
                private[(app.name, ecosystem)] = entries.direct
                # A source is recorded where specone reads one (any host).
                recorded = (
                    locks.private_entries(name, text, frozenset(), app_rel).direct
                    if setting
                    else frozenset()
                )

                names = {d.name for d in deps}
                options: dict[str, Any] = {
                    "resolved": {d.name: d.resolved for d in deps if d.resolved},
                    "extras": _requested_extras(root, app) if name == "pdm.lock" else None,
                }
                tree = transitive_packages(
                    name, text, app_rel, names, **options, private=entries.walk
                )
                by_setting, by_name = _withheld(
                    direct_keys | set(tree or {}), ecosystem, setting, recorded, named
                )
                extra = (by_setting | by_name) - entries.walk
                if extra:
                    private[(app.name, ecosystem)] = entries.direct | extra
                    if tree is not None:
                        tree = transitive_packages(
                            name, text, app_rel, names, **options, private=entries.walk | extra
                        )
            except (ReadError, ValueError, TypeError, RecursionError) as err:
                by_setting, by_name = _withheld(direct_keys, ecosystem, setting, frozenset(), named)
                if by_setting or by_name:  # fail closed: withheld when the lock cannot be read
                    private[(app.name, ecosystem)] = frozenset(by_setting | by_name)
                if by_setting:
                    counts.append(
                        ((app.path, ecosystem == "python"), app.name, lock, len(by_setting))
                    )
                reason = str(_masked(str(err).splitlines()[0] if str(err) else type(err).__name__))
                reason = reason[:TREE_REASON_MAX]
                warnings.append(
                    {
                        "code": "lock_tree_unreadable",
                        "app": app.name,
                        "files": [lock],
                        "message": f"{lock}: {reason}; checked direct dependencies only",
                    }
                )
                continue
            if by_setting:
                counts.append(((app.path, ecosystem == "python"), app.name, lock, len(by_setting)))
            if tree is not None:
                trees[(app.name, ecosystem)] = (lock, tree)
                continue
            why = locks.direct_only_reason(name, text)
            if why is not None:  # AUDIT-SAFE-INSTALL-AC02
                warnings.append(
                    _lock_warning(
                        "lock_direct_only",
                        app.name,
                        [lock],
                        f"{lock}: {why}; checked direct dependencies only",
                    )
                )
    if unrecorded is not None:
        for (_where, python), app_name, lock_used, number in sorted(counts):
            named_files, unread = settings[(app_name, "python" if python else "node")]
            message = (
                f"{', '.join(named_files)}: a private registry or index is set and "
                f"{lock_used or 'the pins'} does not record each package's source; "
                f"{number} packages not sent"
            )
            message += "".join(f"; {f} could not be read" for f in unread)
            unrecorded.append(
                {
                    "code": "registry_unrecorded",
                    "app": app_name,
                    "files": named_files,
                    "message": message,
                }
            )
    return trees, warnings, private


# A registry package name: lower-case, an optional scope, no spaces, `:` or URL text.
NPM_NAME_RE = re.compile(r"^(?:@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$")


def npm_aliases(
    root: Path, detection: Detection, private: PrivateKeys, named: Sequence[str] = ()
) -> dict[tuple[str, str], str]:
    """Finds the npm aliases to query by their real name (AUDIT-INPUTS-AC01).

    Read from the `package-lock.json`, `npm-shrinkwrap.json` or `bun.lock`
    each Node app's versions came from;
    a private alias (by its folder key, or an alias named in
    `[audit] private_packages`) keeps today's handling.

    Returns:
        `(app name, alias)` mapped to the real package name.
    """
    found: dict[tuple[str, str], str] = {}
    for app in detection.apps:
        deps = [
            d
            for d in app.dependencies
            if d.ecosystem == "node"
            and d.resolved
            and (d.resolved_from or "").rsplit("/", 1)[-1] in ALIAS_LOCKS
        ]
        if not deps:
            continue
        lock = root_rel(app.path, cast(str, deps[0].resolved_from))
        bun = lock.rsplit("/", 1)[-1] == "bun.lock"
        read = locks.bun_aliases if bun else locks.package_lock_aliases
        try:
            real = read(read_text(root / lock), app_in_lock_folder(app.path, lock))
        except (ReadError, ValueError, TypeError, RecursionError):
            continue  # the tree step already warns about an unreadable lockfile
        keys = private.get((app.name, "node"), frozenset())
        for dep in deps:
            private_alias = (dep.name, dep.resolved) in keys or named_private(
                dep.name, "node", named
            )
            if dep.name in real and not private_alias and NPM_NAME_RE.match(real[dep.name]):
                found[(app.name, dep.name)] = real[dep.name]
    return found


def real_names(
    detection: Detection, aliases: Mapping[tuple[str, str], str]
) -> tuple[Detection, dict[Query, str]]:
    """Renames aliased npm dependencies to their real names (AUDIT-INPUTS-AC01).

    Returns:
        The renamed detection, and each query used only through one alias
        mapped to that alias.
    """
    if not aliases:
        return detection, {}
    apps: list[AppStack] = []
    used: dict[Query, set[str | None]] = {}
    for app in detection.apps:
        deps: list[Dependency] = []
        for dep in app.dependencies:
            alias = dep.name if (app.name, dep.name) in aliases else None
            if alias is not None:
                dep = dataclasses.replace(dep, name=aliases[(app.name, alias)])
            if (query := _dep_query(dep)) is not None:
                used.setdefault(query, set()).add(alias)
            deps.append(dep)
        apps.append(dataclasses.replace(app, dependencies=tuple(deps)))
    named = {q: next(iter(a)) for q, a in used.items() if len(a) == 1 and None not in a}
    return dataclasses.replace(detection, apps=tuple(apps)), cast(dict[Query, str], named)


def _lock_warning(code: str, app: str, files: list[str], message: str) -> dict[str, Any]:
    """Builds one lockfile warning in the `warnings` shape."""
    return {"code": code, "app": app, "files": files, "message": message}


def _used_lock(app: AppStack, deps: Sequence[Dependency]) -> str | None:
    """Gives the root-relative supported lockfile any version came from, as `_trees` picks it."""
    used = sorted(
        {
            d.resolved_from
            for d in deps
            if d.resolved_from and d.resolved_from.rsplit("/", 1)[-1] in TREE_LOCKS
        }
    )
    return root_rel(app.path, used[0]) if used else None


def _unread_locks(files: frozenset[str], app_path: str, names: Sequence[str]) -> list[str]:
    """Finds each unread lockfile name with `find_up`, by name only (never opened)."""
    found = (find_up(files, app_path, [name]) for name in names)
    return sorted({hit[0] for hit in found if hit is not None})


def _lock_warnings(
    files: frozenset[str], detection: Detection, tree_warnings: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Adds the `lock_unsupported` and "no lockfile used" warnings and sorts them.

    Spec: AUDIT-SAFE-INSTALL-AC01, AC02. Per app and ecosystem with npm or
    Python dependencies: one `lock_unsupported` per unread lockfile found
    from the app folder up to the root; with no supported lockfile used, no
    detection warning on a supported one, and a supported lockfile found or
    no unread one, one `lock_direct_only` naming the manifests. `tree_warnings` (from `_trees`)
    join them, sorted by (app path, node then python, files, code).

    Args:
        files: The project's files, as detection listed them.
        detection: The stack detection result.
        tree_warnings: The `lock_tree_unreadable` and `lock_direct_only`
            warnings of `_trees`.

    Returns:
        The lockfile warnings in output order.
    """
    unread_names = {"node": locks.UNREAD_NODE_LOCKS, "python": tuple(_pylock_names(files))}
    supported = {"node": tuple(locks.NODE_LOCKS), "python": locks.PYTHON_LOCKS}
    paths = {app.name: app.path for app in detection.apps}
    keyed: list[tuple[tuple[str, str], dict[str, Any]]] = []
    for warning in tree_warnings:
        node = warning["files"][0].rsplit("/", 1)[-1] in supported["node"]
        keyed.append(((paths.get(warning["app"], ""), "node" if node else "python"), warning))
    for app in detection.apps:
        failed = {f.rsplit("/", 1)[-1] for w in app.warnings for f in w.files}
        for ecosystem in ("node", "python"):
            deps = [d for d in app.dependencies if d.ecosystem == ecosystem]
            if not deps:
                continue
            manifests = sorted({root_rel(app.path, d.source) for d in deps})
            used = _used_lock(app, deps)
            unread = _unread_locks(files, app.path, unread_names[ecosystem])
            tail = (
                f"versions come from {used} and may differ"
                if used
                else f"only exact versions in {manifests[0]} are checked"
            )
            new = [
                _lock_warning(
                    "lock_unsupported", app.name, [f], f"{f}: this lockfile is not read; {tail}"
                )
                for f in unread
            ]
            has_supported = find_up(files, app.path, supported[ecosystem]) is not None
            if (
                not used
                and (has_supported or not unread)
                and not failed & set(supported[ecosystem])
            ):
                new.append(
                    _lock_warning(
                        "lock_direct_only",
                        app.name,
                        manifests,
                        f"{manifests[0]}: no lockfile used; "
                        f"only exact versions in {manifests[0]} are checked",
                    )
                )
            keyed += [((app.path, ecosystem), w) for w in new]
    order = {"node": 0, "python": 1}
    keyed.sort(key=lambda kw: (kw[0][0], order[kw[0][1]], kw[1]["files"], kw[1]["code"]))
    return [w for _key, w in keyed]


def _pylock_names(files: frozenset[str]) -> list[str]:
    """The sorted `pylock.toml` and `pylock.<name>.toml` file names in the project."""
    names = {f.rsplit("/", 1)[-1] for f in files}
    return sorted(name for name in names if locks.PYLOCK_RE.match(name))


def _requested_extras(root: Path, app: AppStack) -> dict[str, set[str]]:
    """Gives the extras the app's `pyproject.toml` requests per name (`{}` without one).

    Spec: AUDIT-TRANSITIVE-AC04. `pdm.lock` does not record them, so the
    `[project]` dependencies, optional dependencies, `[dependency-groups]`
    and `[tool.pdm.dev-dependencies]` are read.

    A pyproject.toml that cannot be read, or has a value of the wrong type,
    requests no extras, so the lockfile's own tree is still walked
    (review F23).
    """
    path = root / app.path / "pyproject.toml"
    if not path.is_file():
        return {}
    try:
        text = read_text(path)
        _runtimes, declared = read_pyproject(text)
        header = "tool.pdm.dev-dependencies"
        tool = as_table(tomllib.loads(text).get("tool"), "[tool]")
        pdm = as_table(tool.get("pdm"), "[tool.pdm]")
        for group, items in as_table(pdm.get("dev-dependencies"), f"[{header}]").items():
            declared += pep508_items(items, group, [], header, "pyproject.toml")
    except (OSError, ValueError):
        return {}
    requested: dict[str, set[str]] = {}
    for dep in declared:
        if dep.extras:
            requested.setdefault(dep.name, set()).update(dep.extras)
    return requested


def _go_graph(folder: Path) -> str | None:
    """Runs `go mod graph` offline in a module folder; None when it cannot run.

    Spec: AUDIT-TRANSITIVE-AC06, AC07, AC08. List arguments, no shell,
    `GO_GRAPH_ENV` and one 30-second limit for reading, waiting for the exit
    and waiting after a kill, so it never downloads modules or toolchains.
    Reading and waiting for the exit stop `GO_REAP_TIMEOUT` (1 s) early, so
    the wait after a kill still ends by the limit. A reader thread takes the output
    in chunks and ends `go` past `GO_GRAPH_MAX_BYTES` or `LOCK_TREE_MAX_EDGES`
    lines; the caller waits for it only until the time limit, so a child of
    `go` that keeps the pipe open cannot hold the audit.
    """
    program = find_program("go")
    if program is None:
        return None
    try:
        proc = subprocess.Popen(  # noqa: S603 - fixed argv: the PATH `go` and `mod graph`
            [program, "mod", "graph"],
            cwd=folder,
            env={**os.environ, **GO_GRAPH_ENV},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, ValueError):
        return None
    # Reading and waiting stop early enough that the wait for a killed `go`
    # still ends by the one deadline.
    deadline = time.monotonic() + GO_GRAPH_TIMEOUT
    run_until = deadline - GO_REAP_TIMEOUT
    found: list[bytes | None] = []
    reader = threading.Thread(
        target=lambda: found.append(_read_capped(proc, deadline)), daemon=True
    )
    reader.start()
    reader.join(max(0.0, run_until - time.monotonic()))
    if reader.is_alive() or not found or found[0] is None:
        _end(proc, deadline)
        return None
    try:
        code = proc.wait(max(0.0, run_until - time.monotonic()))
    except subprocess.TimeoutExpired:
        _end(proc, deadline)
        return None
    if proc.stdout is not None:
        proc.stdout.close()
    data = found[0]
    if code != 0:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _end(proc: subprocess.Popen[bytes], deadline: float) -> None:
    """Kills a `go` process that is still running and waits for it, never for its pipe.

    Spec: AUDIT-TRANSITIVE-AC08: the wait after the kill leaves no finished
    process behind and ends by the run's deadline (`time.monotonic()`); a
    pipe a child of `go` holds is not read.
    """
    if proc.poll() is None:
        try:
            proc.kill()
            proc.wait(max(0.0, deadline - time.monotonic()))
        except (OSError, subprocess.TimeoutExpired):
            return


def _read_capped(
    proc: subprocess.Popen[bytes], deadline: float, max_bytes: int | None = None
) -> bytes | None:
    """Reads stdout up to the byte and line limits; None (and ends `go`) past them.

    `max_bytes` defaults to `GO_GRAPH_MAX_BYTES`, read at call time.
    """
    limit = GO_GRAPH_MAX_BYTES if max_bytes is None else max_bytes
    stream = proc.stdout
    if stream is None:
        return None
    parts: list[bytes] = []
    size = lines = 0
    try:
        while chunk := stream.read(GO_GRAPH_CHUNK):
            size += len(chunk)
            # A line ends in `\n`, `\r\n` or a lone `\r` (AUDIT-TRANSITIVE-AC08).
            lines += chunk.count(b"\n") + chunk.count(b"\r") - chunk.count(b"\r\n")
            if size > limit or lines > locks.LOCK_TREE_MAX_EDGES:
                _end(proc, deadline)
                return None
            parts.append(chunk)
    except (OSError, ValueError):
        return None
    return b"".join(parts)


def _go_app_via(root: Path, app: AppStack) -> dict[Query, list[str]] | None:
    """Names the parents of one Go app's checked `// indirect` modules.

    Returns:
        `{}` when the app checks no `// indirect` module (no `go` run), else
        each indirect module's query mapped to its parents, or None when the
        graph is unavailable (missing tool, failure, timeout, too many edges).
    """
    go_deps = [
        (dep, q) for dep in app.dependencies if dep.ecosystem == "go" and (q := _dep_query(dep))
    ]
    indirect = {q.name: q for dep, q in go_deps if dep.group == "indirect"}
    if not indirect:
        return {}
    direct = {q.name: q.version for dep, q in go_deps if dep.group != "indirect"}
    source = next(dep.source for dep, _q in go_deps if dep.group == "indirect")
    text = _go_graph((root / app.path / source).parent)
    try:
        via = go_graph_via(text, direct, set(indirect)) if text is not None else None
    except ValueError:
        return None
    return None if via is None else {indirect[m]: names for m, names in via.items()}


def _go_parents(
    root: Path, detection: Detection
) -> tuple[dict[Query, list[str]], list[dict[str, Any]]]:
    """Gives the Go `// indirect` parents and one `go_graph_unavailable` warning per app.

    Spec: AUDIT-TRANSITIVE-AC02, AC06.
    """
    parents: dict[Query, list[str]] = {}
    warnings: list[dict[str, Any]] = []
    for app in detection.apps:
        via = _go_app_via(root, app)
        if via is None:
            go_mod = next(d.source for d in app.dependencies if d.ecosystem == "go")
            warnings.append(
                {
                    "code": "go_graph_unavailable",
                    "app": app.name,
                    "files": [go_mod if app.path == "." else f"{app.path}/{go_mod}"],
                    "message": f"{app.name}: `go mod graph` could not list the module graph; "
                    "the parents of // indirect modules are not named",
                }
            )
            continue
        for query, names in via.items():
            parents.setdefault(query, [])
            parents[query] = sorted({*parents[query], *names})
    return parents, warnings


STDLIB = "stdlib"
STDLIB_REASON = "no released Go version in the go or toolchain line"
GO_RELEASE_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?", re.ASCII)


def _go_release(value: str) -> tuple[int, int, int] | None:
    """Reads a Go release version, `1.22` or `1.22.3` in digits only (AUDIT-GO-STDLIB-AC01)."""
    match = GO_RELEASE_RE.fullmatch(value) if len(value) <= GO_VERSION_MAX else None
    if match is None:
        return None
    return int(match[1]), int(match[2]), int(match[3] or 0)


GO_VERSION_ERROR = (
    '[audit] go_version must be a Go release version in quotes, such as "1.23.4"'
    " (digits only: <major>.<minor> or <major>.<minor>.<patch>)"
)
CONFIG_SOURCE = ".specone/config.toml"


def go_version_override(config: Mapping[str, Any]) -> str | None:
    """Reads `[audit] go_version`, the Go version for every stdlib query.

    Spec: GO-VERSION-OVERRIDE-AC02. Checked with the other `[audit]` keys,
    before detection and any OSV call.

    Returns:
        The value as written, or None when the key (or `[audit]`) is absent.

    Raises:
        SpeconeError: When the value is not a string holding a Go release version.
    """
    table = config.get("audit")
    value = table.get("go_version") if isinstance(table, dict) else None
    if value is None:
        return None
    if not isinstance(value, str) or _go_release(value) is None:
        raise SpeconeError(GO_VERSION_ERROR)
    return value


def _override_stdlib(
    detection: Detection, written: str
) -> tuple[dict[Query, list[dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Gives the one stdlib query at the `[audit] go_version` value (GO-VERSION-OVERRIDE-AC01).

    go.mod is not read: every Go app gets a `config` item and is listed in
    the query with its own go.mod and no line, and no app gets a stdlib
    `not_checkable` row.
    """
    sent = ".".join(str(part) for part in cast(tuple[int, int, int], _go_release(written)))
    items: list[dict[str, Any]] = []
    uses: list[dict[str, Any]] = []
    for app in sorted(detection.apps, key=lambda a: a.name):
        if "go" not in app.languages:
            continue
        source = GO_MOD if app.path == "." else f"{app.path}/{GO_MOD}"
        items.append(
            {
                "app": app.name,
                "version": sent,
                "directive": "config",
                "written": written,
                "source": CONFIG_SOURCE,
                "line": None,
            }
        )
        uses.append({"app": app.name, "source": source, "line": None})
    return ({Query("Go", STDLIB, sent): uses} if uses else {}), items, []


def go_stdlib(
    root: Path, detection: Detection, override: str | None = None
) -> tuple[dict[Query, list[dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Gives one OSV query for the Go standard library of each Go app.

    Spec: AUDIT-GO-STDLIB-AC01, AC02; GO-VERSION-OVERRIDE-AC01 (`override`,
    the `[audit] go_version` value, replaces the go.mod versions). The version comes from the go.mod
    `toolchain go<X>` line when `<X>` is a release version not lower than the
    `go` line, else from the `go` line; `<major>.<minor>` is sent as
    `<major>.<minor>.0`. go.mod is read as text (no Go command), only the
    first `go` and `toolchain` lines count (`directives`), and `go.work` is
    never read. `GOPRIVATE` never applies: `stdlib` is not a module path.

    Args:
        root: The project root.
        detection: The stack detection result.
        override: The `[audit] go_version` value, or None.

    Returns:
        The queries (each with every app's go.mod and line), the `go_stdlib`
        items sorted by app, and one `not_checkable` row per Go app with no
        usable version (or a go.mod that cannot be read).
    """
    if override is not None:
        return _override_stdlib(detection, override)
    queries: dict[Query, list[dict[str, Any]]] = {}
    items: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for app in sorted(detection.apps, key=lambda a: a.name):
        if "go" not in app.languages:
            continue
        source = GO_MOD if app.path == "." else f"{app.path}/{GO_MOD}"
        try:
            found = directives(read_text(root / source))
        except ReadError:
            found = {}
        go = found.get("go")
        go_version = _go_release(go[0]) if go else None
        tool = found.get("toolchain")
        tool_version = (
            _go_release(tool[0].removeprefix("go")) if tool and tool[0].startswith("go") else None
        )
        if tool and tool_version and (go_version is None or tool_version >= go_version):
            directive, (written, line), version = "toolchain", tool, tool_version
        elif go and go_version:
            directive, (written, line), version = "go", go, go_version
        else:
            rows.append(
                {
                    "app": app.name,
                    "name": STDLIB,
                    "ecosystem": "go",
                    "constraint": None,
                    "source": source,
                    "line": None,
                    "reason": STDLIB_REASON,
                }
            )
            continue
        sent = ".".join(str(part) for part in version)
        items.append(
            {
                "app": app.name,
                "version": sent,
                "directive": directive,
                "written": written,
                "source": source,
                "line": line,
            }
        )
        queries.setdefault(Query("Go", STDLIB, sent), []).append(
            {"app": app.name, "source": source, "line": line}
        )
    return queries, items, rows


def _dep_query(dep: Dependency) -> Query | None:
    """Gives one dependency's query, or None without a resolved registry version."""
    if dep.resolved is None or not registry_version(dep.resolved):
        return None
    return Query(ECOSYSTEMS[dep.ecosystem], dep.name, dep.resolved)


def _private(dep: Dependency) -> bool:
    """Tells whether a locked dependency is a git, path, file or URL entry.

    Spec: FIX-DEPS-INIT-AC02. The lockfile readers mark one with no version,
    so it has a lockfile but no resolved version; an unlocked dependency
    keeps its `no resolved version` row.
    """
    return dep.resolved is None and dep.resolved_from is not None


def _direct_queries(app: AppStack) -> set[Query]:
    """Lists the queries of one app's own dependencies."""
    return {query for dep in app.dependencies if (query := _dep_query(dep)) is not None}


def _tree_queries(
    app: AppStack, trees: Trees, private: PrivateKeys | None = None
) -> Iterator[tuple[Query, str, set[str]]]:
    """Yields each locked package one app pulls in: query, lockfile, parents.

    A package version that is also one of the app's own dependencies is
    skipped (AUDIT-TRANSITIVE-AC01), unless that dependency is private and so
    never sent (PRIVATE-REGISTRY-AC01).
    """
    direct = _direct_queries(app)
    for ecosystem in ("node", "python"):
        keys = (private or {}).get((app.name, ecosystem), frozenset())
        direct = {
            q
            for q in direct
            if q.ecosystem != ECOSYSTEMS[ecosystem] or (q.name, q.version) not in keys
        }
        lock, tree = trees.get((app.name, ecosystem), ("", {}))
        for (name, version), parents in sorted(tree.items()):
            query = Query(ECOSYSTEMS[ecosystem], name, version)
            if registry_version(version) and query not in direct:
                yield query, lock, parents


def transitive_marks(
    detection: Detection,
    trees: Trees,
    go_via: Mapping[Query, list[str]] | None = None,
    private: PrivateKeys | None = None,
) -> dict[Query, dict[str, Any]]:
    """Gives each query its `transitive` and `via` fields (AUDIT-TRANSITIVE-AC01, AC02, AC06).

    A version is `transitive: false` when any app has it as its own
    dependency; else `via` is the sorted union of every app's parents. A Go
    `// indirect` module is `transitive: true` with the parents `go mod
    graph` names (`[]` without them).

    Args:
        detection: The stack detection result.
        trees: The lockfile trees from `_trees`.
        go_via: The Go `// indirect` parents from `_go_parents`.
        private: Private registry keys per app and ecosystem (from `_trees`):
            a private direct dependency is never sent, so it does not make a
            public tree package with its name and version direct.

    Returns:
        `{"transitive": bool, "via": [names]}` per query.
    """
    direct: set[Query] = set()
    via: dict[Query, set[str]] = {}
    for app in detection.apps:
        for dep in app.dependencies:
            query = _dep_query(dep)
            keys = (private or {}).get((app.name, dep.ecosystem), frozenset())
            if query is None or (dep.name, dep.resolved or "") in keys:
                continue
            if dep.ecosystem == "go" and dep.group == "indirect":
                via.setdefault(query, set()).update((go_via or {}).get(query, ()))
            else:
                direct.add(query)
        for query, _lock, parents in _tree_queries(app, trees, private):
            via.setdefault(query, set()).update(parents)
    marks = {query: {"transitive": False, "via": []} for query in direct}
    for query, names in via.items():
        marks.setdefault(query, {"transitive": True, "via": sorted(names)})
    return marks


def collect(
    detection: Detection,
    trees: Trees | None = None,
    private: PrivateKeys | None = None,
    go_patterns: Sequence[tuple[int, re.Pattern[str]]] = (),
    named: Sequence[str] = (),
    go_all: bool = False,
) -> tuple[dict[Query, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Turns detected dependencies into OSV queries (AC01).

    Args:
        detection: The stack detection result.
        trees: The lockfile trees from `_trees`; their packages are queried
            too, used at the lockfile with no line (AUDIT-TRANSITIVE-AC01).
        private: Private registry keys per app and ecosystem (from `_trees`).
        go_patterns: The `GOPRIVATE` patterns (`go_private`).
        named: The `[audit] private_packages` entries; a match wins over
            every other `not_checkable` reason (AUDIT-PRIVATE-AC01).
        go_all: Withhold every Go module (`go env GOPRIVATE` failed,
            AUDIT-PRIVATE-AC03).

    Returns:
        The queries, each mapped to where it is used (`app`, root-relative
        `source`, `line`), and the dependencies without a resolved version.
    """
    queries: dict[Query, list[dict[str, Any]]] = {}
    not_checkable: list[dict[str, Any]] = []
    for app in detection.apps:
        for dep in app.dependencies:
            source = dep.source if app.path == "." else f"{app.path}/{dep.source}"
            query = _dep_query(dep)
            keys = (private or {}).get((app.name, dep.ecosystem), frozenset())
            go_private_dep = dep.ecosystem == "go" and (
                go_all or _go_matches(dep.name, go_patterns)
            )
            if (
                go_private_dep
                or named_private(dep.name, dep.ecosystem, named)
                or (dep.name, dep.resolved or "") in keys
            ):
                # Name only, never sent (PRIVATE-REGISTRY-AC01, AC02, AC04).
                not_checkable.append(
                    {
                        "app": app.name,
                        "name": dep.name,
                        "ecosystem": dep.ecosystem,
                        "constraint": None,
                        "source": source,
                        "line": dep.line,
                        "reason": PRIVATE_REASON,
                    }
                )
                continue
            if dep.direct_url:
                # Name only: never the URL (AUDIT-INPUTS-AC03).
                not_checkable.append(
                    {
                        "app": app.name,
                        "name": dep.name,
                        "ecosystem": dep.ecosystem,
                        "constraint": None,
                        "source": source,
                        "line": dep.line,
                        "reason": "not a registry version",
                    }
                )
                continue
            if query is None and _private(dep):
                # Name only: no URL, path or version text (FIX-DEPS-INIT-AC02).
                not_checkable.append(
                    {
                        "app": app.name,
                        "name": dep.name,
                        "ecosystem": dep.ecosystem,
                        "constraint": None,
                        "source": source,
                        "line": dep.line,
                        "reason": "not a registry entry",
                    }
                )
                continue
            if query is None:
                not_checkable.append(
                    {
                        "app": app.name,
                        "name": dep.name,
                        "ecosystem": dep.ecosystem,
                        "constraint": _masked(dep.constraint),
                        "source": source,
                        "line": dep.line,
                        "reason": "no resolved version"
                        if dep.resolved is None
                        else "not a registry version",
                    }
                )
                continue
            usage = {"app": app.name, "source": source, "line": dep.line}
            uses = queries.setdefault(query, [])
            if usage not in uses:
                uses.append(usage)
        for query, lock, _parents in _tree_queries(app, trees or {}, private):
            usage = {"app": app.name, "source": lock, "line": None}
            uses = queries.setdefault(query, [])
            if usage not in uses:
                uses.append(usage)
    not_checkable.sort(key=lambda d: (d["app"], d["name"]))
    return queries, not_checkable


# ---------------------------------------------------------------- pure logic


def version_key(version: str) -> tuple[Any, ...] | None:
    """Returns a sort key for a version, or None when it cannot be parsed.

    The leading release numbers compare as numbers (`1.2.10` > `1.2.9`,
    trailing zeros ignored); a pre-release (`a`, `b`, `rc`, `-alpha`) sorts
    before its release. Epochs, post, dev and local versions give None.

    Args:
        version: The version text.

    Returns:
        The key, or None.
    """
    match = VERSION_RE.match(version.strip().lower())
    if match is None:
        return None
    release = [int(part) for part in match.group(1).split(".")]
    while len(release) > 1 and release[-1] == 0:
        release.pop()
    pre = match.group(2)
    if pre is None:
        return (tuple(release), (1, 0, 0))
    return (tuple(release), (0, PRE_RANK.get(pre, 2), int(match.group(3) or 0)))


_CVSS_WEIGHTS: dict[str, dict[str, float]] = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2},
    "AC": {"L": 0.77, "H": 0.44},
    "PR": {"N": 0.85, "L": 0.62, "H": 0.27},
    "UI": {"N": 0.85, "R": 0.62},
    "S": {"U": 0.0, "C": 1.0},
    "C": {"H": 0.56, "L": 0.22, "N": 0.0},
    "I": {"H": 0.56, "L": 0.22, "N": 0.0},
    "A": {"H": 0.56, "L": 0.22, "N": 0.0},
}
_CVSS_OPTIONAL = frozenset(
    {"E", "RL", "RC", "CR", "IR", "AR", "MAV", "MAC", "MPR", "MUI", "MS", "MC", "MI", "MA"}
)


def _roundup(value: float) -> float:
    """CVSS v3.1 Roundup: the smallest one-decimal number >= value."""
    scaled = round(value * 100_000)
    if scaled % 10_000 == 0:
        return scaled / 100_000.0
    return (math.floor(scaled / 10_000) + 1) / 10.0


def cvss3_score(vector: str) -> float | None:
    """Computes the CVSS 3.x base score of a vector (FIRST CVSS v3.1, section 7).

    Args:
        vector: A vector such as `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`.

    Returns:
        The base score, or None for a malformed vector.
    """
    parts = vector.strip().split("/")
    if parts[0] not in ("CVSS:3.0", "CVSS:3.1"):
        return None
    metrics: dict[str, str] = {}
    for part in parts[1:]:
        name, sep, value = part.partition(":")
        if not sep or name in metrics:
            return None
        if name not in _CVSS_WEIGHTS and name not in _CVSS_OPTIONAL:
            return None
        metrics[name] = value
    weights: dict[str, float] = {}
    for name, table in _CVSS_WEIGHTS.items():
        if metrics.get(name) not in table:
            return None
        weights[name] = table[metrics[name]]
    changed = metrics["S"] == "C"
    if changed and metrics["PR"] in ("L", "H"):
        weights["PR"] = {"L": 0.68, "H": 0.5}[metrics["PR"]]
    iss = 1 - (1 - weights["C"]) * (1 - weights["I"]) * (1 - weights["A"])
    impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if changed else 6.42 * iss
    exploitability = 8.22 * weights["AV"] * weights["AC"] * weights["PR"] * weights["UI"]
    if impact <= 0:
        return 0.0
    total = impact + exploitability
    return _roundup(min(1.08 * total if changed else total, 10.0))


def _rating(score: float) -> str:
    """Maps a CVSS 3.x base score to a level (0.0 has no rating)."""
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    if score >= 0.1:
        return "low"
    return "unknown"


def _dict(value: object) -> dict[str, Any]:
    """Returns the value when it is a dict, else an empty dict."""
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def _list(value: object) -> list[Any]:
    """Returns the value when it is a list, else an empty list."""
    return value if isinstance(value, list) else []


def _same_package(package: dict[str, Any], query: Query) -> bool:
    """Tells whether an `affected[].package` is the queried package."""
    if package.get("ecosystem") != query.ecosystem or not isinstance(package.get("name"), str):
        return False
    name = cast(str, package["name"])
    return (pep503(name) if query.ecosystem == "PyPI" else name) == query.name


def _sort_key(version: str) -> tuple[Any, ...]:
    """Sort key for a list of versions: parsable ones by version, then by text."""
    key = version_key(version)
    return (0, key, version) if key is not None else (1, (), version)


def _fixed(record: dict[str, Any], query: Query) -> list[str]:
    """Lists the `fixed` versions of the queried package's ECOSYSTEM/SEMVER ranges."""
    found: set[str] = set()
    for affected in _list(record.get("affected")):
        if not _same_package(_dict(_dict(affected).get("package")), query):
            continue
        for item in _list(_dict(affected).get("ranges")):
            if _dict(item).get("type") not in ("ECOSYSTEM", "SEMVER"):
                continue
            for event in _list(_dict(item).get("events")):
                fixed = _dict(event).get("fixed")
                if isinstance(fixed, str) and fixed:
                    found.add(fixed)
    return sorted(found, key=_sort_key)


def _upgrade_to(fixed: Sequence[str], version: str) -> str | None:
    """Returns the lowest fixed version above the installed one, or None.

    None when there is no such fix or a version cannot be compared: a guess
    is never made.
    """
    current = version_key(version)
    keys = [version_key(f) for f in fixed]
    if current is None or any(k is None for k in keys):
        return None
    above = [(k, f) for k, f in zip(keys, fixed, strict=True) if k is not None and k > current]
    return min(above)[1] if above else None


def _upgrade_major(version: str, upgrade_to: str | None) -> bool | None:
    """Tells whether `upgrade_to` is a major-version jump from `version`.

    Major when the first release number differs, or both are 0 and the second
    differs; a missing number counts as 0. None when there is no upgrade or a
    version cannot be compared.
    """
    old = version_key(version)
    new = None if upgrade_to is None else version_key(upgrade_to)
    if old is None or new is None:
        return None
    a: tuple[int, ...] = (*old[0], 0)[:2]
    b: tuple[int, ...] = (*new[0], 0)[:2]
    return a[0] != b[0] or (a[0] == 0 and a[1] != b[1])


def _severity(record: dict[str, Any]) -> dict[str, Any]:
    """Finds the severity level, its source and every raw vector."""
    vectors: list[str] = []
    cvss3: list[str] = []
    for item in _list(record.get("severity")):
        score = _dict(item).get("score")
        if isinstance(score, str):
            vectors.append(score)
            if _dict(item).get("type") == "CVSS_V3":
                cvss3.append(score)
    word = _dict(record.get("database_specific")).get("severity")
    if isinstance(word, str) and word.strip().lower() in DATABASE_LEVELS:
        return {
            "level": DATABASE_LEVELS[word.strip().lower()],
            "source": "database",
            "vectors": vectors,
        }
    for vector in cvss3:
        score = cvss3_score(vector)
        if score is not None and _rating(score) != "unknown":
            return {"level": _rating(score), "source": "cvss_v3", "vectors": vectors}
    return {"level": "unknown", "source": None, "vectors": vectors}


def advisory(record: dict[str, Any], query: Query) -> dict[str, Any]:
    """Builds the advisory fields of one OSV record for one package version.

    Args:
        record: The OSV record (`GET /v1/vulns/{id}`).
        query: The package version it was found for.

    Returns:
        The advisory without `apps` (added by the caller).
    """
    record_id = str(record.get("id", ""))
    fixed = _fixed(record, query)
    cwe = [
        c
        for c in _list(_dict(record.get("database_specific")).get("cwe_ids"))
        if isinstance(c, str)
    ]
    summary = record.get("summary")
    aliases = sorted(a for a in _list(record.get("aliases")) if isinstance(a, str))
    severity = _severity(record)
    if any(ident.startswith(MALICIOUS_PREFIX) for ident in [record_id, *aliases]):
        # SECURITY-CHECKS-AC06: a known malicious package version is always critical.
        severity = {"level": "critical", "source": "malicious", "vectors": severity["vectors"]}
    upgrade = _upgrade_to(fixed, query.version)
    if upgrade and query.ecosystem == "Go" and query.name != STDLIB and upgrade[0] != "v":
        upgrade = "v" + upgrade  # `go get` needs the `v` (AUDIT-INPUTS-AC09)
    return {
        "id": record_id,
        "aliases": aliases,
        "summary": summary if isinstance(summary, str) else "",
        "package": query.name,
        "ecosystem": query.ecosystem,
        "version": query.version,
        "severity": severity,
        "cwe": cwe,
        "fixed": fixed,
        "upgrade_to": upgrade,
        "upgrade_major": _upgrade_major(query.version, upgrade),
        "url": OSV_VULN_URL + urllib.parse.quote(record_id, safe=""),
    }


def _preference(item: dict[str, Any]) -> tuple[int, int, str]:
    """Sort key choosing which advisory of an alias group is listed."""
    return (
        0 if item["severity"]["level"] != "unknown" else 1,
        0 if item["id"].startswith("GHSA-") else 1,
        item["id"],
    )


def _merge_aliases(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lists each alias group of one package version once (AC01)."""
    by_id = {item["id"]: item for item in items}
    parent = {key: key for key in by_id}

    def root(key: str) -> str:
        while parent[key] != key:
            key = parent[key]
        return key

    for item in items:
        for alias in item["aliases"]:
            if alias in by_id:
                parent[root(alias)] = root(item["id"])
    groups: dict[str, list[dict[str, Any]]] = {}
    for key in sorted(by_id):
        groups.setdefault(root(key), []).append(by_id[key])
    merged: list[dict[str, Any]] = []
    for group in groups.values():
        group.sort(key=_preference)
        kept = group[0]
        names = {a for g in group for a in [g["id"], *g["aliases"]]} - {kept["id"]}
        kept["aliases"] = sorted(names)
        merged.append(kept)
    return sorted(merged, key=lambda a: a["id"])


# ---------------------------------------------------------------- OSV calls


def _http_fetch(method: str, path: str, body: object | None) -> object:
    """Calls the OSV API; the only code in specone that opens a network connection.

    Args:
        method: `GET` or `POST`.
        path: The path below `OSV_API`, starting with `/`.
        body: The JSON body, or None.

    Returns:
        The decoded JSON answer.

    Raises:
        ValueError: For a path that would leave `OSV_API`.
        OsvError: When the API cannot be reached or answers badly.
    """
    if not path.startswith("/") or "://" in path or ".." in path:
        raise ValueError(f"not an OSV API path: {path}")
    import http.client  # lazy: only network runs need it (speed, Q1)
    import urllib.error
    import urllib.request

    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(  # noqa: S310 (fixed https URL under OSV_API)
        OSV_API + path,
        data=data,
        method=method,
        headers={"User-Agent": f"specone/{__version__}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer:  # noqa: S310
            status = getattr(answer, "status", 200)
            raw = answer.read(MAX_BODY + 1)
    except urllib.error.HTTPError as err:
        raise OsvError(f"HTTP {err.code}") from err
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as err:
        # HTTPException: a cut-off reply or a bad status line (FIX-DEPS-INIT-AC04).
        raise OsvError(str(getattr(err, "reason", err)) or type(err).__name__) from err
    if status != 200:
        raise OsvError(f"HTTP {status}")
    if len(raw) > MAX_BODY:
        raise OsvError("answer too large")
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError) as err:
        raise OsvError("unexpected answer") from err


http_fetch: Fetch = _http_fetch


def _unexpected() -> OsvError:
    """The error for an answer of the wrong shape."""
    return OsvError("unexpected answer")


def _query_body(query: Query, token: str | None) -> dict[str, Any]:
    """Builds one batch query item."""
    item: dict[str, Any] = {
        "package": {"name": query.name, "ecosystem": query.ecosystem},
        "version": query.version,
    }
    if token is not None:
        item["page_token"] = token
    return item


def _batch(
    fetch: Fetch, pending: Sequence[tuple[Query, str | None]]
) -> Iterator[tuple[Query, list[str], str | None]]:
    """Sends one `querybatch` call and yields the IDs and next token per query."""
    answer = fetch("POST", "/querybatch", {"queries": [_query_body(q, t) for q, t in pending]})
    results = _dict(answer).get("results")
    if not isinstance(results, list) or len(results) != len(pending):
        raise _unexpected()
    for (query, _token), result in zip(pending, results, strict=True):
        if not isinstance(result, dict):
            raise _unexpected()
        vulns = result.get("vulns", [])
        token = result.get("next_page_token")
        if not isinstance(vulns, list) or (token is not None and not isinstance(token, str)):
            raise _unexpected()
        ids: list[str] = []
        for vuln in vulns:
            vuln_id = _dict(vuln).get("id")
            if not isinstance(vuln_id, str) or not vuln_id:
                raise _unexpected()
            ids.append(vuln_id)
        yield query, ids, token or None


def lookup(
    queries: Sequence[Query], fetch: Fetch | None = None
) -> dict[Query, list[dict[str, Any]]]:
    """Finds the advisories of every package version in OSV (AC01).

    Args:
        queries: The package versions.
        fetch: The transport; default `http_fetch`.

    Returns:
        Each query mapped to its advisories (withdrawn records dropped, alias
        pairs listed once), sorted by ID.

    Raises:
        OsvError: When OSV cannot be reached or answers badly.
    """
    send = fetch if fetch is not None else http_fetch
    ids: dict[Query, list[str]] = {q: [] for q in queries}
    ordered = sorted(ids)
    for start in range(0, len(ordered), BATCH_MAX):
        pending: list[tuple[Query, str | None]] = [
            (q, None) for q in ordered[start : start + BATCH_MAX]
        ]
        seen: dict[Query, set[str]] = {}
        pages = 0
        while pending:
            pages += 1
            following: list[tuple[Query, str | None]] = []
            for query, found, token in _batch(send, pending):
                ids[query].extend(i for i in found if i not in ids[query])
                if token is not None:
                    if pages >= MAX_PAGES or token in seen.setdefault(query, set()):
                        raise _unexpected()  # endless or repeated page token
                    seen[query].add(token)
                    following.append((query, token))
            pending = following
    unique = sorted({i for found in ids.values() for i in found})

    def get(vuln_id: str) -> dict[str, Any]:
        record = send("GET", "/vulns/" + urllib.parse.quote(vuln_id, safe=""), None)
        if not isinstance(record, dict):
            raise _unexpected()
        return cast(dict[str, Any], record)

    from concurrent.futures import ThreadPoolExecutor  # lazy (speed, Q1)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        records = dict(zip(unique, pool.map(get, unique), strict=True))
    out: dict[Query, list[dict[str, Any]]] = {}
    for query in queries:
        items = [
            advisory({**records[i], "id": i}, query)
            for i in sorted(ids[query])
            if not records[i].get("withdrawn")
        ]
        out[query] = _merge_aliases(items)
    return out


# ---------------------------------------------------------------- report


def today_utc() -> str:
    """Returns today's UTC date as `YYYY-MM-DD`."""
    return datetime.now(UTC).strftime("%Y-%m-%d")


@dataclass
class WaiverStore:
    """The stored advisory waivers (WAIVER-STORE).

    Attributes:
        entries: The valid entries, expired ones included, in file order.
        warnings: One `waiver_invalid` or `waiver_expired` warning per problem.
        broken: True when the file or an entry cannot be used (AC04).
    """

    entries: list[dict[str, str]]
    warnings: list[dict[str, Any]]
    broken: bool

    def active(self, today: str) -> dict[str, dict[str, str]]:
        """The entries whose `until` is today or later, by ID."""
        return {e["id"]: e for e in self.entries if e["until"] >= today}


def _waiver_warning(code: str, message: str) -> dict[str, Any]:
    return {
        "code": code,
        "app": None,
        "files": [WAIVER_FILE],
        "message": f"{WAIVER_FILE}: {message}",
    }


def _date_ok(value: object) -> bool:
    if not isinstance(value, str) or not DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _entry_problem(item: object) -> str | None:
    """Why one `[[waivers]]` table is broken, or None (AC04)."""
    if not isinstance(item, dict):
        return "not a table"
    unknown = sorted(str(k) for k in item if k not in WAIVER_KEYS)
    if unknown:
        return f"unknown key {', '.join(unknown)}"
    for key in ("id", "by", "reason"):
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            return f"{key} is missing or empty"
    for key in ("at", "until"):
        if not _date_ok(item.get(key)):
            return f"{key} is not a YYYY-MM-DD date"
    return None


def load_waivers(root: Path, today: str) -> WaiverStore:
    """Reads `.specone/audit-waivers.toml` (WAIVER-STORE-AC02, AC04).

    A missing file is no stored waiver. A folder, a symlink, an unreadable
    or too large file and a file that is not valid TOML waive nothing and
    give one warning; each broken entry waives nothing and gives a warning
    naming its ID (or the line of its `[[waivers]]` header); each expired
    entry gives `waiver for <ID> expired on <until>`.
    """
    path = root / WAIVER_FILE
    if not path.is_symlink() and not path.exists():
        return WaiverStore([], [], False)
    try:
        if path.is_symlink() or not path.is_file():
            raise OSError("not a regular file")
        if not path.parent.resolve().is_relative_to(root.resolve()):
            raise OSError("its folder is outside the project root")  # AC04, as write_waivers
        raw = read_bounded(path, WAIVER_MAX)
        if len(raw) > WAIVER_MAX:
            raise OSError("too large")
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        reason = err.strerror if isinstance(err, OSError) and err.strerror else str(err)
        warning = _waiver_warning(
            "waiver_invalid", f"cannot be read ({reason}); no stored waiver applies"
        )
        return WaiverStore([], [warning], True)
    try:
        data = load_toml(text)
    except ValueError as err:
        warning = _waiver_warning(
            "waiver_invalid", f"not valid TOML ({err}); no stored waiver applies"
        )
        return WaiverStore([], [warning], True)
    items = data.get("waivers", [])
    extra = sorted(k for k in data if k != "waivers")
    if extra or not isinstance(items, list):
        shape = f"unknown key {', '.join(extra)}" if extra else "waivers is not a list of tables"
        warning = _waiver_warning("waiver_invalid", f"{shape}; no stored waiver applies")
        return WaiverStore([], [warning], True)
    heads = [n for n, line in enumerate(text.splitlines(), start=1) if WAIVER_HEAD_RE.match(line)]
    store = WaiverStore([], [], False)
    for index, item in enumerate(items):
        problem = _entry_problem(item)
        if problem is not None:
            ident = item.get("id") if isinstance(item, dict) else None
            where = (
                f"waiver for {ident}"
                if isinstance(ident, str) and ident.strip()
                else f"waiver at line {heads[index]}"
                if index < len(heads)
                else f"waiver {index + 1}"
            )
            store.warnings.append(
                _waiver_warning("waiver_invalid", f"{where}: {problem}; it waives nothing")
            )
            store.broken = True
            continue
        entry = {key: item[key] for key in WAIVER_KEYS}
        store.entries.append(entry)
        if entry["until"] < today:
            store.warnings.append(
                _waiver_warning(
                    "waiver_expired", f"waiver for {entry['id']} expired on {entry['until']}"
                )
            )
    return store


def mark_waived(advisories: Sequence[dict[str, Any]], active: Mapping[str, dict[str, str]]) -> None:
    """Sets each advisory's `waiver` from the active stored entries (WAIVER-STORE-AC02).

    An entry under the advisory's own ID wins; else the first alias that has one.
    """
    for item in advisories:
        found = next((active[key] for key in [item["id"], *item["aliases"]] if key in active), None)
        item["waiver"] = _shown_waiver(found)


def _shown_waiver(found: Mapping[str, str] | None) -> dict[str, str] | None:
    """A stored entry as an item's `waiver` (`by`, `at`, `reason`, `until`, masked), or None."""
    if found is None:
        return None
    return {k: cast(str, _masked(found[k])) for k in ("by", "at", "reason", "until")}


def mark_checks_waived(
    checks: Sequence[dict[str, Any]], active: Mapping[str, dict[str, str]]
) -> None:
    """Sets each check finding's `waiver` from its check ID's entry (SECURITY-CHECKS-AC05)."""
    for item in checks:
        item["waiver"] = _shown_waiver(active.get(item["id"]))


def _toml_string(value: str) -> str:
    """A TOML basic string: quotes, backslashes and control characters escaped."""
    named = {
        "\\": "\\\\",
        '"': '\\"',
        "\b": "\\b",
        "\t": "\\t",
        "\n": "\\n",
        "\f": "\\f",
        "\r": "\\r",
    }
    out = []
    for char in value:
        if char in named:
            out.append(named[char])
        elif ord(char) < 0x20 or ord(char) == 0x7F:
            out.append(f"\\u{ord(char):04X}")
        else:
            out.append(char)
    return '"' + "".join(out) + '"'


def waivers_text(entries: Sequence[Mapping[str, str]]) -> str:
    """The whole waiver file: the first line, then entries sorted by `id`."""
    blocks = [WAIVER_HEADER + "\n"]
    for entry in sorted(entries, key=lambda e: e["id"]):
        lines = ["[[waivers]]", *(f"{k} = {_toml_string(entry[k])}" for k in WAIVER_KEYS)]
        blocks.append("\n".join(lines) + "\n")
    return "\n".join(blocks)


def new_store(
    store: WaiverStore, new: Sequence[Mapping[str, str]], today: str
) -> list[dict[str, str]] | None:
    """The entries to write after `audit waive`, or None when nothing changes (WAIVER-HUMAN-AC01).

    New entries replace the entry of the same ID; expired entries are removed;
    every other entry is kept as it was.
    """
    kept = [e for e in store.entries if e["until"] >= today]
    if not new and len(kept) == len(store.entries):
        return None
    ids = {e["id"] for e in new}
    return [*(e for e in kept if e["id"] not in ids), *(dict(e) for e in new)]


def write_waivers(root: Path, entries: Sequence[Mapping[str, str]]) -> None:
    """Writes the waiver file atomically (WAIVER-STORE-AC01, WAIVER-HUMAN-AC01).

    Raises:
        SpeconeError: For a folder or symlink at the path, a `.specone`
            outside the root, or a failed write; nothing is changed.
    """
    path = root / WAIVER_FILE
    problem: str | None = None
    if path.is_symlink():
        problem = "is a symlink"
    elif path.exists() and not path.is_file():
        problem = "is not a regular file"
    elif path.parent.exists() and not path.parent.resolve().is_relative_to(root.resolve()):
        problem = "its folder is outside the project root"
    if problem is None:
        try:
            write_text_atomic(path, waivers_text(entries))
            return
        except OSError as err:
            problem = f"cannot be written ({err.strerror or err})"
    raise SpeconeError(f"{WAIVER_FILE} {problem}; nothing was written")


def check_waivers(
    raw: object, n_findings: int, advisory_ids: Mapping[str, str] | None
) -> list[FieldError]:
    """Checks the waivers of the report input (AC02).

    Args:
        raw: The `waivers` value.
        n_findings: The number of code findings (`F1` .. `F<n>`).
        advisory_ids: Advisory IDs and aliases mapped to the listed advisory
            ID, or None before the lookup (advisory IDs are not checked yet).

    Returns:
        One error per failing field; `index` is the waiver's position.
    """
    if not isinstance(raw, list):
        return [FieldError(None, "waivers", "must be a list")]
    errors: list[FieldError] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            errors.append(FieldError(index, "waiver", "must be an object"))
            continue
        errors += [
            FieldError(index, f"waiver.{key}", "unknown field")
            for key in item
            if key not in WAIVER_FIELDS
        ]
        for name in ("by", "reason"):
            value = item.get(name)
            if not isinstance(value, str) or not value.strip():
                errors.append(FieldError(index, f"waiver.{name}", "must be a non-empty string"))
        target = _waiver_target(item.get("id"), n_findings, advisory_ids)
        if isinstance(target, FieldError):
            errors.append(FieldError(index, target.field, target.message))
        elif target is not None:
            if target in seen:
                errors.append(FieldError(index, "waiver.id", f"{target} is waived twice"))
            seen.add(target)
    return errors


def _waiver_target(
    value: object, n_findings: int, advisory_ids: Mapping[str, str] | None
) -> str | FieldError | None:
    """Resolves a waiver ID to `F<n>` or a listed advisory ID.

    Returns:
        The target ID, an error, or None for an advisory ID not checked yet.
    """
    if not isinstance(value, str) or not value.strip():
        return FieldError(
            None, "waiver.id", "must be a finding ID such as F1, an advisory ID or a check ID"
        )
    match = findings.FINDING_ID_RE.match(value)
    if match:
        if not 1 <= int(match.group(1)) <= n_findings:
            return FieldError(None, "waiver.id", f"{value}: there are {n_findings} code finding(s)")
        return value
    if advisory_ids is None:
        return None
    if value not in advisory_ids:
        return FieldError(
            None, "waiver.id", f"{value} is not an advisory or check finding found by this audit"
        )
    return advisory_ids[value]


# FLOW-SHIP-AC04: the statuses a code finding may have in the `--sarif` input.
CODE_STATUSES = ("open", "fixed")


def split_statuses(
    items: Sequence[object],
) -> tuple[list[object], list[str], list[FieldError]]:
    """Takes the optional `status` (`open` or `fixed`, default `open`) off each code finding.

    Args:
        items: The findings from the input.

    Returns:
        The findings without `status`, the status of each, and one error per
        finding whose status is another value.
    """
    rest: list[object] = []
    statuses: list[str] = []
    errors: list[FieldError] = []
    for index, item in enumerate(items):
        status: object = "open"
        if isinstance(item, dict) and "status" in item:
            status = item["status"]
            item = {k: v for k, v in item.items() if k != "status"}
        if status not in CODE_STATUSES:
            errors.append(FieldError(index, "status", "must be `open` or `fixed`"))
        rest.append(item)
        statuses.append(status if isinstance(status, str) else "open")
    return rest, statuses, errors


def _slug(advisory_id: str) -> str:
    """Turns an advisory ID into a finding slug (lower-case, at most 64)."""
    slug = re.sub(r"[^a-z0-9]+", "-", advisory_id.lower()).strip("-")[: findings.SLUG_MAX]
    return slug.strip("-") or "advisory"


def advisory_findings(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Maps one advisory to stored findings, one per app manifest (AC02).

    Args:
        item: An advisory with `apps`.

    Returns:
        The findings with lens `dependencies`.
    """
    fixed = ", ".join(item["fixed"]) or "no fixed version"
    upgrade = item["upgrade_to"]
    label = f"{item['package']} {item['version']}"
    out: list[dict[str, Any]] = []
    for use in item["apps"]:
        out.append(
            {
                "id": item["id"],
                "lens": "dependencies",
                "severity": FINDING_SEVERITY[item["severity"]["level"]],
                "slug": _slug(item["id"]),
                "file": use["source"],
                "line": use["line"],
                "ac": None,
                "summary": f"{label}: {item['summary'] or item['id']}",
                "evidence": f"OSV {item['id']} affects {label}; fixed in {fixed}",
                "verified": False,
                "cwe": item["cwe"][0] if item["cwe"] else None,
                "fix": f"upgrade {label_of(item)} to {upgrade}"
                if upgrade
                else "no fixed version published",
                "status": "open",
                "waiver": None,
                "advisory": item,
            }
        )
    return out


def check_finding(item: dict[str, Any]) -> dict[str, Any]:
    """Maps a check finding to a stored finding, lens `checks` (SECURITY-CHECKS-AC05).

    Its SARIF `ruleId` is `checks/<rule>`; the severity maps as an advisory's.
    """
    where = item["file"] + (f":{item['line']}" if item["line"] is not None else "")
    return {
        "id": item["id"],
        "lens": "checks",
        "severity": FINDING_SEVERITY[item["severity"]],
        "slug": item["rule"],
        "file": item["file"],
        "line": item["line"],
        "ac": None,
        "summary": item["message"],
        "evidence": f"specone audit rule {item['rule']} at {where}",
        "verified": True,
        "cwe": None,
        "fix": item["message"],
        "status": "open",
        "waiver": None,
        "check": item,
    }


def report(
    code: Sequence[dict[str, Any]],
    advisories: Sequence[dict[str, Any]],
    waivers: Sequence[dict[str, Any]],
    advisory_ids: Mapping[str, str] | None = None,
    checks: Sequence[dict[str, Any]] = (),
) -> dict[str, Any]:
    """Builds the SARIF 2.1.0 report (AC02).

    Args:
        code: The checked code findings, in input order (`F1` first).
        advisories: The advisories with `apps`, in output order.
        waivers: The checked waivers.
        advisory_ids: Advisory IDs and aliases (and check IDs) mapped to the listed ID.
        checks: The check findings (SECURITY-CHECKS-AC05), after the advisories.

    Returns:
        The SARIF log, built with the CLI-FINDINGS mapping.
    """
    ids = dict(advisory_ids or {})
    today = today_utc()
    waived: dict[str, dict[str, str]] = {}
    for waiver in waivers:
        target = waiver["id"] if findings.FINDING_ID_RE.match(waiver["id"]) else ids[waiver["id"]]
        waived[target] = {
            "by": cast(str, _masked(waiver["by"])),
            "reason": cast(str, _masked(waiver["reason"])),
            "at": today,
        }
    stored: list[dict[str, Any]] = []
    for number, item in enumerate(code, start=1):
        status = item.get("status") or "open"  # FLOW-SHIP-AC04: `fixed` or `open`
        stored.append({"id": f"F{number}", **item, "status": status, "waiver": None})
    for item in advisories:
        stored += advisory_findings(item)
    stored += [check_finding(item) for item in checks]
    for finding in stored:
        # WAIVER-STORE-AC02: an advisory (or check finding) shows its stored waiver,
        # else its input one, which stays in this report only (WAIVER-HUMAN-AC02).
        kept = (finding.get("advisory") or finding.get("check") or {}).get("waiver")
        if kept or finding["id"] in waived:
            finding["status"] = "waived"
            finding["waiver"] = dict(kept) if kept else waived[finding["id"]]
    return findings.sarif_log(stored, run_properties={"source": "specone audit"})


# ---------------------------------------------------------------- command


def register(subparsers: Subparsers) -> None:
    """Registers `specone audit`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(
        subparsers,
        "audit",
        "check dependency versions against OSV; with --sarif, write the security report",
        needs_config=False,
    )
    parser.add_argument(
        "--sarif", metavar="PATH", help="write the SARIF 2.1.0 security report here (needs --input)"
    )
    parser.add_argument(
        "--input",
        metavar="FILE",
        help=(
            'with --sarif: JSON {"findings": [...], "waivers": [{"id": "F1", "by": "...", '
            '"reason": "..."}]} (`-` reads stdin); findings use the `specone findings add` '
            'format with lens security and an optional "status": "open" (default) or "fixed"'
        ),
    )
    parser.add_argument(
        "--issue",
        action="store_true",
        help="print the advisories as Markdown for a GitHub issue (with --json: the `issue` field)",
    )
    parser.set_defaults(run=run)
    # WAIVER-HUMAN-AC01: `waive` is a subcommand word, as in `findings waive`; plain
    # `specone audit` keeps every flag.
    actions = parser.add_subparsers(dest="audit_action", metavar="<action>")
    waive = actions.add_parser(
        "waive",
        parents=[global_flags()],
        help="store one advisory or check waiver for 30 days (human-only: the owner runs it)",
    )
    waive.add_argument(
        "advisory",
        metavar="ID",
        help="advisory ID, for example GHSA-xxxx-xxxx-xxxx, or a check ID from `specone audit`",
    )
    waive.add_argument("--reason", required=True, help="why it is not fixed now")
    waive.add_argument("--by", help="who waives it (default: git config user.name)")


def _osv_error(err: OsvError) -> SpeconeError:
    """The user-facing error for an OSV failure (AC01)."""
    return SpeconeError(
        f"cannot reach the OSV database at {OSV_HOST} ({err}); check the network and run again"
    )


def _sarif_target(project: Project, raw: str) -> tuple[Path, str]:
    """Checks the `--sarif` path: inside the root and not a secret name.

    Returns:
        The absolute path and its root-relative POSIX form.

    Also refuses `-`, a folder, a path under a file and an existing file
    that is not a specone SARIF report (AUDIT-INPUTS-AC04, AC05), all
    before detection and any OSV call.

    Raises:
        SpeconeError: When the path is refused.
    """
    if raw == "-":
        raise UsageError("--sarif needs a file path; it does not write to stdout")
    path = Path(os.path.normpath(os.path.join(os.getcwd(), raw))).resolve()
    root = project.root.resolve()
    if path == root:
        raise UsageError(f"--sarif {raw}: is a folder")
    if not path.is_relative_to(root):
        raise SpeconeError(f"--sarif {raw}: must be a file inside the project root {root}")
    if is_secret(path):
        raise SpeconeError(f"--sarif {raw}: the name matches the secret denylist")
    rel = path.relative_to(root).as_posix()
    if _specone_owned(project, root, path):
        raise UsageError(f"--sarif {rel}: refusing to overwrite a specone file; pick another path")
    if path.is_dir():
        raise UsageError(f"--sarif {raw}: is a folder")
    if any(p.exists() and not p.is_dir() for p in path.parents if p.is_relative_to(root)):
        raise UsageError(f"--sarif {raw}: a parent is a file")
    if (path.exists() or path.is_symlink()) and not _specone_report(path):
        raise UsageError(
            f"{raw} exists and is not a specone SARIF report; pick another path or delete it"
        )
    return path, rel


SARIF_REPLACE_MAX = 1024 * 1024


def _specone_report(path: Path) -> bool:
    """Tells whether a file is a SARIF log specone wrote (AUDIT-INPUTS-AC05).

    True only for a regular file of at most 1 MB holding JSON whose
    `runs[0].tool.driver.name` is `specone`; any read or parse error is False.
    """
    try:
        raw = read_bounded(path, SARIF_REPLACE_MAX)
        data = json.loads(raw) if len(raw) <= SARIF_REPLACE_MAX else None
    except (OSError, ValueError, RecursionError):
        return False
    runs = data.get("runs") if isinstance(data, dict) else None
    run = runs[0] if isinstance(runs, list) and runs else None
    tool = run.get("tool") if isinstance(run, dict) else None
    driver = tool.get("driver") if isinstance(tool, dict) else None
    return isinstance(driver, dict) and driver.get("name") == "specone"


def _specone_owned(project: Project, root: Path, path: Path) -> bool:
    """Tells whether specone owns `path` (CLI-HARDENING-AC01).

    True for a spec file, a path under the specs folder or `.git/`, or under
    `.specone/` outside `.specone/reports/`.

    Parts compare case-folded, for case-insensitive file systems.
    """
    parts = tuple(part.casefold() for part in path.relative_to(root).parts)
    if parts[0] == ".git":
        return True
    if parts[0] == ".specone":
        return parts[:2] != (".specone", "reports") or len(parts) == 2
    specs = project.specs_dir.resolve()
    if specs == root:
        return parts[-1] in SPEC_FILE_NAMES
    spec_parts = tuple(part.casefold() for part in specs.relative_to(root).parts)
    return parts[: len(spec_parts)] == spec_parts


def _read_report_input(source: str) -> tuple[list[object], object]:
    """Reads the `--input` file: `{"findings", "waivers"}` or a bare list.

    Raises:
        SpeconeError: For a secret file name, an unreadable file or bad JSON.
    """
    text = findings.read_input(source)
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as err:  # also a number of over 4,300 digits
        raise SpeconeError(f"audit input: not valid JSON: {err}") from err
    if isinstance(data, list):
        return list(data), []
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        return list(data["findings"]), data.get("waivers", [])
    raise SpeconeError("audit input: expected a list or an object with a `findings` list")


def packages(advisories: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Groups advisories by package version with one upgrade each (AC03).

    `upgrade_to` is the lowest listed fixed version that fixes every advisory
    of the package: the highest of their own `upgrade_to` values, compared by
    `version_key`; null when one advisory has none. `upgrade_major` comes
    from the row's own `version` and `upgrade_to` (AUDIT-MAJOR-AC01).
    `transitive` and `via` are copied from the package's advisories when
    they have them (AUDIT-TRANSITIVE-AC01); advisories without them give a
    row without them.

    Args:
        advisories: The advisories.

    Returns:
        One row per package version, sorted by name, ecosystem and version.
    """
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for item in advisories:
        key = (str(item["package"]), str(item["ecosystem"]), str(item["version"]))
        groups.setdefault(key, []).append(item)
    rows: list[dict[str, Any]] = []
    for (name, ecosystem, version), items in sorted(groups.items()):
        targets = [item.get("upgrade_to") for item in items]
        upgrade: str | None = None
        if all(isinstance(t, str) and version_key(t) is not None for t in targets):
            upgrade = max(cast(list[str], targets), key=_sort_key)
        rows.append(
            {
                "name": name,
                "ecosystem": ecosystem,
                "version": version,
                "advisories": sorted(str(item["id"]) for item in items),
                "upgrade_to": upgrade,
                "upgrade_major": _upgrade_major(version, upgrade),
                **{k: items[0][k] for k in ("transitive", "via", "alias") if k in items[0]},
            }
        )
    return rows


def _payload(
    checked: int,
    advisories: list[dict[str, Any]],
    not_checkable: list[dict[str, Any]],
    detection: Detection | None,
    errors: Sequence[FieldError] = (),
    report_info: dict[str, Any] | None = None,
    tree_warnings: Sequence[dict[str, Any]] = (),
    stdlib: Sequence[dict[str, Any]] = (),
    app_warnings: Sequence[dict[str, Any]] = (),
    checks: Checks | None = None,
) -> dict[str, Any]:
    """Builds the `specone.audit/1` data; `tree_warnings` follow the detection warnings.

    `stdlib` is the `go_stdlib` list (AUDIT-GO-STDLIB-AC01); `app_warnings`
    (`app_missing`, AUDIT-INPUTS-AC07) come first; the `checks` findings and
    their warnings come last (SECURITY-CHECKS-AC05).
    """
    return {
        "checked": checked,
        "advisories": advisories,
        "packages": packages(advisories),
        "go_stdlib": list(stdlib),
        "not_checkable": not_checkable,
        "checks": checks.findings if checks else [],
        "warnings": [
            *app_warnings,
            *([w.to_dict() for w in detection.warnings] if detection else []),
            *tree_warnings,
            *(checks.warnings if checks else []),
        ],
        "errors": [e.to_dict() for e in errors],
        "report": report_info,
        "next": None,
    }


def _error_result(errors: Sequence[FieldError]) -> Result:
    """The result for invalid report input: exit 1, nothing written."""
    lines = []
    for error in errors:
        kind = "waiver" if error.field.startswith("waiver") else "finding"
        where = "" if error.index is None else f" {error.index + 1}"
        field = error.field.removeprefix("waiver.")
        lines.append(f"{kind}{where}: {field}: {error.message}")
    lines.append("nothing was written")
    return Result(SCHEMA, _payload(0, [], [], None, errors), 1, "\n".join(lines))


def _indirect_checked(detection: Detection) -> bool:
    """Tells whether a Go `// indirect` module was queried (GO-AUDIT-AC01)."""
    return any(
        dep.ecosystem == "go"
        and dep.group == "indirect"
        and dep.resolved is not None
        and registry_version(dep.resolved)
        for app in detection.apps
        for dep in app.dependencies
    )


def _direct_only(detection: Detection, trees: Trees) -> bool:
    """Tells whether to print "checked direct dependencies only".

    Not when a Go `// indirect` module was queried (GO-AUDIT-AC01), nor when
    every npm and Python app has a lockfile tree (AUDIT-TRANSITIVE-AC01).
    """
    if _indirect_checked(detection):
        return False
    needed = {
        (app.name, dep.ecosystem)
        for app in detection.apps
        for dep in app.dependencies
        if dep.ecosystem != "go"
    }
    return not trees or not needed <= set(trees)


# C0, DEL, C1, the line and paragraph separators and the Unicode bidi controls.
_CONTROL_RE = re.compile(
    "[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069]"
)


def one_line(value: object) -> str:
    """Turns every line break and control character into a space (AUDIT-INPUTS-AC08)."""
    return _CONTROL_RE.sub(" ", str(value))


def label_of(item: Mapping[str, Any], key: str = "package") -> str:
    """A package name as shown: `real (installed as alias)` for an npm alias (AUDIT-INPUTS-AC01)."""
    alias = item.get("alias")
    return f"{item[key]} (installed as {alias})" if alias else str(item[key])


SHOWN_ORDER = ("critical", "high", "unknown", "medium", "low")  # SECURITY-CLARITY-AC02


def levels_line() -> str:
    """The one mapping line of shown word, stored level and SARIF level (SEVERITY-ONE-AC02).

    Built from `FINDING_SEVERITY` and `findings.LEVELS`, so it never states
    a map of its own; shown words with the same stored level share a part.
    """
    groups: list[tuple[list[str], str]] = []
    for word in SHOWN_ORDER:
        stored = FINDING_SEVERITY[word]
        if groups and groups[-1][1] == stored:
            groups[-1][0].append(word)
        else:
            groups.append(([word], stored))
    parts = [
        f"{' and '.join(words)} = {stored} ({'SARIF ' if not i else ''}{findings.LEVELS[stored]})"
        for i, (words, stored) in enumerate(groups)
    ]
    return ", ".join(parts)


def _text(data: dict[str, Any], direct_only: bool) -> str:
    """Builds the text report; `direct_only` adds the direct-dependencies line."""
    lines = [
        f"{a['severity']['level']} {label_of(a)} {a['version']} {a['id']} "
        f"fixed: {', '.join(a['fixed']) or 'none'}"
        + (f" (via {', '.join(a['via'])})" if a.get("via") else "")
        + (f" waived until {a['waiver']['until']}" if a.get("waiver") else "")
        for a in data["advisories"]
    ]
    lines += [  # SECURITY-CHECKS-AC05: one line per check finding, after the advisories
        f"{c['severity']} {c['rule']} {c['file']}"
        + (f":{c['line']}" if c["line"] is not None else "")
        + (f" waived until {c['waiver']['until']}" if c.get("waiver") else "")
        for c in data.get("checks", [])
    ]
    lines += [
        f"Go standard library {item['version']} for {item['app']} "
        + (
            f"(from [audit] go_version, {item['source']})"
            if item["directive"] == "config"
            else f"(from the {item['directive']} line, {item['source']}:{item['line']})"
        )
        for item in data.get("go_stdlib", [])
    ]
    for dep in data["not_checkable"]:
        where = dep["source"] + (f":{dep['line']}" if dep["line"] else "")
        name = f"{dep['app']} {dep['name']}"
        if dep["constraint"] is not None:
            name += f" {dep['constraint']}"
        lines.append(f"not checkable: {name} ({where}): {dep['reason']}")
    lines += [
        f"upgrade {label_of(p, 'name')} {p['version']} to {p['upgrade_to']} "
        f"(fixes {len(p['advisories'])})" + (" (major)" if p["upgrade_major"] else "")
        for p in data["packages"]
        if p["upgrade_to"] and len(p["advisories"]) > 1
    ]
    lines.append(
        f"checked {data['checked']} dependency version(s), {len(data['advisories'])} advisory(ies)"
    )
    if direct_only:
        lines.append("checked direct dependencies only")
    if data["checked"]:
        lines.append(
            f"sent {data['checked']} package name(s) and version(s) to api.osv.dev "
            "(nothing else leaves this machine)"
        )
    lines += [f"warning: {w['code']}: {w['message']}" for w in data["warnings"]]
    info = data["report"]
    if info:
        lines.append(
            f"report: {info['path']} ({info['results']} result(s): {info['code_findings']} code "
            f"finding(s), {info['advisories']} advisory finding(s), {info.get('checks', 0)} check "
            f"finding(s), {info['waived']} waived)"
        )
        lines.append(f"levels: {levels_line()}")  # SEVERITY-ONE-AC02
    if data["next"]:
        lines.append(f"next: {data['next']}")
    return "\n".join(one_line(line) for line in lines)  # AUDIT-INPUTS-AC08


def fix_text(item: dict[str, Any]) -> str | None:
    """The fix skill's bug text for an advisory, or None without a fixed version."""
    version = item.get("upgrade_to")
    if not version:
        return None
    if item.get("ecosystem") == "Go" and item.get("package") == STDLIB:
        # GO-VERSION-OVERRIDE-AC03 (every app from `[audit] go_version`, no line)
        # and AUDIT-GO-STDLIB-AC04: the Go toolchain is the fix, never `stdlib`.
        apps = item.get("apps") or []
        if apps and all(app.get("line") is None for app in apps):
            fix = f"build with Go {version} or later, then set [audit] go_version to {version}"
        else:
            fix = f"use Go {version} or later"
        return f"{fix} ({item['id']})"
    return f"upgrade {label_of(item)} to {version} ({item['id']})"


def next_step(project: Project, advisories: Sequence[dict[str, Any]]) -> str | None:
    """The `next` text (SECURITY-NEXT-AC02), or None.

    Names the security skill and the fix command of the most severe advisory
    with a fixed version (`advisories` come sorted by severity), the way
    `specone next` names skills; with advisories but none with a fixed
    version, names only the security skill; None with no advisory. The fix
    command uses the package row's `upgrade_to` when it has one, else the
    advisory's own fixed version (E2E-FIXES-AC05).
    """
    if not advisories:
        return None
    rows = {
        (r["name"], r["ecosystem"], r["version"]): r["upgrade_to"] for r in packages(advisories)
    }

    def target(item: dict[str, Any]) -> dict[str, Any]:
        key = (str(item["package"]), str(item["ecosystem"]), str(item["version"]))
        upgrade = rows.get(key)
        return {**item, "upgrade_to": upgrade} if upgrade else item

    first = next((text for item in advisories if (text := fix_text(target(item)))), None)
    if first is None:
        return f"{skill_ref(project, 'security')} reviews them; no fixed version yet"
    return (
        f"{skill_ref(project, 'security')} fixes them with tests, "
        f"or {skill_ref(project, 'fix')} {first} for one"
    )


ISSUE_LIMIT = 60_000


def _cell(value: object) -> str:
    """One table cell: `|` escaped and line breaks replaced by spaces (SCHEDULED-AUDIT-AC03).

    Other control characters become spaces too, as in the text output (AUDIT-INPUTS-AC08).
    """
    return one_line(" ".join(str(value).replace("|", "\\|").splitlines()))


def issue_text(data: dict[str, Any]) -> str:
    """Builds the Markdown for the audit issue (SCHEDULED-AUDIT-AC03).

    Args:
        data: The `specone.audit/1` payload.

    Returns:
        The counts line, then one table row per advisory and a "How to fix"
        section with one fix command per shown row with a fixed version
        (SECURITY-NEXT-AC03; rows and commands cut above 60,000
        characters), or `No known advisories.`.
    """
    lines = [
        f"Checked {data['checked']} package(s); {len(data['not_checkable'])} could not be checked."
    ]
    # WAIVER-STORE-AC02: waived advisories are left out and counted in one line.
    advisories = [a for a in data["advisories"] if not a.get("waiver")]
    n_waived = len(data["advisories"]) - len(advisories)
    note = [f"{n_waived} waived in {WAIVER_FILE} until their dates."] if n_waived else []
    if not advisories:
        return "\n".join([*lines, "", "No known advisories.", *note])
    lines += ["", "| Package | Version | Advisory | Fixed |", "| --- | --- | --- | --- |"]
    how = [
        "",
        "## How to fix",
        "",
        "Run `/specone:security` in Claude Code (or the skill `specone-security` in other "
        "tools): it fixes each advisory you pick with a test, on its own branch.",
    ]
    intro = [
        "",
        "Or fix one advisory with its fix command (in other tools, the skill "
        "`specone-fix` with the same text):",
        "",
    ]

    def size(parts: Sequence[str]) -> int:
        return sum(len(part) + 1 for part in parts)

    def cut(left: int) -> str:
        return f"... and {left} more; run specone audit locally"

    # Every part counts: the head, rows, cut line, "How to fix" and commands (AUDIT-INPUTS-AC06).
    used = size(lines) - 1 + size(how) + size(note)
    rows: list[str] = []
    commands: list[str] = []
    for shown, item in enumerate(advisories):
        fixed = ", ".join(item["fixed"]) or "none"
        row = (
            f"| `{_cell(label_of(item))}` | {_cell(item['version'])} | "
            f"`{_cell(item['id'])}` | {_cell(fixed)} |"
        )
        text = fix_text(item)
        command = f"- `/specone:fix {_cell(text)}`" if text else ""
        extra = len(row) + 1 + (len(command) + 1 if command else 0)
        if command and not commands:
            extra += size(intro)
        left = len(advisories) - shown - 1
        tail = len(cut(left)) + 1 if left else 0
        if used + extra + tail > ISSUE_LIMIT:
            rows.append(cut(len(advisories) - shown))
            break
        used += extra
        rows.append(row)
        if command:
            commands.append(command)
    lines += [*rows, *note, *how]
    if commands:
        lines += [*intro, *commands]
    return "\n".join(lines)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone audit`.

    Args:
        args: The parsed arguments (`sarif`, `input`, `issue`).
        project: The project.

    Returns:
        The `specone.audit/1` result (with `--issue`: the issue Markdown as
        text and in `issue`): exit 0 with or without advisories; exit 1
        for invalid report input (nothing written).

    Raises:
        UsageError: For `--sarif` without `--input` or the reverse, or
            `--issue` with `--sarif`.
        SpeconeError: When OSV cannot be reached, or for a refused path.
    """
    if getattr(args, "audit_action", None) == "waive":
        return run_waive(args, project)
    if (args.sarif is None) != (args.input is None):
        raise UsageError("--sarif and --input go together")
    if args.issue and args.sarif is not None:
        raise UsageError(
            "--issue and --sarif do not go together: --issue prints the issue text, "
            "--sarif writes the security report; run them separately"
        )
    code: list[dict[str, Any]] = []
    raw_waivers: object = []
    target: tuple[Path, str] | None = None
    if args.sarif is not None:
        target = _sarif_target(project, args.sarif)
        items, raw_waivers = _read_report_input(args.input)
        items, statuses, status_errors = split_statuses(items)
        code, errors = findings.check_findings(items, lens="security", ac_ids=())
        errors = status_errors + errors
        code = [{**item, "status": status} for item, status in zip(code, statuses, strict=False)]
        if not errors:  # findings name real files and lines (owner plan C.3)
            errors = findings.check_locations(project.root, code)
        errors += check_waivers(raw_waivers, len(items), None)
        if errors:
            return _error_result(errors)
    public = public_hosts(project.config)  # checked before detection and any OSV call
    named = private_packages(project.config)
    go_version = go_version_override(project.config)  # GO-VERSION-OVERRIDE-AC02
    go_patterns = go_private(os.environ)
    refs = apps_from_config(project.config) if project.has_config else None
    missing = [
        {
            "code": "app_missing",
            "app": ref.name,
            "files": [],
            "message": f"{ref.name}: [[apps]] path {ref.path} is not a folder; "
            "fix the path in .specone/config.toml",
        }
        for ref in refs or []
        if not (project.root / ref.path).is_dir()
    ]  # AUDIT-INPUTS-AC07
    files = list_files(project.root)
    detection = detect(project.root, refs, files=files)
    go_all = False
    env_warnings: list[dict[str, Any]] = []
    secrets_warning = config_warning(current_rules())  # SECRET-LIST-AC05
    secrets_warnings = [secrets_warning] if secrets_warning else []
    go_mods = [root_rel(a.path, GO_MOD) for a in detection.apps if "go" in a.languages]
    if go_mods and not os.environ.get("GOPRIVATE"):  # AUDIT-PRIVATE-AC03
        value, problem = go_env_private()
        if value is not None:
            go_patterns = go_private({"GOPRIVATE": value}, "go env")
        else:
            go_all = problem == GO_ENV_FAILED
            env_warnings.append(
                {"code": "goprivate_unread", "app": None, "files": go_mods, "message": problem}
            )
    settings = private_settings(project.root, files, detection, public)
    unrecorded: list[dict[str, Any]] = []
    trees, tree_warnings, private = _trees(
        project.root, detection, public, settings, named, unrecorded
    )
    tree_warnings = _lock_warnings(files, detection, tree_warnings)
    # The tree walk finds an alias by its folder; queries use the real name.
    queried, alias_of = real_names(detection, npm_aliases(project.root, detection, private, named))
    queries, not_checkable = collect(queried, trees, private, go_patterns, named, go_all)
    stdlib_queries, stdlib_items, stdlib_rows = go_stdlib(project.root, detection, go_version)
    for query, uses in stdlib_queries.items():  # AUDIT-GO-STDLIB-AC01
        queries.setdefault(query, []).extend(uses)
    not_checkable = sorted([*not_checkable, *stdlib_rows], key=lambda d: (d["app"], d["name"]))
    go_via, go_warnings = _go_parents(project.root, detection)
    marks = transitive_marks(queried, trees, go_via, private)
    for query in stdlib_queries:
        marks.setdefault(query, {"transitive": False, "via": []})
    for query, alias in alias_of.items():
        if query in marks:
            marks[query]["alias"] = alias
    from concurrent.futures import ThreadPoolExecutor  # lazy (speed, Q1)

    # SECURITY-CHECKS: the checks read local files while OSV answers; on an OSV
    # error they are not shown (Constraints).
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(run_checks, project.root)
        try:
            found = lookup(list(queries))
        except OsvError as err:
            raise _osv_error(err) from err
        checks = pending.result()
    # SECURITY-CHECKS-AC05: severity (critical first), file, line (none first), rule.
    checks.findings.sort(
        key=lambda c: (LEVELS.index(c["severity"]), c["file"], c["line"] or 0, c["rule"])
    )
    advisories: list[dict[str, Any]] = []
    for query, items_found in found.items():
        for item in items_found:
            advisories.append({**item, **marks[query], "apps": queries[query]})
    advisories.sort(key=lambda a: (LEVELS.index(a["severity"]["level"]), a["package"], a["id"]))
    report_info: dict[str, Any] | None = None
    today = today_utc()
    stored = load_waivers(project.root, today)  # WAIVER-STORE-AC02, AC04
    mark_waived(advisories, stored.active(today))
    mark_checks_waived(checks.findings, stored.active(today))
    if target is not None:
        ids: dict[str, str] = {item["id"]: item["id"] for item in checks.findings}
        for item in advisories:
            ids[item["id"]] = item["id"]
            for alias in item["aliases"]:
                ids.setdefault(alias, item["id"])
        errors = check_waivers(raw_waivers, len(code), ids)
        if errors:
            return _error_result(errors)
        if stored.broken:  # WAIVER-STORE-AC04: a hand-edited file is fixed first
            raise SpeconeError(
                f"{WAIVER_FILE} is not valid TOML or has a broken entry (see the warnings of "
                "`specone audit`); fix or delete it by hand; no report was written"
            )
        # WAIVER-HUMAN-AC02: input waivers go into this report only; the file is never written.
        waivers = cast(list[dict[str, Any]], raw_waivers)
        log = report(code, advisories, waivers, ids, checks.findings)
        path, rel = target
        try:
            write_json_atomic(path, log)
        except OSError as err:
            raise SpeconeError(f"{rel} cannot be written ({err.strerror or err})") from err
        results = log["runs"][0]["results"]
        report_info = {
            "path": rel,
            "results": len(results),
            "code_findings": len(code),
            "advisories": len(results) - len(code) - len(checks.findings),
            "checks": len(checks.findings),
            "waived": sum(1 for r in results if "suppressions" in r),
        }
    data = _payload(
        len(queries),
        advisories,
        not_checkable,
        detection,
        (),
        report_info,
        [
            *tree_warnings,
            *unrecorded,
            *env_warnings,
            *go_warnings,
            *secrets_warnings,
            *stored.warnings,
        ],
        stdlib_items,
        missing,
        checks,
    )
    data["next"] = next_step(project, [a for a in advisories if a["waiver"] is None])
    if args.issue:
        data["issue"] = issue_text(data)
        return Result(SCHEMA, data, 0, data["issue"])
    return Result(SCHEMA, data, 0, _text(data, _direct_only(detection, trees)))


def run_waive(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone audit waive <ID> --reason <reason> [--by <name>]` (WAIVER-HUMAN-AC01).

    Stores one advisory waiver in the waiver file for 30 days, as the report
    run stored it before: the entry of the same ID is replaced, expired ones
    are removed and every other entry is kept. No network is used.

    Args:
        args: The parsed arguments (`advisory`, `reason`, `by`).
        project: The project.

    Returns:
        The `specone.audit-waive/1` result.

    Raises:
        UsageError: For an audit option before `waive`, an ID that is not an
            advisory ID, a missing or placeholder reason, or no name.
        SpeconeError: For a broken or unwritable waiver file.
    """
    used = [
        flag
        for flag, value in (
            ("--sarif", args.sarif),
            ("--input", args.input),
            ("--issue", args.issue),
        )
        if value
    ]
    if used:
        raise UsageError(
            f"{used[0]} does not go with waive; waive must be the first word after audit"
        )
    ident = args.advisory
    if not ADVISORY_ID_RE.fullmatch(ident) and not CHECK_ID_RE.fullmatch(ident):
        raise UsageError(
            f"{ident!r} is neither an advisory ID (GHSA-, CVE-, PYSEC-, GO-, RUSTSEC-, MAL- or "
            "OSV-) nor a check ID (`<rule>:<file>:<line>`, or `secret-file:<file>`, as "
            "`specone audit --json` lists it); a review finding of a spec is waived with "
            "`specone findings waive`"
        )
    reason = args.reason
    if not reason.strip():
        raise UsageError("--reason must not be empty")
    if found := PLACEHOLDER_RE.search(reason):
        raise UsageError(f"replace the placeholder {found.group(0)!r} with your reason")
    from specone.approve import git_identity  # approve imports state peers

    by = (args.by or "").strip() or (git_identity(project)["name"] or "").strip()
    if not by:
        raise UsageError(
            "no name for the waiver: set `git config user.name`, or run "
            f"`specone audit waive {ident} --reason <reason> --by <name>` in a terminal"
        )
    today = today_utc()
    # Read to write under one lock, so no waive is lost (FIX-BATCH-SIX-AC03). The
    # lock sits in `.specone/state/`, which `runtime_dir` keeps inside the root.
    with locked(local_file(project, "audit-waivers.toml")):
        stored = load_waivers(project.root, today)
        if stored.broken:  # WAIVER-STORE-AC04: a hand-edited file is never overwritten
            raise SpeconeError(
                f"{WAIVER_FILE} is not valid TOML or has a broken entry (see the warnings of "
                "`specone audit`); fix or delete it by hand; nothing was written"
            )
        until = (date.fromisoformat(today) + timedelta(days=WAIVER_DAYS)).isoformat()
        waiver = {
            "id": ident,
            "by": cast(str, _masked(by)),
            "reason": cast(str, _masked(reason)),
            "at": today,
            "until": until,
        }
        write_waivers(project.root, new_store(stored, [waiver], today) or [waiver])
    return Result(WAIVE_SCHEMA, {"waiver": waiver}, 0, f"Waived {ident} until {until}.")
