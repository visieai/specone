"""Knowledge sources, the knowledge step record and patterns (spec: CLI-KNOWLEDGE).

Registers a `validate` check (`knowledge_source_missing`, AC01; and the
`knowledge_source_moved` warning, KNOWLEDGE-FRESH-AC01) and a state
guard (`knowledge_missing`, AC03), adds `specone knowledge record` (AC02), and
parses pattern entries (`patterns.md` and the per-spec `patterns/<spec-id-lower>.md`
files, PATTERNS-PER-SPEC) for `specone context` (AC04).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, cast

from specone.command import (
    Result,
    SpeconeError,
    Subparsers,
    UsageError,
    add_command,
    global_flags,
)
from specone.project import Project, app_for
from specone.secrets import (
    is_regular_file,
    is_secret,
    mask_secret_values,
    read_bounded,
    walk_files,
)
from specone.spec import Spec, relative
from specone.state import (
    Move,
    Refusal,
    StateData,
    find_spec,
    now_iso,
    register_guard,
    update_state,
)
from specone.trace import Glob, GlobSet, compile_glob, globs_overlap
from specone.validate import CheckContext, Issue, register_check

SCHEMA = "specone.knowledge/1"
KNOWLEDGE_DIR = Path(".specone") / "knowledge"
APPS_DIR = KNOWLEDGE_DIR / "apps"
PATTERNS_FILE = "patterns.md"
PATTERNS_DIR = "patterns"
MAX_BYTES = 1_000_000
_SOURCE_RE = re.compile(r"<!--\s*source:\s*(.*?)\s*(?:,\s*updated:[^>]*?)?-->")
_CITED_RE = re.compile(r"`([^`:\r\n]+):(\d+)`")
_PATH_LINE_RE = re.compile(r"^(?P<path>[^:\r\n\x00]+?)(?::(?P<line>\d+))?$")
_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,8}$")
_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*(?:-AC\d{2,3})?(?:\.\d+)?$")
_BACKTICK_RE = re.compile(r"`([^`\s]+)`")
_HEADING_RE = re.compile(r"^##(?!#)\s+(\S.*)$")
_TERM_RE = re.compile(r"`([^`\r\n]+)`")
MOVED_WINDOW = 3





def _citations(text: str) -> Iterator[tuple[int, str]]:
    "."







    for number, line in enumerate(text.splitlines(), start=1):
        for match in _SOURCE_RE.finditer(line):
            for value in re.split(r"[;,]", match.group(1)):
                value = value.strip()
                if _is_path(value):
                    yield number, value
        for match in _CITED_RE.finditer(line):
            yield number, f"{match.group(1)}:{match.group(2)}"


def _is_path(value: str) -> bool:
    "."
    if not value or " " in value or "://" in value or _ID_RE.match(value):
        return False
    path = value.rsplit(":", 1)[0] if re.search(r":\d+$", value) else value
    return "/" in path or bool(_EXT_RE.search(path))


def _app_path(project: Project, rel: str) -> str | None:
    "."
    parts = PurePosixPath(rel).parts
    prefix = APPS_DIR.parts
    if len(parts) <= len(prefix) + 1 or parts[: len(prefix)] != prefix:
        return None
    name = parts[len(prefix)]
    apps = project.config.get("apps")
    for app in apps if isinstance(apps, list) else []:
        if isinstance(app, dict) and app.get("name") == name and isinstance(app.get("path"), str):
            return cast(str, app["path"])
    return None



FileLines = tuple[list[str], bool] | None


def _file_lines(path: Path, cache: dict[Path, FileLines]) -> FileLines:
    "."









    if path not in cache:
        try:
            data = read_bounded(path, MAX_BYTES) if is_regular_file(path) else None
        except OSError:
            data = None
        text = None if data is None else data.decode("utf-8", errors="replace")
        cache[path] = None if text is None else (text.splitlines(), len(data or b"") > MAX_BYTES)
    return cache[path]


def _resolve(project: Project, bases: Sequence[str], rel: str) -> Path | None:
    "."









    posix = PurePosixPath(rel)
    if posix.is_absolute() or ".." in posix.parts:
        return None
    root = project.root.resolve()
    for base in bases:
        full = project.root / base / rel
        try:
            inside = full.resolve().is_relative_to(root)
        except (OSError, RuntimeError):
            continue
        if inside and full.exists():
            return full
    return None


def _exists(
    project: Project,
    bases: Sequence[str],
    value: str,
    cache: dict[Path, FileLines] | None = None,
) -> bool:
    "."



    match = _PATH_LINE_RE.match(value)
    if match is None:
        return False
    rel, line = match.group("path"), match.group("line")
    cache = {} if cache is None else cache
    for base in bases:
        full = _resolve(project, [base], rel)
        if full is None:
            continue
        if line is None or is_secret(full) or full.is_dir():
            return True
        read = _file_lines(full, cache)
        if read is not None and 1 <= int(line) <= len(read[0]):
            return True
    return False


def _terms(text: str) -> set[str]:
    "."








    return {
        span
        for span in _TERM_RE.findall(text)
        if len(span) >= 3
        and "/" not in span
        and "*" not in span
        and not _CITED_RE.fullmatch(f"`{span}`")
    }


def _entry_text(lines: Sequence[str], number: int, blocks: Sequence[Pattern] | None) -> str:
    "."












    for block in reversed(blocks or []):
        if block.line <= number:
            return block.text
    line = lines[number - 1]
    if number > 1 and not _SOURCE_RE.sub("", line).strip():
        return lines[number - 2] + "\n" + line
    return line


def _moved_issue(
    project: Project,
    bases: Sequence[str],
    rel: str,
    number: int,
    value: str,
    terms: set[str],
    cache: dict[Path, FileLines],
) -> Issue | None:
    "."
















    match = _PATH_LINE_RE.match(value)
    if match is None or match.group("line") is None or not terms:
        return None
    full = _resolve(project, bases, match.group("path"))
    if full is None or is_secret(full):
        return None
    read = _file_lines(full, cache)
    if read is None or read[1]:
        return None
    lines, cited = read[0], int(match.group("line"))
    if not 1 <= cited <= len(lines):
        return None
    holding = [n for n, line in enumerate(lines, start=1) if any(t in line for t in terms)]
    if any(abs(n - cited) <= MOVED_WINDOW for n in holding):
        return None
    if holding:
        nearest = min(holding, key=lambda n: (abs(n - cited), n))
        where = f"the nearest line that holds one is line {nearest}"
    else:
        where = "no line of the file holds one now"
    return Issue(
        "warning",
        MOVED,
        None,
        rel,
        number,
        f"{rel} cites `{value}`, but none of the entry's terms is near that line; {where}",
        "Check the fact, then cite the line that holds it now, or drop the entry.",
    )


def knowledge_paths(project: Project) -> list[Path]:
    "."







    folders = [project.root / KNOWLEDGE_DIR]
    table = project.config.get("knowledge")
    common = table.get("common_path") if isinstance(table, dict) else None
    if isinstance(common, str) and common:
        folders.append(project.root / common)
    found: set[Path] = set()
    for folder in folders:
        resolved = folder.resolve()
        if folder.is_dir() and resolved.is_relative_to(project.root):
            found.update(p for p in walk_files(folder) if p.suffix == ".md")
    return sorted(found)


def _read(path: Path) -> str | None:
    "."
    try:
        return read_bounded(path, MAX_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return None


MOVED = "knowledge_source_moved"


@register_check
def _knowledge_check(ctx: CheckContext) -> list[Issue]:
    "."









    if ctx.selected_ids:
        return []
    return _knowledge_issues(ctx.project, moved=True)


def source_issues(project: Project) -> list[Issue]:
    "."








    return _knowledge_issues(project, moved=False)


def _knowledge_issues(project: Project, *, moved: bool) -> list[Issue]:
    "."








    issues: list[Issue] = []
    cache: dict[Path, FileLines] = {}
    sizes: dict[str, tuple[int, bool]] = {}
    for path in knowledge_paths(project):
        text = _read(path)
        if text is None:
            continue
        rel = relative(path, project.root)
        bases = ["."]
        app = _app_path(project, rel)
        if app:
            bases.append(app)
        lines = text.splitlines()
        in_patterns = moved and _in_patterns_place(rel)
        blocks = parse_patterns(text, rel) if in_patterns else None
        if in_patterns:
            issues += _heading_issues(rel, lines)
            _add_size(sizes, rel, text)
        for line, value in _citations(text):
            if not _exists(project, bases, value, cache):
                issues.append(
                    Issue(
                        "error",
                        "knowledge_source_missing",
                        None,
                        rel,
                        line,
                        f"{rel} cites `{value}`, which does not exist",
                        "Cite a real file and line, or remove the line (no invented facts).",
                    )
                )
            elif moved:
                terms = _terms(_entry_text(lines, line, blocks))
                issue = _moved_issue(project, bases, rel, line, value, terms, cache)
                if issue is not None:
                    issues.append(issue)
    if moved:
        issues += _budget_issues(project, sizes)
    return issues


MAX_HEADING_CHARS = 80
DEFAULT_PATTERNS_BUDGET = 8000


def _heading_issues(rel: str, lines: Sequence[str]) -> list[Issue]:
    "."









    issues: list[Issue] = []
    for number, line in enumerate(lines, 1):
        match = _HEADING_RE.match(line)
        if match is None or match.group(1).strip().startswith("<"):
            continue
        title = match.group(1)
        problems = []
        if title.count("`") % 2:
            problems.append("an odd number of backticks")
        if len(title) > MAX_HEADING_CHARS:
            problems.append(f"{len(title)} characters (more than {MAX_HEADING_CHARS})")
        if problems:
            issues.append(
                Issue(
                    "warning",
                    "pattern_heading_bad",
                    None,
                    rel,
                    number,
                    f"{rel}:{number}: the pattern heading has {' and '.join(problems)}",
                    f"Close every backtick and keep the heading to {MAX_HEADING_CHARS} characters.",
                )
            )
    return issues


def _app_patterns_folder(rel: str) -> str | None:
    "."
    path = PurePosixPath(rel)
    folder = path.parent if path.name == PATTERNS_FILE else path.parent.parent
    if folder.parent.parts != APPS_DIR.parts:
        return None
    return folder.as_posix()


def _add_size(sizes: dict[str, tuple[int, bool]], rel: str, text: str) -> None:
    "."







    folder = _app_patterns_folder(rel)
    if folder is not None:
        chars, per_spec = sizes.get(folder, (0, False))
        sizes[folder] = (chars + len(text), per_spec or not rel.endswith(PATTERNS_FILE))


def _pattern_tokens(chars: int) -> int:
    "."
    return (chars + 3) // 4


def _patterns_budget(project: Project) -> int:
    "."
    table = project.config.get("knowledge")
    budget = table.get("patterns_token_budget") if isinstance(table, dict) else None
    if not isinstance(budget, int) or isinstance(budget, bool) or budget <= 0:
        return DEFAULT_PATTERNS_BUDGET
    return budget


def _over_budget(project: Project, spec: Spec) -> str | None:
    "."











    app = app_for(project, spec)
    name = app.get("name") if app else None
    if not isinstance(name, str) or not name:
        return None
    folder = (APPS_DIR / name).as_posix()
    sizes: dict[str, tuple[int, bool]] = {}
    for path in knowledge_paths(project):
        rel = relative(path, project.root)
        text = _read(path) if _in_patterns_place(rel) else None
        if text is not None:
            _add_size(sizes, rel, text)
    tokens = _pattern_tokens(sizes.get(folder, (0, False))[0])
    budget = _patterns_budget(project)
    if tokens <= budget:
        return None
    return (
        f"patterns_over_budget: {folder} pattern files hold {tokens} tokens, over [knowledge] "
        f"patterns_token_budget = {budget}; merge the per-spec files in patterns/ into "
        "patterns.md, shorten or drop entries, then record again"
    )


def _budget_issues(project: Project, sizes: dict[str, tuple[int, bool]]) -> list[Issue]:
    "."









    budget = _patterns_budget(project)
    issues: list[Issue] = []
    for folder, (chars, per_spec) in sorted(sizes.items()):
        tokens = _pattern_tokens(chars)
        if tokens <= budget:
            continue
        merge = (
            "Merge the per-spec files in patterns/ into patterns.md, then shorten "
            if per_spec
            else "Shorten "
        )
        issues.append(
            Issue(
                "warning",
                "patterns_over_budget",
                None,
                folder,
                None,
                f"{folder} pattern files hold {tokens} tokens, over [knowledge] "
                f"patterns_token_budget = {budget}",
                merge + "or drop entries until they fit.",
            )
        )
    return issues


def _in_patterns_place(rel: str) -> bool:
    "."







    return is_patterns_file(rel, [PurePosixPath(rel).parent.parent.as_posix()])




MAX_PATTERN_FILES = 10


@register_check
def _pattern_paths_check(ctx: CheckContext) -> list[Issue]:
    "."










    if ctx.selected_ids:
        return []
    project = ctx.project
    issues: list[Issue] = []
    for path in knowledge_paths(project):
        if path.name != PATTERNS_FILE and path.parent.name != PATTERNS_DIR:
            continue
        text = _read(path)
        if text is None:
            continue
        rel = relative(path, project.root)
        for entry in parse_patterns(text, rel):
            if not entry.globs:
                continue
            matcher = GlobSet(entry.globs)
            count = sum(1 for name in ctx.cache.project_files(project.root) if matcher.match(name))
            if count > MAX_PATTERN_FILES:
                issues.append(
                    Issue(
                        "warning",
                        "pattern_paths_broad",
                        None,
                        rel,
                        entry.line,
                        f"`{entry.title}` has Paths that match {count} files "
                        f"(more than {MAX_PATTERN_FILES})",
                        "List only the files the pattern is about, not a whole folder tree.",
                    )
                )
    return issues




_TASK_LINE_RE = re.compile(r"^\s*[-*+]\s+\[(?P<box>[ xX])\]\s+(?P<text>.*\S)\s*$")
_REUSE_RE = re.compile(r"reuse:[^()\n]*\((?P<cite>[^\s():]+:\d+)\)")
_TEST_TASK_RE = re.compile(r"\b(?:failing tests?|tests? for|host tasks)\b", re.IGNORECASE)
PLAN_STATES = ("approved", "planned", "implementing")
FINISHED_STATES = ("done", "cancelled")
_LATEST_RE = re.compile(r"\blatest\b", re.IGNORECASE)


def _design_sections(text: str) -> dict[str, list[tuple[int, str]]]:
    "."
    sections: dict[str, list[tuple[int, str]]] = {}
    current: list[tuple[int, str]] | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith("## "):
            current = sections.setdefault(line[3:].strip().lower(), [])
        elif current is not None:
            current.append((number, line))
    return sections


def _spec_app_path(project: Project, names: Sequence[str]) -> str | None:
    "."
    apps = project.config.get("apps")
    for app in apps if isinstance(apps, list) else []:
        if isinstance(app, dict) and app.get("name") in names:
            path = app.get("path")
            return path if isinstance(path, str) and path not in ("", ".") else None
    return None


@register_check
def _plan_check(ctx: CheckContext) -> list[Issue]:
    "."












    project = ctx.project
    issues: list[Issue] = []
    for spec in ctx.selected:
        path = spec.path.parent / "design.md"
        if not is_regular_file(path):
            continue
        text = _read(path)
        if text is None:
            continue
        rel = relative(path, project.root)
        bases = ["."]
        app = _spec_app_path(project, spec.list_field("app"))
        if app:
            bases.append(app)
        sections = _design_sections(text)
        try:
            current = ctx.state(spec)["state"]
        except SpeconeError:
            current = None
        building = current in PLAN_STATES
        finished = current in FINISHED_STATES
        for number, line in sections.get("tasks", []):
            for match in _REUSE_RE.finditer(line):
                if not _exists(project, bases, match.group("cite")):
                    issues.append(
                        Issue(
                            "warning" if finished else "error",
                            "plan_source_stale" if finished else "plan_source_missing",
                            spec.id,
                            rel,
                            number,
                            f"{rel} reuses `{match.group('cite')}`, which does not exist",
                            "Cite the real file and line of the helper, or write "
                            "`new pattern: <why>` (no invented facts).",
                        )
                    )
            task = _TASK_LINE_RE.match(line)
            if (
                building
                and task
                and task.group("box") == " "
                and "reuse:" not in line
                and "new pattern:" not in line
                and not _TEST_TASK_RE.search(line)
            ):
                issues.append(
                    Issue(
                        "warning",
                        "plan_reuse_missing",
                        spec.id,
                        rel,
                        number,
                        "the task says neither `reuse:` nor `new pattern:`",
                        "Add `reuse: <helper> (<file>:<line>)` from the patterns, or "
                        "`new pattern: <why>`.",
                    )
                )
        for number, line in sections.get("stack check", []) if building else []:
            if _LATEST_RE.search(line):
                issues.append(
                    Issue(
                        "warning",
                        "plan_latest_version",
                        spec.id,
                        rel,
                        number,
                        "the Stack check says `latest`",
                        "Use the version from stack.md or stack-deps.md.",
                    )
                )
    return issues


@register_guard
def _plan_cites_guard(move: Move) -> list[Refusal]:
    "."










    if move.state.get("lane") != "full" or move.to not in ("planned", "implementing"):
        return []
    ctx = CheckContext(move.project, [move.spec], [move.spec], [str(move.spec.id)], False)
    found = [i for i in _plan_check(ctx) if i.code in ("plan_source_missing", "plan_reuse_missing")]
    if not found:
        return []
    shown = "; ".join(f"{i.file}:{i.line} {i.message}" for i in found[:5])
    return [
        Refusal(
            "plan_unchecked",
            f"{shown}; fix design.md (cite the real helper, or write `new pattern: <why>`)",
            True,
        )
    ]





def _entered_verifying(state: StateData) -> int:
    "."
    start = 0
    for index, item in enumerate(state.get("history", [])):
        if isinstance(item, dict) and item.get("to") == "verifying":
            start = index + 1
    return start


def knowledge_recorded(state: StateData) -> bool:
    "."










    record = state.get("knowledge")
    index = record.get("move_index") if isinstance(record, dict) else None
    if isinstance(index, bool) or not isinstance(index, int):
        return False
    return index >= _entered_verifying(state)


def _missing_sources(issues: Sequence[Issue]) -> str:
    "."
    shown = [f"{i.file}:{i.line} ({i.message.split(' cites ', 1)[-1]})" for i in issues[:5]]
    more = f" and {len(issues) - 5} more" if len(issues) > 5 else ""
    return ", ".join(shown) + more


@register_guard
def _knowledge_guard(move: Move) -> list[Refusal]:
    "."







    if move.to != "done":
        return []
    if not knowledge_recorded(move.state):
        message = (
            "the knowledge step is not recorded since entering verifying; run "
            f"`specone knowledge record {move.spec.id} --summary <text>` or "
            "`--nothing-new --reason <text>`"
        )
        return [Refusal("knowledge_missing", message, True)]
    issues = source_issues(move.project)
    if issues:
        message = (
            f"knowledge lines cite sources that do not exist: {_missing_sources(issues)}; "
            "correct each source from the code or drop the line, then record again"
        )
        return [Refusal("knowledge_missing", message, True)]
    return []


def register(subparsers: Subparsers) -> None:
    "."




    parser = add_command(subparsers, "knowledge", "record that the knowledge step ran")
    actions = parser.add_subparsers(dest="knowledge_action", metavar="<action>", required=True)
    record = actions.add_parser(
        "record", parents=[global_flags()], help="record the knowledge update of a spec"
    )
    record.add_argument("id", metavar="ID", help="spec ID or folder name")
    record.add_argument("--summary", help="what was added to the knowledge (`-` reads stdin)")
    record.add_argument(
        "--nothing-new", action="store_true", help="nothing new was learned (needs --reason)"
    )
    record.add_argument("--reason", help="why nothing is new (`-` reads stdin)")
    record.add_argument("--by", default="specone", help="who records it (default: specone)")
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    "."











    summary, reason = args.summary, args.reason
    if (summary is None) == (not args.nothing_new):
        raise UsageError("give --summary <text> or --nothing-new --reason <text>")
    if args.nothing_new and not (reason or "").strip():
        raise UsageError("--nothing-new needs --reason <text>")
    if summary is not None and not summary.strip():
        raise UsageError("--summary must not be empty")
    if not args.by.strip():
        raise UsageError("--by must not be empty")
    spec = find_spec(project, args.id)
    spec_id = cast(str, spec.id)
    issues = source_issues(project)
    if issues:
        raise SpeconeError(
            f"knowledge lines cite sources that do not exist: {_missing_sources(issues)}; "
            "correct each source from the code or drop the line, then record again"
        )
    over = _over_budget(project, spec)
    if over is not None:
        raise SpeconeError(over)
    record: dict[str, Any] = {}

    def write(state: StateData) -> None:
        record.update(
            at=now_iso(),
            by=mask_secret_values(args.by),
            summary=mask_secret_values(summary),
            nothing_new=bool(args.nothing_new),
            reason=mask_secret_values(reason) if args.nothing_new else None,
            move_index=len(state.get("history", [])),
        )
        state["knowledge"] = dict(record)

    update_state(project, spec_id, write)
    what = "nothing new: " + str(record["reason"]) if args.nothing_new else str(record["summary"])
    return Result(SCHEMA, {"id": spec_id, "knowledge": record}, 0, f"{spec_id}: knowledge {what}")





@dataclass(frozen=True)
class Pattern:
    "."









    title: str
    file: str
    line: int
    text: str
    globs: tuple[Glob, ...]

    def to_dict(self) -> dict[str, Any]:
        "."
        return {"title": self.title, "file": self.file, "line": self.line, "text": self.text}


def _entry_globs(lines: Iterable[str]) -> tuple[Glob, ...]:
    "."
    paths: list[str] = []
    use: str | None = None
    for line in lines:
        body = line.strip().lstrip("-* ").strip()
        key, _sep, rest = body.partition(":")
        values = _BACKTICK_RE.findall(rest)
        if key.lower() == "paths":
            paths += values
        elif key.lower() == "use" and values and use is None:
            use = values[0].rsplit(":", 1)[0] if re.search(r":\d+$", values[0]) else values[0]
    if not paths and use:
        parent = PurePosixPath(use).parent.as_posix()
        paths = ["**" if parent == "." else f"{parent}/**"]
    safe = [p for p in paths if not PurePosixPath(p).is_absolute() and ".." not in p]
    return tuple(compile_glob(p) for p in safe)


def parse_patterns(text: str, rel: str) -> list[Pattern]:
    "."








    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if _HEADING_RE.match(line)]
    entries: list[Pattern] = []
    for pos, start in enumerate(starts):
        end = starts[pos + 1] if pos + 1 < len(starts) else len(lines)
        body = lines[start:end]
        match = _HEADING_RE.match(lines[start])
        title = match.group(1).strip() if match else ""
        if title.startswith("<"):
            continue
        text_block = "\n".join(body).strip()
        entries.append(Pattern(title, rel, start + 1, text_block, _entry_globs(body[1:])))
    return entries


def is_patterns_file(rel: str, folders: Iterable[str]) -> bool:
    "."










    path = PurePosixPath(rel)
    if path.name == PATTERNS_FILE:
        return True
    if path.suffix != ".md" or path.parent.name != PATTERNS_DIR:
        return False
    roots = {PurePosixPath(folder).as_posix() for folder in folders}
    return path.parent.parent.as_posix() in roots


def matching_patterns(
    project: Project,
    files: Sequence[str],
    wanted: Sequence[Glob],
    folders: Iterable[str],
) -> list[Pattern]:
    "."













    roots = list(folders)
    found: list[Pattern] = []
    for rel in files:
        if not is_patterns_file(rel, roots):
            continue
        text = _read(project.root / rel)
        if text is None:
            continue
        for entry in parse_patterns(text, rel):
            if not wanted or any(globs_overlap(g, w) for g in entry.globs for w in wanted):
                found.append(entry)
    return found
