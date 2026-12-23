"""Spec files: data classes, parsing, discovery and selection (spec: CLI-VALIDATE).

Files are only read as text; nothing from the project is run or imported.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from specone.frontmatter import FrontMatter, FrontMatterError, parse_frontmatter
from specone.project import Project
from specone.secrets import is_regular_file, read_bounded

# The review findings file next to `spec.md`; here so modules that must not
# import `findings` can still name it (FAST-START).
SARIF_NAME = "review.sarif"

SPEC_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*(?:\.\d+)?$")
SPEC_ID_MIN_LEN = 2
SPEC_ID_MAX_LEN = 40
AC_HEADING_RE = re.compile(r"^###\s+([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-AC\d{2,3})\s*:\s*(\S.*)$")
STATUSES = ("draft", "active", "deprecated")
MAX_SPEC_BYTES = 1_000_000
ACCEPTANCE_CRITERIA = "acceptance criteria"

# `(.*)` plus `.strip()` instead of `(.*?)\s*$`, which takes quadratic time.
_SECTION_RE = re.compile(r"^##(?!#)\s+(.*)$")
_SUBHEADING_RE = re.compile(r"^###(?!#)\s*(.*)$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


@dataclass(frozen=True)
class Section:
    """A `## ` section of a spec.

    Attributes:
        name: The heading text, lower-cased.
        line: The 1-based line of the heading.
        lines: The body lines as (1-based line, text), up to the next section.
    """

    name: str
    line: int
    lines: list[tuple[int, str]]


@dataclass(frozen=True)
class AC:
    """A `### ` heading in the Acceptance criteria section.

    Attributes:
        id: The AC ID, or None when the heading does not match `AC_HEADING_RE`.
        title: The AC title, or the whole heading text when `id` is None.
        line: The 1-based line of the heading.
        body: The body lines as (1-based line, text), up to the next heading.
    """

    id: str | None
    title: str
    line: int
    body: list[tuple[int, str]]


@dataclass(frozen=True)
class Spec:
    """A parsed `spec.md`.

    Attributes:
        path: The absolute path of the file.
        rel_path: The POSIX path relative to the project root.
        folder: The name of the folder that holds the file.
        frontmatter: The parsed front matter, or None when absent or invalid.
        frontmatter_error: The parse error, when the front matter is invalid.
        sections: `## ` sections by lower-cased name (first one wins).
        acs: The `### ` headings in the Acceptance criteria section.
    """

    path: Path
    rel_path: str
    folder: str
    frontmatter: FrontMatter | None
    frontmatter_error: FrontMatterError | None
    sections: dict[str, Section]
    acs: list[AC]

    def _value(self, key: str) -> str | None:
        """Returns a front matter value when it is a string.

        Args:
            key: The front matter key.

        Returns:
            The string value, or None.
        """
        if self.frontmatter is None:
            return None
        value = self.frontmatter.values.get(key)
        return value if isinstance(value, str) else None

    @property
    def id(self) -> str | None:
        """The front matter `id` when it is a string."""
        return self._value("id")

    @property
    def status(self) -> str | None:
        """The front matter `status` when it is a string."""
        return self._value("status")

    @property
    def root_id(self) -> str | None:
        """The ID without its `.<n>` suffix."""
        return None if self.id is None else root_id(self.id)

    @property
    def label(self) -> str:
        """The ID, or the upper-cased folder name when there is no ID."""
        return self.id if self.id is not None else self.folder.upper()

    def list_field(self, key: str) -> list[str]:
        """Returns a front matter field as a list.

        Args:
            key: The front matter key.

        Returns:
            The list, a one-item list for a string, or [] when missing.
        """
        if self.frontmatter is None:
            return []
        value = self.frontmatter.values.get(key)
        if value is None:
            return []
        return [value] if isinstance(value, str) else list(value)


LoadFailure = Literal["too_large", "not_utf8", "unreadable"]


@dataclass(frozen=True)
class SpecLoadError:
    """A `spec.md` that could not be read.

    Attributes:
        path: The absolute path of the file.
        rel_path: The POSIX path relative to the project root.
        folder: The name of the folder that holds the file.
        message: Why it could not be read.
        reason: `too_large`, `not_utf8` or `unreadable`.
    """

    path: Path
    rel_path: str
    folder: str
    message: str
    reason: LoadFailure = "unreadable"


def root_id(spec_id: str) -> str:
    """Returns a spec ID without its `.<n>` suffix.

    Args:
        spec_id: A spec ID such as `CLI-VALIDATE.1`.

    Returns:
        The root ID, such as `CLI-VALIDATE`.
    """
    return spec_id.split(".", 1)[0]


def relative(path: Path, root: Path) -> str:
    """Returns a path relative to the project root, in POSIX form.

    Args:
        path: The path.
        root: The project root.

    Returns:
        The relative POSIX path.
    """
    return Path(os.path.relpath(path, root)).as_posix()


def discover_specs(specs_dir: Path) -> list[Path]:
    """Lists the `spec.md` files directly below each folder of `specs_dir`.

    Symlinked spec folders and symlinked or special `spec.md` files are
    skipped, so a link cannot make specone read a secret file or a file outside
    the project.

    Args:
        specs_dir: The specs folder.

    Returns:
        The paths, sorted; [] when the folder does not exist.
    """
    if not specs_dir.is_dir():
        return []
    try:
        folders = list(specs_dir.iterdir())
    except OSError:
        return []
    found: list[Path] = []
    for folder in folders:
        if folder.is_symlink() or not folder.is_dir():
            continue
        path = folder / "spec.md"
        if is_regular_file(path):
            found.append(path)
    return sorted(found)


def _body_lines(text: str, start: int) -> list[tuple[int, str]]:
    """Numbers the lines of a file, starting at a given line.

    Args:
        text: The file text.
        start: The first 1-based line to keep.

    Returns:
        (line, text) pairs for the lines from `start` on.
    """
    return [
        (number, line) for number, line in enumerate(text.splitlines(), start=1) if number >= start
    ]


def parse_spec(text: str, path: Path, root: Path) -> Spec:
    """Parses the text of a `spec.md`.

    Headings inside fenced code blocks are ignored.

    Args:
        text: The file text.
        path: The absolute path of the file.
        root: The project root.

    Returns:
        The parsed spec.
    """
    frontmatter: FrontMatter | None = None
    error: FrontMatterError | None = None
    start = 1
    try:
        frontmatter = parse_frontmatter(text)
    except FrontMatterError as err:
        error = err
    if frontmatter is not None:
        start = frontmatter.end_line + 1

    sections: dict[str, Section] = {}
    acs: list[AC] = []
    current: Section | None = None
    current_ac: AC | None = None
    fence: str | None = None
    for number, line in _body_lines(text, start):
        # Fenced code blocks, markers included, are left out of section and
        # AC bodies, so sample text cannot satisfy or trip a check.
        fence_match = _FENCE_RE.match(line)
        if fence is not None:
            if fence_match and fence_match.group(1) == fence:
                fence = None
            continue
        if fence_match:
            fence = fence_match.group(1)
            continue
        section_match = _SECTION_RE.match(line)
        if section_match:
            name = section_match.group(1).strip().lower()
            current = Section(name=name, line=number, lines=[])
            sections.setdefault(current.name, current)
            current_ac = None
            continue
        heading_match = _SUBHEADING_RE.match(line)
        if heading_match and current is not None and current.name == ACCEPTANCE_CRITERIA:
            ac_match = AC_HEADING_RE.match(line)
            if ac_match:
                current_ac = AC(ac_match.group(1), ac_match.group(2).strip(), number, [])
            else:
                current_ac = AC(None, heading_match.group(1).strip(), number, [])
            acs.append(current_ac)
            continue
        if heading_match:
            current_ac = None
        if current is not None:
            current.lines.append((number, line))
        if current_ac is not None:
            current_ac.body.append((number, line))

    return Spec(
        path=path,
        rel_path=relative(path, root),
        folder=path.parent.name,
        frontmatter=frontmatter,
        frontmatter_error=error,
        sections=sections,
        acs=acs,
    )


def decode_text(data: bytes) -> str:
    """Decodes UTF-8 text, dropping one leading BOM (INPUT-ROBUST-AC01).

    Args:
        data: The file bytes.

    Returns:
        The text, as if the BOM were absent.

    Raises:
        UnicodeDecodeError: When the bytes are not valid UTF-8.
    """
    return data.decode("utf-8-sig")


def load_specs(project: Project) -> tuple[list[Spec], list[SpecLoadError]]:
    """Reads and parses every spec in the project.

    A file that cannot be read, is larger than `MAX_SPEC_BYTES` or is not
    valid UTF-8 becomes a `SpecLoadError`; the other specs still load.

    Args:
        project: The project.

    Returns:
        The parsed specs and the files that failed to load, both sorted by path.
    """
    specs: list[Spec] = []
    failures: list[SpecLoadError] = []
    for path in discover_specs(project.specs_dir):
        reason: LoadFailure
        try:
            data = read_bounded(path, MAX_SPEC_BYTES)
            if len(data) > MAX_SPEC_BYTES:
                reason, message = "too_large", "larger than 1 MB"
            else:
                text = decode_text(data)
                specs.append(parse_spec(text, path, project.root))
                continue
        except UnicodeDecodeError as err:
            reason, message = "not_utf8", f"not valid UTF-8 (byte {err.start}: {err.reason})"
        except OSError as err:
            reason, message = "unreadable", f"cannot read the file: {err.strerror or err}"
        failures.append(
            SpecLoadError(path, relative(path, project.root), path.parent.name, message, reason)
        )
    return specs, failures


def select(
    specs: list[Spec], failures: list[SpecLoadError], ids: Sequence[str]
) -> tuple[list[Spec], list[SpecLoadError], list[str]]:
    """Applies the ID arguments of a command.

    An argument selects a spec when it equals the spec ID or when its lower
    case equals the folder name.

    Args:
        specs: The loaded specs.
        failures: The specs that failed to load.
        ids: The ID arguments; empty selects everything.

    Returns:
        The selected specs, the selected failures, and the arguments that
        selected nothing (in argument order, without repeats).
    """
    if not ids:
        return list(specs), list(failures), []
    unknown: list[str] = []
    wanted_specs: set[int] = set()
    wanted_failures: set[int] = set()
    for arg in ids:
        hit = False
        for index, spec in enumerate(specs):
            if spec.id == arg or arg.lower() == spec.folder:
                wanted_specs.add(index)
                hit = True
        for index, failure in enumerate(failures):
            if arg.lower() == failure.folder:
                wanted_failures.add(index)
                hit = True
        if not hit and arg not in unknown:
            unknown.append(arg)
    return (
        [spec for index, spec in enumerate(specs) if index in wanted_specs],
        [failure for index, failure in enumerate(failures) if index in wanted_failures],
        unknown,
    )
