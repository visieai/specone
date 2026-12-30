"""Test tracing and `specone trace` (spec: CLI-TRACE).

Finds test files (CLI-TRACE-AC01), records the AC IDs they mention with file
and line (CLI-TRACE-AC02), adds the unknown and untested AC checks to
`specone validate` (CLI-TRACE-AC03) and builds the trace report
(CLI-TRACE-AC04). Importing this module registers its validate checks.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import re
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import cache
from typing import Any, Literal, cast

from specone.command import Result, SpeconeError, Subparsers, add_command
from specone.project import Project
from specone.secrets import read_bounded, walk_files
from specone.spec import Spec, amended_by, load_specs, relative, root_id, select
from specone.validate import PIPELINE, CheckContext, Issue, Severity, register_check

SCHEMA = "specone.trace/1"

DEFAULT_TEST_GLOBS: tuple[str, ...] = (
    "**/test_*.py",
    "**/*_test.py",
    "**/tests/**/*.py",
    "**/*.test.js",
    "**/*.test.ts",
    "**/*.test.jsx",
    "**/*.test.tsx",
    "**/*.spec.js",
    "**/*.spec.ts",
    "**/*.spec.jsx",
    "**/*.spec.tsx",
    "**/*_test.go",
)

MAX_TEST_FILE_BYTES = 1_000_000



_WORD_CHAIN_RE = re.compile(r"[A-Z][A-Z0-9]*(?:[-_][A-Z][A-Z0-9]*)*")
_WORD_RE = re.compile(r"[A-Z][A-Z0-9]*")
_AC_WORD_RE = re.compile(r"AC(\d{2,3})")

_TEST_PREFIX = "Test"
_TEST_START = ("def ", "async def ", "it(", "test(", "it.", "test.")

SkipReason = Literal["too_large", "not_utf8", "unreadable"]


@dataclass(frozen=True)
class Mention:
    "."







    ac_id: str
    file: str
    line: int


@dataclass(frozen=True)
class SkippedFile:
    "."






    file: str
    reason: SkipReason


@dataclass(frozen=True)
class SyntaxProblem:
    "."







    file: str
    line: int | None
    message: str


@dataclass(frozen=True)
class NotTestsGlob:
    "."







    spec_id: str | None
    file: str
    pattern: str


@dataclass(frozen=True)
class Scan:
    "."










    files: list[str]
    mentions: list[Mention]
    skipped: list[SkippedFile]
    syntax: list[SyntaxProblem] = field(default_factory=list)
    not_tests: list[NotTestsGlob] = field(default_factory=list)


class Glob:
    "."











    def __init__(self, pattern: str) -> None:
        "."




        self.pattern = pattern
        segments: list[str] = []
        for part in pattern.split("/"):
            if part == "**":
                if not segments or segments[-1] != "**":
                    segments.append("**")
                continue
            part = re.sub(r"\*+", "*", part).replace("[", "[[]")
            segments.append(part)
        self._segments = tuple(segments)


        self._matchers = tuple(
            None if part == "**" else re.compile(fnmatch.translate(part)).match
            for part in self._segments
        )

    @property
    def segments(self) -> tuple[str, ...]:
        "."
        return self._segments

    def fullmatch(self, rel: str) -> bool:
        "."







        path = rel.split("/")
        last = self._matchers[-1] if self._matchers else None
        if last is not None and last(path[-1]) is None:
            return False
        return _match_compiled(self._matchers, path)


def _match_compiled(matchers: tuple[Any, ...], path: Sequence[str]) -> bool:
    "."











    count = len(path)
    after = [False] * count + [True]
    for index in range(len(matchers) - 1, -1, -1):
        matcher = matchers[index]
        row = [False] * (count + 1)
        if matcher is None:
            if index == len(matchers) - 1:
                row = [j < count for j in range(count + 1)]
            else:
                found = False
                for j in range(count, -1, -1):
                    found = found or after[j]
                    row[j] = found
        else:
            for j in range(count):
                row[j] = after[j + 1] and matcher(path[j]) is not None
        after = row
    return after[0]


def _name_overlap(a: str, b: str) -> bool:
    "."










    a_wild, b_wild = any(c in a for c in "*?"), any(c in b for c in "*?")
    if a_wild and b_wild:
        return True
    if not a_wild and not b_wild:
        return a == b
    literal, pattern = (b, a) if a_wild else (a, b)
    return fnmatch.fnmatchcase(literal.replace("[[]", "["), pattern)


def globs_overlap(a: Glob, b: Glob) -> bool:
    "."












    def spread(segments: tuple[str, ...]) -> tuple[str, ...]:

        return (*segments[:-1], "*", "**") if segments[-1:] == ("**",) else segments

    left, right = spread(a.segments), spread(b.segments)

    @cache
    def match(i: int, j: int) -> bool:
        if i == len(left) and j == len(right):
            return True
        if (
            i < len(left)
            and left[i] == "**"
            and (match(i + 1, j) or (j < len(right) and match(i, j + 1)))
        ):
            return True
        if (
            j < len(right)
            and right[j] == "**"
            and (match(i, j + 1) or (i < len(left) and match(i + 1, j)))
        ):
            return True
        if i == len(left) or j == len(right) or "**" in (left[i], right[j]):
            return False
        return _name_overlap(left[i], right[j]) and match(i + 1, j + 1)

    return match(0, 0)


def compile_glob(pattern: str) -> Glob:
    "."







    return Glob(pattern)


def _literal(segment: str) -> str | None:
    "."
    if segment == "**" or "*" in segment or "?" in segment:
        return None
    return segment.replace("[[]", "[")


class GlobSet:
    "."









    def __init__(self, globs: Iterable[Glob]) -> None:
        "."




        self.globs = list(globs)
        self._exact: set[str] = set()
        self._folders: set[str] = set()
        self._other: list[Glob] = []
        for glob in self.globs:
            parts = [_literal(s) for s in glob.segments]
            if all(p is not None for p in parts):
                self._exact.add("/".join(cast(list[str], parts)))
            elif (
                len(parts) > 1
                and glob.segments[-1] == "**"
                and all(p is not None for p in parts[:-1])
            ):
                self._folders.add("/".join(cast(list[str], parts[:-1])))
            else:
                self._other.append(glob)

    def __iter__(self) -> Iterator[Glob]:
        "."
        return iter(self.globs)

    def match(self, rel: str) -> bool:
        "."







        if rel in self._exact:
            return True
        if self._folders:
            end = rel.find("/")
            while end != -1:
                if rel[:end] in self._folders:
                    return True
                end = rel.find("/", end + 1)
        return any(glob.fullmatch(rel) for glob in self._other)


def is_test_file(rel: str, globs: Iterable[Glob]) -> bool:
    "."








    if isinstance(globs, GlobSet):
        return globs.match(rel)
    return any(glob.fullmatch(rel) for glob in globs)


def _after_test_prefix(line: str, start: int) -> bool:
    "."








    begin = start - len(_TEST_PREFIX)
    if begin < 0 or not line.startswith(_TEST_PREFIX, begin):
        return False
    return begin == 0 or not (line[begin - 1].isascii() and line[begin - 1].isalnum())


def find_ac_refs(line: str) -> list[str]:
    "."














    found: list[str] = []
    for chain in _WORD_CHAIN_RE.finditer(line):
        words = [(m.group(0), m.start()) for m in _WORD_RE.finditer(chain.group(0))]
        after = chain.end()
        if after < len(line) and line[after].isalnum() and line[after].isascii():


            words[-1] = ("", words[-1][1])
        first = 0
        before = chain.start() - 1
        if (
            before >= 0
            and line[before].isascii()
            and line[before].isalnum()
            and not _after_test_prefix(line, chain.start())
        ):
            first = 1
        while first < len(words):
            last = next(
                (k for k in range(len(words) - 1, first, -1) if _AC_WORD_RE.fullmatch(words[k][0])),
                None,
            )
            if last is None:
                break
            prefix = "-".join(word for word, _ in words[first:last])
            found.append(f"{prefix}-{words[last][0]}")
            first = last + 1
    return found


def _is_cancelled(ctx: CheckContext, spec: Spec) -> bool:
    "."











    if spec.id is None:
        return False
    try:
        data = ctx.state(spec)
    except SpeconeError:
        return False
    return bool(data["state"] == "cancelled")


def _from_state_reached(ctx: CheckContext, spec: Spec) -> bool:
    "."












    if ctx.from_state is None or spec.id is None:
        return True
    try:
        data = ctx.state(spec)
    except SpeconeError:
        return True
    current = data["state"]
    if current == "blocked":
        current = data.get("blocked_from")
    if current not in PIPELINE:
        return False
    return PIPELINE.index(current) >= PIPELINE.index(ctx.from_state)


def entry_glob(entry: str) -> str:
    "."







    return f"{entry}**" if entry.endswith("/") else entry


def _test_globs(specs: Iterable[Spec]) -> GlobSet:
    "."







    patterns = list(DEFAULT_TEST_GLOBS)
    for spec in specs:
        for entry in spec.list_field("tests"):
            pattern = entry_glob(entry)
            if pattern not in patterns:
                patterns.append(pattern)
    return GlobSet(compile_glob(pattern) for pattern in patterns)


def syntax_problem(rel: str, text: str) -> SyntaxProblem | None:
    "."










    try:
        ast.parse(text, filename=rel)
    except SyntaxError as err:
        return SyntaxProblem(rel, err.lineno, err.msg)
    except ValueError as err:
        return SyntaxProblem(rel, None, str(err))
    except (RecursionError, MemoryError) as err:
        return SyntaxProblem(rel, None, f"too complex to parse ({type(err).__name__})")
    return None


def _not_tests_globs(
    specs: Iterable[Spec], excluded: Sequence[str], tests: Sequence[str]
) -> list[NotTestsGlob]:
    "."









    found: list[NotTestsGlob] = []
    if not excluded:
        return found
    for spec in specs:
        for entry in spec.list_field("tests"):
            glob = compile_glob(entry_glob(entry))
            if any(glob.fullmatch(rel) for rel in excluded) and not any(
                glob.fullmatch(rel) for rel in tests
            ):
                found.append(NotTestsGlob(spec.id, spec.rel_path, entry))
    return found


def _not_tests_prefixes(project: Project, specs: Iterable[Spec]) -> list[tuple[str, ...]]:
    "."











    root = project.root.resolve()
    folders = [spec.path.parent.resolve() for spec in specs]
    specs_dir = project.specs_dir.resolve()
    if specs_dir != root:
        folders.append(specs_dir)
    prefixes: list[tuple[str, ...]] = []
    for folder in folders:
        rel = relative(folder, root)
        if rel != ".":
            prefixes.append(tuple(rel.split("/")))
    return prefixes


def scan_tests(
    project: Project,
    specs: Iterable[Spec],
    *,
    check_syntax: bool = False,
    files: Iterable[str] | None = None,
) -> Scan:
    "."


















    listed = (
        (relative(p, project.root) for p in walk_files(project.root)) if files is None else files
    )
    specs = list(specs)
    globs = _test_globs(specs)
    prefixes = set(_not_tests_prefixes(project, specs))
    lengths = sorted({len(p) for p in prefixes})
    found_files: list[str] = []
    mentions: list[Mention] = []
    skipped: list[SkippedFile] = []
    syntax: list[SyntaxProblem] = []
    excluded: list[str] = []
    for rel in listed:
        path = project.root / rel
        if not is_test_file(rel, globs):
            continue
        parts = tuple(rel.split("/"))
        if rel.lower().endswith(".md") or any(parts[:n] in prefixes for n in lengths):
            excluded.append(rel)
            continue
        try:
            data = read_bounded(path, MAX_TEST_FILE_BYTES)
            if len(data) > MAX_TEST_FILE_BYTES:
                skipped.append(SkippedFile(rel, "too_large"))
                continue
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            skipped.append(SkippedFile(rel, "not_utf8"))
            continue
        except OSError:
            skipped.append(SkippedFile(rel, "unreadable"))
            continue
        found_files.append(rel)
        found = len(mentions)
        if "AC" in text:
            covered: tuple[int, set[str]] | None = None
            for number, line in enumerate(text.splitlines(), start=1):
                stripped = line.strip()
                indent = len(line) - len(line.lstrip())
                if covered and stripped and indent <= covered[0]:
                    covered = None
                refs = find_ac_refs(line) if "AC" in line else []
                if covered and stripped.startswith(("#", "//")):
                    refs = [ref for ref in refs if ref not in covered[1]]
                elif refs and stripped.startswith(_TEST_START):
                    covered = (indent, set(refs))
                mentions.extend(Mention(ac_id, rel, number) for ac_id in refs)
        if check_syntax and rel.endswith(".py") and len(mentions) > found:
            problem = syntax_problem(rel, text)
            if problem is not None:
                syntax.append(problem)
    tests = found_files + [s.file for s in skipped]
    return Scan(found_files, mentions, skipped, syntax, _not_tests_globs(specs, excluded, tests))


def context_scan(ctx: CheckContext, check_syntax: bool) -> Scan:
    "."












    cached = ctx.cache.scans.get(check_syntax)
    if isinstance(cached, Scan):
        return cached
    files = ctx.cache.project_files(ctx.project.root)
    scan = scan_tests(ctx.project, ctx.specs, check_syntax=check_syntax, files=files)
    ctx.cache.scans[check_syntax] = scan
    return scan


def _defined_ids(specs: Iterable[Spec]) -> set[str]:
    "."







    return {ac.id for spec in specs for ac in spec.acs if ac.id is not None}


def _trace_check(ctx: CheckContext) -> list[Issue]:
    "."









    scan = context_scan(ctx, ctx.require_tests)
    defined = _defined_ids(ctx.specs)
    selected_roots = {spec.root_id for spec in ctx.selected if spec.root_id is not None}



    failed_roots = {root_id(failure.folder).upper() for failure in ctx.failures}
    check_unknown = bool(ctx.specs or ctx.failures)
    issues: list[Issue] = []
    for mention in scan.mentions:
        mention_root = mention.ac_id.rsplit("-AC", 1)[0]
        if not check_unknown or mention.ac_id in defined or mention_root in failed_roots:
            continue
        if ctx.selected_ids and mention_root not in selected_roots:
            continue
        issues.append(
            Issue(
                "error",
                "unknown_ac",
                None,
                mention.file,
                mention.line,
                f"{mention.ac_id} is not defined by any spec",
                "Fix the AC ID, or add the AC to its spec.",
            )
        )
    tested = {mention.ac_id for mention in scan.mentions}
    for spec in ctx.selected:
        if _is_cancelled(ctx, spec):

            continue
        required = ctx.require_tests and _from_state_reached(ctx, spec)
        severity: Severity = "error" if required else "warning"
        for ac in spec.acs:
            if ac.id is None or ac.id in tested:
                continue
            issues.append(
                Issue(
                    severity,
                    "untested_ac",
                    spec.id,
                    spec.rel_path,
                    ac.line,
                    f"{ac.id} has no test that mentions it",
                    f"Add a test whose name or comment contains {ac.id}.",
                )
            )
    issues.extend(
        Issue(
            "warning",
            "test_syntax_error",
            None,
            problem.file,
            problem.line,
            f"test file does not parse: {problem.message}",
            "Fix the syntax error; specone only parses the file, it never imports or runs it.",
        )
        for problem in scan.syntax
    )
    selected_files = {spec.rel_path for spec in ctx.selected}
    issues.extend(
        Issue(
            "error",
            "tests_glob_not_tests",
            glob.spec_id,
            glob.file,
            None,
            f"tests entry {glob.pattern} matches only Markdown files or files under the "
            "specs folder, which never count as tests",
            "Point the tests entry at real test files.",
        )
        for glob in scan.not_tests
        if glob.file in selected_files
    )
    if not ctx.selected_ids:
        issues.extend(
            Issue(
                "warning",
                "test_file_skipped",
                None,
                skipped.file,
                None,
                f"test file not scanned ({skipped.reason})",
                "Keep test files under 1 MB, saved as readable UTF-8.",
            )
            for skipped in scan.skipped
        )
    return issues


register_check(_trace_check)


def _report(specs: Sequence[Spec], scan: Scan, spec_ids: Collection[str]) -> dict[str, Any]:
    "."









    by_ac: dict[str, list[tuple[str, int]]] = {}
    for mention in scan.mentions:
        places = by_ac.setdefault(mention.ac_id, [])
        if (mention.file, mention.line) not in places:
            places.append((mention.file, mention.line))
    rows: list[dict[str, Any]] = []
    all_tested = 0
    all_total = 0
    for spec in specs:
        acs: list[dict[str, Any]] = []
        amends = amended_by(spec, spec_ids)
        for ac in spec.acs:
            if ac.id is None:
                continue
            tests = [{"file": file, "line": line} for file, line in sorted(by_ac.get(ac.id, []))]
            row = {"id": ac.id, "title": ac.title, "tests": tests}
            acs.append({**row, "amended_by": amends.get(ac.id, [])})
        tested = sum(1 for ac_row in acs if ac_row["tests"])
        all_tested += tested
        all_total += len(acs)
        rows.append(
            {
                "id": spec.label,
                "file": spec.rel_path,
                "tested": tested,
                "total": len(acs),
                "acs": acs,
            }
        )
    return {
        "specs": rows,
        "skipped": [{"file": s.file, "reason": s.reason} for s in scan.skipped],
        "counts": {"tested": all_tested, "total": all_total},
    }


def _text_report(data: dict[str, Any]) -> str:
    "."








    lines: list[str] = []
    for spec in data["specs"]:
        lines.append(f"{spec['id']}: {spec['tested']}/{spec['total']} tested ({spec['file']})")
        for ac in spec["acs"]:
            where = ", ".join(f"{t['file']}:{t['line']}" for t in ac["tests"]) or "no tests"
            amends = ac.get("amended_by")
            tail = f" (amended by {', '.join(amends)})" if amends else ""
            lines.append(f"  {ac['id']} {ac['title']}: {where}{tail}")
    for skipped in data["skipped"]:
        lines.append(f"warning: {skipped['file']}: not scanned ({skipped['reason']})")
    counts = data["counts"]
    lines.append(f"{counts['tested']}/{counts['total']} acceptance criteria tested")
    return "\n".join(lines)


def register(subparsers: Subparsers) -> None:
    "."




    parser = add_command(subparsers, "trace", "show which tests cover each acceptance criterion")
    parser.add_argument("ids", nargs="*", metavar="ID", help="spec IDs or folder names")
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    "."












    specs, failures = load_specs(project)
    selected, selected_failures, unknown = select(specs, failures, list(args.ids))
    if unknown:
        raise SpeconeError("unknown spec: " + ", ".join(unknown))
    scan = scan_tests(project, specs)
    unloaded = [SkippedFile(f.rel_path, f.reason) for f in selected_failures]
    ids = {spec.id for spec in specs if spec.id is not None}
    data = _report(selected, Scan(scan.files, scan.mentions, scan.skipped + unloaded), ids)
    return Result(SCHEMA, data, 0, _text_report(data))
