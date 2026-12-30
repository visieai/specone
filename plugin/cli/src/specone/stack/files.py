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
    "."


def list_files(root: Path) -> frozenset[str]:
    "."







    return frozenset(p.relative_to(root).as_posix() for p in walk_files(root))


def read_text(path: Path) -> str:
    "."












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
    "."









    regex = re.compile(pattern)
    for index in range(max(start, 0), len(lines)):
        if regex.search(lines[index]):
            return index + 1
    return None


def header_line(lines: Sequence[str], header: str) -> int | None:
    "."








    escaped = re.escape(header)
    return find_line(lines, rf'^\s*\[\s*{escaped}\s*\]|"{escaped}"\s*:')


def find_key_line(lines: Sequence[str], key: str, header: str | None) -> int | None:
    "."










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
    "."







    return re.sub(r"[-_.]+", "-", name).lower()


DOCKER_FROM_RE = re.compile(r"^\s*FROM\s+(?:--\S+\s+)*(?:\S+/)?(python|node):(\S+)", re.IGNORECASE)
DOCKER_TAG_RE = re.compile(r"v?(\d+(?:\.\d+){0,2})")


def docker_versions(text: str, image: str) -> list[tuple[str, int]]:
    "."









    found: list[tuple[str, int]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = DOCKER_FROM_RE.match(line)
        if match and match.group(1).lower() == image:
            tag = DOCKER_TAG_RE.match(match.group(2))
            if tag:
                found.append((tag.group(1), number))
    return found


def root_rel(app_path: str, rel: str) -> str:
    "."








    parts: list[str] = [] if app_path == "." else app_path.split("/")
    for part in rel.split("/"):
        if part == "..":
            if parts:
                parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts) or "."


def find_up(files: frozenset[str], app_path: str, names: Sequence[str]) -> tuple[str, str] | None:
    "."










    parts: list[str] = [] if app_path == "." else app_path.split("/")
    for up in range(len(parts) + 1):
        folder = parts[: len(parts) - up]
        for name in names:
            rel = "/".join([*folder, name])
            if rel in files:
                return rel, "/".join([*([".."] * up), name])
    return None


def names_in(files: frozenset[str], folder: str) -> list[str]:
    "."








    prefix = "" if folder == "." else f"{folder}/"
    return sorted(
        rel[len(prefix) :]
        for rel in files
        if rel.startswith(prefix) and "/" not in rel[len(prefix) :]
    )


class AppFiles:
    "."

    def __init__(self, root: Path, app: str, app_path: str, files: frozenset[str]) -> None:
        "."







        self.root = root
        self.app = app
        self.app_path = app_path
        self.files = files
        self.names = names_in(files, app_path)
        self.invalid: list[tuple[str, str]] = []

        self.unread_includes: list[str] = []

    def has(self, rel: str) -> bool:
        "."
        return root_rel(self.app_path, rel) in self.files

    def read(self, rel: str) -> str | None:
        "."








        if not self.has(rel):
            return None
        target = root_rel(self.app_path, rel)
        try:
            return read_text(self.root / target)
        except ReadError as exc:
            self.fail(rel, str(exc))
            return None

    def fail(self, rel: str, reason: str) -> None:
        "."





        self.invalid.append((root_rel(self.app_path, rel), reason))
