"""`specone map`: map changed files to the specs and ACs that cover them (spec: CLI-MAP).

Without `--fill` the command is read-only: path arguments are normalized by
text only and the given files are never opened. Globs are compiled with
trace's matcher, so `map` and `trace` never disagree on what a glob means.

`specone map --fill <id>` (CLI-MAP-AC05) adds the files the spec's own commits
changed (AC06) on its branch, or on the checked-out build branch (AC07), to its
`code` and `tests` front matter lists; only those two lines (or list blocks)
of `spec.md` change.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
from collections.abc import Sequence
from pathlib import Path, PurePath
from typing import Any

from specone import trace
from specone.branch import branch_start, commit_files, scope_re, spec_branches
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.frontmatter import _unquote
from specone.project import Project
from specone.secrets import git, git_text, is_secret, read_text_bounded
from specone.spec import Spec, load_specs
from specone.state import find_spec, load_state, write_text_atomic
from specone.tools import not_feature_file

SCHEMA = "specone.map/1"


def _relative_paths(args: Sequence[str], root: PurePath) -> list[str]:
    """Turns path arguments into root-relative POSIX paths.

    Each argument is joined to the current folder and normalized by text, so
    nothing is opened and symlinks are not followed. An absolute argument
    that reaches the root only through a symlinked prefix (or a different
    letter case) is therefore refused. Duplicates are dropped, keeping the
    first occurrence.

    Args:
        args: The path arguments, relative to the current folder or absolute.
        root: The resolved project root.

    Returns:
        The root-relative POSIX paths, in input order.

    Raises:
        SpeconeError: A path is not below the project root, or is the root
            itself (exit 1).
    """
    # The current folder is resolved like the root, so a relative argument
    # matches it even when the folder name differs only in form (a Windows
    # short name such as RUNNER~1, CLI-WINDOWS-AC03). Arguments are still
    # joined by text and never resolved.
    cwd = os.path.realpath(os.getcwd())
    found: list[str] = []
    seen: set[str] = set()
    for arg in args:
        full = PurePath(os.path.normpath(os.path.join(cwd, arg)))
        try:
            rel = full.relative_to(root).as_posix()
        except ValueError:
            raise SpeconeError(f"path outside the project root: {arg}") from None
        if rel == ".":
            raise SpeconeError(f"not a file inside the project root: {arg}")
        if rel not in seen:
            seen.add(rel)
            found.append(rel)
    return found


def _spec_globs(specs: Sequence[Spec]) -> list[tuple[Spec, list[trace.Glob]]]:
    """Compiles the `code` and `tests` entries of every spec with an ID.

    An entry ending in `/` is a folder entry and matches every file below it.

    Args:
        specs: The loaded specs.

    Returns:
        Each spec with an ID, paired with its compiled globs.
    """
    compiled: list[tuple[Spec, list[trace.Glob]]] = []
    for spec in specs:
        if spec.id is None:
            continue
        entries = spec.list_field("code") + spec.list_field("tests")
        globs = [trace.compile_glob(trace.entry_glob(e)) for e in entries]
        compiled.append((spec, globs))
    return compiled


def map_files(files: Sequence[str], specs: Sequence[Spec]) -> dict[str, Any]:
    """Maps files to the specs whose `code` or `tests` globs match them.

    Args:
        files: Root-relative POSIX paths.
        specs: The loaded specs.

    Returns:
        `{"files", "specs", "unmapped"}` as in `specone.map/1`: matched files in
        input order with their sorted spec IDs, the matched specs sorted by ID
        with their ACs in spec order, and the files no spec matches.
    """
    spec_globs = _spec_globs(specs)
    mapped: list[dict[str, Any]] = []
    unmapped: list[str] = []
    matched: dict[str, Spec] = {}
    for rel in files:
        hits = [spec for spec, globs in spec_globs if any(g.fullmatch(rel) for g in globs)]
        if not hits:
            unmapped.append(rel)
            continue
        for spec in hits:
            matched.setdefault(str(spec.id), spec)
        mapped.append({"file": rel, "specs": sorted({str(spec.id) for spec in hits})})
    spec_rows = [
        {
            "id": spec_id,
            "file": spec.rel_path,
            "acs": [{"id": ac.id, "title": ac.title} for ac in spec.acs if ac.id is not None],
        }
        for spec_id, spec in sorted(matched.items())
    ]
    return {"files": mapped, "specs": spec_rows, "unmapped": unmapped}


def register(subparsers: Subparsers) -> None:
    """Registers `specone map`.

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "map", "map changed files to their specs and ACs")
    parser.add_argument("files", nargs="*", metavar="FILE", help="changed files")
    parser.add_argument(
        "--fill",
        metavar="ID",
        default=None,
        help="add the files changed on the spec's branch to its code and tests",
    )
    parser.set_defaults(run=run)


# Control characters and the Unicode line breaks `str.splitlines` splits at
# would add lines to spec.md (CLI-MAP-AC05).
_UNSAFE_ENTRY = frozenset(",[]\"'#" + "".join(map(chr, range(32))) + "\x7f\x85\u2028\u2029")


def _commits(root: Path, start: str, tip: str, *flags: str) -> list[tuple[str, set[str]]]:
    """Lists the non-merge commits in `start..tip` with the files each changed.

    Args:
        root: The project root (git runs there; paths are relative to it).
        start: The start commit.
        tip: The branch tip.
        *flags: More `git log` flags (`--first-parent`).

    Returns:
        `(subject, files)` per commit, newest first.

    Raises:
        SpeconeError: When `git log` fails.
    """
    found = commit_files(root, "--no-merges", *flags, f"{start}..{tip}", "--")
    if found is None:
        raise SpeconeError(f"git log {start}..{tip} failed")
    return [(subject, set(files)) for _merge, subject, files in found]


def _own_files(root: Path, start: str, tip: str, spec_id: str) -> set[str]:
    """The files the spec's own commits changed since its start (CLI-MAP-AC06).

    Own commits are the non-merge commits whose subject has the scope
    `(<id>)`; when none has it, the non-merge commits on the first-parent line.
    """
    scope = scope_re(spec_id)
    scoped = [files for subject, files in _commits(root, start, tip) if scope.match(subject)]
    if not scoped:
        scoped = [files for _subject, files in _commits(root, start, tip, "--first-parent")]
    return set().union(*scoped)


def _branch_files(project: Project, spec_id: str, branch: str) -> list[str]:
    """Lists the files the spec's own commits changed on a branch (CLI-MAP-AC06).

    Args:
        project: The project.
        spec_id: The spec ID, whose recorded `branch_base` is the start
            while it is valid; else the merge base with main or master
            (BRANCH-BASE-AC02, AC03).
        branch: The branch to fill from: a spec branch or the checked-out one.

    Returns:
        Root-relative POSIX paths that differ between the start and the tip
        and that an own commit changed (or, when the branch is checked out,
        that have uncommitted changes); deletions left out; sorted.

    Raises:
        SpeconeError: Outside git, without the branch, or without a valid
            `branch_base` or a merge base with `main`/`master` (exit 1).
    """
    root = project.root
    if git(root, "rev-parse", "--is-inside-work-tree") is None:
        raise SpeconeError("specone map --fill needs a git repository")
    if git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}") is None:
        raise SpeconeError(f"no branch {branch}")
    start = branch_start(project, spec_id, f"refs/heads/{branch}")
    if start is None:
        raise SpeconeError(f"no merge base between {branch} and main or master")
    base = start[0]
    current = git_text(root, "branch", "--show-current") or ""
    checked_out = current == branch
    target = [] if checked_out else [branch]
    diff = git(
        root, "diff", "--name-only", "-z", "--relative", "--diff-filter=d", base, *target, "--"
    )
    if diff is None:
        raise SpeconeError(f"git diff against the merge base of {branch} failed")
    own = _own_files(root, base, "HEAD" if checked_out else f"refs/heads/{branch}", spec_id)
    if checked_out:  # uncommitted changes to tracked files count (AC05, AC06)
        dirty = git(root, "diff", "--name-only", "-z", "--relative", "HEAD", "--") or b""
        own |= {os.fsdecode(raw) for raw in dirty.split(b"\0") if raw}
    return sorted({os.fsdecode(raw) for raw in diff.split(b"\0") if raw} & own)


def _left_out(rel: str, spec: Spec) -> bool:
    """Tells whether a changed file is never added (CLI-MAP-AC05)."""
    folder = spec.rel_path.rsplit("/", 1)[0] + "/"
    specs = spec.rel_path.rsplit("/", 2)[0]  # `<specs_dir>/<folder>/spec.md`
    return (
        not_feature_file(rel, specs)
        or rel.startswith(folder)
        or is_secret(rel)
        or rel != rel.strip()
    )


def _safe_entry(rel: str) -> str | None:
    """The front matter entry for a changed file (CLI-MAP-AC05).

    A path with a character a front matter list cannot hold (a Next.js
    `[slug].js` route, say) becomes its nearest safe parent folder `dir/`, a
    folder entry that covers it; None when no parent folder is safe.
    """
    if _UNSAFE_ENTRY.isdisjoint(rel):
        return rel
    parts = rel.split("/")[:-1]
    while parts and not _UNSAFE_ENTRY.isdisjoint("/".join(parts)):
        parts.pop()
    return "/".join(parts) + "/" if parts else None


_ONE_VALUE = re.compile(r"(\"[^\"]*\"|'[^']*'|.*?)(\s+#.*)?")  # one value, then a comment


def _without_comment(entry: str) -> str:
    """A front matter value without its trailing `# comment` and outer quotes (AC03)."""
    match = _ONE_VALUE.fullmatch(entry)
    return _unquote(match[1] if match else entry)


def add_entries(text: str, key: str, paths: Sequence[str]) -> str:
    """Appends paths to one front matter list, changing no other byte.

    Args:
        text: The whole `spec.md`.
        key: `code` or `tests`.
        paths: The entries to append.

    Returns:
        The new text: an inline list `key: [a]` gets `, b`; one value
        `key: a` becomes `key: [a, b]` (a comment stays after it); a block list gets
        one `- b` line per path after its last item; a missing key gets a
        `key: [b]` line before the closing `---`.
    """
    if not paths:
        return text
    lines = text.splitlines(keepends=True)
    eol = "\r\n" if lines[0].endswith("\r\n") else "\n"  # CLI-HARDENING-AC04: keep CRLF
    end = next(i for i in range(1, len(lines)) if lines[i].rstrip() == "---")
    for index in range(1, end):
        line = lines[index]
        name, colon, rest = line.partition(":")
        if not colon or name.strip() != key or line[:1].isspace():
            continue
        body = rest.strip()
        newline = line[len(line.rstrip("\r\n")) :]
        if body.startswith("[") and body.endswith("]"):
            inner = body[1:-1].strip()
            items = ([inner] if inner else []) + list(paths)
            lines[index] = f"{name}: [{', '.join(items)}]{newline or eol}"
            return "".join(lines)
        one = _ONE_VALUE.fullmatch(body)
        if one and one[1] and one[1][0] not in "[#":  # FIX-BATCH-FOUR-AC03: `key: a`
            items = [one[1], *paths]
            lines[index] = f"{name}: [{', '.join(items)}]{one[2] or ''}{newline or eol}"
            return "".join(lines)
        last = index
        indent = "  "
        for follow in range(index + 1, end):
            stripped = lines[follow].strip()
            if stripped == "-" or stripped.startswith("- "):
                last = follow
                indent = lines[follow][: len(lines[follow]) - len(lines[follow].lstrip())]
            elif stripped and not stripped.startswith("#"):
                break
        added = [f"{indent}- {path}{eol}" for path in paths]
        lines[last + 1 : last + 1] = added
        return "".join(lines)
    lines.insert(end, f"{key}: [{', '.join(paths)}]{eol}")
    return "".join(lines)


def _not_usable(project: Project, branch: str) -> tuple[str, str, bool] | None:
    """Tells why a spec branch is not used by `--fill` (MAP-FILL-BRANCH-AC01, AC02).

    The base is the first of `main`, `master` that exists and shares history
    with the branch (as `branch_start` picks it). The branch is used when it
    holds the local base tip or the `origin/<base>` tip.

    Args:
        project: The project.
        branch: The local spec branch name.

    Returns:
        None when the branch is used, or when neither `main` nor `master`
        exists (no base tip to check; `branch_base` decides then); else
        `(base, reason, old)`, where `old` is true when the branch shares
        history with the base but lacks its tip (METRICS-SINCE-AC04).
    """
    root = project.root
    ref = f"refs/heads/{branch}"
    bases = [
        n
        for n in ("main", "master")
        if git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{n}") is not None
    ]
    if not bases:
        return None
    base = next(
        (n for n in bases if git(root, "merge-base", ref, f"refs/heads/{n}") is not None), None
    )
    if base is None:
        return bases[0], f"{branch} has no merge base with {bases[0]}", False
    tips = [f"refs/heads/{base}", f"refs/remotes/origin/{base}"]
    if any(
        git(root, "rev-parse", "--verify", "--quiet", tip) is not None
        and git(root, "merge-base", "--is-ancestor", tip, ref) is not None
        for tip in tips
    ):
        return None
    return base, f"{branch} is not based on the current {base}", True


def _has_own_commit(project: Project, spec_id: str, branch: str) -> bool:
    """Whether a branch has a non-merge commit scoped `(<id>)` since its start (CLI-MAP-AC07)."""
    start = branch_start(project, spec_id, f"refs/heads/{branch}")
    if start is None:
        return False
    scope = scope_re(spec_id)
    commits = _commits(project.root, start[0], f"refs/heads/{branch}")
    return any(scope.match(subject) for subject, _files in commits)


def _usable_branch(project: Project, spec_id: str) -> str:
    """Picks the branch to fill from (MAP-FILL-BRANCH-AC04, CLI-MAP-AC07).

    The checked-out branch, when it is not a spec branch, `main` or
    `master`, and it has a commit scoped `(<id>)` or no spec branch exists;
    else the first spec branch that holds the base tip.

    Args:
        project: The project.
        spec_id: The spec ID.

    Returns:
        The branch name; `feat/<id>` when none exists and the checked-out
        branch is not used (on `main`, `master`, a detached HEAD, outside
        git: `_branch_files` then says "no branch" or "needs a git repository").

    Raises:
        SpeconeError: When every existing spec branch is old or unrelated to
            the base (exit 1); the message names each one. When one of them
            is old, a `fill_refused` entry is added first (METRICS-SINCE-AC04).
    """
    root = project.root
    names = spec_branches(spec_id)  # feat/, fix/ or the older specone/ (CLI-WORKFLOW-AC09)
    existing = [
        n
        for n in names
        if git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{n}") is not None
    ]
    current = git_text(root, "branch", "--show-current") or ""
    build = current and current not in names and current not in ("main", "master")
    if build and (not existing or _has_own_commit(project, spec_id, current)):  # CLI-MAP-AC07
        return current
    refused: list[tuple[str, str]] = []
    old = False
    for name in existing:
        why = _not_usable(project, name)
        if why is None:
            return name
        refused.append(why[:2])
        old = old or why[2]
    if not refused:
        return names[0]
    base = refused[0][0]
    reasons = "; ".join(reason for _base, reason in refused)
    message = (
        f"{spec_id}: no spec branch to fill from: {reasons}. Fix: run `git rebase {base}` "
        f"on the branch, then `specone map --fill {spec_id}`, or delete the branch"
    )
    if old:
        _record_refusal(project, spec_id, message)
    raise SpeconeError(message)


def _record_refusal(project: Project, spec_id: str, message: str) -> None:
    """Adds a `fill_refused` entry to the spec's metrics file (METRICS-SINCE-AC04).

    The entry is written under the metrics lock without waiting for it; when
    it cannot be written (unreadable file, busy lock, size limit), nothing is
    written and the refusal stays the same.

    Args:
        project: The project.
        spec_id: The spec ID.
        message: The refusal message.
    """
    from specone.metrics import FILL_REFUSED, add_entry  # lazy: only on a refusal

    with contextlib.suppress(SpeconeError, OSError):
        add_entry(project, spec_id, FILL_REFUSED, message, None, wait=False)


def _front_matter_problem(spec: Spec) -> str | None:
    """Tells why `fill` cannot edit the spec's front matter (INPUT-ROBUST-AC04).

    Args:
        spec: The spec.

    Returns:
        The parse error, or for a `code` or `tests` value that opens a list
        with `[` and never closes it, that problem; None when it parses.
    """
    if spec.frontmatter_error is not None:
        return str(spec.frontmatter_error)
    front = spec.frontmatter
    for key in ("code", "tests"):
        value = front.values.get(key) if front else None
        if front and isinstance(value, str) and value.startswith("[") and not value.endswith("]"):
            return f"line {front.lines[key]}: `{key}:` opens a list with [ and has no closing ]"
    return None


def fill(project: Project, spec_arg: str) -> dict[str, Any]:
    """Adds the branch's unmatched changed files to a spec (CLI-MAP-AC05).

    Args:
        project: The project.
        spec_arg: The spec ID or folder name.

    Returns:
        `{"id", "branch", "added", "code", "tests", "tests_left_out"}`. An
        approved spec's `tests` is never changed (the approval covers it,
        FILL-KEEPS-APPROVAL-AC01): its new test files go to `tests_left_out`.

    Raises:
        SpeconeError: Outside git, without the branch or merge base, when no
            spec branch holds the current base tip (MAP-FILL-BRANCH-AC01), or
            when `spec.md` cannot be read or its front matter does not parse
            (exit 1); nothing is written then.
    """
    spec = find_spec(project, spec_arg)
    spec_id = str(spec.id)
    problem = _front_matter_problem(spec)
    if problem is not None:  # INPUT-ROBUST-AC04: never rewrite what does not parse
        raise SpeconeError(
            f"{spec.rel_path}: front matter does not parse ({problem}); "
            f"fix it, then run specone map --fill {spec_arg}"
        )
    branch = _usable_branch(project, spec_id)
    changed = _branch_files(project, spec_id, branch)
    specs, _failures = load_specs(project)
    test_globs = trace._test_globs(specs)
    own = [
        trace.compile_glob(trace.entry_glob(_without_comment(e)))
        for e in spec.list_field("code") + spec.list_field("tests")
    ]
    code: list[str] = []
    tests: list[str] = []
    for rel in changed:
        if _left_out(rel, spec) or any(g.fullmatch(rel) for g in own):
            continue
        entry = _safe_entry(rel)
        if entry is None or entry in code or entry in tests:
            continue
        (tests if trace.is_test_file(rel, test_globs) else code).append(entry)
    left_out: list[str] = []
    if load_state(project, spec_id).get("approval"):
        left_out, tests = tests, []
    if code or tests:
        path = project.root / spec.rel_path
        try:  # CLI-HARDENING-AC04: no symlink, non-regular or oversize file
            # INPUT-ROBUST-AC01: a leading BOM is dropped, nothing else changes.
            text = read_text_bounded(path).removeprefix("\ufeff")
        except (OSError, UnicodeDecodeError) as err:
            raise SpeconeError(f"{spec.rel_path}: cannot read it: {err}") from err
        new = add_entries(add_entries(text, "code", code), "tests", tests)
        if new != text:
            write_text_atomic(path, new)
    return {
        "id": spec_id,
        "branch": branch,
        "added": sorted(code + tests),
        "code": code,
        "tests": tests,
        "tests_left_out": left_out,
    }


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone map`.

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.map/1` result (exit 0); with `--fill`, `fill` holds the
        added paths and the map covers them.

    Raises:
        SpeconeError: A path is outside the project root, or `--fill` cannot
            find the branch diff (exit 1).
        UsageError: Neither files nor `--fill`, or both (exit 2).
    """
    if args.fill is not None:
        if args.files:
            raise UsageError("specone map: give files or --fill <id>, not both")
        filled = fill(project, args.fill)
        specs, _failures = load_specs(project)
        data = {**map_files(filled["added"], specs), "fill": filled}
        added = ", ".join(filled["added"]) or "nothing"
        return Result(SCHEMA, data, 0, f"{filled['id']}: added {added}")
    if not args.files:
        raise UsageError("specone map: give at least one file, or --fill <id>")
    files = _relative_paths(args.files, project.root)
    specs, _failures = load_specs(project)
    data = map_files(files, specs)
    lines = [f"{entry['file']}  {', '.join(entry['specs'])}" for entry in data["files"]]
    lines += [f"{rel}  (unmapped)" for rel in data["unmapped"]]
    return Result(SCHEMA, data, 0, "\n".join(lines))
