"""Front matter subset parser (spec: CLI-VALIDATE, decision D0008).

The supported subset is `key: value`, `key: [a, b]`, `key: []`, and `key:`
followed by `- item` lines. Blank lines and lines starting with `#` are
skipped. Values are strings; matching outer quotes are removed. Anything else
raises `FrontMatterError` with the 1-based line number of the problem.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

FrontValue = str | list[str]

_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_DELIMITER = "---"


class FrontMatterError(ValueError):
    """A front matter line outside the supported subset.

    Attributes:
        message: What is wrong.
        line: The 1-based line number in the file.
    """

    def __init__(self, message: str, line: int) -> None:
        """Creates the error.

        Args:
            message: What is wrong.
            line: The 1-based line number in the file.
        """
        super().__init__(f"line {line}: {message}")
        self.message = message
        self.line = line


@dataclass(frozen=True)
class FrontMatter:
    """Parsed front matter.

    Attributes:
        values: Keys mapped to a string or a list of strings.
        lines: Keys mapped to the 1-based line where they are defined.
        end_line: The 1-based line of the closing `---`.
    """

    values: dict[str, FrontValue]
    lines: dict[str, int]
    end_line: int


_LIST_COMMENT = re.compile(r"(\[[^\]]*\])\s+#.*")


def _unquote(value: str) -> str:
    """Removes matching outer quotes from a value (also used by stack/locks.py and map.py).

    Args:
        value: The value; outer whitespace is stripped first.

    Returns:
        The value without one pair of matching outer quotes.
    """
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _parse_value(raw: str) -> FrontValue:
    """Parses the text after `key:`.

    Args:
        raw: The stripped, non-empty value text.

    Returns:
        A list for `[a, b]` (also with a trailing ` # comment`, FIX-BATCH-FOUR-AC03),
        otherwise the unquoted string.
    """
    listed = _LIST_COMMENT.fullmatch(raw)
    if listed:
        raw = listed[1]
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        return [_unquote(part.strip()) for part in inner.split(",") if part.strip()]
    return _unquote(raw)


def md_lines(text: str) -> list[str]:
    """Splits text into lines where Markdown does: at LF, CRLF or CR only.

    `str.splitlines` also splits at form feed, U+2028 and other characters
    that a Markdown renderer keeps inside one line (AC-HASH-FULL-AC02).

    Args:
        text: The text.

    Returns:
        The lines, without their line ends.
    """
    lines = re.split(r"\r\n|\r|\n", text)
    return lines[:-1] if lines[-1] == "" else lines


def parse_frontmatter(text: str) -> FrontMatter | None:
    """Parses the front matter at the top of a Markdown file.

    Args:
        text: The whole file text.

    Returns:
        The front matter, or None when line 1 is not exactly `---`.

    Raises:
        FrontMatterError: When the front matter is outside the subset or has
            no closing `---`.
    """
    lines = md_lines(text)
    if not lines or lines[0].rstrip() != _DELIMITER:
        return None
    values: dict[str, FrontValue] = {}
    key_lines: dict[str, int] = {}
    list_key: str | None = None
    list_items: list[str] = []
    for number, line in enumerate(lines[1:], start=2):
        stripped = line.strip()
        if line.rstrip() == _DELIMITER:
            return FrontMatter(values=values, lines=key_lines, end_line=number)
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "-" or stripped.startswith("- "):
            if list_key is None:
                raise FrontMatterError("list item without a `key:` line above it", number)
            list_items.append(_unquote(stripped[1:].strip()))
            continue
        list_key = None
        if line[0].isspace():
            raise FrontMatterError(
                "indented line: nested mappings are not supported, use `key: value`", number
            )
        key, colon, rest = line.partition(":")
        key = key.strip()
        if not colon:
            raise FrontMatterError("expected `key: value`", number)
        if not _KEY_RE.match(key):
            raise FrontMatterError(f"invalid key {key!r}", number)
        if key in values:
            raise FrontMatterError(f"duplicate key {key!r}", number)
        raw = rest.strip()
        key_lines[key] = number
        if raw:
            values[key] = _parse_value(raw)
        else:
            list_items = []
            values[key] = list_items
            list_key = key
    raise FrontMatterError("front matter has no closing `---`", 1)
