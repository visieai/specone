"""`specone adopt`: give Spec Kit scenarios and Superpowers tasks stable AC IDs (spec: ADOPT).

Adopt reads the other tool's files, never writes them, and records every
adopted item in `.specone/adopted.json`. For each adopted spec it writes one
generated specone spec in `specs_dir`, so `specone validate` and `specone trace`
check adopted ACs like any other (ADOPT-AC04). Formats follow Spec Kit
`templates/spec-template.md` (1.4.x) and Superpowers
`skills/writing-plans/SKILL.md` (7.0.2), read on 2026-12-01.

Stages: find sources, parse (line based, stdlib only), assign IDs, render
(deterministic text), write (atomic, under a lock, all checks first).
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import itertools
import json
import os
import posixpath
import re
import shlex
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Literal, TypeAlias

from specone import state
from specone.command import Result, SpeconeError, Subparsers, add_command
from specone.frontmatter import FrontMatterError, parse_frontmatter
from specone.project import Project
from specone.secrets import read_text_bounded
from specone.spec import SPEC_ID_MAX_LEN, SPEC_ID_RE, discover_specs, relative

SCHEMA = "specone.adopt/1"
MAPPING_PATH = Path(".specone") / "adopted.json"
MAPPING_VERSION = 1
ID_ROOT_MAX = 38
MAX_AC_NUMBER = 999

Tool: TypeAlias = Literal["spec-kit", "superpowers"]
ItemStatus: TypeAlias = Literal["added", "unchanged", "changed", "gone"]
Mapping_: TypeAlias = dict[str, Any]

TOOLS: tuple[Tool, ...] = ("spec-kit", "superpowers")
TOOL_NAMES = {"spec-kit": "Spec Kit", "superpowers": "Superpowers"}
SPECKIT_DIR = "specs"
SPECIFY_DIR = ".specify"
PLANS_DIR = "docs/superpowers/plans"
SUPERPOWERS_DIR = "docs/superpowers"
FORMATS = (
    "supported: Spec Kit feature spec (specs/<name>/spec.md), "
    "Superpowers plan (docs/superpowers/plans/YYYY-MM-DD-<name>.md)"
)

_FEATURE_DIR_RE = re.compile(r"^(?:\d{3,}-|\d{8}-\d{6}-)")
_PLAN_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-?")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_H1_RE = re.compile(r"^#\s+(.*)$")
_HEADING_RE = re.compile(r"^#{1,3}\s")
_STORY_RE = re.compile(
    r"^###\s+User Story\s+(\d+)\s*(?:[-\u2013\u2014:]\s*)?(.*?)\s*"
    r"(?:\(Priority:\s*([^)]*?)\s*\))?\s*$"
)
_SCENARIOS_RE = re.compile(r"^\s*\*\*Acceptance Scenarios\*\*")
_NUMBERED_RE = re.compile(r"^\s*(\d+)\.\s+(.*)$")
_RULE_RE = re.compile(r"^\s*---+\s*$")
_GWT_MARK_RE = re.compile(r"\*\*(Given|When|Then|And|But)\*\*")
_TASK_RE = re.compile(r"^###\s+Task\s+(\d+)\s*:\s*(.*?)\s*$")
_GOAL_RE = re.compile(r"^\*\*Goal:\*\*\s*(.*)$")
_SPEC_LINE_RE = re.compile(r"^\*\*Spec:\*\*\s*(.*)$")
_FILES_RE = re.compile(r"^\*\*Files:\*\*")
_BULLET_RE = re.compile(r"^\s*[-*]\s+\S")
_STEP_RE = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s+\*\*(Step\s+\d+:.*?)\*\*")
_TEST_WORD_RE = re.compile(r"(?i)\btests?\b")
_RUN_RE = re.compile(r"^\s*(?:[-*]\s+)?((?:Run|Expected):.*)$")
_FILE_PATH_RE = re.compile(r"^(?:Create|Modify|Test|Delete):\s*`?([^`]+?)`?\s*$")
_SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9_./-]+$")
_LINE_RANGE_RE = re.compile(r":\d+(?:-\d+)?$")
_AC_NUMBER_RE = re.compile(r"-AC(\d{2,3})$")
_TITLE_DROP_RE = re.compile(r"[\[\]\"'`]")
_APP_NAME_RE = re.compile(r"^[A-Za-z0-9_.@+-]{1,64}$")


@dataclass(frozen=True)
class SourceItem:
    """One Spec Kit scenario or Superpowers task, as parsed.

    Attributes:
        number: Spec Kit: the running scenario index; Superpowers: task N.
        anchor: Story title + Given clause, or the task name.
        position: (story, scenario), or (task N, 0).
        title: The AC title to show.
        text: The item text as written, used for the fingerprint.
        clauses: given/when/then (Spec Kit) or name (Superpowers).
        line: The 1-based line in the source.
        record: The tool-specific fields kept in the mapping.
    """

    number: int
    anchor: str
    position: tuple[int, int]
    title: str
    text: str
    clauses: dict[str, str]
    line: int
    record: dict[str, Any]

    @property
    def fingerprint(self) -> str:
        """The sha256 of the text with whitespace collapsed and `*` removed."""
        norm = " ".join(self.text.replace("*", "").split())
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Source:
    """One parsed source file.

    Attributes:
        tool: The source tool.
        rel_path: The root-relative POSIX path.
        name: The folder name (Spec Kit) or file stem (Superpowers).
        title: The feature title.
        source_spec: The plan's `**Spec:**` path, or None.
        goal: The plan's `**Goal:**`, or None.
        items: The parsed items, in file order.
    """

    tool: Tool
    rel_path: str
    name: str
    title: str
    source_spec: str | None
    goal: str | None
    items: list[SourceItem]


@dataclass(frozen=True)
class AdoptWarning:
    """A warning in the `specone.adopt/1` payload.

    Attributes:
        code: The warning code.
        file: The root-relative file, or None.
        line: The 1-based line, or None.
        message: What happened.
    """

    code: str
    file: str | None
    line: int | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON form."""
        return {"code": self.code, "file": self.file, "line": self.line, "message": self.message}


@dataclass
class AdoptPlan:
    """What one run computed: the new mapping, files to write, and the report.

    Attributes:
        mapping: The new mapping.
        mapping_text: The rendered mapping.
        specs: The payload rows of the reported specs.
        writes: (root-relative path, text) of generated specs to write.
        removes: Root-relative paths of owned files to remove.
        files: The payload `files` rows (actions computed against disk).
        warnings: The warnings.
    """

    mapping: Mapping_
    mapping_text: str
    specs: list[dict[str, Any]] = field(default_factory=list)
    writes: list[tuple[str, str]] = field(default_factory=list)
    removes: list[str] = field(default_factory=list)
    files: list[dict[str, str]] = field(default_factory=list)
    warnings: list[AdoptWarning] = field(default_factory=list)


def today() -> str:
    """Returns today's date as `YYYY-MM-DD` (patched in tests)."""
    return datetime.date.today().isoformat()


# --- parsing --------------------------------------------------------------------------


def _strip_comments(line: str, in_comment: bool) -> tuple[str, bool, bool]:
    """Removes HTML comment parts from one line.

    Args:
        line: The line.
        in_comment: Whether a comment is open before this line.

    Returns:
        The kept text, whether a comment is open after it, and whether any
        comment text was removed.
    """
    kept: list[str] = []
    removed = in_comment
    rest = line
    while rest:
        if in_comment:
            end = rest.find("-->")
            if end < 0:
                return "".join(kept), True, True
            rest = rest[end + 3 :]
            in_comment = False
            continue
        start = rest.find("<!--")
        if start < 0:
            kept.append(rest)
            break
        kept.append(rest[:start])
        rest = rest[start + 4 :]
        in_comment = True
        removed = True
    return "".join(kept), in_comment, removed


def visible_lines(text: str) -> list[tuple[int, str]]:
    """Numbers the lines outside fenced blocks and HTML comments.

    A fence opens with three or more backticks or tildes and closes with the
    same character, at least as many times. A line that held only comment
    text is dropped.

    Args:
        text: The file text.

    Returns:
        (1-based line, text) pairs.
    """
    found: list[tuple[int, str]] = []
    fence: str | None = None
    in_comment = False
    for number, line in enumerate(text.splitlines(), start=1):
        if fence is not None:
            match = _FENCE_RE.match(line)
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence):
                fence = None
            continue
        if not in_comment:
            match = _FENCE_RE.match(line)
            if match:
                fence = match.group(1)
                continue
        kept, in_comment, removed = _strip_comments(line, in_comment)
        if removed and not kept.strip():
            continue
        found.append((number, kept))
    return found


def _clean_title(text: str) -> str:
    """Makes a title safe for one front matter line and one heading.

    Args:
        text: The raw title.

    Returns:
        The title without brackets, quotes and backticks, whitespace collapsed.
    """
    return " ".join(_TITLE_DROP_RE.sub("", text).split())


def _first_h1(lines: Sequence[tuple[int, str]]) -> str | None:
    """Returns the text of the first `# ` heading, or None."""
    for _, line in lines:
        match = _H1_RE.match(line)
        if match:
            return match.group(1).strip()
    return None


def detect_format(text: str) -> Tool | None:
    """Tells which tool wrote a file.

    Spec Kit: the first H1 starts with `Feature Specification` or a
    `### User Story` heading exists. Superpowers: the first H1 ends with
    `Implementation Plan` or a `**Goal:**` line exists.

    Args:
        text: The file text.

    Returns:
        The tool, or None when neither format is recognised.
    """
    lines = visible_lines(text)
    h1 = _first_h1(lines)
    if h1 is not None and h1.startswith("Feature Specification"):
        return "spec-kit"
    if h1 is not None and h1.endswith("Implementation Plan"):
        return "superpowers"
    if any(line.startswith("### User Story") for _, line in lines):
        return "spec-kit"
    if any(_GOAL_RE.match(line) for _, line in lines):
        return "superpowers"
    return None


def _gwt_clauses(text: str) -> dict[str, str] | None:
    """Splits a scenario on its bold Given/When/Then markers.

    `**And**` and `**But**` join the clause before them.

    Args:
        text: The scenario text.

    Returns:
        The clauses found (keys given, when, then), or None without `**Given**`.
    """
    marks = list(_GWT_MARK_RE.finditer(text))
    if not any(m.group(1) == "Given" for m in marks):
        return None
    clauses: dict[str, str] = {}
    last: str | None = None
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        part = text[mark.end() : end].strip().rstrip(",;").strip()
        word = mark.group(1).lower()
        if word in ("and", "but"):
            if last is not None:
                clauses[last] = f"{clauses[last]} {word} {part}".strip()
            continue
        clauses[word] = f"{clauses[word]} and {part}" if word in clauses else part
        last = word
    return clauses


def parse_speckit(text: str, rel_path: str) -> tuple[Source | None, list[AdoptWarning]]:
    """Parses a Spec Kit feature spec (ADOPT-AC01).

    Every numbered item after `**Acceptance Scenarios**` inside a
    `### User Story N - <title> (Priority: Pn)` section is one scenario;
    indented lines continue it. Edge Cases, FR- and SC- lines give no item.

    Args:
        text: The file text.
        rel_path: The root-relative path, for warnings.

    Returns:
        The source (None when it has no scenario) and the warnings.
    """
    lines = visible_lines(text)
    warnings: list[AdoptWarning] = []
    items: list[SourceItem] = []
    raw: list[
        tuple[int, int, str, str | None, int, list[str]]
    ] = []  # story, n, title, prio, line, parts
    story: tuple[int, str, str | None] | None = None
    in_scenarios = False
    current: list[str] | None = None
    count = 0
    for number, line in lines:
        match = _STORY_RE.match(line)
        if match:
            title = _clean_title(match.group(2)) or f"User Story {match.group(1)}"
            story = (int(match.group(1)), title, match.group(3) or None)
            in_scenarios, current, count = False, None, 0
            continue
        if _HEADING_RE.match(line) or _RULE_RE.match(line):
            story, in_scenarios, current = None, False, None
            continue
        if story is None:
            continue
        if _SCENARIOS_RE.match(line):
            in_scenarios, current = True, None
            continue
        if not in_scenarios or not line.strip():
            continue
        numbered = _NUMBERED_RE.match(line)
        if numbered:
            count += 1
            current = [numbered.group(2).strip()]
            raw.append((story[0], count, story[1], story[2], number, current))
        elif current is not None and line[:1].isspace():
            current.append(line.strip())
        else:
            current = None
    for story_n, scenario_n, story_title, priority, line_n, parts in raw:
        scenario_text = " ".join(parts)
        clauses = _gwt_clauses(scenario_text)
        if clauses is None:
            warnings.append(
                AdoptWarning(
                    "scenario_not_gwt",
                    rel_path,
                    line_n,
                    f"User Story {story_n} scenario {scenario_n} has no **Given**: no AC",
                )
            )
            continue
        missing = [w.capitalize() for w in ("given", "when", "then") if not clauses.get(w)]
        if missing:
            warnings.append(
                AdoptWarning(
                    "scenario_incomplete",
                    rel_path,
                    line_n,
                    f"User Story {story_n} scenario {scenario_n} has no " + ", ".join(missing),
                )
            )
        items.append(
            SourceItem(
                number=len(items) + 1,
                anchor=f"{story_title}|{clauses.get('given', '')}",
                position=(story_n, scenario_n),
                title=f"{story_title} (story {story_n}, scenario {scenario_n})",
                text=f"{story_title}\n{scenario_text}",
                clauses=clauses,
                line=line_n,
                record={
                    "story": story_n,
                    "story_title": story_title,
                    "priority": priority,
                    "scenario": scenario_n,
                    "text": scenario_text,
                },
            )
        )
    name = PurePosixPath(rel_path).parent.name
    if not items:
        warnings.append(
            AdoptWarning("spec_without_scenarios", rel_path, None, "no acceptance scenario found")
        )
        return None, warnings
    h1 = _first_h1(lines) or ""
    title = _clean_title(h1.removeprefix("Feature Specification").lstrip(":").strip())
    return Source("spec-kit", rel_path, name, title or name, None, None, items), warnings


def _plan_header(lines: Sequence[tuple[int, str]]) -> tuple[str | None, str | None]:
    """Reads the plan's `**Goal:**` and `**Spec:**` values.

    The Spec value may wrap onto the next lines, up to a blank line, a
    heading or another bold field.

    Args:
        lines: The visible lines.

    Returns:
        (goal, spec path).
    """
    goal: str | None = None
    spec_parts: list[str] | None = None
    spec: str | None = None
    for _, line in lines:
        if spec_parts is not None:
            if line.strip() and not line.startswith(("#", "**")):
                spec_parts.append(line.strip())
                continue
            spec, spec_parts = "".join(spec_parts), None
        if _TASK_RE.match(line):
            break
        goal_match = _GOAL_RE.match(line)
        if goal_match and goal is None:
            goal = goal_match.group(1).strip() or None
        spec_match = _SPEC_LINE_RE.match(line)
        if spec_match and spec is None:
            spec_parts = [spec_match.group(1).strip()]
    if spec_parts is not None:
        spec = "".join(spec_parts)
    if spec is not None:
        spec = spec.replace("`", "").strip() or None
    return goal, spec


def parse_superpowers(text: str, rel_path: str) -> tuple[Source | None, list[AdoptWarning]]:
    """Parses a Superpowers plan (ADOPT-AC02).

    Each `### Task N: <name>` heading is one item. Recorded as written: the
    `**Files:**` bullet lines, and each checkbox step whose title names a
    test or that has a `Run:` line, with its `Run:` and `Expected:` lines.

    Args:
        text: The file text.
        rel_path: The root-relative path, for warnings.

    Returns:
        The source (None when it has no task) and the warnings.
    """
    lines = visible_lines(text)
    goal, spec = _plan_header(lines)
    warnings: list[AdoptWarning] = []
    tasks: list[tuple[int, str, int, list[str], list[str]]] = []
    in_files = False
    in_test_step = False
    step_title = ""
    for number, line in lines:
        match = _TASK_RE.match(line)
        if match:
            tasks.append((int(match.group(1)), match.group(2), number, [], []))
            in_files = in_test_step = False
            step_title = ""
            continue
        if _HEADING_RE.match(line):
            in_files = in_test_step = False
            step_title = ""
            if tasks and line.startswith(("# ", "## ", "### ")):
                tasks.append((-1, "", number, [], []))  # closes the section
            continue
        if not tasks or tasks[-1][0] < 0:
            continue
        _, _, _, files, steps = tasks[-1]
        if _FILES_RE.match(line):
            in_files = True
            continue
        if in_files:
            if _BULLET_RE.match(line) and not _STEP_RE.match(line):
                files.append(line.strip())
                continue
            if line.strip():
                in_files = False
        step = _STEP_RE.match(line)
        if step:
            step_title = step.group(1).strip()
            in_test_step = bool(_TEST_WORD_RE.search(step_title))
            if in_test_step:
                steps.append(step_title)
            continue
        run = _RUN_RE.match(line)
        if run and not in_test_step and step_title and run.group(1).startswith("Run:"):
            # A step with a `Run:` line is a test step too (ADOPT-AC02).
            in_test_step = True
            steps.append(step_title)
        if in_test_step and run:
            steps.append(run.group(1).strip())
    items: list[SourceItem] = []
    for task_n, name, line_n, files, steps in tasks:
        if task_n < 0:
            continue
        clean = _clean_title(name) or f"Task {task_n}"
        if not steps:
            warnings.append(
                AdoptWarning(
                    "task_without_test_step",
                    rel_path,
                    line_n,
                    f"Task {task_n} has no test step; its AC says the deliverable works",
                )
            )
        items.append(
            SourceItem(
                number=task_n,
                anchor=clean,
                position=(task_n, 0),
                title=f"Task {task_n}: {clean}",
                text="\n".join([f"Task {task_n}: {name}", *files, *steps]),
                clauses={"name": clean},
                line=line_n,
                record={"task": task_n, "title": clean, "files": files, "test_steps": steps},
            )
        )
    stem = PurePosixPath(rel_path).stem
    if not items:
        warnings.append(
            AdoptWarning("plan_without_tasks", rel_path, None, "no `### Task N:` heading")
        )
        return None, warnings
    h1 = _first_h1(lines) or ""
    title = _clean_title(h1.removesuffix("Implementation Plan"))
    fallback = _PLAN_DATE_RE.sub("", stem) or stem
    return Source("superpowers", rel_path, stem, title or fallback, spec, goal, items), warnings


# --- IDs ------------------------------------------------------------------------------


def _id_parts(prefix: str, name: str) -> list[str]:
    """Splits a name into ID parts after the prefix.

    Segments starting with a digit join the part before them (the prefix for
    leading ones).

    Args:
        prefix: `SK` or `SP`.
        name: The folder or file name.

    Returns:
        The parts; the first is the prefix with any leading digits.
    """
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    segments = [s for s in re.split(r"[^A-Z0-9]+", folded.upper()) if s]
    parts = [prefix]
    for segment in segments:
        if segment[0].isdigit():
            parts[-1] += segment
        else:
            parts.append(segment)
    return parts


def _cut(parts: Sequence[str], limit: int) -> str:
    """Joins ID parts with `-`, cut at a part boundary to `limit` characters.

    Args:
        parts: The parts.
        limit: The longest result.

    Returns:
        The joined ID.
    """
    kept = list(parts)
    while len(kept) > 1 and len("-".join(kept)) > limit:
        kept.pop()
    return "-".join(kept)[:limit]


def _suffixes() -> Iterator[str]:
    """Yields `B` to `Z`, then `BB`, `BC`, ... for ID clashes."""
    letters = "BCDEFGHIJKLMNOPQRSTUVWXYZ"
    for size in itertools.count(1):
        for combo in itertools.product(letters, repeat=size):
            yield "".join(combo)


def spec_id_for(tool: Tool, name: str, taken: set[str]) -> str:
    """Derives an adopted spec ID (decided 2026-12-01; rules in docs/cli-json.md).

    `SK` + folder name; `SP-` + plan name without the `YYYY-MM-DD-` date.
    The name is folded to ASCII and upper-cased; other characters become
    `-`; digit segments join the part before them. The root is cut at a part
    boundary to 38 characters. A clash adds `-B`, `-C`, ... `-Z`, `-BB`.

    Args:
        tool: The source tool.
        name: The folder name or plan file stem.
        taken: IDs already in use.

    Returns:
        A spec ID that matches `SPEC_ID_RE` and is not in `taken`.
    """
    if tool == "superpowers":
        name = _PLAN_DATE_RE.sub("", name)
    prefix = "SK" if tool == "spec-kit" else "SP"
    parts = _id_parts(prefix, name)
    if parts == [prefix]:
        parts.append("FEATURE" if tool == "spec-kit" else "PLAN")
    candidate = _cut(parts, ID_ROOT_MAX)
    if candidate not in taken:
        return candidate
    for suffix in _suffixes():
        candidate = f"{_cut(parts, SPEC_ID_MAX_LEN - len(suffix) - 1)}-{suffix}"
        if candidate not in taken:
            return candidate
    raise AssertionError("unreachable")  # pragma: no cover


# --- matching -----------------------------------------------------------------------------


def _ac_number(ac_id: str) -> int:
    """Returns the number of an AC ID (0 when it has none)."""
    match = _AC_NUMBER_RE.search(ac_id)
    return int(match.group(1)) if match else 0


def _item_record(item: SourceItem, old: dict[str, Any] | None, ac: str, day: str) -> dict[str, Any]:
    """Builds the mapping record of a matched or new item.

    Args:
        item: The parsed item.
        old: The old record, or None for a new item.
        ac: The AC ID.
        day: Today's date.

    Returns:
        The record, `adopted_on` kept from the old one.
    """
    return {
        **item.record,
        "id": ac,
        "status": "active",
        "adopted_on": old["adopted_on"] if old is not None else day,
        "gone_on": None,
        "line": item.line,
        "anchor": item.anchor,
        "position": list(item.position),
        "fingerprint": item.fingerprint,
    }


def match_items(
    old: list[dict[str, Any]], new: list[SourceItem], next_ac: int, spec_id: str, day: str
) -> tuple[list[dict[str, Any]], int, dict[str, ItemStatus]]:
    """Pairs new items with the mapping's old ones (ADOPT-AC03).

    In order, each pass pairing only unpaired items in file order: same
    fingerprint (`unchanged`), same anchor (`changed`), same position
    (`changed`). Old items left are `gone` (kept, number never reused); new
    items left get the number after the highest ever used (`added`).

    Args:
        old: The old item records.
        new: The parsed items, in file order.
        next_ac: The mapping's next AC number.
        spec_id: The adopted spec ID.
        day: Today's date.

    Returns:
        The new item records sorted by number, the new `next_ac`, and the
        status of every item by AC ID.
    """
    highest = max((_ac_number(str(o.get("id", ""))) for o in old), default=0)
    next_ac = max(next_ac, highest + 1)
    candidates = [o for o in old if o.get("status") != "gone"]
    paired: dict[int, dict[str, Any]] = {}
    used: set[int] = set()
    passes: tuple[tuple[str, Any, ItemStatus], ...] = (
        ("fingerprint", lambda i: i.fingerprint, "unchanged"),
        ("anchor", lambda i: i.anchor, "changed"),
        ("position", lambda i: list(i.position), "changed"),
    )
    statuses: dict[str, ItemStatus] = {}
    for key, value, status in passes:
        for index, item in enumerate(new):
            if index in paired:
                continue
            for o_index, candidate in enumerate(candidates):
                if o_index not in used and candidate.get(key) == value(item):
                    paired[index] = candidate
                    used.add(o_index)
                    statuses[str(candidate["id"])] = status
                    break
    records: list[dict[str, Any]] = []
    for index, item in enumerate(new):
        if index in paired:
            ac = str(paired[index]["id"])
            records.append(_item_record(item, paired[index], ac, day))
            continue
        if next_ac > MAX_AC_NUMBER:
            raise SpeconeError(f"{spec_id}: more than {MAX_AC_NUMBER} AC numbers used")
        ac = f"{spec_id}-AC{next_ac:02d}"
        next_ac += 1
        records.append(_item_record(item, None, ac, day))
        statuses[ac] = "added"
    for o_index, candidate in enumerate(candidates):
        if o_index not in used:
            records.append(
                {**candidate, "status": "gone", "gone_on": candidate.get("gone_on") or day}
            )
            statuses[str(candidate["id"])] = "gone"
    for record in old:
        if record.get("status") == "gone":
            records.append(record)
            statuses[str(record["id"])] = "gone"
    records.sort(key=lambda r: (_ac_number(str(r["id"])), str(r["id"])))
    return records, next_ac, statuses


def _gone_entry(entry: dict[str, Any], day: str) -> dict[str, ItemStatus]:
    """Marks an adopted spec whose source no longer exists as gone (in place).

    Args:
        entry: The mapping entry.
        day: Today's date.

    Returns:
        The status of every item (all `gone`).
    """
    entry["status"] = "gone"
    entry["gone_on"] = entry.get("gone_on") or day
    for item in entry["items"]:
        if item.get("status") != "gone":
            item["status"] = "gone"
            item["gone_on"] = day
    return {str(item["id"]): "gone" for item in entry["items"]}


# --- mapping ------------------------------------------------------------------------------


def _invalid(what: str) -> SpeconeError:
    """Builds the `mapping_invalid` error."""
    return SpeconeError(
        f"mapping_invalid: {MAPPING_PATH.as_posix()}: {what}; fix or remove the entry "
        "(adopt never overwrites a mapping it cannot read)"
    )


def _valid_spec_id(value: object) -> bool:
    """Tells whether a value is a spec ID without a `.<n>` suffix."""
    return (
        isinstance(value, str)
        and "." not in value
        and bool(SPEC_ID_RE.match(value))
        and 2 <= len(value) <= SPEC_ID_MAX_LEN
    )


def _safe_rel(value: str) -> bool:
    """Tells whether a path is root-relative, normalized POSIX, with no `..` part (ADOPT-AC05)."""
    return (
        bool(value)
        and "\\" not in value
        and not value.startswith("/")
        and not re.match(r"^[A-Za-z]:", value)
        and posixpath.normpath(value) == value
        and ".." not in value.split("/")
    )


def _check_paths(spec_id: str, entry: dict[str, Any]) -> None:
    """Checks the paths of one mapping entry: adopt reads and deletes only inside the root.

    Args:
        spec_id: The entry's spec ID.
        entry: The mapping entry.

    Raises:
        SpeconeError: `mapping_invalid` for a `source` or `generated` that is
            absolute, not normalized or climbs out with `..`, a `generated`
            that is not `<folder>/<name>/spec.md`, or a bad hash.
    """
    if not _safe_rel(str(entry["source"])):
        raise _invalid(f"{spec_id}: source {entry['source']!r} is not a project-relative path")
    target = entry.get("generated")
    if target is not None and (
        not isinstance(target, str)
        or not _safe_rel(target)
        or not re.fullmatch(r"(?:[^/]+/)+[^/]+/spec\.md", target)
    ):
        raise _invalid(f"{spec_id}: generated {target!r} is not a generated spec path")
    sha = entry.get("generated_sha256")
    if sha is not None and not (isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha)):
        raise _invalid(f"{spec_id}: generated_sha256 is not a sha256")


def _check_mapping(data: object) -> Mapping_:
    """Checks the mapping's shape and IDs.

    Args:
        data: The decoded JSON.

    Returns:
        The mapping.

    Raises:
        SpeconeError: `mapping_invalid` naming the bad entry.
    """
    if not isinstance(data, dict):
        raise _invalid("not a JSON object")
    if data.get("schema_version") != MAPPING_VERSION:
        raise _invalid(f"schema_version {data.get('schema_version')!r} is not {MAPPING_VERSION}")
    specs = data.get("specs")
    if not isinstance(specs, list):
        raise _invalid("`specs` is not a list")
    seen: set[str] = set()
    sources: set[str] = set()
    for entry in specs:
        if not isinstance(entry, dict):
            raise _invalid("a `specs` entry is not an object")
        spec_id = entry.get("id")
        if not _valid_spec_id(spec_id):
            raise _invalid(f"invalid spec id {spec_id!r}")
        if spec_id in seen:
            raise _invalid(f"duplicate id {spec_id}")
        seen.add(str(spec_id))
        if entry.get("tool") not in TOOLS:
            raise _invalid(f"{spec_id}: unknown tool {entry.get('tool')!r}")
        source = entry.get("source")
        if not isinstance(source, str) or source in sources:
            raise _invalid(f"{spec_id}: missing or duplicate source")
        sources.add(source)
        _check_paths(str(spec_id), entry)
        app = entry.get("app")
        if app is not None and not (isinstance(app, str) and _APP_NAME_RE.match(app)):
            raise _invalid(f"{spec_id}: invalid app {app!r}")
        items = entry.get("items")
        if not isinstance(items, list) or not isinstance(entry.get("next_ac"), int):
            raise _invalid(f"{spec_id}: `items` or `next_ac` missing")
        pattern = re.compile(rf"^{re.escape(str(spec_id))}-AC\d{{2,3}}$")
        for item in items:
            if not isinstance(item, dict):
                raise _invalid(f"{spec_id}: an item is not an object")
            ac = item.get("id")
            if not isinstance(ac, str) or not pattern.match(ac):
                raise _invalid(f"{spec_id}: invalid AC id {ac!r}")
            if ac in seen:
                raise _invalid(f"duplicate id {ac}")
            seen.add(ac)
    return data


def load_mapping(path: Path) -> Mapping_:
    """Reads and checks `.specone/adopted.json` (an empty mapping when missing).

    Args:
        path: The mapping path.

    Returns:
        The mapping.

    Raises:
        SpeconeError: `mapping_invalid` (exit 1) for unreadable or invalid content.
    """
    if not os.path.lexists(path):
        return {"schema_version": MAPPING_VERSION, "specs": []}
    try:
        data = json.loads(read_text_bounded(path))
    except (OSError, ValueError) as err:  # UnicodeDecodeError is a ValueError
        raise _invalid(f"cannot read it ({err})") from err
    return _check_mapping(data)


def render_mapping(mapping: Mapping_) -> str:
    """Renders the mapping deterministically (sorted keys, 2-space indent).

    Args:
        mapping: The mapping.

    Returns:
        The JSON text with a trailing newline.
    """
    data = {**mapping, "specs": sorted(mapping["specs"], key=lambda e: str(e["id"]))}
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


# --- generated specs ----------------------------------------------------------------------------


def _plan_paths(items: Sequence[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Collects safe `code` and `tests` paths from active plan items.

    Args:
        items: The plan's active item records.

    Returns:
        (code paths, test paths), sorted and unique.
    """
    code: set[str] = set()
    tests: set[str] = set()
    for item in items:
        for line in item.get("files") or []:
            text = re.sub(r"^\s*[-*]\s+", "", str(line))
            match = _FILE_PATH_RE.match(text)
            if not match:
                continue
            path = _LINE_RANGE_RE.sub("", match.group(1).strip())
            unsafe = path.startswith("/") or ".." in PurePosixPath(path).parts
            if unsafe or not _SAFE_PATH_RE.match(path):
                continue
            (tests if text.startswith("Test:") else code).add(path)
    return sorted(code), sorted(tests)


def _one_line(text: object) -> str:
    """Collapses whitespace so a value fits on one Markdown line."""
    return " ".join(str(text or "").split())


def _speckit_ac(item: dict[str, Any], source: str) -> list[str]:
    """Renders the body of one Spec Kit AC."""
    clauses = _gwt_clauses(str(item.get("text", ""))) or {}
    missing = "(not stated in the source scenario)"
    priority = f" (Priority: {item['priority']})" if item.get("priority") else ""
    return [
        f"- **Given** {_one_line(clauses.get('given')) or missing}",
        f"- **When** {_one_line(clauses.get('when')) or missing}",
        f"- **Then** {_one_line(clauses.get('then')) or missing}",
        f"- Source: `{source}` line {item.get('line')}, User Story {item.get('story')}"
        f"{priority}, scenario {item.get('scenario')}.",
    ]


def _plan_ac(item: dict[str, Any], goal: object, source: str) -> list[str]:
    """Renders the body of one Superpowers AC."""
    files = "; ".join(
        _one_line(re.sub(r"^\s*[-*]\s+", "", str(f))) for f in item.get("files") or []
    )
    steps = [_one_line(s) for s in item.get("test_steps") or []]
    lines = [
        f"- **Given** the plan goal: {_one_line(goal) or 'the plan as written'}",
        f'- **When** Task {item.get("task")} "{_one_line(item.get("title"))}" is implemented'
        f" (files: {files or 'none listed'})",
    ]
    if steps:
        lines.append("- **Then** its test steps pass as written:")
        lines += [f"  - {step}" for step in steps]
    else:
        lines.append("- **Then** its deliverable works as the plan describes")
    lines.append(f"- Source: `{source}` line {item.get('line')}, Task {item.get('task')}.")
    return lines


def _ac_title(entry: dict[str, Any], item: dict[str, Any]) -> str:
    """The AC title shown in headings and the payload."""
    if entry["tool"] == "spec-kit":
        return (
            f"{_one_line(item.get('story_title'))} (story {item.get('story')}, "
            f"scenario {item.get('scenario')})"
        )
    return f"Task {item.get('task')}: {_one_line(item.get('title'))}"


def _ac_text(entry: dict[str, Any], item: dict[str, Any]) -> str:
    """The item text shown in Retired ACs and the payload."""
    if entry["tool"] == "spec-kit":
        return _one_line(item.get("text"))
    return _ac_title(entry, item)


def render_spec(entry: dict[str, Any]) -> str:
    """Renders the generated specone spec of one adopted spec (ADOPT-AC04).

    It passes `specone validate` as written. Gone ACs are never AC headings;
    they are listed under `## Retired ACs`. A gone source gives
    `status: deprecated` and no AC heading.

    Args:
        entry: The mapping entry.

    Returns:
        The spec text.
    """
    tool: Tool = entry["tool"]
    source = str(entry["source"])
    active = [i for i in entry["items"] if i.get("status") != "gone"]
    gone = [i for i in entry["items"] if i.get("status") == "gone"]
    title = _clean_title(str(entry.get("title") or entry["id"])) or str(entry["id"])
    front = [
        "---",
        f"id: {entry['id']}",
        f"title: {title}",
        f"status: {'deprecated' if entry.get('status') == 'gone' else 'active'}",
        f"owner: {tool}",
        "generated: specone adopt",
        f"source: {source}",
    ]
    if entry.get("app"):
        front.append(f"app: {entry['app']}")
    if tool == "superpowers":
        if entry.get("source_spec") and _SAFE_PATH_RE.match(str(entry["source_spec"])):
            front.append(f"source_spec: {entry['source_spec']}")
        code, tests = _plan_paths(active)
        if code:
            front.append(f"code: [{', '.join(code)}]")
        if tests:
            front.append(f"tests: [{', '.join(tests)}]")
    kind = "Spec Kit feature" if tool == "spec-kit" else "Superpowers plan"
    lines = [
        *front,
        "---",
        "",
        f"# {title}",
        "",
        "## Purpose",
        "",
        f"Generated by `specone adopt` from {kind} `{source}`.",
        "Do not edit: change the source and run `specone adopt` again. Tests prove",
        "these ACs by naming their IDs.",
        "",
        "## Acceptance criteria",
        "",
    ]
    if entry.get("status") == "gone":
        lines += [f"No active ACs: the source `{source}` no longer exists.", ""]
    else:
        for item in active:
            lines += [f"### {item['id']}: {_ac_title(entry, item)}", ""]
            if tool == "spec-kit":
                lines += _speckit_ac(item, source)
            else:
                lines += _plan_ac(item, entry.get("goal"), source)
            lines.append("")
    owner = TOOL_NAMES[tool]
    lines += [
        "## Constraints and non-goals",
        "",
        f"- Owned by {owner}; approval and changes happen there (ADOPT non-goals).",
        "",
    ]
    retired = gone if entry.get("status") != "gone" else entry["items"]
    if retired:
        lines += ["## Retired ACs", ""]
        lines += [
            f"- {i['id']} (gone since {i.get('gone_on') or entry.get('gone_on')}): "
            f"{_ac_text(entry, i)}."
            for i in retired
        ]
        lines.append("")
    lines += ["## History", "", f"- {entry.get('adopted_on')}: Generated by specone adopt.", ""]
    return "\n".join(lines)


# --- sources ------------------------------------------------------------------------------


def _rel_dir(project: Project) -> str:
    """Returns `specs_dir` as a normalized root-relative POSIX path."""
    return relative(project.specs_dir.resolve(), project.root)


def _is_under(path: str, folder: str) -> bool:
    """Tells whether a POSIX path equals or is below a folder (`.` is the root)."""
    return folder == "." or path == folder or path.startswith(folder + "/")


def _check_specs_dir(project: Project, speckit_folders: Sequence[str]) -> None:
    """Refuses a `specs_dir` that mixes generated specs with the tools' files.

    Args:
        project: The project.
        speckit_folders: Root-relative Spec Kit feature folders.

    Raises:
        SpeconeError: `specs_dir` is `specs`, the root, above a feature folder,
            or inside `.specify/`, `docs/superpowers/` or a feature folder.
    """
    specs_dir = _rel_dir(project)
    tool: str | None = None
    in_feature = re.match(rf"^{SPECKIT_DIR}/[^/]+", specs_dir)
    if (
        specs_dir in (".", SPECKIT_DIR)
        or _is_under(specs_dir, SPECIFY_DIR)
        or (in_feature and _FEATURE_DIR_RE.match(in_feature.group(0)[len(SPECKIT_DIR) + 1 :]))
    ):
        tool = "Spec Kit"
    elif _is_under(specs_dir, SUPERPOWERS_DIR):
        tool = "Superpowers"
    elif any(_is_under(f, specs_dir) or _is_under(specs_dir, f) for f in speckit_folders):
        tool = "Spec Kit"
    if tool is not None:
        raise SpeconeError(
            f"specs_dir `{project.config['specs_dir']}` mixes generated specs with {tool} "
            "files; set specs_dir to `specs/features`"
        )


def _discover(root: Path, specs_dir: str) -> tuple[list[str], list[AdoptWarning]]:
    """Finds Spec Kit feature specs and Superpowers plans.

    Args:
        root: The project root.
        specs_dir: The root-relative `specs_dir`.

    Returns:
        The root-relative source paths (sorted) and warnings for linked ones.
    """
    found: list[str] = []
    warnings: list[AdoptWarning] = []
    speckit = root / SPECKIT_DIR
    if speckit.is_dir() and not speckit.is_symlink():
        for folder in sorted(speckit.iterdir()):
            rel = f"{SPECKIT_DIR}/{folder.name}"
            if not _FEATURE_DIR_RE.match(folder.name) or _is_under(specs_dir, rel):
                continue
            if folder.is_symlink():
                warnings.append(
                    AdoptWarning(
                        "source_unreadable", f"{rel}/spec.md", None, "linked folder: skipped"
                    )
                )
            elif (folder / "spec.md").exists() or (folder / "spec.md").is_symlink():
                found.append(f"{rel}/spec.md")
    plans = root / PLANS_DIR
    if plans.is_dir() and not plans.is_symlink():
        found += [f"{PLANS_DIR}/{p.name}" for p in sorted(plans.glob("*.md"))]
    return found, warnings


def _arg_source(root: Path, cwd: Path, arg: str) -> tuple[str, bool]:
    """Turns a path argument into a root-relative source path.

    Args:
        root: The resolved project root.
        cwd: The current folder.
        arg: The argument.

    Returns:
        (root-relative path, whether it exists).

    Raises:
        SpeconeError: The path is outside the root, inside `.specify/`, or missing.
    """
    joined = Path(os.path.normpath(cwd / arg))
    if not os.path.lexists(joined):
        try:
            rel = joined.relative_to(root).as_posix()
        except ValueError:
            raise SpeconeError(f"path outside the project root: {arg}") from None
        return rel, False
    resolved = joined.resolve()
    if not resolved.is_relative_to(root):
        raise SpeconeError(f"path outside the project root: {arg}")
    if resolved.is_dir():
        resolved = resolved / "spec.md"
        if not resolved.exists():
            raise SpeconeError(f"no such file: {relative(resolved, root)}")
    rel = relative(resolved, root)
    if _is_under(rel, SPECIFY_DIR):
        raise SpeconeError(f"{arg}: Spec Kit's own templates are not features")
    return rel, True


def _read_source(root: Path, rel: str) -> tuple[Source | None, list[AdoptWarning]]:
    """Reads and parses one source file.

    Args:
        root: The project root.
        rel: The root-relative path.

    Returns:
        The source (None when it has no item) and warnings.

    Raises:
        OSError, UnicodeDecodeError: The file cannot be read.
        ValueError: The format is not recognised.
    """
    if not (root / rel).resolve().is_relative_to(root.resolve()):
        raise OSError(f"{rel}: outside the project root")
    text = read_text_bounded(root / rel)
    tool = detect_format(text)
    if tool == "spec-kit":
        return parse_speckit(text, rel)
    if tool == "superpowers":
        return parse_superpowers(text, rel)
    raise ValueError(f"{rel}: no recognised format; {FORMATS}")


def _hand_spec_ids(project: Project, owned: set[str]) -> set[str]:
    """Collects the IDs of specs in `specs_dir` not written by adopt.

    Args:
        project: The project.
        owned: Root-relative paths of generated specs in the mapping.

    Returns:
        The spec IDs (root form).
    """
    ids: set[str] = set()
    for path in discover_specs(project.specs_dir):
        if relative(path, project.root) in owned:
            continue
        try:
            front = parse_frontmatter(read_text_bounded(path))
        except (OSError, UnicodeDecodeError, FrontMatterError):
            continue
        value = front.values.get("id") if front is not None else None
        if isinstance(value, str):
            ids.add(value.split(".", 1)[0])
    return ids


def _all_ids(mapping: Mapping_) -> set[str]:
    """Collects every spec and AC ID in the mapping."""
    ids: set[str] = set()
    for entry in mapping["specs"]:
        ids.add(str(entry["id"]))
        ids.update(str(item["id"]) for item in entry["items"])
    return ids


# --- plan and apply -----------------------------------------------------------------------


def _sha(text: str) -> str:
    """Returns the sha256 hex digest of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _update_entry(
    entry: dict[str, Any] | None, source: Source, spec_id: str, day: str
) -> tuple[dict[str, Any], dict[str, ItemStatus]]:
    """Builds the new mapping entry of a parsed source.

    Args:
        entry: The old entry, or None for a new source.
        source: The parsed source.
        spec_id: The spec ID.
        day: Today's date.

    Returns:
        The new entry and the item statuses.
    """
    old = entry or {}
    items, next_ac, statuses = match_items(
        list(old.get("items", [])), source.items, int(old.get("next_ac", 1)), spec_id, day
    )
    new = {
        **old,
        "id": spec_id,
        "tool": source.tool,
        "status": "active",
        "source": source.rel_path,
        "source_spec": source.source_spec,
        "title": source.title,
        "adopted_on": old.get("adopted_on") or day,
        "gone_on": None,
        "next_ac": next_ac,
        "items": items,
    }
    if source.tool == "superpowers":
        new["goal"] = source.goal
    return new, statuses


def _spec_row(entry: dict[str, Any], statuses: dict[str, ItemStatus]) -> dict[str, Any]:
    """Builds one `specs` row of the payload."""
    return {
        "id": entry["id"],
        "tool": entry["tool"],
        "title": entry.get("title") or entry["id"],
        "source": entry["source"],
        "source_spec": entry.get("source_spec"),
        "generated": entry["generated"],
        "app": entry.get("app"),
        "status": entry["status"],
        "acs": [
            {
                "id": item["id"],
                "title": _ac_title(entry, item),
                "status": statuses.get(str(item["id"]), "gone"),
                "line": item.get("line") if item.get("status") != "gone" else None,
                "text": _ac_text(entry, item),
            }
            for item in entry["items"]
        ],
    }


def check_write_target(rel: str, specs_dir: str) -> None:
    """Final guard: adopt writes only its mapping and files in `specs_dir` (ADOPT-AC05).

    Args:
        rel: The root-relative path to write or remove.
        specs_dir: The root-relative `specs_dir`.

    Raises:
        AssertionError: The path is a source tool's file or outside the two
            allowed places.
    """
    if not _safe_rel(rel):
        raise AssertionError(f"specone adopt must not write {rel}")
    source_place = (
        _is_under(rel, SPECIFY_DIR)
        or _is_under(rel, SUPERPOWERS_DIR)
        or bool(re.match(r"^specs/[^/]+/spec\.md$", rel) and not _is_under(rel, specs_dir))
        or bool(
            _FEATURE_DIR_RE.match(rel.removeprefix(f"{SPECKIT_DIR}/")) and rel.startswith("specs/")
        )
    )
    allowed = rel == MAPPING_PATH.as_posix() or (
        _is_under(rel, specs_dir) and rel.endswith("/spec.md")
    )
    if source_place or not allowed:
        raise AssertionError(f"specone adopt must not write {rel}")


def _file_action(root: Path, rel: str, text: str) -> str:
    """Tells whether writing `text` creates, updates or leaves a file."""
    path = root / rel
    if not os.path.lexists(path):
        return "created"
    try:
        return "unchanged" if path.read_bytes() == text.encode("utf-8") else "updated"
    except OSError:
        return "updated"


def _ownership(
    root: Path, target: str, old: dict[str, Any] | None, plan: AdoptPlan, source: str
) -> None:
    """Checks that adopt may write a generated spec and plans removals.

    Args:
        root: The project root.
        target: The root-relative target path.
        old: The old mapping entry, or None.
        plan: The plan; a moved owned file is added to `removes`.
        source: The source path, for the hand-edit message.

    Raises:
        SpeconeError: The target is not owned, or an owned file was edited.
    """
    old_path = old.get("generated") if old else None
    old_sha = old.get("generated_sha256") if old else None
    path = root / target
    if not path.resolve().is_relative_to(root) or path.parent.is_symlink():
        raise SpeconeError(f"not written by specone adopt: {target}")
    if os.path.lexists(path):
        if old_path != target or path.is_symlink() or not path.is_file():
            raise SpeconeError(f"not written by specone adopt: {target}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != old_sha:
            raise SpeconeError(
                f"generated spec was edited by hand: {target}; move the change to {source} "
                "and delete the file, then run specone adopt again"
            )
    folder = target.rsplit("/", 2)[0]
    if isinstance(old_path, str) and old_path != target and _is_under(old_path, folder):
        moved = root / old_path
        inside = moved.parent.resolve().is_relative_to((root / folder).resolve())
        if inside and os.path.lexists(moved) and moved.is_file() and not moved.is_symlink():
            if hashlib.sha256(moved.read_bytes()).hexdigest() != old_sha:
                raise SpeconeError(
                    f"generated spec was edited by hand: {old_path}; move the change to "
                    f"{source} and delete the file, then run specone adopt again"
                )
            plan.removes.append(old_path)


def generated_tool(values: object) -> Tool | None:
    """Tells which host tool owns a generated spec (CLI-CONTEXT-AC07, CLI-WORKFLOW-AC06).

    Args:
        values: The spec's front matter values (a dict), or None.

    Returns:
        `spec-kit` or `superpowers` for a spec with `generated: specone adopt`
        (`spec-kit` when the owner is not a known tool), else None.
    """
    if not isinstance(values, dict) or values.get("generated") != "specone adopt":
        return None
    owner = values.get("owner")
    return "superpowers" if owner == "superpowers" else "spec-kit"


class AppNeededError(SpeconeError):
    """A new adopted spec needs `--app`: the project has two or more apps (ADOPT-AC06).

    Attributes:
        apps: The configured app names.
        spec_ids: The adopted specs that need an app.
    """

    def __init__(self, apps: Sequence[str], needs: Sequence[tuple[str, str]]) -> None:
        """Creates the error.

        Args:
            apps: The configured app names.
            needs: The (spec ID, source path) of each adopted spec that needs an app.
        """
        spec_ids = [spec_id for spec_id, _ in needs]
        examples = "; ".join(f"specone adopt {shlex.quote(src)} --app <name>" for _, src in needs)
        super().__init__(
            f"this project has several apps ({', '.join(apps)}); name the app of "
            f"{', '.join(spec_ids)} with --app <name>, one source at a time: {examples}"
        )
        self.apps = list(apps)
        self.spec_ids = list(spec_ids)


def configured_apps(project: Project) -> list[str]:
    """Lists the app names in `.specone/config.toml`, in config order.

    Args:
        project: The project.

    Returns:
        The `[[apps]]` names.
    """
    apps = project.config.get("apps")
    if not isinstance(apps, list):
        return []
    return [str(a["name"]) for a in apps if isinstance(a, dict) and isinstance(a.get("name"), str)]


def _check_app(app: str | None, names: Sequence[str]) -> None:
    """Refuses an `--app` value that is not a configured app (ADOPT-AC06).

    Args:
        app: The `--app` value, or None.
        names: The configured app names.

    Raises:
        SpeconeError: The name is unknown or cannot be written in front matter.
    """
    if app is None:
        return
    if app not in names or not _APP_NAME_RE.match(app):
        known = ", ".join(names) or "none (add [[apps]] to .specone/config.toml)"
        raise SpeconeError(f"unknown app: {app}; known apps: {known}")


def _set_app(
    entry: dict[str, Any], app: str | None, names: Sequence[str], new: bool, named: bool
) -> str | None:
    """Sets the app of an adopted spec entry (ADOPT-AC06).

    `--app` sets the app of a new entry, of an entry without an app and of an
    entry whose source was named on the command line; a recorded app is
    otherwise kept, so `specone adopt --app X` alone never moves other specs.
    Without `--app` the recorded app is kept, else a single configured app is
    used.

    Args:
        entry: The new mapping entry, changed in place.
        app: The `--app` value, or None.
        names: The configured app names.
        new: Whether the entry is new in this run.
        named: Whether the source was named by a path argument.

    Returns:
        The spec ID when a new entry needs `--app` (two or more apps), else None.
    """
    if app is not None and (new or named or not entry.get("app")):
        entry["app"] = app
    elif not entry.get("app"):
        entry.pop("app", None)
        if len(names) == 1 and _APP_NAME_RE.match(names[0]):
            entry["app"] = names[0]
        elif len(names) > 1 and new:
            return str(entry["id"])
    return None


def plan_adopt(
    project: Project, paths: Sequence[str], cwd: Path, day: str, app: str | None = None
) -> AdoptPlan:
    """Computes everything a run would do, without writing (ADOPT-AC01 to AC06).

    Args:
        project: The project.
        paths: Path arguments; empty means every source found.
        cwd: The current folder for relative paths.
        day: Today's date.
        app: The `--app` value: the app of the adopted specs (ADOPT-AC06).

    Returns:
        The plan.

    Raises:
        SpeconeError: A refusal (exit 1); nothing is written.
    """
    root = project.root
    names = configured_apps(project)
    _check_app(app, names)
    needs_app: list[tuple[str, str]] = []
    specs_dir = _rel_dir(project)
    arg_sources = [_arg_source(root, cwd, arg) for arg in paths]
    mapping = load_mapping(root / MAPPING_PATH)
    by_source = {str(e["source"]): e for e in mapping["specs"]}
    warnings: list[AdoptWarning] = []
    if paths:
        wanted = [rel for rel, _ in arg_sources]
        for (rel, exists), arg in zip(arg_sources, paths, strict=True):
            if not exists and rel not in by_source:
                raise SpeconeError(f"no such file: {arg}")
    else:
        found, warnings = _discover(root, specs_dir)
        wanted = sorted(set(found) | set(by_source))
    speckit_folders = [
        str(PurePosixPath(rel).parent)
        for rel in wanted
        if rel.startswith(f"{SPECKIT_DIR}/") and rel.count("/") == 2
    ]
    _check_specs_dir(project, speckit_folders)
    owned = {str(e.get("generated")) for e in mapping["specs"]}
    taken = _all_ids(mapping) | _hand_spec_ids(project, owned)
    reported: list[tuple[dict[str, Any], dict[str, ItemStatus]]] = []
    new_specs = {str(e["source"]): e for e in mapping["specs"]}
    for rel in dict.fromkeys(wanted):
        old = by_source.get(rel)
        if not os.path.lexists(root / rel):
            if old is not None:
                entry = json.loads(json.dumps(old))
                reported.append((entry, _gone_entry(entry, day)))
                new_specs[rel] = entry
            continue
        try:
            source, found_warnings = _read_source(root, rel)
        except (OSError, UnicodeDecodeError) as err:
            if paths:
                raise SpeconeError(f"cannot read {rel}: {err}") from err
            warnings.append(AdoptWarning("source_unreadable", rel, None, f"cannot read it: {err}"))
            continue
        except ValueError as err:
            if paths:
                raise SpeconeError(str(err)) from err
            warnings.append(AdoptWarning("source_unrecognised", rel, None, str(err)))
            continue
        warnings += found_warnings
        if source is None:
            continue
        spec_id = str(old["id"]) if old else spec_id_for(source.tool, source.name, taken)
        taken.add(spec_id)
        entry, statuses = _update_entry(old, source, spec_id, day)
        missing = _set_app(entry, app, names, old is None, bool(paths))
        if missing:
            needs_app.append((missing, rel))

        taken.update(str(i["id"]) for i in entry["items"])
        new_specs[rel] = entry
        reported.append((entry, statuses))
    if needs_app:
        raise AppNeededError(names, needs_app)
    plan = AdoptPlan(mapping={}, mapping_text="", warnings=warnings)
    for entry, _ in reported:
        target = f"{specs_dir}/{str(entry['id']).lower()}/spec.md"
        old = by_source.get(str(entry["source"]))
        _ownership(root, target, old, plan, str(entry["source"]))
        entry["generated"] = target
        entry.pop("generated_sha256", None)
        text = render_spec(entry)
        entry["generated_sha256"] = _sha(text)
        plan.writes.append((target, text))
    new_mapping: Mapping_ = {
        "schema_version": MAPPING_VERSION,
        "specs": sorted(new_specs.values(), key=lambda e: str(e["id"])),
    }
    _check_mapping(json.loads(json.dumps(new_mapping)))
    plan.mapping = new_mapping
    plan.mapping_text = render_mapping(new_mapping)
    plan.specs = [_spec_row(entry, statuses) for entry, statuses in reported]
    plan.specs.sort(key=lambda row: str(row["id"]))
    if new_mapping["specs"] or os.path.lexists(root / MAPPING_PATH):
        rel_map = MAPPING_PATH.as_posix()
        plan.files.append(
            {"path": rel_map, "action": _file_action(root, rel_map, plan.mapping_text)}
        )
    plan.files += [{"path": rel, "action": "removed"} for rel in plan.removes]
    plan.writes.sort()
    plan.files += [
        {"path": rel, "action": _file_action(root, rel, text)} for rel, text in plan.writes
    ]
    for rel in [row["path"] for row in plan.files]:
        check_write_target(rel, specs_dir)
    return plan


def apply_plan(project: Project, plan: AdoptPlan) -> None:
    """Writes the plan: removed moves, generated specs, then the mapping.

    Files whose bytes would not change are not touched.

    Args:
        project: The project.
        plan: The plan from `plan_adopt`.
    """
    root = project.root
    actions = {row["path"]: row["action"] for row in plan.files}
    for rel in plan.removes:
        (root / rel).unlink()
    for rel, text in plan.writes:
        if actions[rel] != "unchanged":
            state.write_text_atomic(root / rel, text)
    rel_map = MAPPING_PATH.as_posix()
    if actions.get(rel_map) in ("created", "updated"):
        state.write_text_atomic(root / rel_map, plan.mapping_text)


def adopt(
    project: Project,
    paths: Sequence[str],
    *,
    cwd: Path,
    dry_run: bool = False,
    check: bool = False,
    app: str | None = None,
    day: str | None = None,
) -> dict[str, Any]:
    """Adopts sources and returns the `specone.adopt/1` data (host integrations call this).

    Refusals happen before anything is written. A run that writes holds a
    lock on the mapping and plans again under it, so a hook and a user can
    run adopt at the same time. A dry run takes no lock and writes nothing.

    Args:
        project: The project.
        paths: Path arguments; empty means every source found.
        cwd: The current folder for relative paths.
        dry_run: Compute and report only.
        check: Compute and report only, for CI (ADOPT-AC07); the caller
            exits 1 when a file would change.
        app: The `--app` value (ADOPT-AC06).
        day: The date to record (default: today).

    Returns:
        The payload fields other than `schema` and `ok`.

    Raises:
        SpeconeError: A refusal (exit 1); nothing is written.
    """
    day = day or today()
    plan = plan_adopt(project, paths, cwd, day, app)
    if not (dry_run or check) and any(row["action"] != "unchanged" for row in plan.files):
        with state.locked(project.root / MAPPING_PATH):
            plan = plan_adopt(project, paths, cwd, day, app)
            apply_plan(project, plan)
    acs = [ac for row in plan.specs for ac in row["acs"]]
    return {
        "dry_run": dry_run,
        "check": check,
        "specs": plan.specs,
        "files": plan.files,
        "warnings": [w.to_dict() for w in plan.warnings],
        "counts": {
            "specs": len(plan.specs),
            "acs": sum(1 for ac in acs if ac["status"] != "gone"),
            "added": sum(1 for ac in acs if ac["status"] == "added"),
            "changed": sum(1 for ac in acs if ac["status"] == "changed"),
            "gone": sum(1 for ac in acs if ac["status"] == "gone"),
        },
    }


def _text_report(data: dict[str, Any], launcher: str) -> str:
    """Formats the report for people; `launcher` names the CLI in the next line."""
    lines = ["Dry run: nothing written."] if data["dry_run"] else []
    if data.get("check"):
        stale = any(row["action"] != "unchanged" for row in data["files"])
        lines.append(
            "Check: adopt would change the files marked below; run specone adopt and commit"
            if stale
            else "Check: adoption is up to date"
        )
    for row in data["specs"]:
        acs = row["acs"]
        active = sum(1 for ac in acs if ac["status"] != "gone")
        counts = {
            s: sum(1 for ac in acs if ac["status"] == s) for s in ("added", "changed", "gone")
        }
        lines.append(
            f"{row['id']}  {active} ACs: {counts['added']} added, {counts['changed']} changed, "
            f"{counts['gone']} gone  {row['source']}"
        )
    if not data["specs"]:
        lines.append("nothing to adopt: no Spec Kit feature spec or Superpowers plan found")
    lines += [f"  {row['action']}  {row['path']}" for row in data["files"]]
    lines += [
        f"warning: {w['code']}: {w['file'] or ''}"
        + (f":{w['line']}" if w["line"] else "")
        + f": {w['message']}"
        for w in data["warnings"]
    ]
    ids = [row["id"] for row in data["specs"] if row["status"] != "deprecated"]
    if ids and not (data["dry_run"] or data.get("check")):
        # E2E-FIXES-AC06: the command the user types, through the launcher when there is one.
        lines.append(f"next: {launcher} validate --require-tests {' '.join(ids)}")
    return "\n".join(lines)


def register(subparsers: Subparsers) -> None:
    """Registers `specone adopt`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(
        subparsers, "adopt", "give Spec Kit scenarios and Superpowers plan tasks specone AC IDs"
    )
    parser.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="a Spec Kit feature folder or spec.md, or a Superpowers plan (default: all found)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="show what would change; write nothing"
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="for CI: write nothing; exit 1 when adopt would change something",
    )
    parser.add_argument(
        "--app",
        metavar="NAME",
        help="the app of the adopted specs (needed for a new spec when there are 2+ apps)",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone adopt`.

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.adopt/1` result (exit 0, warnings allowed; with
        `--check`, exit 1 when a file would change).

    Raises:
        SpeconeError: A refusal (exit 1); nothing is written.
    """
    data = adopt(
        project,
        args.paths,
        cwd=Path.cwd(),
        dry_run=args.dry_run,
        check=args.check,
        app=args.app,
    )
    stale = args.check and any(row["action"] != "unchanged" for row in data["files"])
    text = _text_report(data, state.cli_launcher(project))
    return Result(SCHEMA, data, 1 if stale else 0, text)
