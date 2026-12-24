r"""Unified diff parser: changed files and their hunks.

Paths come from the `---`/`+++` lines, or `rename from`/`rename to`, or the
`diff --git` header when a file has no hunks (mode change, binary, pure
rename). git C-quotes a path with special characters (`"a/caf\303\251.py"`); such
names are unquoted, so no changed file is dropped (REVIEW-MAP-AC01, AC04).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

from specone_review.workspace import head_file

_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class Hunk:
    """One hunk of a file diff (lines keep their `+`, `-` or ` ` prefix)."""

    path: str
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    lines: tuple[str, ...]
    old_path: str | None = field(default=None, compare=False)
    """The file's name before a rename, so a renamed secret file stays out
    (REVIEW-HARDEN-AC08); not compared, as the file diff holds it too."""


@dataclass(frozen=True)
class FileDiff:
    """The diff of one file."""

    path: str
    old_path: str | None
    status: Literal["A", "M", "D", "R"]
    hunks: tuple[Hunk, ...]
    nul_hunks: int = field(default=0, compare=False)
    """Hunks of a text file left out for a NUL byte (SECRET-LIST-AC07)."""


_STATUSES = ("A", "M", "D", "R")


def file_to_json(d: FileDiff) -> dict[str, Any]:
    """Returns a file diff as plain JSON data (the analyze artifact, FORK-SECURITY-AC02)."""
    return {
        "path": d.path,
        "old_path": d.old_path,
        "status": d.status,
        "hunks": [
            {
                "old_start": h.old_start,
                "old_len": h.old_len,
                "new_start": h.new_start,
                "new_len": h.new_len,
                "lines": list(h.lines),
            }
            for h in d.hunks
        ],
    }


def file_from_json(data: Mapping[str, Any]) -> FileDiff:
    """Returns the file diff `file_to_json` wrote.

    Args:
        data: One item of an artifact's `diff` list.

    Returns:
        The file diff; each hunk takes the file's `path`.

    Raises:
        ValueError: A field is missing or has the wrong type.
    """
    path, old_path, status = data.get("path"), data.get("old_path"), data.get("status")
    hunks = data.get("hunks")
    if (
        not isinstance(path, str)
        or not (old_path is None or isinstance(old_path, str))
        or status not in _STATUSES
        or not isinstance(hunks, list)
    ):
        raise ValueError("file diff: bad path, old_path, status or hunks")
    return FileDiff(
        path,
        old_path,
        cast(Literal["A", "M", "D", "R"], status),
        tuple(_hunk_from_json(path, h, old_path) for h in hunks),
    )


def _hunk_from_json(path: str, data: Any, old_path: str | None = None) -> Hunk:
    if not isinstance(data, Mapping):
        raise ValueError("file diff: a hunk is not an object")
    numbers: list[int] = []
    for key in ("old_start", "old_len", "new_start", "new_len"):
        value = data.get(key)
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"file diff: bad hunk field {key}")
        numbers.append(value)
    lines = data.get("lines")
    if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
        raise ValueError("file diff: bad hunk lines")
    old_start, old_len, new_start, new_len = numbers
    return Hunk(path, old_start, old_len, new_start, new_len, tuple(lines), old_path)


def parse_diff(text: str) -> list[FileDiff]:
    """Parses `git diff` output into one `FileDiff` per file, in diff order."""
    files: list[FileDiff] = []
    for chunk in re.split(r"(?m)^(?=diff --git )", text):
        if chunk.startswith("diff --git "):
            header, *lines = chunk.split("\n")
            files.append(_parse_file(header.removeprefix("diff --git "), lines))
    return files


def unquote(name: str) -> str:
    """Returns a path as git printed it, with C-style quoting removed."""
    if not (len(name) >= 2 and name[0] == name[-1] == '"'):
        return name
    out = bytearray()
    body, index = name[1:-1], 0
    while index < len(body):
        char = body[index]
        if char != "\\" or index + 1 == len(body):
            out += char.encode("utf-8")
            index += 1
        elif body[index + 1] in _ESCAPES:
            out.append(_ESCAPES[body[index + 1]])
            index += 2
        else:
            out.append(int(body[index + 1 : index + 4], 8) & 0xFF)
            index += 4
    return out.decode("utf-8", errors="replace")


def _side(name: str, prefix: str) -> str | None:
    """Returns the path of a `---`/`+++` name, or None for `/dev/null`."""
    name = unquote(name.removesuffix("\t"))
    return None if name == "/dev/null" else name.removeprefix(prefix)


def _header_paths(header: str) -> tuple[str, str]:
    """Returns (old, new) from the rest of a `diff --git` line.

    Used only for files without `---`/`+++` lines; quoted names are split
    at the closing quote, and unquoted ones are the same path twice.
    """
    if header.startswith('"'):
        end = re.match(r'"(?:[^"\\]|\\.)*"', header)
        old = header[: end.end()] if end else header
        new = header[len(old) + 1 :]
    else:
        half = (len(header) - 1) // 2
        old, new = header[:half], header[half + 1 :]
    return unquote(old).removeprefix("a/"), unquote(new).removeprefix("b/")


def _parse_file(header: str, lines: list[str]) -> FileDiff:
    status: Literal["A", "M", "D", "R"] = "M"
    names: dict[str, str | None] = {}
    heads: list[tuple[int, int, int, int]] = []
    bodies: list[list[str]] = []
    for line in lines:
        match = _HUNK_RE.match(line)
        if match:
            old_start, old_len, new_start, new_len = match.groups()
            heads.append((int(old_start), int(old_len or 1), int(new_start), int(new_len or 1)))
            bodies.append([])
        elif bodies and line[:1] in ("+", "-", " ", "\\"):
            bodies[-1].append(line)
        elif bodies:
            continue
        elif line.startswith("new file mode"):
            status = "A"
        elif line.startswith("deleted file mode"):
            status = "D"
        elif line.startswith(("--- ", "+++ ")):
            names[line[:3]] = _side(line[4:], "a/" if line[0] == "-" else "b/")
        elif line.startswith(("rename from ", "rename to ")):
            key = "---" if line.startswith("rename from ") else "+++"
            names[key] = unquote(line.split(" ", 2)[2])
    old, new = _header_paths(header)
    old_path = names.get("---", old) or new
    path = names.get("+++", new) or old_path
    if status == "M" and old_path != path:
        status = "R"
    renamed_from = old_path if status == "R" else None
    hunks = tuple(
        Hunk(path, *head, lines=tuple(body), old_path=renamed_from)
        for head, body in zip(heads, bodies, strict=True)
    )
    kept = tuple(h for h in hunks if not any("\0" in line for line in h.lines))
    if len(kept) == len(hunks):
        return FileDiff(path, renamed_from, status, hunks)
    if _binary(hunks[0]):
        return FileDiff(path, renamed_from, status, ())
    return FileDiff(path, renamed_from, status, kept, len(hunks) - len(kept))


_BINARY_PREFIX = 8000


def without_binary(diff: Sequence[FileDiff], base: Path, head: Path) -> list[FileDiff]:
    """Gives every file git calls binary no hunks (SECRET-LIST-AC07).

    git's rule is a NUL byte in the first 8000 bytes of a side. `Git.diff`
    runs with `--text` and a hunk shows only part of a file, so the rule is
    applied to the materialized base and head files: a change in the middle
    of a binary file never reaches the model.

    Args:
        diff: The parsed diff.
        base: The materialized base tree.
        head: The materialized head tree.

    Returns:
        The diff, with no hunks for binary files.
    """
    kept: list[FileDiff] = []
    for f in diff:
        sides = [(base, f.old_path or f.path), (head, f.path)]
        if f.hunks and any(_binary_file(root, rel) for root, rel in sides):
            f = FileDiff(f.path, f.old_path, f.status, ())
        kept.append(f)
    return kept


def _binary_file(root: Path, rel: str) -> bool:
    """Whether a regular file of a tree has a NUL byte in its first 8000 bytes."""
    path = head_file(root, rel)
    if path is None:
        return False
    with path.open("rb") as handle:
        return b"\0" in handle.read(_BINARY_PREFIX)


def _binary(first: Hunk) -> bool:
    """Whether a file is binary by git's rule: a NUL in its first 8000 bytes.

    `Git.diff` runs with `--text`, so the rule is applied here, to a side of
    the first hunk that starts at line 1; a later NUL drops only its hunk.
    """
    sides = ((first.old_start, "-"), (first.new_start, "+"))
    texts = (
        "".join(line[1:] + "\n" for line in first.lines if line[:1] in (" ", sign))
        for start, sign in sides
        if start == 1
    )
    return any(b"\0" in text.encode()[:_BINARY_PREFIX] for text in texts)
