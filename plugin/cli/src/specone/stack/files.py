"""File listing and the only file reader of specone.stack (spec: CLI-STACK).

`read_text` refuses names on the secret denylist before opening anything, so
detection never opens a secret file (CLI-STACK-AC05).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from specone.secrets import is_secret, read_bounded, walk_files

MAX_FILE_BYTES = 5 * 1024 * 1024


class ReadError(Exception):
    """A file that cannot be read: secret, too large, not UTF-8 or an OS error."""


def list_files(root: Path) -> frozenset[str]:
    """Lists the project's files through the shared walker.

    Args:
        root: The project root.

    Returns:
        POSIX paths relative to `root`.
    """
    return frozenset(p.relative_to(root).as_posix() for p in walk_files(root))


def read_text(path: Path) -> str:
    """Reads a small UTF-8 text file (CLI-STACK-AC05).

    Args:
        path: The file to read.

    Returns:
        The text, without a leading byte order mark.

    Raises:
        ReadError: When the name is on the denylist (the file is not opened),
            the file is larger than `MAX_FILE_BYTES`, is not valid UTF-8 or
            cannot be read.
    """
    if is_secret(path):
        raise ReadError(f"refusing to open a secret file: {path.name}")
    try:
        data = read_bounded(path, MAX_FILE_BYTES)
    except OSError as exc:
        raise ReadError(exc.strerror or str(exc)) from exc
    if len(data) > MAX_FILE_BYTES:
        raise ReadError("too large")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ReadError("not valid UTF-8") from exc
    return text.removeprefix("﻿")


def find_line(lines: Sequence[str], pattern: str, start: int = 0) -> int | None:
    """Finds the first line matching a pattern.

    Args:
        lines: The file's lines.
        pattern: A regular expression, matched with `re.search`.
        start: The 0-based index of the first line to search.

    Returns:
        The 1-based line number, or None when no line matches.
    """
    regex = re.compile(pattern)
    for index in range(max(start, 0), len(lines)):
        if regex.search(lines[index]):
            return index + 1
    return None


def header_line(lines: Sequence[str], header: str) -> int | None:
    """Finds a TOML table header or a JSON object key line.

    Args:
        lines: The file's lines.
        header: A TOML table name (`tool.poetry.dependencies`) or a JSON key.

    Returns:
        The 1-based line of `[header]` or `"header":`, or None.
    """
    escaped = re.escape(header)
    return find_line(lines, rf'^\s*\[\s*{escaped}\s*\]|"{escaped}"\s*:')


def find_key_line(lines: Sequence[str], key: str, header: str | None) -> int | None:
    """Finds the line of a TOML or JSON key, searched from its table header.

    Args:
        lines: The file's lines.
        key: The key as written in the file.
        header: The TOML table or JSON object holding the key, or None to
            search from the top.

    Returns:
        The 1-based line, or None when the header or the key is not found.
    """
    start = 0
    if header is not None:
        found = header_line(lines, header)
        if found is None:
            return None
        start = found - 1
    escaped = re.escape(key)
    pattern = rf"""^\s*(?:{escaped}|"{escaped}"|'{escaped}')\s*=|"{escaped}"\s*:"""
    return find_line(lines, pattern, start)


def pep503(name: str) -> str:
    """Normalizes a Python package name as in PEP 503 (CLI-STACK-AC02).

    Args:
        name: The name as written.

    Returns:
        The lower-case name with runs of `-`, `_` and `.` turned into `-`.
    """
    return re.sub(r"[-_.]+", "-", name).lower()


DOCKER_FROM_RE = re.compile(r"^\s*FROM\s+(?:--\S+\s+)*(?:\S+/)?(python|node):(\S+)", re.IGNORECASE)
DOCKER_TAG_RE = re.compile(r"v?(\d+(?:\.\d+){0,2})")


def docker_versions(text: str, image: str) -> list[tuple[str, int]]:
    """Lists the versions of one image in a Dockerfile's FROM lines.

    Args:
        text: The Dockerfile text.
        image: `python` or `node`.

    Returns:
        `(version, 1-based line)` per FROM line of the image whose tag starts
        with a version (`3.14-slim` gives `3.14`; `latest` is skipped).
    """
    found: list[tuple[str, int]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = DOCKER_FROM_RE.match(line)
        if match and match.group(1).lower() == image:
            tag = DOCKER_TAG_RE.match(match.group(2))
            if tag:
                found.append((tag.group(1), number))
    return found


def root_rel(app_path: str, rel: str) -> str:
    """Turns a path relative to an app folder into a root-relative one.

    Args:
        app_path: The app folder, root-relative POSIX (`.` for the root).
        rel: A path relative to the app folder (may start with `../`).

    Returns:
        The normalized root-relative POSIX path.
    """
    parts: list[str] = [] if app_path == "." else app_path.split("/")
    for part in rel.split("/"):
        if part == "..":
            if parts:
                parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts) or "."


def find_up(files: frozenset[str], app_path: str, names: Sequence[str]) -> tuple[str, str] | None:
    """Finds the nearest file with one of the names, from an app folder up to the root.

    Args:
        files: The project's files.
        app_path: The app folder, root-relative POSIX (`.` for the root).
        names: File names to look for, in priority order per folder.

    Returns:
        `(root-relative path, app-relative path)` of the first file found, or
        None.
    """
    parts: list[str] = [] if app_path == "." else app_path.split("/")
    for up in range(len(parts) + 1):
        folder = parts[: len(parts) - up]
        for name in names:
            rel = "/".join([*folder, name])
            if rel in files:
                return rel, "/".join([*([".."] * up), name])
    return None


def names_in(files: frozenset[str], folder: str) -> list[str]:
    """Lists the names of the files directly inside one folder.

    Args:
        files: The project's files.
        folder: A root-relative POSIX folder (`.` for the root).

    Returns:
        The sorted file names (not recursive).
    """
    prefix = "" if folder == "." else f"{folder}/"
    return sorted(
        rel[len(prefix) :]
        for rel in files
        if rel.startswith(prefix) and "/" not in rel[len(prefix) :]
    )


class AppFiles:
    """Reads files of one app folder and collects `manifest_invalid` warnings."""

    def __init__(self, root: Path, app: str, app_path: str, files: frozenset[str]) -> None:
        """Creates the reader.

        Args:
            root: The project root.
            app: The app name, used in warnings.
            app_path: The app folder, root-relative POSIX (`.` for the root).
            files: The project's files.
        """
        self.root = root
        self.app = app
        self.app_path = app_path
        self.files = files
        self.names = names_in(files, app_path)
        self.invalid: list[tuple[str, str]] = []
        # Root-relative included files that exist but could not be read (AUDIT-INPUTS-AC02).
        self.unread_includes: list[str] = []

    def has(self, rel: str) -> bool:
        """Tells whether an app-relative file exists in the walker's list."""
        return root_rel(self.app_path, rel) in self.files

    def read(self, rel: str) -> str | None:
        """Reads an app-relative file listed by the walker.

        Args:
            rel: The path relative to the app folder.

        Returns:
            The text, or None when the file is not listed or cannot be read
            (then an invalid entry is recorded).
        """
        if not self.has(rel):
            return None
        target = root_rel(self.app_path, rel)
        try:
            return read_text(self.root / target)
        except ReadError as exc:
            self.fail(rel, str(exc))
            return None

    def fail(self, rel: str, reason: str) -> None:
        """Records a file that cannot be used.

        Args:
            rel: The path relative to the app folder.
            reason: Why it cannot be used.
        """
        self.invalid.append((root_rel(self.app_path, rel), reason))
