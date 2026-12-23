"""Read `spec.md` text: front matter, AC sections and the AC hash.

The AC hash copies the rule of specone's CLI (`specone.approve`, hash
version 2, AC-HASH-FULL-AC01, AC02), because specone has no command that
prints it and the Action never imports the CLI (REVIEW-HARDEN-AC01): the
heading `"<AC-ID>: <title>"` plus every whole clause (a Given/When/Then/And/But
line with the lines that continue it, fenced code included, HTML comments
left out), each with whitespace runs collapsed, joined by newlines and hashed
with SHA-256. Version 1 (keyword lines only) is kept for old approvals
(AC-HASH-FULL-AC03). `tests/support/cli_hash.py` checks both against the CLI.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

AC_HEADING_RE = re.compile(r"^###\s+([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-AC\d{2,3})\s*:\s*(\S.*)$")
_SECTION_RE = re.compile(r"^##(?!#)\s+(.*)$")
_SUBHEADING_RE = re.compile(r"^###(?!#)")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
# The CLI's fence marker run and the rest of its line (AC-HASH-FULL-AC02).
_HASH_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
_LIST_MARKER_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_EMPHASIS_RE = re.compile(r"^(?:\*\*|__)")
_KEYWORD_RE = re.compile(r"^(?:given|when|then|and|but)(?![A-Za-z0-9])", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")


def _collapse(text: str) -> str:
    return _SPACE_RE.sub(" ", text.strip())


def _bare(line: str) -> str:
    """A line without its white space, one list marker and leading bold markers."""
    return _EMPHASIS_RE.sub("", _LIST_MARKER_RE.sub("", line.strip(), count=1), count=1)


@dataclass(frozen=True)
class Ac:
    """One AC section of a spec.

    Attributes:
        ac_id: The AC ID, such as `LOGIN-AC01`.
        title: The heading text after the ID.
        text: The section: heading and body, trailing blank lines removed.
        hash: The AC hash, version 2 (the CLI's clause rule).
        hash_v1: The version 1 hash (keyword lines only), for old approvals.
    """

    ac_id: str
    title: str
    text: str
    hash: str
    hash_v1: str = ""


def _md_lines(text: str) -> list[str]:
    """Splits text at LF, CRLF or CR only, as the CLI does (AC-HASH-FULL-AC02)."""
    lines = re.split(r"\r\n|\r|\n", text)
    return lines[:-1] if lines[-1] == "" else lines


def _fence_after(fence: str | None, match: re.Match[str] | None) -> str | None:
    """Returns the open fence after a line, as the CLI (CommonMark) reads it."""
    if match is None:
        return fence
    run, rest = match.group(1), match.group(2)
    if fence is None:
        return None if run[0] == "`" and "`" in rest else run
    if run[0] == fence[0] and len(run) >= len(fence) and not rest.strip(" \t"):
        return None
    return fence


def _visible(text: str) -> str:
    """Drops the HTML comments that open and close on one line (AC-HASH-FULL-AC02)."""
    kept: list[str] = []
    while (start := text.find("<!--")) >= 0:
        end = text.find("-->", start + 2)
        if end < 0:
            break
        kept.append(text[:start])
        text = text[end + 3 :]
    kept.append(text)
    return "".join(kept).strip()


def _indent(line: str) -> int:
    """Returns the columns of spaces and tabs a line starts with (tab = 4)."""
    wide = line.expandtabs(4)
    return len(wide) - len(wide.lstrip(" "))


def _uncommented(lines: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """Returns an AC's body lines without HTML comment blocks, as the CLI does.

    Args:
        lines: Each body line with whether it is fenced code, in file order.

    Returns:
        Each kept line, stripped, with whether it is fenced code.
    """
    kept: list[tuple[str, bool]] = []
    opened: list[tuple[str, bool]] | None = None
    indent = 0
    for line, code in lines:
        text = line.strip()
        if opened is not None:
            if indent and text and _indent(line) < indent:
                kept.extend(opened)
                opened = None
            elif (end := text.find("-->")) < 0:
                opened.append((text, code))
                continue
            else:
                kept.append((_visible(text[end + 3 :]), False))
                opened = None
                continue
        if not code and line.lstrip(" \t").startswith("<!--") and _indent(line) < 4:
            if (end := text.find("-->", 2)) < 0:
                opened, indent = [(text, False)], _indent(line)
                continue
            text = _visible(text[end + 3 :])
        kept.append((text, code))
    return kept + (opened or [])


def _clauses(lines: list[tuple[str, bool]]) -> list[str]:
    """Returns an AC body as whole clauses (the CLI's version 2 rule)."""
    clauses: list[list[str]] = []
    for text, code in _uncommented(lines):
        if not text:
            continue
        if not clauses or (not code and _KEYWORD_RE.match(_bare(text))):
            clauses.append([])
        clauses[-1].append(text)
    return [_collapse(" ".join(clause)) for clause in clauses]


def _sha256(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def parse_acs(text: str) -> list[Ac]:
    """Returns every AC in a spec's Acceptance criteria section, in file order.

    Headings inside fenced code blocks are ignored, as specone does.

    Args:
        text: The `spec.md` text.

    Returns:
        The ACs.
    """
    # id, title, heading, body lines (text, fenced), raw section lines
    found: list[tuple[str, str, str, list[tuple[str, bool]], list[str]]] = []
    section = ""
    current: tuple[list[tuple[str, bool]], list[str]] | None = None
    fence: str | None = None
    for line in _md_lines(text):
        after = _fence_after(fence, _HASH_FENCE_RE.match(line))
        if fence is not None or after is not None:
            fence = after
            if current is not None:
                current[0].append((line, True))
                current[1].append(line)
            continue
        section_match = _SECTION_RE.match(line)
        if section_match:
            section = section_match[1].strip().lower()
            current = None
            continue
        if _SUBHEADING_RE.match(line):
            current = None
            ac_match = AC_HEADING_RE.match(line)
            if section == "acceptance criteria" and ac_match:
                current = ([], [line])
                found.append((ac_match[1], ac_match[2].strip(), ac_match[2], *current))
            continue
        if current is not None:
            current[0].append((line, False))
            current[1].append(line)
    acs: list[Ac] = []
    for ac_id, title, heading_title, body, raw in found:
        head = [_collapse(f"{ac_id}: {heading_title.strip()}")]
        v1 = [_collapse(line) for line, code in body if not code and _KEYWORD_RE.match(_bare(line))]
        acs.append(
            Ac(
                ac_id=ac_id,
                title=title,
                text="\n".join(raw).rstrip(),
                hash=_sha256(head + _clauses(body)),
                hash_v1=_sha256(head + v1),
            )
        )
    return acs


def ac_hashes(text: str) -> dict[str, str]:
    """Returns the hash of every AC in a spec's Acceptance criteria section.

    Args:
        text: The `spec.md` text.

    Returns:
        AC ID to SHA-256 hex digest, in file order.
    """
    return {ac.ac_id: ac.hash for ac in parse_acs(text)}


def without_acs(text: str) -> str:
    """Returns a spec's text with its Acceptance criteria section removed.

    The section runs from its `## Acceptance criteria` heading to the next
    `##` heading outside a fenced code block. What is left is the same for
    every AC of the spec, so it is the stable prompt prefix (COST-NOISE-AC05).

    Args:
        text: The `spec.md` text.

    Returns:
        The text without that section; unchanged when it has none.
    """
    kept: list[str] = []
    in_acs = False
    fence: str | None = None
    for line in text.splitlines(keepends=True):
        fence_match = _FENCE_RE.match(line)
        if fence is None and not fence_match:
            section = _SECTION_RE.match(line.rstrip("\r\n"))
            if section:
                in_acs = section[1].strip().lower() == "acceptance criteria"
        elif fence is None and fence_match:
            fence = fence_match[1]
        elif fence_match and fence_match[1] == fence:
            fence = None
        if not in_acs:
            kept.append(line)
    return "".join(kept)


def front_matter(text: str) -> dict[str, str | list[str]]:
    """Returns the front matter of a `spec.md` (specone's subset, read leniently).

    Supports `key: value`, `key: [a, b]` and `key:` followed by `- item`
    lines. Lines outside the subset are skipped; `specone validate` reports
    them, so this reader never fails.

    Args:
        text: The `spec.md` text.

    Returns:
        Key to string or list of strings; empty without front matter.
    """
    lines = text.splitlines()
    if not lines or lines[0].rstrip() != "---":
        return {}
    values: dict[str, str | list[str]] = {}
    items: list[str] | None = None
    for line in lines[1:]:
        stripped = line.strip()
        if line.rstrip() == "---":
            break
        if not stripped or stripped.startswith("#"):
            continue
        if items is not None and (stripped == "-" or stripped.startswith("- ")):
            items.append(_unquote(stripped[1:].strip()))
            continue
        items = None
        key, colon, rest = line.partition(":")
        if not colon or line[0].isspace():
            continue
        raw = rest.strip()
        if not raw:
            items = []
            values[key.strip()] = items
        elif raw.startswith("[") and raw.endswith("]"):
            values[key.strip()] = [_unquote(p.strip()) for p in raw[1:-1].split(",") if p.strip()]
        else:
            values[key.strip()] = _unquote(raw)
    return values


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def ac_line(text: str, ac_id: str) -> int | None:
    """Returns the 1-based line of an AC's heading, or None when the spec has no such AC.

    Only headings in the Acceptance criteria section and outside fenced code
    blocks count, as in `parse_acs`. An AC-level finding is located there
    (EVAL-SUITE design, Corpus).

    Args:
        text: The `spec.md` text.
        ac_id: The AC ID.
    """
    section = ""
    fence: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        fence_match = _FENCE_RE.match(line)
        if fence is not None:
            if fence_match and fence_match[1] == fence:
                fence = None
            continue
        if fence_match:
            fence = fence_match[1]
            continue
        section_match = _SECTION_RE.match(line)
        if section_match:
            section = section_match[1].strip().lower()
            continue
        heading = AC_HEADING_RE.match(line)
        if section == "acceptance criteria" and heading and heading[1] == ac_id:
            return number
    return None


def ac_lines(text: str) -> dict[str, tuple[int, int]]:
    """Returns each AC's heading line and the last non-blank line of its section.

    The section ends at the next `##` or `###` heading outside a fenced code
    block, as in `parse_acs`. An AC-level finding is placed on a changed line
    inside its section, and SARIF points it at the heading (REVIEW-PUBLISH-AC01,
    AC06).

    Args:
        text: The `spec.md` text.

    Returns:
        AC ID to (heading line, last line), both 1-based, in file order.
    """
    found: dict[str, tuple[int, int]] = {}
    section = ""
    current: str | None = None
    fence: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        fence_match = _FENCE_RE.match(line)
        if fence is None and not fence_match:
            section_match = _SECTION_RE.match(line)
            if section_match or _SUBHEADING_RE.match(line):
                current = None
            if section_match:
                section = section_match[1].strip().lower()
                continue
            heading = AC_HEADING_RE.match(line)
            if section == "acceptance criteria" and heading:
                current = heading[1]
                found[current] = (number, number)
                continue
        elif fence is None:
            fence = fence_match[1] if fence_match else None
        elif fence_match and fence_match[1] == fence:
            fence = None
        if current is not None and line.strip():
            found[current] = (found[current][0], number)
    return found
