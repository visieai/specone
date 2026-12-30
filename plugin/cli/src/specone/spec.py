"""Spec files: data classes, parsing, discovery and selection (spec: CLI-VALIDATE).

Files are only read as text; nothing from the project is run or imported.
"""

from __future__ import annotations

import os
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from specone.frontmatter import FrontMatter, FrontMatterError, md_lines, parse_frontmatter
from specone.project import Project
from specone.secrets import is_regular_file, memo, read_bounded



SARIF_NAME = "review.sarif"

SPEC_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*(?:\.\d+)?$")
SPEC_ID_MIN_LEN = 2
SPEC_ID_MAX_LEN = 40
AC_HEADING_RE = re.compile(r"^###\s+([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-AC\d{2,3})\s*:\s*(\S.*)$")
STATUSES = ("draft", "active", "deprecated")
MAX_SPEC_BYTES = 1_000_000
ACCEPTANCE_CRITERIA = "acceptance criteria"
HISTORY = "history"


_SECTION_RE = re.compile(r"^##(?!#)\s+(.*)$")
_SUBHEADING_RE = re.compile(r"^###(?!#)\s*(.*)$")

_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class Section:
    "."







    name: str
    line: int
    lines: list[tuple[int, str]]


@dataclass(frozen=True)
class AC:
    "."











    id: str | None
    title: str
    line: int
    body: list[tuple[int, str]]
    fenced: list[tuple[int, str]] = field(default_factory=list)


@dataclass(frozen=True)
class Spec:
    "."











    path: Path
    rel_path: str
    folder: str
    frontmatter: FrontMatter | None
    frontmatter_error: FrontMatterError | None
    sections: dict[str, Section]
    acs: list[AC]

    def _value(self, key: str) -> str | None:
        "."







        if self.frontmatter is None:
            return None
        value = self.frontmatter.values.get(key)
        return value if isinstance(value, str) else None

    @property
    def id(self) -> str | None:
        "."
        return self._value("id")

    @property
    def status(self) -> str | None:
        "."
        return self._value("status")

    @property
    def root_id(self) -> str | None:
        "."
        return None if self.id is None else root_id(self.id)

    @property
    def label(self) -> str:
        "."
        return self.id if self.id is not None else self.folder.upper()

    def list_field(self, key: str) -> list[str]:
        "."







        if self.frontmatter is None:
            return []
        value = self.frontmatter.values.get(key)
        if value is None:
            return []
        return [value] if isinstance(value, str) else list(value)


LoadFailure = Literal["too_large", "not_utf8", "unreadable"]


@dataclass(frozen=True)
class SpecLoadError:
    "."









    path: Path
    rel_path: str
    folder: str
    message: str
    reason: LoadFailure = "unreadable"


def root_id(spec_id: str) -> str:
    "."







    return spec_id.split(".", 1)[0]


def relative(path: Path, root: Path) -> str:
    "."








    return Path(os.path.relpath(path, root)).as_posix()


def discover_specs(specs_dir: Path) -> list[Path]:
    "."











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
    "."








    return [
        (number, line) for number, line in enumerate(md_lines(text), start=1) if number >= start
    ]


def _fence_after(fence: str | None, match: re.Match[str] | None) -> str | None:
    "."











    if match is None:
        return fence
    run, rest = match.group(1), match.group(2)
    if fence is None:
        return None if run[0] == "`" and "`" in rest else run
    if run[0] == fence[0] and len(run) >= len(fence) and not rest.strip(" \t"):
        return None
    return fence


def parse_spec(text: str, path: Path, root: Path) -> Spec:
    "."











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


        after = _fence_after(fence, _FENCE_RE.match(line))
        if fence is not None or after is not None:
            if current_ac is not None:
                current_ac.fenced.append((number, line))
            fence = after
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
    "."










    return data.decode("utf-8-sig")



_AMEND_START_RE = re.compile(r"^- \d{4}-\d{2}-\d{2}: (?:Amended|Changed) by ")
_SOURCE_RE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*(?:\.\d+)?(?:/AC\d{2,3})*")
_SOURCE_AC_RE = re.compile(r"^(.+)-(AC\d{2,3})((?:/AC\d{2,3})*)$")
_SOURCE_JOIN_RE = re.compile(r", | and ")
_SHORT_AC_RE = re.compile(r"(?<![A-Za-z0-9_/-])AC\d{2,3}(?!\d)")
_NO_AC_CHANGED = "no ac changed"


@dataclass(frozen=True)
class AmendLine:
    "."










    line: int
    sources: tuple[str, ...]
    source_specs: tuple[str, ...]
    acs: tuple[str, ...]
    no_ac_changed: bool


def _history_items(spec: Spec) -> list[tuple[int, str]]:
    "."







    section = spec.sections.get(HISTORY)
    items: list[tuple[int, list[str]]] = []
    for number, line in section.lines if section else []:
        if line.startswith("- "):
            items.append((number, [line.strip()]))
        elif items and line.strip():
            items[-1][1].append(line.strip())
    return [(number, " ".join(parts)) for number, parts in items]


def _sources(text: str, own: str, spec_ids: Collection[str]) -> tuple[list[str], list[str], int]:
    "."









    sources: list[str] = []
    specs: list[str] = []
    pos = 0
    while True:
        match = _SOURCE_RE.match(text, pos)
        if match is None:
            break
        token = match.group(0)
        ac_match = _SOURCE_AC_RE.match(token)
        spec_id = ac_match.group(1) if ac_match else token
        if spec_id == own and sources:
            break
        if "/" not in spec_id and spec_id in spec_ids and spec_id != own:
            if spec_id not in specs:
                specs.append(spec_id)
            if ac_match:
                for part in [ac_match.group(2), *ac_match.group(3).split("/")[1:]]:
                    sources.append(f"{spec_id}-{part}")
            else:
                sources.append(spec_id)
        pos = match.end()
        join = _SOURCE_JOIN_RE.match(text, pos)
        if join is None or not _SOURCE_RE.match(text, join.end()):
            break
        pos = join.end()
    return sources, specs, pos


def amend_lines(spec: Spec, spec_ids: Collection[str]) -> list[AmendLine]:
    "."











    if spec.id is None:
        return []
    root = root_id(spec.id)
    headings = {ac.id for ac in spec.acs if ac.id is not None}
    full_re: re.Pattern[str] | None = None
    found: list[AmendLine] = []
    for number, text in _history_items(spec):
        start = _AMEND_START_RE.match(text)
        if start is None:
            continue
        rest = text[start.end() :]
        sources, specs, end = _sources(rest, spec.id, spec_ids)
        if not sources:
            continue
        rest = rest[end:]
        if full_re is None:
            full_re = re.compile(rf"(?<![A-Za-z0-9-]){re.escape(root)}-(AC\d{{2,3}})(?!\d)")
        named = [f"{root}-{m.group(1)}" for m in full_re.finditer(rest)]
        named += [f"{root}-{m.group(0)}" for m in _SHORT_AC_RE.finditer(rest)]
        acs = tuple(dict.fromkeys(ac_id for ac_id in named if ac_id in headings))
        found.append(
            AmendLine(number, tuple(sources), tuple(specs), acs, _NO_AC_CHANGED in rest.lower())
        )
    return found


def amended_by(spec: Spec, spec_ids: Collection[str]) -> dict[str, list[str]]:
    "."









    found: dict[str, list[str]] = {}
    for amend in amend_lines(spec, spec_ids):
        for ac_id in amend.acs:
            row = found.setdefault(ac_id, [])
            for source in amend.sources:
                if source not in row:
                    row.append(source)
    return found


def load_specs(project: Project) -> tuple[list[Spec], list[SpecLoadError]]:
    "."











    specs, failures = memo(("load_specs", str(project.specs_dir)), lambda: _load_specs(project))
    return list(specs), list(failures)


def _load_specs(project: Project) -> tuple[list[Spec], list[SpecLoadError]]:
    "."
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
    "."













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
