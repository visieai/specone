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

# A run of uppercase words joined by `-` or `_`. Each word is maximal, so the
# regex never backtracks and one pass over a line is linear.
_WORD_CHAIN_RE = re.compile(r"[A-Z][A-Z0-9]*(?:[-_][A-Z][A-Z0-9]*)*")
_WORD_RE = re.compile(r"[A-Z][A-Z0-9]*")
_AC_WORD_RE = re.compile(r"AC(\d{2,3})")
# GO-STACK-AC03: a leading `Test` is a word boundary (`TestTICKET_TAGS_AC01`).
_TEST_PREFIX = "Test"
_TEST_START = ("def ", "async def ", "it(", "test(", "it.", "test.")

SkipReason = Literal["too_large", "not_utf8", "unreadable"]


@dataclass(frozen=True)
class Mention:
    """One AC ID mentioned in a test file.

    Attributes:
        ac_id: The AC ID in hyphen form.
        file: The POSIX path of the test file, relative to the project root.
        line: The 1-based line.
    """

    ac_id: str
    file: str
    line: int


@dataclass(frozen=True)
class SkippedFile:
    """A test file that was found but not scanned.

    Attributes:
        file: The POSIX path relative to the project root.
        reason: `too_large`, `not_utf8` or `unreadable`.
    """

    file: str
    reason: SkipReason


@dataclass(frozen=True)
class SyntaxProblem:
    """A cited Python test file that does not parse (CLI-TRACE-AC05).

    Attributes:
        file: The root-relative path.
        line: The line of the error, or None.
        message: The parser's message.
    """

    file: str
    line: int | None
    message: str


@dataclass(frozen=True)
class NotTestsGlob:
    """A spec `tests` entry that matched only files that never count as tests (CLI-TRACE-AC01).

    Attributes:
        spec_id: The ID of the spec that lists the entry.
        file: The spec file, relative to the project root.
        pattern: The entry as written.
    """

    spec_id: str | None
    file: str
    pattern: str


@dataclass(frozen=True)
class Scan:
    """The result of scanning the project's test files.

    Attributes:
        files: The scanned test files (relative POSIX paths), in walk order.
        mentions: Every AC mention found, in file and line order.
        syntax: Cited Python test files that do not parse (only when asked).
        skipped: The test files that could not be scanned.
        not_tests: Spec `tests` entries that matched only Markdown files or
            files under `specs_dir`.
    """

    files: list[str]
    mentions: list[Mention]
    skipped: list[SkippedFile]
    syntax: list[SyntaxProblem] = field(default_factory=list)
    not_tests: list[NotTestsGlob] = field(default_factory=list)


class Glob:
    """A compiled path glob, matched one path segment at a time.

    `**` as a whole segment matches zero or more folders (one or more when it
    is the last segment), `*` matches within one name and `?` matches one
    character of a name; `[` is a literal. Matching works segment by segment
    with memoization, so its cost grows with pattern length times path
    length, never exponentially.

    Attributes:
        pattern: The glob as written.
    """

    def __init__(self, pattern: str) -> None:
        """Compiles a glob.

        Args:
            pattern: A POSIX path glob relative to the project root.
        """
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
        # One compiled matcher per name segment (fnmatch's own non-backtracking
        # translation), so a match builds nothing per call (speed, Q1).
        self._matchers = tuple(
            None if part == "**" else re.compile(fnmatch.translate(part)).match
            for part in self._segments
        )

    @property
    def segments(self) -> tuple[str, ...]:
        """The compiled segments (`**` stands for any number of folders)."""
        return self._segments

    def fullmatch(self, rel: str) -> bool:
        """Tells whether the glob matches a whole path.

        Args:
            rel: The POSIX path relative to the project root.

        Returns:
            True when the glob matches.
        """
        path = rel.split("/")
        last = self._matchers[-1] if self._matchers else None
        if last is not None and last(path[-1]) is None:
            return False  # the file name decides most misses at once
        return _match_compiled(self._matchers, path)


def _match_compiled(matchers: tuple[Any, ...], path: Sequence[str]) -> bool:
    """Matches compiled glob segments against path segments, bottom up.

    A `None` matcher is `**`. It uses a table of `len(matchers) * len(path)`
    cells and no recursion.

    Args:
        matchers: One compiled `match` per segment, None for `**`.
        path: Path segments.

    Returns:
        True when the whole path matches.
    """
    count = len(path)
    after = [False] * count + [True]  # pattern[i + 1:] matches path[j:]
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
    """Tells whether some file name could match two glob segments.

    Two segments that both hold `*` or `?` are taken to overlap.

    Args:
        a: A compiled segment (`[` is escaped as `[[]`).
        b: Another compiled segment.

    Returns:
        True when a name could match both.
    """
    a_wild, b_wild = any(c in a for c in "*?"), any(c in b for c in "*?")
    if a_wild and b_wild:
        return True
    if not a_wild and not b_wild:
        return a == b
    literal, pattern = (b, a) if a_wild else (a, b)
    return fnmatch.fnmatchcase(literal.replace("[[]", "["), pattern)


def globs_overlap(a: Glob, b: Glob) -> bool:
    """Tells whether some path could match both globs (D0036).

    Walks both globs segment by segment with the rules of `Glob`: a `**`
    segment spans zero or more folders, one or more when it is last.

    Args:
        a: A compiled glob.
        b: Another compiled glob.

    Returns:
        True when the globs overlap; symmetric.
    """

    def spread(segments: tuple[str, ...]) -> tuple[str, ...]:
        # A last `**` matches one or more segments: `*` then zero or more.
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
    """Compiles a path glob.

    Args:
        pattern: A POSIX path glob relative to the project root.

    Returns:
        The compiled glob; use `fullmatch`.
    """
    return Glob(pattern)


def _literal(segment: str) -> str | None:
    """Returns a glob segment's text when it has no wildcard, else None."""
    if segment == "**" or "*" in segment or "?" in segment:
        return None
    return segment.replace("[[]", "[")


class GlobSet:
    """Many globs matched at once (speed, QA-MASS Constraints Q1).

    A glob without wildcards is a set lookup, and a folder entry
    (`a/b/**`) is a lookup of the path's folders; only the other globs are
    matched one by one. The answer is the same as `any(g.fullmatch(rel))`.

    Attributes:
        globs: Every glob, in the order given.
    """

    def __init__(self, globs: Iterable[Glob]) -> None:
        """Sorts the globs into exact paths, folder prefixes and the rest.

        Args:
            globs: Compiled globs.
        """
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
        """Iterates over every glob, in the order given."""
        return iter(self.globs)

    def match(self, rel: str) -> bool:
        """Tells whether one of the globs matches the whole path.

        Args:
            rel: The POSIX path relative to the project root.

        Returns:
            True when one glob matches.
        """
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
    """Tells whether a path matches any test glob.

    Args:
        rel: The POSIX path relative to the project root.
        globs: Compiled globs from `compile_glob`, or a `GlobSet`.

    Returns:
        True when one glob matches the whole path.
    """
    if isinstance(globs, GlobSet):
        return globs.match(rel)
    return any(glob.fullmatch(rel) for glob in globs)


def _after_test_prefix(line: str, start: int) -> bool:
    """Tells whether a word-starting `Test` ends right before `start` (GO-STACK-AC03).

    Args:
        line: One line of text.
        start: Where an uppercase chain starts.

    Returns:
        True for `TestFOO_AC01` at the start of a word, False for `MyTestFOO`.
    """
    begin = start - len(_TEST_PREFIX)
    if begin < 0 or not line.startswith(_TEST_PREFIX, begin):
        return False
    return begin == 0 or not (line[begin - 1].isascii() and line[begin - 1].isalnum())


def find_ac_refs(line: str) -> list[str]:
    """Finds the AC IDs mentioned in one line.

    Matches are leftmost-longest without overlap; a letter or digit next to
    the ID is not a boundary, `_` and `-` are, and so is a leading `Test`
    that starts a word (GO-STACK-AC03). Underscores become hyphens.
    Matching is purely by pattern: `CLI_CORE_AC03` is `CLI-CORE-AC03` even
    when only a spec `CORE` exists (CLI-TRACE-AC02). The work is linear in
    the length of the line.

    Args:
        line: One line of text.

    Returns:
        The AC IDs in hyphen form, in order of appearance.
    """
    found: list[str] = []
    for chain in _WORD_CHAIN_RE.finditer(line):
        words = [(m.group(0), m.start()) for m in _WORD_RE.finditer(chain.group(0))]
        after = chain.end()
        if after < len(line) and line[after].isalnum() and line[after].isascii():
            # A lowercase letter right after the chain: its last word is not
            # followed by a boundary, so it cannot end an ID.
            words[-1] = ("", words[-1][1])
        first = 0
        before = chain.start() - 1
        if (
            before >= 0
            and line[before].isascii()
            and line[before].isalnum()
            and not _after_test_prefix(line, chain.start())
        ):
            first = 1  # The chain starts inside a word: not a boundary.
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
    """Tells whether a spec's state is `cancelled` (CLI-TRACE-AC06).

    A spec whose state file cannot be read is not cancelled (the safe side
    for CI).

    Args:
        ctx: The validate check context.
        spec: The spec.

    Returns:
        True when the spec's state is `cancelled`.
    """
    if spec.id is None:
        return False
    try:
        data = ctx.state(spec)
    except SpeconeError:
        return False
    return bool(data["state"] == "cancelled")


def _from_state_reached(ctx: CheckContext, spec: Spec) -> bool:
    """Tells whether a spec is at or after `--from-state` (CLI-TRACE-AC03).

    A `blocked` spec counts with the state it was blocked from. A spec whose
    state file cannot be read counts as reached (the safe side for CI).

    Args:
        ctx: The validate check context.
        spec: The spec.

    Returns:
        True without `--from-state`, or when the spec's state is that state
        or a later one.
    """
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
    """Reads a spec `code`/`tests` entry as a glob (CLI-TRACE Constraints, CLI-MAP).

    Args:
        entry: The entry from the front matter.

    Returns:
        `dir/**` for a folder entry `dir/`, else the entry unchanged.
    """
    return f"{entry}**" if entry.endswith("/") else entry


def _test_globs(specs: Iterable[Spec]) -> GlobSet:
    """Builds the test globs: the defaults plus every spec's `tests` field.

    Args:
        specs: The loaded specs.

    Returns:
        The compiled globs, as a `GlobSet`.
    """
    patterns = list(DEFAULT_TEST_GLOBS)
    for spec in specs:
        for entry in spec.list_field("tests"):
            pattern = entry_glob(entry)
            if pattern not in patterns:
                patterns.append(pattern)
    return GlobSet(compile_glob(pattern) for pattern in patterns)


def syntax_problem(rel: str, text: str) -> SyntaxProblem | None:
    """Parses a Python file's text with `ast.parse` only (CLI-TRACE-AC05).

    The file is never imported, compiled to bytecode or run.

    Args:
        rel: The root-relative path.
        text: The file text.

    Returns:
        The problem, or None when the text parses.
    """
    try:
        ast.parse(text, filename=rel)
    except SyntaxError as err:
        return SyntaxProblem(rel, err.lineno, err.msg)
    except ValueError as err:  # for example a null byte
        return SyntaxProblem(rel, None, str(err))
    except (RecursionError, MemoryError) as err:  # deep nesting, "Parser stack overflowed"
        return SyntaxProblem(rel, None, f"too complex to parse ({type(err).__name__})")
    return None


def _not_tests_globs(
    specs: Iterable[Spec], excluded: Sequence[str], tests: Sequence[str]
) -> list[NotTestsGlob]:
    """Finds spec `tests` entries that match only excluded files (CLI-TRACE-AC01).

    Args:
        specs: The loaded specs.
        excluded: Paths that matched a test glob but never count as tests.
        tests: Paths that matched a test glob and count as tests.

    Returns:
        One record per spec entry that matches some excluded path and no test.
    """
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
    """Lists the folders whose files never count as tests (CLI-TRACE-AC01).

    These are each spec's own folder and `specs_dir` unless it is the project
    root. Paths are resolved first, so a symlinked `specs_dir` still matches.

    Args:
        project: The project.
        specs: The loaded specs.

    Returns:
        The folders as root-relative path segments.
    """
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
    """Finds the project's test files and records their AC mentions.

    Uses `walk_files`, so ignored folders, secret files, symlinks and special
    files are never opened. At most `MAX_TEST_FILE_BYTES + 1` bytes are read
    from a file; files are decoded as strict UTF-8. Markdown files (`.md` in any case),
    files in a spec's own folder and files under `specs_dir` (when it is not
    the project root) never count as tests (CLI-TRACE-AC01).

    Args:
        project: The project.
        specs: The loaded specs, whose `tests` globs are added to the defaults.
        check_syntax: Whether to parse each `.py` test file that mentions an
            AC ID (`--require-tests`, CLI-TRACE-AC05).
        files: The project's files, root-relative POSIX, as `walk_files`
            lists them; None to walk the project here.

    Returns:
        The scan result.
    """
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
        if "AC" in text:  # Every AC ID holds an uppercase `AC` word.
            covered: tuple[int, set[str]] | None = None  # FRICTION-FIXES-AC01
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
    """Scans the test tree once per validate call (FAST-STATUS-AC01).

    The scan is kept in `ctx.cache.scans` under its `check_syntax` flag, so
    later checks in the same call reuse it instead of reading the files again.

    Args:
        ctx: The validate check context.
        check_syntax: Whether to parse `.py` test files that mention an AC ID,
            as `scan_tests` does.

    Returns:
        The scan result.
    """
    cached = ctx.cache.scans.get(check_syntax)
    if isinstance(cached, Scan):
        return cached
    files = ctx.cache.project_files(ctx.project.root)  # the repository is listed once
    scan = scan_tests(ctx.project, ctx.specs, check_syntax=check_syntax, files=files)
    ctx.cache.scans[check_syntax] = scan
    return scan


def _defined_ids(specs: Iterable[Spec]) -> set[str]:
    """Collects the AC IDs that specs define.

    Args:
        specs: The specs.

    Returns:
        The AC IDs.
    """
    return {ac.id for spec in specs for ac in spec.acs if ac.id is not None}


def _trace_check(ctx: CheckContext) -> list[Issue]:
    """Reports unknown and untested ACs and skipped test files (CLI-TRACE-AC03).

    Also reports spec `tests` entries that match no real test (CLI-TRACE-AC01).

    Args:
        ctx: The validate check context.

    Returns:
        The issues found.
    """
    scan = context_scan(ctx, ctx.require_tests)
    defined = _defined_ids(ctx.specs)
    selected_roots = {spec.root_id for spec in ctx.selected if spec.root_id is not None}
    # ACs of a spec that failed to load are unknown only because of the
    # `read_error` already reported for it; with no specs at all, `no_specs`
    # is the only report (CLI-VALIDATE).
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
            # CLI-TRACE-AC06: a cancelled spec needs no tests; its ACs stay defined.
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
    """Builds the `specone.trace/1` data fields.

    Args:
        specs: The selected specs.
        scan: The scan result.
        spec_ids: The project's spec IDs, for `amended_by` (AMENDED-BY-AC03).

    Returns:
        The `specs`, `skipped` and `counts` fields.
    """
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
    """Formats the trace report for people.

    Args:
        data: The `specone.trace/1` data fields.

    Returns:
        One block per spec with one line per AC, skipped-file warnings and a
        summary line.
    """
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
    """Registers `specone trace [ids...]`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "trace", "show which tests cover each acceptance criterion")
    parser.add_argument("ids", nargs="*", metavar="ID", help="spec IDs or folder names")
    parser.set_defaults(run=run)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone trace`.

    Args:
        args: Parsed arguments (`ids`).
        project: The project.

    Returns:
        The `specone.trace/1` result, always exit 0. Selected spec files that
        could not be loaded are listed in `skipped` with their reason.

    Raises:
        SpeconeError: When an ID argument selects no spec (exit 1).
    """
    specs, failures = load_specs(project)
    selected, selected_failures, unknown = select(specs, failures, list(args.ids))
    if unknown:
        raise SpeconeError("unknown spec: " + ", ".join(unknown))
    scan = scan_tests(project, specs)
    unloaded = [SkippedFile(f.rel_path, f.reason) for f in selected_failures]
    ids = {spec.id for spec in specs if spec.id is not None}
    data = _report(selected, Scan(scan.files, scan.mentions, scan.skipped + unloaded), ids)
    return Result(SCHEMA, data, 0, _text_report(data))
