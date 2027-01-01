"""Workflow commands `new`, `lane`, `testrun` and their guards (spec: CLI-WORKFLOW).

Adds `specone new` (AC01), `specone lane` (AC02) and `specone testrun` (AC04), and
registers three state guards: the plan guard and the done guard (AC03) and the
red-before-green guard (AC05). Also holds small helpers later modules reuse:
`load_design`, `config_int`, `git` and `acs_to_approve` (`app_for` and `spec_test`
live in project.py).
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import hashlib
import json
import os
import posixpath
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import IO, Any, cast

from specone import secrets
from specone.adopt import _check_app, configured_apps
from specone.approve import ac_hash, ac_hashes, hash_version, test_field_hashes
from specone.branch import branch_start, scope_re, spec_branches
from specone.checkout import Checkout, clean_checkout
from specone.command import Result, SpeconeError, Subparsers, UsageError, add_command
from specone.project import Project, app_for, spec_test, spec_test_in_check
from specone.secrets import read_text_bounded
from specone.shared_proof import (
    all_runs,
    amend_move_refusal,
    amend_path_source,
    amend_proof,
    failed_by,
    is_failed,
    reused_record,
    source_run,
    spoiled,
)
from specone.spec import (
    MAX_SPEC_BYTES,
    SPEC_ID_MAX_LEN,
    SPEC_ID_MIN_LEN,
    SPEC_ID_RE,
    Spec,
    load_specs,
    parse_spec,
    relative,
    root_id,
)
from specone.state import (
    Move,
    Refusal,
    StateData,
    apply_move,
    cli_launcher,
    create_state,
    find_spec,
    load_state,
    locked,
    now_iso,
    parse_time,
    register_guard,
    state_path,
    update_state,
)
from specone.tools import not_feature_file, not_proof_file
from specone.trace import find_ac_refs, scan_tests
from specone.validate import validate

SPEC_TEMPLATE = """---
id: {{ID}}
title: {{TITLE}}
status: draft
owner: {{OWNER}}
app: {{APP}}
code: []
tests: []
depends_on: []
last_reviewed: {{DATE}}
---

# {{TITLE}}

## Purpose

<!-- Who needs this, what changes for them, and why it matters. One paragraph
     that a developer new to the project understands. Plain words, short
     sentences. -->

## Users and scenarios

<!-- Who uses it and the main situations, in plain language. -->

-

## Requirements

<!-- One per line: "When <trigger>, the system shall <response>." -->

- When ..., the system shall ...

## Acceptance criteria

<!-- One "###" heading per AC: "### {{ID}}-AC01: <short title>", then
     Given, When and Then lines. AC IDs are never reused or renumbered once approved.
     Every AC must be testable and is covered by at least one test that
     mentions its ID. -->

### {{ID}}-AC01: <short title>

- **Given** ...
- **When** ...
- **Then** ...

## Constraints and non-goals

<!-- Limits the solution must respect, and what this spec deliberately does not cover. -->

-

## Glossary

<!-- Optional. Domain terms a new developer would not know, one line each. -->

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- {{DATE}}: Created.
"""

QUICK_DEFAULTS = {"max_acs": 2, "max_apps": 1, "max_files": 3}
DEFAULT_TIMEOUT_S = 900
OUTPUT_TAIL_CHARS = 4000
OUTPUT_BUFFER_BYTES = 64 * 1024  # enough bytes for the 4,000-character tail
OUTPUT_GRACE_S = 5  # wait for the output pipe after the command ends
WAIT_STEP_S = 0.5  # how often the run's timeout is checked (CLI-WORKFLOW-AC10)
KILL_SWEEPS = 3  # rounds of finding and killing a timed-out run's processes (AC10)
KILL_BUDGET_S = 4  # all sweeps share it; with OUTPUT_GRACE_S the grace stays under 10 s
PHASES = ("red", "green", "verify")
QUICK_STATES = ("draft", "spec_review", "approved", "planned")
LANE_SWITCH_NOTE = "lane switch"  # the history note of `specone lane <ID> full`
TASK_RE = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(?:(\d+(?:\.\d+)*)\s+)?(.*\S)\s*$")
_HEADING_RE = re.compile(r"^##(?!#)\s+(.*?)\s*$")
_SEPARATOR_RE = re.compile(r"^[\s|:-]+$")


@dataclass(frozen=True)
class Task:
    """One checkbox line under `## Tasks` in `design.md`.

    Attributes:
        id: The task number such as `1.2`, or None.
        text: The task text after the number.
        done: Whether the box is checked.
        line: The 1-based line in `design.md`.
        covers: The AC IDs the line mentions.
    """

    id: str | None
    text: str
    done: bool
    line: int
    covers: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Returns the task as a JSON object.

        Returns:
            The fields as a dict.
        """
        return {
            "id": self.id,
            "text": self.text,
            "done": self.done,
            "line": self.line,
            "covers": list(self.covers),
        }


@dataclass(frozen=True)
class Design:
    """The parts of a `design.md` specone reads.

    Attributes:
        path: The absolute path.
        rel_path: The POSIX path relative to the project root.
        tasks: The checkbox lines under `## Tasks`.
        tasks_text: The lines of `## Tasks`, up to the next `## ` heading.
        files: The `## Files to change` rows: (path, AC IDs).
        text: The whole file as read, so callers need not open it again
            (FAST-STATUS-AC01).
    """

    path: Path
    rel_path: str
    tasks: list[Task]
    tasks_text: str
    files: list[tuple[str, list[str]]]
    text: str = field(repr=False, compare=False)

    @property
    def done(self) -> int:
        """The number of checked tasks."""
        return sum(1 for task in self.tasks if task.done)

    @property
    def total(self) -> int:
        """The number of tasks."""
        return len(self.tasks)

    def next_task(self) -> Task | None:
        """Returns the first task that is not done.

        Returns:
            The task, or None when every task is done.
        """
        return next((task for task in self.tasks if not task.done), None)


def _sections(lines: list[str]) -> dict[str, list[tuple[int, str]]]:
    """Splits markdown lines into `## ` sections.

    Args:
        lines: The file lines.

    Returns:
        Lower-cased heading to its (1-based line, text) pairs.
    """
    sections: dict[str, list[tuple[int, str]]] = {}
    current: list[tuple[int, str]] | None = None
    for number, line in enumerate(lines, start=1):
        match = _HEADING_RE.match(line)
        if match:
            current = sections.setdefault(match.group(1).lower(), [])
            continue
        if current is not None:
            current.append((number, line))
    return sections


def _file_rows(body: list[tuple[int, str]]) -> list[tuple[str, list[str]]]:
    """Reads the rows of the `## Files to change` table.

    Args:
        body: The section lines.

    Returns:
        (path, AC IDs) per data row; header and separator rows are skipped.
    """
    rows: list[tuple[str, list[str]]] = []
    for _, line in body:
        text = line.strip()
        if not text.startswith("|"):
            continue
        if _SEPARATOR_RE.match(text):
            if rows:
                rows.pop()  # the row before a separator is the header
            continue
        cells = [cell.strip() for cell in text.strip("|").split("|")]
        rows.append((cells[0].replace("`", ""), find_ac_refs(cells[-1])))
    return rows


def load_design(spec: Spec) -> Design | None:
    """Reads the `design.md` next to a spec.

    Args:
        spec: The spec.

    Returns:
        The design, or None when the file does not exist.

    Raises:
        SpeconeError: When the file exists but cannot be read.
    """
    path = spec.path.parent / "design.md"
    rel_path = str(Path(spec.rel_path).parent.as_posix()) + "/design.md"
    try:
        text = read_text_bounded(path)
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as err:
        raise SpeconeError(f"{rel_path}: cannot read it: {err}") from err
    sections = _sections(text.splitlines())
    task_lines = sections.get("tasks", [])
    tasks: list[Task] = []
    for number, line in task_lines:
        match = TASK_RE.match(line)
        if match:
            tasks.append(
                Task(
                    match.group(2),
                    match.group(3),
                    match.group(1) != " ",
                    number,
                    list(dict.fromkeys(find_ac_refs(line))),  # once each (CLI-CONTEXT-AC05)
                )
            )
    return Design(
        path=path,
        rel_path=rel_path,
        tasks=tasks,
        tasks_text="\n".join(line for _, line in task_lines),
        files=_file_rows(sections.get("files to change", [])),
        text=text,
    )


TASK_TRAILER_RE = re.compile(r"^Task:\s*(\S+)\s*$")


def committed_tasks(project: Project, spec: Spec, since: str | None = None) -> set[str]:
    """Lists the plan tasks that have a commit on the branch (recheck round 3).

    A task commit has a Conventional Commits subject with the scope `(<ID>)`
    and a `Task: <n>` trailer (docs/spec-format.md). Without `since`, only
    commits since the branch's start (`branch_start`: the recorded
    `branch_base`, else the merge base with `main` or `master`) count, so an earlier
    build of the same spec never marks a task of this one done. With `since`
    (TASK-REVIEW-SINCE), every commit reachable from HEAD whose own committer
    date is at or after it counts; a `since` that is not a past time
    counts every task commit reachable from HEAD.

    Args:
        project: The project.
        spec: The spec.
        since: The build start (an ISO time): only commits whose own committer
            date is at or after it count (TASK-REVIEW-SINCE); None keeps the
            merge-base range.

    Returns:
        The task numbers; empty outside git.
    """
    head = secrets.git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    if not head:
        return set()
    if since is not None:  # the build's start bounds the commits, on any branch
        return _task_trailers(project, spec, ["HEAD"], _since_seconds(since))
    start = branch_start(project, str(spec.id), "HEAD")  # BRANCH-BASE-AC02, AC03
    base = start[0] if start else None
    if base == head:
        return set()
    rev = f"{base}..HEAD" if base else "HEAD"
    return _task_trailers(project, spec, [rev])


def _since_seconds(since: str) -> int:
    """The build start as Unix seconds (TASK-REVIEW-SINCE).

    Returns 0, so every task commit counts, when the time cannot be read or
    lies in the future: a broken history makes the guard stricter, never
    weaker.
    """
    when = parse_time(since)
    if when is None:
        return 0
    seconds = int(when.timestamp())
    return seconds if seconds <= int(time.time()) else 0


def _task_trailers(
    project: Project, spec: Spec, rev: list[str], since: int | None = None
) -> set[str]:
    """The `Task: <n>` numbers of the spec's task commits in a `git log` range.

    With `since`, each commit is judged by its own committer date (`%ct`), so
    one back-dated commit never hides the commits under it.
    """
    out = secrets.git(project.root, "log", "-n", "2000", "--format=%ct%x00%B%x1e", *rev)
    subject_re = scope_re(str(spec.id))
    found: set[str] = set()
    for record in os.fsdecode(out or b"").split("\x1e"):
        stamp, _, body = record.strip("\n").partition("\0")
        if since and (not stamp.strip().isdigit() or int(stamp) < since):
            continue
        lines = [line.strip() for line in body.strip().splitlines()]
        if not lines or not subject_re.match(lines[0]):
            continue
        for line in lines[1:]:
            match = TASK_TRAILER_RE.match(line)
            if match:
                found.add(match.group(1))
    return found


def with_committed_tasks(project: Project, spec: Spec, design: Design | None) -> Design | None:
    """Marks a task done when the box is checked or its `Task: <n>` commit exists.

    A resumed run then never redoes a committed task (recheck round 3).

    Args:
        project: The project.
        spec: The spec.
        design: Its design, or None.

    Returns:
        The design with those tasks done, or None.
    """
    if design is None:
        return None
    done = committed_tasks(project, spec)
    if not done:
        return design
    tasks = [replace(t, done=True) if t.id in done and not t.done else t for t in design.tasks]
    return replace(design, tasks=tasks)


def config_int(project: Project, section: str, key: str, default: int) -> int:
    """Reads a whole number from the config.

    Args:
        project: The project.
        section: The table name, for example `quick`.
        key: The key in that table.
        default: The value when the table or key is missing.

    Returns:
        The number.

    Raises:
        SpeconeError: When the value is not a whole number.
    """
    table = project.config.get(section)
    if not isinstance(table, dict) or key not in table:
        return default
    value = table[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise SpeconeError(f"[{section}] {key} in .specone/config.toml must be a whole number")
    return value


def app_check(project: Project, spec: Spec) -> str | None:
    """Returns the app's `check` command (VERIFY-CHECK-AC01).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The command, stripped, or None when `check` is missing, blank or not text.
    """
    app = app_for(project, spec)
    value = app.get("check") if app else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def _command_pairs(values: list[Any]) -> list[tuple[str, str]]:
    """Pairs each set command with its masked text and hash, deduplicated by hash.

    Args:
        values: Candidate commands; non-text and blank values are skipped.

    Returns:
        `(masked, sha256)` pairs in order (RUN-HASH-AC02).
    """
    out: list[tuple[str, str]] = []
    for item in values:
        if isinstance(item, str) and item.strip():
            digest = command_sha256(item)
            if all(digest != sha for _masked, sha in out):
                out.append((cast(str, secrets.mask_secret_values(item)), digest))
    return out


def configured_tests(project: Project, spec: Spec) -> list[tuple[str, str]]:
    """Lists the test commands that count for red, green and verify (AC03, AC05).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The spec's `test`, then the app's `[[apps]].test`, as `(masked, sha256)`
        pairs: secret values masked as in the recorded runs (AC04), hashed as
        in `command_sha256` and deduplicated by hash (RUN-HASH-AC02); empty
        when neither is set.
    """
    app = app_for(project, spec)
    return _command_pairs([spec_test(spec), app.get("test") if app else None])


def spec_scoped_test(project: Project, spec: Spec) -> str | None:
    """Returns the app's `test_spec` with `{id}` replaced by the spec ID (RUN-SCOPE-AC05).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The resolved command, or None when the app sets no `test_spec`.
    """
    app = app_for(project, spec)
    value = app.get("test_spec") if app else None
    if not isinstance(value, str) or not value.strip() or spec.id is None:
        return None
    return value.replace("{id}", spec.id)


_SHA256_RE = re.compile(r"[0-9a-f]{64}")


def _valid_sha(value: object) -> bool:
    """Tells whether a recorded `command_sha256` is 64 lowercase hex characters."""
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def same_command(run: dict[str, Any], masked: str, sha: str) -> bool:
    """Tells whether a recorded run used a command (RUN-HASH-AC02, RUN-HASH-AC03).

    A run with `command_sha256` matches only on an equal, valid hash; a
    malformed one never matches. A run without one (an older CLI) matches by
    masked text.

    Args:
        run: The recorded run.
        masked: The command's masked text.
        sha: The command's `command_sha256`.

    Returns:
        True when the run used the command.
    """
    if "command_sha256" in run:
        recorded = run["command_sha256"]
        return _valid_sha(recorded) and recorded == sha
    return run.get("command") == masked


def run_key(run: dict[str, Any], index: int, commands: list[tuple[str, str]]) -> str:
    """Returns the key that groups runs of the same command (RUN-HASH-AC02, RUN-HASH-AC03).

    Args:
        run: The recorded run.
        index: The run's position, which keys a malformed hash alone.
        commands: The configured `(masked, sha256)` pairs.

    Returns:
        The valid hash; for a run without a hash, the hash of the first
        configured command with its masked text, else `masked:<text>`; and
        `invalid:<index>` for a malformed hash, which never shares a key.
    """
    if "command_sha256" not in run:
        text = run.get("command")
        return next((sha for masked, sha in commands if masked == text), f"masked:{text}")
    recorded = run["command_sha256"]
    if _valid_sha(recorded):
        return cast(str, recorded)
    return f"invalid:{index}"


def same_run(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """Tells whether two recorded runs used the same command (RUN-HASH-AC02, RUN-HASH-AC03).

    Two runs with `command_sha256` match on an equal, valid hash; a malformed
    hash never matches. When either run has no hash (an older CLI), they
    match by masked text.

    Args:
        first: One recorded run.
        second: The other recorded run.

    Returns:
        True when both runs used the same command.
    """
    runs = (first, second)
    if any("command_sha256" in r and not _valid_sha(r["command_sha256"]) for r in runs):
        return False
    if all("command_sha256" in r for r in runs):
        return bool(first["command_sha256"] == second["command_sha256"])
    return first.get("command") == second.get("command")


MASKED_MISMATCH = "a run with the same masked text used a different command"


def _named(commands: list[str]) -> str:
    """Names test commands for a message: `a` or `b`."""
    return " or ".join(f"`{c}`" for c in commands)


def acs_to_approve(spec: Spec, state: StateData) -> list[str]:
    """Lists the ACs added or changed since the last approval.

    Args:
        spec: The spec.
        state: The spec's state data.

    Returns:
        AC IDs whose hash differs from the approval's per-AC hash (or, with
        no approval, from `previous_ac_hashes`), hashed with the version
        stored with those hashes (AC-HASH-FULL-AC04); every AC when the spec
        was never approved or the version is unknown.
    """
    approval = state.get("approval")
    stored = approval.get("ac_hashes") if isinstance(approval, dict) else None
    version = hash_version(approval) if isinstance(approval, dict) else None
    if not isinstance(stored, dict):
        # CLI-WORKFLOW-AC02: after a move to spec_review, the cleared approval's hashes.
        stored = state.get("previous_ac_hashes")
        version = hash_version(state, "previous_hash_version")  # AC-HASH-FULL-AC04
    if not isinstance(stored, dict) or version is None:
        stored = {}
    return [
        ac.id
        for ac in spec.acs
        if ac.id is not None and stored.get(ac.id) != ac_hash(ac, version or 1)
    ]


# --- guards ------------------------------------------------------------------


def plan_missing_acs(spec: Spec, design: Design) -> list[str]:
    """Lists the spec's AC IDs that the `design.md` Tasks section never mentions.

    The plan guard (AC03) and `specone context` (CLI-CONTEXT-AC05) both use it.

    Args:
        spec: The spec.
        design: Its design.

    Returns:
        The missing AC IDs, in spec order.
    """
    mentioned = {ref for line in design.tasks_text.splitlines() for ref in find_ac_refs(line)}
    return [ac.id for ac in spec.acs if ac.id is not None and ac.id not in mentioned]


def entered_at(state: StateData, target: str) -> int:
    """Returns the `move_index` from which runs count after entering a state.

    Args:
        state: The state data.
        target: The state, for example `verifying`.

    Returns:
        One more than the index of the last history move into `target`
        (0 when there is none).
    """
    start = 0
    for index, item in enumerate(state.get("history", [])):
        if item.get("to") == target:
            start = index + 1
    return start


def unchanged_since(project: Project, spec: Spec, commit: object, head: str) -> bool:
    """Tells whether only runtime files changed between a commit and HEAD (AC03).

    A commit that touches only specone's own files, caches or `review.sarif`
    (the files `findings scope` leaves out, CLI-FINDINGS-AC05) keeps a verify
    run current (recheck round 3), and so does one of only shared batch files
    (DONE-SHARED-FILES-AC01) or done-step edits of the spec's own `spec.md`
    (DONE-LEAN-AC03). Rename detection is off, so a rename lists both
    paths (DONE-SHARED-FILES-AC03).

    Args:
        project: The project.
        spec: The spec.
        commit: The recorded commit.
        head: The current HEAD commit.

    Returns:
        True when `commit` is HEAD, or every file changed since is allowed.
    """
    if not isinstance(commit, str) or not secrets.COMMIT_RE.fullmatch(commit):
        return False  # never pass a state-file value to git as an option
    if commit == head:
        return True
    from specone.findings import review_paths  # findings imports state guards

    names = review_paths(project, commit, head)
    if names is None:
        return False
    sarif = relative(spec.path.parent / "review.sarif", project.root)
    specs = relative(project.specs_dir, project.root)
    # A config commit counts: its commands drive the runs (PROOF-INPUTS-AC05).
    return all(
        name == sarif
        or not_proof_file(name, specs)
        or _shared_file(project, spec, name, (commit, head))
        for name in names
    )


def _shared_file(project: Project, spec: Spec, name: str, commits: tuple[str, str]) -> bool:
    """Tells whether a changed path is a shared batch file (DONE-SHARED-FILES-AC01, AC03).

    Args:
        project: The project.
        spec: The spec whose proof is checked.
        name: A project-relative POSIX path from `git diff`.
        commits: The recorded commit and HEAD.

    Returns:
        True for any spec's `pr.md` or `changes/<name>.md`, another spec's
        `review.sarif`, another spec's `spec.md` with the same AC and
        test-field hashes at both commits, or the spec's own `spec.md` as
        `_own_spec_kept` allows (DONE-LEAN-AC03). Paths match by exact text only.
    """
    kind = _batch_kind(project, spec, name)
    if kind == "spec":
        before, after = (_spec_hashes(project, name, commit) for commit in commits)
        return before is not None and before == after
    if kind == "own-spec":
        return _own_spec_kept(project, spec, commits)
    return kind is not None


def _batch_kind(project: Project, spec: Spec, name: str) -> str | None:
    """Classifies a path as a shared batch file by its text (DONE-SHARED-FILES-AC01, AC03).

    Args:
        project: The project.
        spec: The spec whose proof is checked.
        name: A project-relative POSIX path.

    Returns:
        `pr` (any spec's `pr.md`), `change` (any spec's `changes/<name>.md`),
        `sarif` (another spec's `review.sarif`), `spec` (another spec's
        `spec.md`), `own-spec` (the spec's own `spec.md`), or None. Paths
        match by exact text, one folder below `specs_dir`.
    """
    specs = relative(project.specs_dir, project.root).strip("/")
    prefix = f"{specs}/" if specs and specs != "." else ""
    if not name.startswith(prefix):
        return None
    parts = name[len(prefix) :].split("/")
    own_folder = spec.rel_path.rsplit("/", 1)[0] + "/"
    if len(parts) == 2 and parts[1] == "pr.md":
        return "pr"
    if len(parts) == 2 and parts[1] == "review.sarif" and not name.startswith(own_folder):
        return "sarif"  # another spec's review record (DONE-SHARED-FILES-AC01, amended 2026-12-24)
    if len(parts) == 3 and parts[1] == "changes" and parts[2].endswith(".md"):
        return "change"
    if name == spec.rel_path:
        return "own-spec"
    if len(parts) == 2 and parts[1] == "spec.md":
        return "spec"
    return None


def _own_spec_kept(project: Project, spec: Spec, commits: tuple[str, str]) -> bool:
    """Tells whether the spec's own `spec.md` changed only as the done step does (DONE-LEAN-AC03).

    Reads only git: `spec.md` at the run's commit and at HEAD.

    Args:
        project: The project.
        spec: The spec whose proof is checked.
        commits: The recorded commit and HEAD.

    Returns:
        True when the AC and test-field hashes are the same at both commits,
        no `code` or `tests` entry at HEAD is bad (empty, absolute or with
        `..`), and each list keeps every entry it had at the run's commit
        (REVIEW-SKIP-AC04).
    """
    from specone.findings import _entries_at, _entries_kept, bad_entry  # findings imports us

    before, after = (_spec_hashes(project, spec.rel_path, commit) for commit in commits)
    if before is None or before != after:
        return False
    now = _entries_at(project, spec, commits[1])
    if now is None or any(bad_entry(entry) for entry in (*now[0], *now[1])):
        return False
    return _entries_kept(_entries_at(project, spec, commits[0]), now[0], now[1])


def _spec_hashes(
    project: Project, name: str, commit: str
) -> tuple[dict[str, str], dict[str, str]] | None:
    """The AC and test-field hashes of a `spec.md` at a commit, or None when absent."""
    raw = secrets.git(project.root, "show", f"{commit}:./{name}")
    if raw is None:
        return None
    parsed = parse_spec(raw.decode("utf-8", errors="replace"), project.root / name, project.root)
    return (ac_hashes(parsed), test_field_hashes(parsed))


def _verify_commands(project: Project, spec: Spec) -> list[tuple[str, str]]:
    """The app's configured lint and typecheck commands as `(masked, sha256)` pairs (AC03)."""
    app = app_for(project, spec)
    return _command_pairs([app.get(key) if app else None for key in ("lint", "typecheck")])


NO_TEST_COMMAND = (
    "no test command: set `test` in the spec's front matter, or the app's `test` or `check` "
    "in .specone/config.toml"
)


def verify_problems(project: Project, spec: Spec, state: StateData) -> list[str]:
    """Lists what the verify step still misses; see `_verify_problems`.

    A `proven_by` run that a failed run or an unreadable state file spoils
    counts for nothing, and the problems name why (VERIFY-ONCE-AC03).

    Args:
        project: The project.
        spec: The spec.
        state: The spec's state data.

    Returns:
        One short text per missing item; empty when verify passed.
    """
    counted, notes = drop_spoiled(project, state)
    problems = _verify_problems(project, spec, counted)
    if not problems or problems == [NO_TEST_COMMAND]:
        return problems
    return [*problems, *notes]


def drop_spoiled(project: Project, state: StateData) -> tuple[StateData, list[str]]:
    """Leaves out the `proven_by` runs that no longer count (VERIFY-ONCE-AC03).

    Args:
        project: The project.
        state: The spec's state data.

    Returns:
        The state with only the runs that count, and one reason per run left
        out (it names the spec with a failed run, or the unreadable file).
    """
    runs = state.get("runs", [])
    if not any(isinstance(item, dict) and "proven_by" in item for item in runs):
        return state, []
    every = all_runs(project)
    kept: list[Any] = []
    notes: list[str] = []
    for item in runs:
        why = spoiled(every, item) if isinstance(item, dict) and "proven_by" in item else None
        if why is None:
            kept.append(item)
        elif why not in notes:
            notes.append(why)
    return {**state, "runs": kept}, notes


def _verify_problems(project: Project, spec: Spec, state: StateData) -> list[str]:
    """Lists what the verify step still misses since the spec last entered `verifying`.

    A passing `verify` run of a configured test command (the spec's or the
    app's; with none set, `NO_TEST_COMMAND` is the only problem), at HEAD or with only runtime files
    changed since; a passing run of the app's `lint` and `typecheck` when set;
    and the latest run of each command must have passed (AC03, recheck round 3).
    Runs recorded with uncommitted feature files (`dirty` true) do not count.
    When the app sets `check`, see `_check_problems` (VERIFY-CHECK-AC03).

    Args:
        project: The project.
        spec: The spec.
        state: The spec's state data.

    Returns:
        One short text per missing item; empty when verify passed.
    """
    runs = [
        item
        for item in verify_runs(state)
        if item.get("dirty") is not True  # D0051 A2: uncommitted feature files
    ]
    check = app_check(project, spec)
    if check is not None:
        return _check_problems(project, spec, runs, check, test_proven(project, spec, state))
    configured = configured_tests(project, spec)
    if not configured:  # D0051 A6
        return [NO_TEST_COMMAND]
    linters = _verify_commands(project, spec)
    problems = _failed_latest(runs, configured + linters)
    head = secrets.git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    tests = [
        item
        for item in runs
        if item.get("matched") and any(same_command(item, m, s) for m, s in configured)
    ]
    if not tests:
        named = _named([masked for masked, _sha in configured])
        problems.append(
            "no passing verify run of the app's test command since entering verifying"
            f"; the verify run must use the configured test command {named}"
        )
    elif (
        head
        and tests[-1].get("commit")
        and not unchanged_since(project, spec, tests[-1].get("commit"), head)
    ):
        problems.append("the last passing verify run is not at the current HEAD commit")
    for command, digest in linters:
        if not any(item.get("matched") and same_command(item, command, digest) for item in runs):
            problems.append(f"no passing verify run of `{command}` since entering verifying")
    if problems and masked_mismatch(runs, configured + linters):
        problems.append(MASKED_MISMATCH)
    return problems


def _failed_latest(runs: list[dict[str, Any]], commands: list[tuple[str, str]]) -> list[str]:
    """Reports the commands whose latest verify run failed, grouped by `run_key` (RUN-HASH-AC02).

    Args:
        runs: The verify runs to group, oldest first.
        commands: The configured `(masked, sha256)` pairs.

    Returns:
        One problem naming the failed commands' masked text, or none.
    """
    latest: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(runs):
        latest[run_key(item, index, commands)] = item
    names = (str(item.get("command")) for item in latest.values() if not item.get("matched"))
    failed = list(dict.fromkeys(names))
    return [f"the last verify run of {_named(failed)} failed"] if failed else []


def masked_mismatch(runs: list[dict[str, Any]], commands: list[tuple[str, str]]) -> bool:
    """Tells whether a run has a command's masked text but not its hash (RUN-HASH-AC02).

    Args:
        runs: The recorded runs.
        commands: `(masked, sha256)` pairs.

    Returns:
        True when some run has a command's masked text and matches no
        command.
    """
    masked_texts = {masked for masked, _digest in commands}
    return any(
        item.get("command") in masked_texts
        and not any(same_command(item, m, s) for m, s in commands)
        for item in runs
    )


def test_proven(
    project: Project, spec: Spec, state: StateData, command: str | None = None
) -> dict[str, Any] | None:
    """Finds an earlier passing run of the spec's `test` at HEAD (DONE-LEAN-AC02).

    A green run of this implementing round or a verify run since entering
    `verifying` counts when it passed, was recorded with every feature file
    committed (`dirty` false) and only runtime files changed since its commit,
    and no later green (dirty or not) or verify run of the same command failed.

    Args:
        project: The project.
        spec: The spec.
        state: The spec's state data.
        command: The test command to look for; default the spec's `test`
            (FLOW-TRIM-AC04 passes the app's `test` when the spec has none).

    Returns:
        The latest such run, or None.
    """
    own = _command_pairs([command if command is not None else spec_test(spec)])
    head = secrets.git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    if not own or not head:
        return None
    counted = [*green_runs(state, dirty=True), *verify_runs(state)]
    runs = [
        item
        for item in state.get("runs", [])
        if any(item is run for run in counted) and same_command(item, *own[0])
    ]
    failed = [index for index, item in enumerate(runs) if not item.get("matched")]
    proofs = [
        item
        for item in runs[failed[-1] + 1 if failed else 0 :]
        if item.get("dirty") is False and unchanged_since(project, spec, item.get("commit"), head)
    ]
    return proofs[-1] if proofs else None


def _check_problems(
    project: Project,
    spec: Spec,
    runs: list[dict[str, Any]],
    check: str,
    proof: dict[str, Any] | None,
) -> list[str]:
    """Lists what verify misses when the app sets `check` (VERIFY-CHECK-AC03).

    Only verify runs of `check` and of the spec's own `test` count: a passing
    `check` run at HEAD (or with only runtime files changed since), and the
    latest run of each of the two must have passed. A `test_proven` run
    stands in for a verify run of the spec's `test` (DONE-LEAN-AC02).
    The spec's `test` is not needed when `check` already runs it
    (AGENT-LOOP-AC05).

    Args:
        project: The project.
        spec: The spec.
        runs: The verify runs since the spec last entered `verifying`.
        check: The app's `check` command.
        proof: The `test_proven` run, or None.

    Returns:
        One short text per missing item; empty when verify passed.
    """
    masked, digest = _command_pairs([check])[0]
    # AGENT-LOOP-AC05: `check` already runs a spec `test` equal to the app's.
    own = [] if spec_test_in_check(project, spec) else _command_pairs([spec_test(spec)])
    counted = [(masked, digest), *own]
    problems = _failed_latest(
        [item for item in runs if any(same_command(item, m, s) for m, s in counted)], counted
    )
    passing = [item for item in runs if item.get("matched") and same_command(item, masked, digest)]
    head = secrets.git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    if not passing:
        problems.append(
            f"no passing verify run of the app's `check` command `{masked}` "
            "since entering verifying"
        )
    elif (
        head
        and passing[-1].get("commit")
        and not unchanged_since(project, spec, passing[-1].get("commit"), head)
    ):
        problems.append(
            f"the last passing verify run of `{masked}` is not at the current HEAD commit"
        )
    if own and proof is None and not any(same_command(item, *own[0]) for item in runs):
        problems.append(
            f"no verify run of the spec's `test` command `{own[0][0]}` since entering verifying"
        )
    configured = [
        *counted,
        *configured_tests(project, spec),
        *_verify_commands(project, spec),
    ]
    if problems and masked_mismatch(runs, configured):
        problems.append(MASKED_MISMATCH)
    return problems


def verify_passed(project: Project, spec: Spec, state: StateData) -> bool:
    """Tells whether the verify step passed (AC03); see `verify_problems`.

    Args:
        project: The project.
        spec: The spec.
        state: The spec's state data.

    Returns:
        True when nothing is missing.
    """
    return not verify_problems(project, spec, state)


END_REVIEW_LENSES = ("spec-compliance", "security")


def review_at_head(project: Project, spec: Spec) -> tuple[bool, str]:
    """Tells whether `review.sarif` records a review at the current HEAD (AC03).

    Asked once per spec inside `secrets.read_only` (QA-MASS-AC05).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        (True, "") when it does (any recorded review outside git), else
        (False, why).
    """
    return secrets.memo(("review_at_head", str(spec.path)), lambda: _review_at_head(project, spec))


def _review_at_head(project: Project, spec: Spec) -> tuple[bool, str]:
    """Answers `review_at_head` (each review commit checked once)."""
    from specone.findings import load_last_review  # findings imports state guards

    last = load_last_review(spec)
    if last is None or "commit" not in last:  # task reviews alone are not the end review
        return False, "no review recorded in review.sarif; run the review step"
    from specone.findings import review_paths, review_untouched, same_reuse_spec, same_review_spec

    head = secrets.git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    # A commit of runtime files only (state, review.sarif, knowledge) keeps the
    # review current, as `findings scope` reuses it (recheck round 3).
    same_spec = same_review_spec(last, spec) or same_reuse_spec(  # REVIEW-SKIP-AC04
        project, spec, last.get("ac_sha256"), last.get("commit")
    )

    answers: dict[object, bool] = {}  # the lenses normally share the last review's commit

    def current(commit: object) -> bool:
        if commit not in answers:
            answers[commit] = _current(commit)
        return answers[commit]

    def _current(commit: object) -> bool:
        if commit == head:
            return True
        if head is None or not same_spec:
            return False
        paths = review_paths(project, commit, head)
        if paths is None:
            return False
        # One rule: the one `findings scope` reuses by, the kept-file rule
        # (REVIEW-REUSE-AC03, REVIEW-SKIP-AC03, DONE-SHARED-FILES-AC02); it
        # skips the spec's own done files (DONE-LEAN-AC01).
        return review_untouched(project, spec, str(commit), head, paths)

    if head and not current(last.get("commit")):
        return False, "the last review is not at the current HEAD commit; run the review again"
    lenses = last.get("lenses")
    lenses = lenses if isinstance(lenses, dict) else {}
    dirty = last.get("dirty_lenses")
    dirty = dirty if isinstance(dirty, list) else []
    missing = [
        lens
        for lens in END_REVIEW_LENSES
        if lens not in lenses or lens in dirty or (head is not None and not current(lenses[lens]))
    ]
    if missing:
        return False, (
            f"the {' and '.join(missing)} review is not recorded at the current HEAD "
            "commit with no uncommitted feature files; the end review runs both lenses"
        )
    return True, ""


def _plan_guard(move: Move) -> list[Refusal]:
    """Refuses full-lane moves to planned or implementing without a plan (AC03).

    Args:
        move: The requested move.

    Returns:
        A forceable `plan_missing` refusal, or nothing.
    """
    if move.state.get("lane") != "full" or move.to not in ("planned", "implementing"):
        return []
    design = load_design(move.spec)
    if design is None:
        return [Refusal("plan_missing", "design.md is missing", True)]
    missing = plan_missing_acs(move.spec, design)
    if missing:
        return [
            Refusal("plan_missing", f"design.md Tasks does not mention: {', '.join(missing)}", True)
        ]
    return []


# Validation errors that come from a spec's state, not its text (SPEC-REVIEW-GUARD).
_STATE_ERRORS = frozenset({"approval_stale", "untested_ac"})


def review_ready_guard(move: Move) -> list[Refusal]:
    """Refuses a move into spec_review while the spec has validation errors.

    SPEC-REVIEW-GUARD-AC01: a template-only or broken draft never reaches spec
    review. Not forceable, like the same refusal in `specone approve`.
    The spec is judged as it will be in spec_review: errors that come from its
    current state never refuse, so reopening works from any state
    (`approval_stale`, which this move clears, and `untested_ac`, which only
    later states require).

    Args:
        move: The requested move.

    Returns:
        One `validation_errors` refusal per error, or nothing.
    """
    if move.to != "spec_review":
        return []
    issues, _count = validate(move.project, [cast(str, move.spec.id)])
    return [
        Refusal("validation_errors", f"{issue.code}: {issue.message}", False)
        for issue in issues
        if issue.severity == "error"
        and issue.code not in _STATE_ERRORS
        and (issue.file == move.spec.rel_path or issue.spec_id == move.spec.id)
    ]


def implementing_start(state: StateData) -> int:
    """Returns the history index right after the spec last entered implementing.

    A return from `blocked` does not count as entering it again, and neither
    does the return after a lane switch (`specone lane <ID> full`: a move from
    implementing or verifying to approved with the note `lane switch`, which
    `state set` cannot make): the round that began before the switch goes on,
    so its red and green runs still count (LANE-KEEPS-PROOF-AC01).

    Args:
        state: The spec's state data.

    Returns:
        The index; runs with `move_index` at or above it belong to this round.
    """
    start = 0
    switched = False
    for index, item in enumerate(state.get("history", [])):
        if not isinstance(item, dict):
            continue
        if (
            item.get("from") in ("implementing", "verifying")
            and item.get("to") == "approved"
            and item.get("note") == LANE_SWITCH_NOTE
        ):
            switched = True  # only `specone lane` makes this move; `state set` refuses it
        elif item.get("to") == "implementing" and item.get("from") != "blocked":
            if not switched:
                start = index + 1
            switched = False
    return start


KEPT_RUNS = 50  # the newest runs a trim always keeps (STATE-SIZE-AC04)
KEPT_COMMITS = 50  # the newest distinct commits whose failed-run spoilers stay (STATE-SIZE-AC04)


def _group_key(run: dict[str, Any]) -> str:
    """Groups runs by phase, command and `dirty` for `trim_runs` (STATE-SIZE-AC04)."""
    command = run["command_sha256"] if "command_sha256" in run else run.get("command")
    return json.dumps([run.get("phase"), command, run.get("dirty")], default=repr)


def trim_runs(state: StateData) -> None:
    """Bounds the run history without changing what any guard decides (STATE-SIZE-AC04).

    With more than `KEPT_RUNS` runs it keeps the newest `KEPT_RUNS`; per
    phase, command (`command_sha256`, else the masked `command`) and `dirty`
    value the latest run, the latest matched run and the first matched red
    run since implementing began; every failed green or verify run at the
    newest run's commit; and the newest failed green or verify run per
    command, `cwd` and commit, for the newest `KEPT_COMMITS` distinct
    commits, so a failed run that spoils another spec's `proven_by` run at
    those commits stays (VERIFY-ONCE-AC03, review F1). Kept runs keep their
    order and fields; `history` is never trimmed.

    Args:
        state: The spec's state data, changed in place.
    """
    runs = state["runs"]
    if len(runs) <= KEPT_RUNS:
        return
    start = implementing_start(state)
    newest = runs[-1].get("commit") if isinstance(runs[-1], dict) else None
    keep = set(range(len(runs) - KEPT_RUNS, len(runs)))
    latest: dict[str, int] = {}
    matched: dict[str, int] = {}
    first_red: dict[str, int] = {}
    failed: dict[str, int] = {}
    failed_at: dict[str, object] = {}
    for index, run in enumerate(runs):
        if not isinstance(run, dict):
            continue
        key = _group_key(run)
        if is_failed(run):
            command = run["command_sha256"] if "command_sha256" in run else run.get("command")
            spoiler = json.dumps([command, run.get("cwd"), run.get("commit")], default=repr)
            failed[spoiler] = index
            failed_at[spoiler] = run.get("commit")
        latest[key] = index
        if run.get("matched"):
            matched[key] = index
            index_at = run.get("move_index")
            if (
                run.get("phase") == "red"
                and isinstance(index_at, int)
                and index_at >= start
                and key not in first_red
            ):
                first_red[key] = index
        if isinstance(newest, str) and is_failed(run) and run.get("commit") == newest:
            keep.add(index)
    recent: list[object] = []  # the newest distinct commits, newest first
    for run in reversed(runs):
        commit = run.get("commit") if isinstance(run, dict) else None
        if commit not in recent:
            recent.append(commit)
            if len(recent) == KEPT_COMMITS:
                break
    spoilers = [index for key, index in failed.items() if failed_at[key] in recent]
    keep.update(latest.values(), matched.values(), first_red.values(), spoilers)
    state["runs"] = [runs[index] for index in sorted(keep)]


def append_run(state: StateData, run: dict[str, Any]) -> None:
    """Adds a run to a state and trims the history in the same write (STATE-SIZE-AC04)."""
    state["runs"].append(run)
    trim_runs(state)


def green_missing_note(project: Project, spec: Spec, state: StateData) -> str | None:
    """Tells why the last green run since implementing began does not count (GREEN-ONCE-AC03).

    Only green runs of the configured test command or spec-scoped ones
    (`scope: "spec"` or the resolved `test_spec`, as the red/green guard
    counts them, RUN-SCOPE) count, and only runs recorded with every feature
    file committed; with neither, none counts (a `--cmd true` run proves
    nothing). A `proven_by` last run counts only while no failed run of its
    command at its commit exists and every state file can be read.

    Args:
        project: The project.
        spec: The spec.
        state: The spec's state data.

    Returns:
        None when the last such green run passed and counts; else "" or the
        reason a reused run is spoiled (it names the spec or the file).
    """
    configured = configured_tests(project, spec)
    resolved = spec_scoped_test(project, spec)
    resolved_sha = command_sha256(resolved) if resolved is not None else None
    last: dict[str, Any] | None = None
    for item in green_runs(state):
        if (
            item.get("scope") == "spec"
            or (resolved_sha is not None and item.get("command_sha256") == resolved_sha)
            or any(same_command(item, masked, sha) for masked, sha in configured)
        ):
            last = item
    if last is None or not last.get("matched"):
        return ""
    if "proven_by" in last:
        return spoiled(all_runs(project), last)
    return None


def green_runs(state: StateData, *, dirty: bool = False) -> list[dict[str, Any]]:
    """Lists the green runs since implementing began, recorded with every feature file committed.

    Args:
        state: The spec's state data.
        dirty: Also list runs recorded with uncommitted feature files.

    Returns:
        The runs, oldest first.
    """
    start = implementing_start(state)
    return [
        item
        for item in state.get("runs", [])
        if isinstance(item, dict)
        and item.get("phase") == "green"
        and isinstance(item.get("move_index"), int)
        and item["move_index"] >= start
        and (dirty or item.get("dirty") is not True)
    ]


def verify_runs(state: StateData) -> list[dict[str, Any]]:
    """Lists the verify runs since the spec last entered `verifying`.

    Args:
        state: The spec's state data.

    Returns:
        The runs, oldest first.
    """
    start = entered_at(state, "verifying")
    return [
        item
        for item in state.get("runs", [])
        if isinstance(item, dict)
        and item.get("phase") == "verify"
        and isinstance(item.get("move_index"), int)
        and item["move_index"] >= start
    ]


def _red_green_guard(move: Move) -> list[Refusal]:
    """Refuses leaving implementing without red then green runs (AC05).

    The green run must use the red run's command or the app's configured
    `test` command, so `--cmd false` then `--cmd true` does not count.

    Args:
        move: The requested move.

    Returns:
        A forceable `red_green_missing` refusal, or nothing.
    """
    if move.frm != "implementing" or move.to not in ("reviewing", "verifying"):
        return []
    start = implementing_start(move.state)
    configured = configured_tests(move.project, move.spec)
    masked_configured = [masked for masked, _sha in configured]
    resolved = spec_scoped_test(move.project, move.spec)
    resolved_sha = command_sha256(resolved) if resolved is not None else None
    reds: list[dict[str, Any]] = []
    green_other = False
    red_other = False
    mismatch = False  # RUN-HASH-AC02: same masked text, another command
    for item in move.state.get("runs", []):
        index = item.get("move_index")
        if not isinstance(index, int) or index < start or not item.get("matched"):
            continue
        if "proven_by" in item:  # GREEN-ONCE-AC03: red then green stays the spec's own proof
            continue
        spec_scoped = (  # RUN-SCOPE-AC02; AC05 by hash, also for runs before it
            item.get("scope") == "spec"
            or (resolved_sha is not None and item.get("command_sha256") == resolved_sha)
        )
        if item.get("phase") == "red":
            if (
                configured
                and not spec_scoped
                and not any(same_command(item, m, s) for m, s in configured)
            ):
                red_other = True  # AC05: with a configured test, only its red run counts
                mismatch = mismatch or item.get("command") in masked_configured
                continue
            reds.append(item)
        elif item.get("phase") == "green" and reds:
            hashed = _valid_sha(item.get("command_sha256"))
            if (
                spec_scoped
                or any(same_command(item, m, s) for m, s in configured)
                or (not (configured and hashed) and any(same_run(item, red) for red in reds))
            ):
                return []
            green_other = True
            masked_reds = [red.get("command") for red in reds]
            mismatch = mismatch or item.get("command") in masked_reds + masked_configured
    spec_id = move.spec.id
    message = (
        f"record a failing red run (`specone testrun {spec_id} --phase red`), then a passing "
        f"green run (`specone testrun {spec_id} --phase green`), since entering implementing"
    )
    if red_other:
        message += (
            f"; the red run must use the configured test command {_named(masked_configured)} "
            "or the spec's own tests"
        )
    if green_other:
        message += (
            "; the green run must use the same command as the red run, the app's "
            "configured test command or the spec's own tests"
        )
    if mismatch:
        message += f"; {MASKED_MISMATCH}"
    return [Refusal("red_green_missing", message, True)]


def _done_guard(move: Move) -> list[Refusal]:
    """Refuses `done` until the spec is tested, verified and reviewed (AC03).

    Args:
        move: The requested move.

    Returns:
        Forceable `done_validate`, `done_test_missing` (no test command, D0051
        A6; then no `done_verify_missing`), `done_verify_missing`,
        `done_review_missing`, `done_uncommitted` (D0051 A2) and
        `amend_source_open` (AMEND-PROOF-AC04) refusals, or nothing.
    """
    if move.to != "done":
        return []
    spec_id = cast(str, move.spec.id)
    refusals: list[Refusal] = []
    issues, _count = validate(move.project, [spec_id], require_tests=True)
    errors = [
        i
        for i in issues
        if i.severity == "error" and (i.spec_id == spec_id or i.file == move.spec.rel_path)
    ]
    if errors:
        codes = ", ".join(sorted({i.code for i in errors}))
        refusals.append(
            Refusal("done_validate", f"{len(errors)} validation error(s): {codes}", True)
        )
    problems = verify_problems(move.project, move.spec, move.state)
    if problems == [NO_TEST_COMMAND]:
        refusals.append(Refusal("done_test_missing", NO_TEST_COMMAND, True))
    elif problems:
        hint = f"specone testrun {spec_id} --phase verify"
        check = app_check(move.project, move.spec)
        if check is not None:
            hint += f' --cmd "{secrets.mask_secret_values(check)}"'
        message = "; ".join(problems) + f"; run `{hint}`"
        refusals.append(Refusal("done_verify_missing", message, True))
    source = amend_path_source(move.state)
    if source is not None:  # AMEND-PROOF-AC04: the source must still have its proof
        _run, gone = amend_proof(move.project, move.spec, source)
        if gone:
            refusals.append(Refusal("amend_source_open", f"amend source {source}: {gone}", True))
    reviewed, why = review_at_head(move.project, move.spec)
    if not reviewed:
        refusals.append(Refusal("done_review_missing", why, True))
    dirty = dirty_feature_files(move.project, move.spec) or []
    if dirty == [DIRTY_UNKNOWN]:
        refusals.append(
            Refusal(
                "done_uncommitted",
                "the uncommitted state is unknown: `git status` failed; fix git and retry",
                True,
            )
        )
    elif dirty == [DIRTY_OTHER_TREE]:
        message = (
            "the uncommitted state is unknown: git resolves another work tree than the"
            " project (for example GIT_DIR or GIT_WORK_TREE is set); unset them and retry"
        )
        refusals.append(Refusal("done_uncommitted", message, True))
    elif dirty:
        named = ", ".join(dirty[:5]) + (f" and {len(dirty) - 5} more" if len(dirty) > 5 else "")
        refusals.append(
            Refusal("done_uncommitted", f"uncommitted feature files: {named}; commit them", True)
        )
    return refusals


def _amend_guard(move: Move) -> list[Refusal]:
    """Guards the amend path move `approved -> verifying` (AMEND-PROOF-AC03).

    Args:
        move: The requested move.

    Returns:
        A non-forceable `amend_proof_missing` refusal, or nothing.
    """
    if move.frm != "approved" or move.to != "verifying":
        return []
    why = amend_move_refusal(move.project, move.spec, move.state)
    if why is None:
        return []
    return [Refusal("amend_proof_missing", f"no amend proof: {why}", False)]


register_guard(_plan_guard)
register_guard(_amend_guard)
register_guard(review_ready_guard)
register_guard(_red_green_guard)
register_guard(_done_guard)


# --- commands ----------------------------------------------------------------


def _timeout(value: str) -> int:
    """Parses `--timeout`.

    Args:
        value: The argument.

    Returns:
        The number of seconds.

    Raises:
        argparse.ArgumentTypeError: When it is not a positive whole number.
    """
    if not re.fullmatch(r"\d+", value) or int(value) <= 0:
        raise argparse.ArgumentTypeError("--timeout must be a whole number of seconds above 0")
    return int(value)


def _run_timeout(args: argparse.Namespace, app: dict[str, Any] | None) -> int:
    """Returns the run's limit: `--timeout`, else `[[apps]].timeout_s`, else 900 (LOOP-SPEED-AC07).

    Args:
        args: The parsed arguments.
        app: The spec's app, or None; `load_config` already checked its value.

    Returns:
        The seconds before the run is stopped.
    """
    if args.timeout is not None:
        return int(args.timeout)
    value = app.get("timeout_s") if app else None
    return value if isinstance(value, int) and not isinstance(value, bool) else DEFAULT_TIMEOUT_S


def _count(value: str) -> int:
    """Parses `--estimated-files`.

    Args:
        value: The argument.

    Returns:
        The number.

    Raises:
        argparse.ArgumentTypeError: When it is not a whole number >= 0.
    """
    if not re.fullmatch(r"\d+", value):
        raise argparse.ArgumentTypeError("--estimated-files must be a whole number >= 0")
    return int(value)


SIZE_DEFAULTS = {"max_acs": 7, "max_estimated_files": 15, "max_apps": 1}


def exceeded_size(
    project: Project, spec: Spec, estimated_files: int | None
) -> list[dict[str, Any]]:
    """Compares a spec with the `[size]` limits (AC07); never a refusal.

    Args:
        project: The project.
        spec: The spec.
        estimated_files: The caller's file estimate, or None to skip that limit.

    Returns:
        `{limit, max, actual}` for each exceeded limit, in the order
        `size.max_acs`, `size.max_apps`, `size.max_estimated_files`.
    """
    checks: list[tuple[str, int]] = [
        ("max_acs", sum(1 for ac in spec.acs if ac.id is not None)),
        ("max_apps", len(spec.list_field("app"))),
    ]
    if estimated_files is not None:
        checks.append(("max_estimated_files", estimated_files))
    found: list[dict[str, Any]] = []
    for key, actual in checks:
        most = config_int(project, "size", key, SIZE_DEFAULTS[key])
        if actual > most:
            found.append({"limit": f"size.{key}", "max": most, "actual": actual})
    return found


def register(subparsers: Subparsers) -> None:
    """Registers `specone new`, `specone lane` and `specone testrun`.

    Args:
        subparsers: The top-level subparsers object.
    """
    new = add_command(subparsers, "new", "create a spec from the template")
    new.add_argument(
        "id", metavar="ID", help="new spec ID: upper-case words joined by '-', for example PWRESET"
    )
    new.add_argument("--title", required=True, help="the spec title (`-` reads stdin)")
    new.add_argument(
        "--owner", default=None, help="owner (default: git config user.name, else the OS user)"
    )
    new.add_argument("--app", default=None, help="app name for the `app` field")
    new.set_defaults(run=run_new)
    lane = add_command(subparsers, "lane", "put a spec in the quick or full lane")
    lane.add_argument("id", metavar="ID", help="spec ID or folder name")
    lane.add_argument("lane", choices=("quick", "full"), help="the lane")
    lane.add_argument("--by", default="specone", help="who changes it (default: specone)")
    lane.add_argument(
        "--check",
        action="store_true",
        help="quick only: report the quick-lane limits with changed files; change nothing",
    )
    lane.add_argument(
        "--estimated-files",
        type=_count,
        default=None,
        metavar="N",
        help="estimated files to change, compared with size.max_estimated_files "
        "and, for the quick lane, quick.max_files",
    )
    lane.set_defaults(run=run_lane)
    testrun = add_command(subparsers, "testrun", "run the tests and record the result")
    testrun.add_argument("id", metavar="ID", help="spec ID or folder name")
    testrun.add_argument("--by", default="unknown", help="tool recording the build")
    testrun.add_argument("--phase", required=True, choices=PHASES, help="red, green or verify")
    testrun.add_argument(
        "--cmd", default=None, help="command to run instead of the spec's `test` or [[apps]].test"
    )
    testrun.add_argument(
        "--timeout",
        type=_timeout,
        default=None,
        help=f"seconds before the run is stopped (default: [[apps]].timeout_s, else "
        f"{DEFAULT_TIMEOUT_S})",
    )
    testrun.add_argument(
        "--skip-proven",
        action="store_true",
        help="green or verify: when a clean passing run of this command (the spec's own, or "
        "another spec's that covers it) is at HEAD, run nothing",
    )
    testrun.set_defaults(run=run_testrun)


def run_new(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone new` (AC01).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.new/1` result.

    Raises:
        UsageError: For an empty or multi-line title, or a multi-line owner
            or app, or one holding any `str.splitlines` break (CLI-HARDENING-AC05).
        SpeconeError: For an ID that breaks D0010 or already exists, or an
            `--app` that `[[apps]]` does not list (E2E-FIXES-AC07).
    """
    spec_id: str = args.id
    title: str = args.title.strip()
    if not title or len(title.splitlines()) != 1:
        raise UsageError("--title must be one non-empty line")
    for flag, value in (("--owner", args.owner), ("--app", args.app)):
        if value and value.splitlines() != [value]:
            raise UsageError(f"{flag} must be one line")
    if not SPEC_ID_RE.fullmatch(spec_id) or not (
        SPEC_ID_MIN_LEN <= len(root_id(spec_id)) <= SPEC_ID_MAX_LEN
    ):
        raise SpeconeError(
            f"invalid spec id {spec_id!r}: use upper-case words joined by '-', "
            f"{SPEC_ID_MIN_LEN} to {SPEC_ID_MAX_LEN} characters, for example PWRESET"
        )
    folder = project.specs_dir / spec_id.lower()
    specs, _failures = load_specs(project)
    exists = f"spec {spec_id} already exists; run `specone next {spec_id}` or choose another ID"
    if folder.exists() or any(s.id == spec_id for s in specs):
        raise SpeconeError(exists)
    if state_path(project, spec_id).exists():
        raise SpeconeError(f"a state file for {spec_id} already exists")
    named = configured_apps(project)
    _check_app(args.app, named)  # E2E-FIXES-AC07, as `specone adopt --app`
    owner = args.owner or _user(project.root)
    app = args.app
    note = ""
    if app is None:
        app = named[0] if len(named) == 1 else ""
        if len(named) > 1:
            note = (
                f"\nnote: this project has several apps ({', '.join(named)}); "
                "set `app:` in the spec (or pass --app), else no app knowledge is loaded"
            )
    # An AC ID uses the spec ID without its `.<n>` suffix (D0010, recheck round 3).
    text = SPEC_TEMPLATE.replace("{{ID}}-AC", root_id(spec_id) + "-AC")
    for key, value in (
        ("ID", spec_id),
        ("TITLE", title),
        ("OWNER", owner),
        ("APP", app),
        ("DATE", date.today().isoformat()),  # local date, as `specone amend`
    ):
        text = text.replace("{{" + key + "}}", value)
    path = folder / "spec.md"
    try:
        folder.mkdir(parents=True)
    except FileExistsError as exc:  # another `specone new` made it since the check
        raise SpeconeError(exists) from exc
    try:
        path.write_text(text, encoding="utf-8", newline="\n")
        create_state(project, spec_id, by=owner)
    except BaseException:
        with contextlib.suppress(OSError):  # each on its own: a spec file never
            path.unlink(missing_ok=True)  # written must not skip the folder (FIX-BATCH-SIX-AC02)
        with contextlib.suppress(OSError):
            folder.rmdir()
        raise
    data = {
        "id": spec_id,
        "file": relative(path, project.root),
        "state_file": relative(state_path(project, spec_id), project.root),
        "state": "draft",
        "lane": "full",
    }
    text = f"created {data['file']} (draft, full lane)"
    text += note or (
        f"\nnext: fill in the ACs, then `{cli_launcher(project)} state set {spec_id} spec_review`"
    )
    return Result("specone.new/1", data, 0, text)


def _user(root: Path) -> str:
    """Returns the owner name for a new spec (AC01).

    Args:
        root: The project root, where `git config` runs.

    Returns:
        `git config user.name` when set, else the login name, else `unknown`.
    """
    name = secrets.git_text(root, "config", "user.name")
    if name:
        return name
    try:
        return getpass.getuser() or "unknown"
    except (OSError, KeyError):
        return "unknown"


def run_lane(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone lane <id> quick|full` (AC02).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.lane/1` result: exit 1 when quick is refused.
    """
    if args.check and args.lane != "quick":
        raise UsageError("--check works with the quick lane only")
    spec = find_spec(project, args.id)
    spec_id = cast(str, spec.id)
    state = load_state(project, spec_id)
    previous = state["lane"]
    changed = acs_to_approve(spec, state)
    data: dict[str, Any] = {
        "id": spec_id,
        "lane": previous,
        "previous_lane": previous,
        "changed_acs": changed,
        "exceeded": [],
        "refusals": [],
        "moved_to": None,
        "state": state["state"],
        "exceeded_size": exceeded_size(project, spec, args.estimated_files),
        "check": bool(args.check),
        "limits": [],
    }
    size_lines = [
        f"size warning: {e['limit']} = {e['max']}, the spec has {e['actual']}; "
        "consider splitting it"
        for e in data["exceeded_size"]
    ]
    if args.check:
        return _quick_check(project, spec, data, changed, size_lines)
    if args.lane == "quick":

        def too_late(now: str) -> Result:
            refusal = Refusal(
                "lane_too_late",
                f"the quick lane is only for specs before implementing; {spec_id} is {now}",
                False,
            )
            data.update(refusals=[refusal.to_dict()], state=now)
            return _lane_result(data, 1, f"refused: {refusal.message}", size_lines)

        def set_quick(now: StateData) -> None:
            if now["state"] in QUICK_STATES:  # again, under the state lock
                _set_lane(now, "quick", args.by)

        if state["state"] not in QUICK_STATES:
            return too_late(state["state"])
        limits = (
            (
                "quick.max_acs",
                config_int(project, "quick", "max_acs", QUICK_DEFAULTS["max_acs"]),
                len(changed),
            ),
            (
                "quick.max_apps",
                config_int(project, "quick", "max_apps", QUICK_DEFAULTS["max_apps"]),
                len(spec.list_field("app")),
            ),
            (
                "quick.max_files",
                config_int(project, "quick", "max_files", QUICK_DEFAULTS["max_files"]),
                _max_files_actual(project, spec, args.estimated_files),
            ),
        )
        exceeded = [
            {"limit": name, "max": most, "actual": actual}
            for name, most, actual in limits
            if actual is not None and actual > most
        ]
        if exceeded:
            data["exceeded"] = exceeded
            lines = [f"exceeded {e['limit']}: {e['actual']} > {e['max']}" for e in exceeded]
            return _lane_result(data, 1, "\n".join(lines), size_lines)
        written = update_state(project, spec_id, set_quick)
        if written["state"] not in QUICK_STATES:
            data["lane"] = written["lane"]
            return too_late(written["state"])
        data.update(lane="quick", state=written["state"])
        return _lane_result(data, 0, f"{spec_id}: quick lane", size_lines)
    if previous == "quick" and state["state"] in ("implementing", "verifying"):
        outcome = apply_move(
            project,
            spec,
            "approved",
            by=args.by,
            note=LANE_SWITCH_NOTE,
            via="lane",
            check_guards=False,
            mutate=lambda s: s.update(lane="full"),
        )
        if not outcome.moved:  # the state moved on since it was read
            data.update(
                lane=outcome.state["lane"],
                state=outcome.state["state"],
                refusals=[r.to_dict() for r in outcome.refusals],
            )
            why = "; ".join(r.message for r in outcome.refusals)
            return _lane_result(data, 1, f"refused: {why}", size_lines)
        data.update(lane="full", moved_to="approved", state=outcome.state["state"])
        return _lane_result(
            data, 0, f"{spec_id}: full lane, moved back to approved to plan", size_lines
        )
    written = update_state(project, spec_id, lambda s: _set_lane(s, "full", args.by))
    data.update(lane="full", state=written["state"])
    return _lane_result(data, 0, f"{spec_id}: full lane", size_lines)


def _max_files_actual(project: Project, spec: Spec, estimated: int | None) -> int | None:
    """Returns the larger of the estimate and the branch's changed files (AC02).

    The branch's files count only on the spec's own branch (AC09's names); on
    any other branch they are not this spec's work.

    Args:
        project: The project.
        spec: The spec.
        estimated: The `--estimated-files` value, or None.

    Returns:
        The count checked against `quick.max_files`, or None when neither is known.
    """
    found = None
    current = secrets.git_text(project.root, "branch", "--show-current")
    if current in spec_branches(cast(str, spec.id)):
        found = branch_files(project, spec)
    counts = [n for n in (estimated, None if found is None else len(found)) if n is not None]
    return max(counts) if counts else None


def _set_lane(state: dict[str, Any], lane: str, by: str) -> None:
    """Sets the lane and records a real change in the history (AC02).

    Args:
        state: The state to change in place.
        lane: The new lane.
        by: Who changes it.
    """
    if state["lane"] == lane:
        return
    state["lane"] = lane
    state["history"].append(
        {
            "from": state["state"],
            "to": state["state"],
            "at": now_iso(),
            "by": secrets.mask_secret_values(by),
            "note": f"lane {lane}",
            "rework": False,
            "forced": False,
        }
    )


def branch_files(project: Project, spec: Spec) -> list[str] | None:
    """Lists the files changed on the branch since its start (AC08, BRANCH-BASE-AC02).

    Committed, staged, unstaged and untracked changes count; `.specone/**` and
    the spec's own folder do not.

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The root-relative paths, or None outside git or with no start.
    """
    from specone.context import changed_files  # context imports this module

    current = secrets.git_text(project.root, "branch", "--show-current")
    names = spec_branches(str(spec.id))
    other = None
    if current not in names:  # HARDENING-AC04: the spec's branch by its ref
        other = next(
            (
                f"refs/heads/{n}"
                for n in names
                if secrets.git_text(project.root, "rev-parse", "--verify", "-q", f"refs/heads/{n}")
            ),
            None,
        )
    start = branch_start(project, str(spec.id), other or "HEAD")  # BRANCH-BASE-AC02, AC03
    if start is None:
        return None
    base = start[0]
    if other is None:
        return outside_spec_folder(spec, changed_files(project, base))
    out = secrets.git(project.root, "diff", "--name-only", "-z", "--relative", base, other)
    found = [os.fsdecode(raw) for raw in (out or b"").split(b"\0") if raw]
    specs = relative(project.specs_dir, project.root)
    kept = [p for p in found if not not_feature_file(p, specs)]
    return outside_spec_folder(spec, sorted(kept))


# `dirty_feature_files` when git fails inside a repository (review F11).
DIRTY_UNKNOWN = "(unknown: git status failed)"
# `dirty_feature_files` when git resolves another work tree than the project,
# as with GIT_DIR or GIT_WORK_TREE set (review F15/F18/F20).
DIRTY_OTHER_TREE = "(unknown: git resolves another work tree)"


def dirty_feature_files(project: Project, spec: Spec) -> list[str] | None:
    """Lists the uncommitted, untracked and index-hidden feature files (AC03, D0051 A2).

    Tracked files flagged skip-worktree or assume-unchanged count when their
    content differs from HEAD (review F10a, F13). The AC08 filter applies
    (`.specone/**` and caches do not count; lock files do), and so does the
    spec's own folder, whose record files specone writes. Other specs'
    record files are left out too, unless one of the spec's own `code` or
    `tests` entries matches them; the old path of a rename counts
    (SHARED-TREE-AC01, AC02).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The root-relative paths; `[DIRTY_UNKNOWN]` when git fails inside a
        repository and `[DIRTY_OTHER_TREE]` when it resolves another work
        tree, so the state is never taken as clean; None outside git.
    """
    from specone.context import rename_origins, uncommitted_files  # context imports this module
    from specone.map import own_entry_globs  # map imports this module

    found = outside_spec_folder(spec, uncommitted_files(project))
    if not found or DIRTY_UNKNOWN in found or DIRTY_OTHER_TREE in found:
        return found
    origins = rename_origins(project)
    if origins is None:
        return [DIRTY_UNKNOWN]
    specs = relative(project.specs_dir, project.root)
    extra = outside_spec_folder(spec, [p for p in origins if not not_proof_file(p, specs)]) or []
    own = own_entry_globs(spec)
    return sorted(
        {
            name
            for name in [*found, *extra]
            if any(glob.fullmatch(name) for glob in own) or not _record_file(project, spec, name)
        }
    )


def _record_file(project: Project, spec: Spec, name: str) -> bool:
    """Tells whether an uncommitted path is another spec's record file (SHARED-TREE-AC01).

    The same set as `_shared_file` (DONE-SHARED-FILES-AC01) without the state
    files, which never count: another spec's `review.sarif`, `pr.md`,
    `changes/<name>.md` (one level), and its `spec.md` when the working
    copy's AC and test-field hashes equal those at HEAD. With `specs_dir`
    `.`, a folder counts only when HEAD holds its `spec.md` (review F8).

    Args:
        project: The project.
        spec: The spec whose dirty list is computed.
        name: A project-relative POSIX path from `git status`.

    Returns:
        True for a record file; False for anything else, also for a `spec.md`
        that HEAD does not hold or whose working copy cannot be read or parsed.
    """
    kind = _batch_kind(project, spec, name)
    if kind is None or kind == "own-spec":
        return False
    folder = name.split("/")[-3 if kind == "change" else -2]
    at_root = relative(project.specs_dir, project.root).strip("/") in ("", ".")
    if at_root and secrets.git(project.root, "cat-file", "-e", f"HEAD:./{folder}/spec.md") is None:
        return False
    if kind == "spec":
        head = _spec_hashes(project, name, "HEAD")
        return head is not None and head == _working_spec_hashes(project, name)
    return True


def _working_spec_hashes(
    project: Project, name: str
) -> tuple[dict[str, str], dict[str, str]] | None:
    """The AC and test-field hashes of a working-copy `spec.md`, or None when unknown."""
    path = project.root / name
    try:
        text = secrets.read_bounded(path, MAX_SPEC_BYTES).decode("utf-8")
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    parsed = parse_spec(text, path, project.root)
    if parsed.frontmatter_error is not None:
        return None
    return (ac_hashes(parsed), test_field_hashes(parsed))


def outside_spec_folder(spec: Spec, found: list[str] | None) -> list[str] | None:
    """Drops the paths inside the spec's own folder (None stays None)."""
    if found is None:
        return None
    folder = Path(spec.rel_path).parent.as_posix() + "/"
    return [p for p in found if not p.startswith(folder)]


def _quick_check(
    project: Project,
    spec: Spec,
    data: dict[str, Any],
    changed: list[str],
    size_lines: list[str],
) -> Result:
    """Runs `specone lane <id> quick --check` (AC08): reports, changes nothing.

    Args:
        project: The project.
        spec: The spec.
        data: The payload so far.
        changed: The changed AC IDs.
        size_lines: The size warning lines.

    Returns:
        The `specone.lane/1` result: exit 1 when a limit is exceeded.
    """
    files = branch_files(project, spec)
    limits: list[dict[str, Any]] = [
        {
            "limit": f"quick.{key}",
            "max": config_int(project, "quick", key, QUICK_DEFAULTS[key]),
            "actual": actual,
        }
        for key, actual in (
            ("max_acs", len(changed)),
            ("max_apps", len(spec.list_field("app"))),
            ("max_files", None if files is None else len(files)),
        )
    ]
    exceeded = [x for x in limits if x["actual"] is not None and x["actual"] > x["max"]]
    data.update(limits=limits, exceeded=exceeded)
    lines = [
        f"{x['limit']}: {'unknown' if x['actual'] is None else x['actual']} of {x['max']}"
        + ("  EXCEEDED" if x in exceeded else "")
        for x in limits
    ]
    return _lane_result(data, 1 if exceeded else 0, "\n".join(lines), size_lines)


def _lane_result(data: dict[str, Any], code: int, text: str, size_lines: list[str]) -> Result:
    """Builds the `specone.lane/1` result with the size warnings (AC07).

    Args:
        data: The payload.
        code: The exit code (the size check never changes it).
        text: The text output.
        size_lines: One warning line per exceeded `[size]` limit.

    Returns:
        The result.
    """
    return Result("specone.lane/1", data, code, "\n".join([text, *size_lines]))


def _kill_group(proc: subprocess.Popen[bytes], mark: str) -> None:
    """Kills a process and every process it started.

    POSIX stops the process group, kills every process of the run that
    `_run_processes` finds (a descendant, or one that carries the run's `mark`
    in its environment after its parent exited, also in its own group or
    session), then kills the group (CLI-WORKFLOW-AC10); Windows kills the process tree
    with `taskkill /T`, since killing `cmd.exe` alone would leave the test
    command running (CLI-WINDOWS-AC03).

    Args:
        proc: The process started by `_execute`.
        mark: The `NAME=1` environment entry every process of the run inherits.
    """
    if sys.platform == "win32":
        taskkill = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "taskkill.exe"
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(  # noqa: S603 - fixed absolute program and arguments
                [str(taskkill), "/F", "/T", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
        proc.kill()
    else:
        with contextlib.suppress(OSError):  # a stopped group starts nothing new
            os.killpg(proc.pid, signal.SIGSTOP)
        deadline = _run_clock() + KILL_BUDGET_S
        for _sweep in range(KILL_SWEEPS):
            left = deadline - _run_clock()
            if left <= 0:
                break
            stray = _run_processes(proc.pid, mark, left)
            for pid in stray:
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGKILL)
            if not stray:
                break
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)


def _run_processes(root: int, mark: str, limit: float) -> set[int]:
    """Finds the live processes of a run (CLI-WORKFLOW-AC10).

    A process counts when it is below `root` in one `ps` snapshot, or when
    its environment has `mark` (read with `ps -E` on macOS, from
    `/proc/<pid>/environ` on Linux), which also finds a process whose
    parent exited. A `ps` that cannot run or takes too long counts as an
    empty listing, so Linux still finds the marked processes
    (TIMEOUT-SWEEP-AC01).

    Args:
        root: The ID of the process `_execute` started.
        mark: The run's `NAME=1` environment entry.
        limit: Seconds left for the sweeps. On Linux `ps` gets half of them, so
            that a hanging `ps` leaves time for the search by mark, the kill
            and another sweep; elsewhere `ps` is the only source and gets all.

    Returns:
        The process IDs, without specone's own.
    """
    ps = shutil.which("ps") or "/bin/ps"
    argv = [ps, "-A", "-o", "pid=", "-o", "ppid="]
    if sys.platform == "darwin":
        argv = [ps, "-A", "-E", "-ww", "-o", "pid=", "-o", "ppid=", "-o", "command="]
    try:
        listing = subprocess.run(  # noqa: S603 - fixed program and arguments
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=limit / 2 if sys.platform == "linux" else limit,
            check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        listing = ""
    children: dict[int, list[int]] = {}
    found: set[int] = set()
    for line in listing.splitlines():
        fields = line.split(maxsplit=2)
        if len(fields) < 2 or not (fields[0].isdigit() and fields[1].isdigit()):
            continue
        children.setdefault(int(fields[1]), []).append(int(fields[0]))
        if len(fields) == 3 and mark in fields[2].split():
            found.add(int(fields[0]))
    if sys.platform == "linux":
        found |= _marked_linux(mark)
    todo = [root]
    while todo:
        for child in children.get(todo.pop(), []):
            if child not in found:
                found.add(child)
                todo.append(child)
    found.discard(os.getpid())
    return found


def _marked_linux(mark: str) -> set[int]:
    """Lists the Linux processes whose environment has `mark` (CLI-WORKFLOW-AC10).

    Args:
        mark: The run's `NAME=1` environment entry.

    Returns:
        The process IDs this user may read.
    """
    needle = mark.encode()
    found: set[int] = set()
    with contextlib.suppress(OSError):
        for entry in Path("/proc").iterdir():
            if entry.name.isdigit():
                with contextlib.suppress(OSError):
                    if needle in (entry / "environ").read_bytes().split(b"\0"):
                        found.add(int(entry.name))
    return found


def _run_clock() -> float:
    """Returns seconds on a clock that keeps counting while the computer sleeps.

    `time.monotonic` stops during sleep on macOS (`mach_absolute_time`) and
    Linux (`CLOCK_MONOTONIC`), so a timeout on it can last hours of real time
    (CLI-WORKFLOW-AC10). Windows' `time.monotonic` already counts sleep.

    Returns:
        The clock reading in seconds.
    """
    if sys.platform == "darwin":
        return time.clock_gettime(time.CLOCK_MONOTONIC)
    if sys.platform == "linux":
        return time.clock_gettime(time.CLOCK_BOOTTIME)
    return time.monotonic()  # pragma: no cover - Windows


def _wait(proc: subprocess.Popen[bytes], timeout: int) -> bool:
    """Waits for a process until `timeout` seconds of real time have passed.

    Args:
        proc: The process.
        timeout: The limit in seconds, counted on `_run_clock` (CLI-WORKFLOW-AC10).

    Returns:
        True when the limit passed first.
    """
    deadline = _run_clock() + timeout
    while (left := deadline - _run_clock()) > 0:
        try:
            proc.wait(timeout=min(left, WAIT_STEP_S))
        except subprocess.TimeoutExpired:
            continue
        return False
    return True


def _execute(command: str, cwd: Path, timeout: int) -> tuple[int | None, bool, str]:
    """Runs a shell command in a new process group.

    stdin is empty, and only the last `OUTPUT_BUFFER_BYTES` of output are
    kept in memory. A grandchild that keeps the output pipe open cannot hold
    the run past the timeout (plus `OUTPUT_GRACE_S`).

    Args:
        command: The shell command.
        cwd: The folder to run in.
        timeout: Seconds before the whole group is killed.

    Returns:
        (exit code or None, timed out, combined output tail).

    Raises:
        SpeconeError: When the command cannot be started.
    """
    # CLI-WORKFLOW-AC10: every process of the run inherits this entry, so the
    # timeout finds one that left the group and lost its parent.
    name = f"SPECONE_TESTRUN_{os.urandom(8).hex()}"
    mark = f"{name}=1"
    kwargs: dict[str, Any] = {"env": {**os.environ, name: "1"}}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined,unused-ignore]
    else:
        kwargs["start_new_session"] = True
    try:
        proc = subprocess.Popen(  # noqa: S602 - the user's own test command (AC04)
            command,
            shell=True,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            **kwargs,
        )
    except OSError as err:
        raise SpeconeError(f"cannot run the test command: {err}") from err
    stdout = cast(IO[bytes], proc.stdout)
    tail = bytearray()

    def pump() -> None:
        with stdout:  # closed once the output ends, even after the grace (TEST-HYGIENE-AC04)
            for chunk in iter(lambda: stdout.read1(1 << 16), b""):  # type: ignore[attr-defined]
                tail.extend(chunk)
                del tail[:-OUTPUT_BUFFER_BYTES]

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    try:
        timed_out = _wait(proc, timeout)
        if timed_out:
            _kill_group(proc, mark)
            proc.wait()
    except KeyboardInterrupt:
        _kill_group(proc, mark)
        raise
    reader.join(OUTPUT_GRACE_S)
    output = bytes(tail).decode("utf-8", errors="replace")
    return (None if timed_out else proc.returncode), timed_out, output


NOT_RUN_EXIT_CODES = (126, 127, 9009)  # 9009: Windows cmd
# The shell's words for a command that could not start (AC04, D0051 A10).
# bash: `command not found`, `cd: x: No such file or directory`; dash:
# `sh: 1: x: not found`, `cd: can't cd to x`; Windows cmd: `is not recognized
# as an internal or external command` (review F1/F12). make's missing
# target: GNU make and gmake `No rule to make target`, BSD make and nmake
# (U1073) `don't know how to make` (owner 2026-12-23).
NOT_STARTED_RE = re.compile(
    r"command not found|\bcd: .*: No such file or directory"
    r"|\bNo rule to make target\b|\bdon't know how to make\b"
    r"|^\S+: \d+: [^:\n]+: not found$|\bcan't cd to\b"
    r"|is not recognized as an internal or external command"
    r"|The system cannot find the path specified\.",
    re.MULTILINE,
)
# A run that failed before any test ran (AC04): pytest exit codes 2-5
# (interrupted, internal error, usage error, no tests), and the output of a
# collection or import error. The same signatures as the implement skill.
PYTEST_RE = re.compile(r"(?<![\w-])pytest(?![\w-])")
PYTEST_COLLECTION_EXITS = (2, 3, 4, 5)
COLLECTION_SIGNATURES = (
    "ERROR collecting",
    "errors during collection",
    "Failed to import test module",
    "Cannot find module",
    "ERR_MODULE_NOT_FOUND",
    "Test suite failed to run",
    # FRONTEND-READY-AC04: Vitest and Jest files that could not load.
    "Failed to load url",
    "Failed to parse source for import analysis",
    "Transform failed",
    "No test suite found in file",
    # GO-STACK-AC02: a Go package that did not build or set up.
    "[build failed]",
    "[setup failed]",
    # FIX-BATCH-FOUR-AC04: unittest, jest and vitest runs that found no tests.
    "NO TESTS RAN",
    "No tests found",
    "No test files found",
)
# FIX-BATCH-FOUR-AC04: the summary line of a runner that ran its tests: pytest,
# unittest, jest or vitest, and a go package line; CRLF line ends allowed.
RUNNER_SUMMARY_RE = re.compile(
    r"^=+ [^\n]* in \d+(?:\.\d+)?s\b[^\n]*=\r?$"
    r"|^Ran \d+ tests? in "
    r"|^[ \t]*(?:Tests:|Test Files\b)"
    r"|^(?:ok|FAIL)\t\S",
    re.MULTILINE,
)
# GO-STACK-AC02: a failing Go run that found no tests is a collection error
# unless some test ran and failed (`--- FAIL:`), as in a multi-package run.
GO_NO_TESTS = ("[no test files]", "no tests to run")
GO_TEST_FAILED = "--- FAIL:"
# Tests ran and failed without a `--- FAIL:` line: a package FAIL line or a panic.
GO_RAN_FAILED_RE = re.compile(r"^(?:FAIL\b|panic:)", re.MULTILINE)
# A test file that does not compile (recheck round 2 B2): unittest loading a
# module by name, or node loading a CommonJS or ES module. A SyntaxError thrown
# inside a test (JSON.parse) has neither frame, so it still counts as red.
LOAD_ERROR_RE = re.compile(
    r'unittest[\\/]loader\.py", line \d+, in loadTestsFromNames?\b'
    r"|^\s*at (?:wrapSafe|compileSourceTextModule) \(node:internal/"
    # A SyntaxError right after a Vitest file-level header (FRONTEND-READY-AC04).
    r"|^[ \t]*FAIL[ \t]+(\S+)[ \t]+\[[ \t]*\1[ \t]*\][ \t]*\r?\n[ \t]*SyntaxError\b",
    re.MULTILINE,
)


def go_tests_failed(output: str) -> bool:
    """Tells whether Go output shows tests that ran and failed (GO-STACK-AC02).

    Args:
        output: The kept output.

    Returns:
        True for a `--- FAIL:` line, a line starting `FAIL` or a `panic:` line.
    """
    return GO_TEST_FAILED in output or bool(GO_RAN_FAILED_RE.search(output))


def collection_error(command: str, exit_code: int | None, output: str) -> bool:
    """Tells whether a failing run stopped at collection or import (AC04).

    Args:
        command: The test command.
        exit_code: Its exit code (None when it timed out).
        output: The kept output.

    Returns:
        True for pytest exit 2-5, or a failing run whose output shows a
        collection or import error, or a Go run that found no tests and has
        no `--- FAIL:`, package `FAIL` or `panic:` line (GO-STACK-AC02).
    """
    if exit_code in (None, 0) or exit_code in NOT_RUN_EXIT_CODES:
        return False
    if PYTEST_RE.search(command) and exit_code in PYTEST_COLLECTION_EXITS:
        return True
    if any(sig in output for sig in GO_NO_TESTS) and not go_tests_failed(output):
        return True
    return any(sig in output for sig in COLLECTION_SIGNATURES) or bool(LOAD_ERROR_RE.search(output))


def not_started(exit_code: int | None, output: str) -> bool:
    """Tells whether the test command could not start (AC04, D0051 A10).

    Args:
        exit_code: Its exit code (None when it timed out).
        output: The kept output.

    Returns:
        True for exit 126, 127 or 9009, or a non-zero exit whose output names
        a missing command or folder and has no runner summary line
        (FIX-BATCH-FOUR-AC04).
    """
    if exit_code in NOT_RUN_EXIT_CODES:
        return True
    return (
        exit_code != 0
        and bool(NOT_STARTED_RE.search(output))
        and not RUNNER_SUMMARY_RE.search(output)
    )


def _run_notes(state: StateData, record: dict[str, Any], not_run: bool) -> list[str]:
    """Explains a run in the text output.

    Covers a command that never ran, a red run that passed, and runs that
    will not count for the red-before-green guard (AC05).
    """
    notes: list[str] = []
    phase, command = record["phase"], record["command"]
    if not_run:
        notes.append(
            f"the test command could not run (exit {record['exit_code']}: command not found, "
            f"not executable or a missing folder): `{command}`; this is not a failing test. "
            "Install the runner, set `test` in the spec's front matter or under [[apps]] "
            "in .specone/config.toml, or pass --cmd"
        )
    elif record.get("collection_error"):  # any phase (FRONTEND-READY-AC04)
        notes.append(
            "the tests did not run: a collection or import error, not a failing test; "
            "fix the test file or its imports, then run red again"
        )
    elif phase == "red" and record["exit_code"] == 0:
        notes.append("the tests passed on the current code; a red run must fail first")
    if state["state"] != "implementing":
        notes.append(
            f"not counted for red-then-green: the spec is in {state['state']}; "
            "only runs after it enters implementing count"
        )
        return notes
    start = implementing_start(state)
    reds = [
        r
        for r in state.get("runs", [])
        if r.get("phase") == "red"
        and r.get("matched")
        and isinstance(r.get("move_index"), int)
        and r["move_index"] >= start
    ]
    if phase == "green" and not reds:
        notes.append(
            "no failing red run yet since entering implementing; this green run counts "
            "only after one"
        )
    elif phase == "green" and reds and not same_run(reds[-1], record) and "scope" not in record:
        notes.append(
            f"the green command differs from the red run's command `{reds[-1].get('command')}`"
        )
    return notes


# Files a test runner loads by itself (HARDENING-AC02).
LOADER_NAMES = ("conftest.py", "pytest.ini", "setup.cfg", "tox.ini")
LOADER_PREFIXES = ("vitest.setup.", "jest.setup.", "vitest.config.", "jest.config.")
TEST_FOLDERS = ("test", "tests", "__tests__")


def is_loader(rel: str) -> bool:
    """Tells whether a path is a file a test runner loads (HARDENING-AC02)."""
    parts = rel.split("/")
    name = parts[-1]
    if name in LOADER_NAMES or name.startswith(LOADER_PREFIXES):
        return True
    return name == "__init__.py" and len(parts) > 1 and parts[-2] in TEST_FOLDERS


def ignored_loaders(project: Project) -> list[str]:
    """Lists the git-ignored files a test runner loads (HARDENING-AC02).

    Ignored folders come back from git as one entry each; every one is looked
    into (up to `MAX_IGNORED_FOLDERS`) unless it is a virtual environment,
    `node_modules`, build output or a cache (`HEAVY_FOLDERS`).

    Args:
        project: The project.

    Returns:
        Sorted root-relative paths; empty outside git.
    """
    out = secrets.git(
        project.root,
        "ls-files",
        "-z",
        "--others",
        "--ignored",
        "--exclude-standard",
        "--directory",
    )
    names = [os.fsdecode(raw) for raw in (out or b"").split(b"\0") if raw]
    found = {n for n in names if not n.endswith("/") and is_loader(n)}
    # An ignored folder is looked into, unless it is a virtual environment,
    # node_modules, build output or a cache.
    folders = [n for n in names if n.endswith("/") and not _heavy(n)][:MAX_IGNORED_FOLDERS]
    for folder in folders:
        inner = secrets.git(
            project.root,
            "ls-files",
            "-z",
            "--others",
            "--ignored",
            "--exclude-standard",
            "--",
            folder,
        )
        found.update(
            n
            for n in (os.fsdecode(raw) for raw in (inner or b"").split(b"\0") if raw)
            if is_loader(n) and not any(_heavy(part + "/") for part in n.split("/")[:-1])
        )
    return sorted(found)


# At most this many ignored folders are looked into per run (documented in
# docs/cli-json.md), so a tree of many ignored folders stays fast.
MAX_IGNORED_FOLDERS = 200
HEAVY_FOLDERS = frozenset(
    {
        "node_modules",
        ".venv",
        "venv",
        "dist",
        "build",
        ".next",
        ".nuxt",
        "__pycache__",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "site-packages",
        ".cache",
    }
)


def _heavy(folder: str) -> bool:
    """Tells whether an ignored folder is one the loader check never looks into."""
    return folder.rstrip("/").rsplit("/", 1)[-1] in HEAVY_FOLDERS


def command_sha256(command: str) -> str:
    """Returns the sha256 hex digest of the stripped raw command (RUN-HASH-AC01).

    Only space, tab and newline are stripped: other characters Python counts
    as whitespace are part of the command the shell runs. `surrogateescape`
    keeps undecodable bytes from the shell hashable.
    """
    return hashlib.sha256(command.strip(" \t\n").encode("utf-8", "surrogateescape")).hexdigest()


# RUN-SCOPE-AC01: a narrowed command longer than this runs the whole `test`.
NARROW_MAX_CHARS = 8000
_ENV_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.S)
_PYTHON = ("python", "python3")
_CMD_SPECIAL = frozenset('&|<>^%!"()')


def _runner_kind(words: list[str]) -> str | None:
    """Names the known runner of a split `test` command (RUN-SCOPE Constraints).

    Args:
        words: The command's words after its leading `NAME=value` words.

    Returns:
        `files` (add the paths), `go` (replace `./...`) or None when unknown.
    """
    if words[:1] == ["pytest"]:
        rest = words[1:]
    elif len(words) >= 3 and words[0] in _PYTHON and words[1:3] == ["-m", "pytest"]:
        rest = words[3:]
    elif len(words) == 3 and words[0] in _PYTHON and words[1:3] == ["-m", "unittest"]:
        return "files"
    elif words == ["go", "test", "./..."]:
        return "go"
    elif words in (["npx", "jest"], ["npx", "vitest", "run"], ["jest"], ["vitest", "run"]):
        return "files"
    else:
        return None
    return "files" if all(word.startswith("-") for word in rest) else None


def narrow_command(test: str, files: list[str]) -> str | None:
    """Adds the spec's test files to a known runner command (RUN-SCOPE-AC01).

    Args:
        test: The app's `test` command.
        files: The spec's test files, relative to the app folder, POSIX.

    Returns:
        The narrowed command, or None when the runner is unknown, there is no
        file, or the result is longer than `NARROW_MAX_CHARS`.
    """
    kind = _runner_kind_of(test)
    if kind is None:
        return None
    # Only files of the runner's language: a Python runner never gets a `.spec.ts`.
    suffixes = _RUNNER_SUFFIXES[_runner_language(test)]
    paths = sorted({f for f in files if f.endswith(suffixes)})
    if not paths:
        return None
    base = test.rstrip()
    if kind == "go":
        base = base.removesuffix("./...").rstrip()
        paths = sorted({"./" + d if (d := posixpath.dirname(f)) else "." for f in paths})
    # A path read as an option or argument file, or one cmd.exe would read as an operator, is
    # never added: the whole `test` runs instead (RUN-SCOPE-AC01 security).
    if any(p.startswith(("-", "@")) or (os.name == "nt" and _CMD_SPECIAL & set(p)) for p in paths):
        return None
    quoted = subprocess.list2cmdline(paths) if os.name == "nt" else shlex.join(paths)
    narrowed = f"{base} {quoted}"
    return narrowed if len(narrowed) <= NARROW_MAX_CHARS else None


def narrowed_test(project: Project, spec: Spec) -> str | None:
    """Returns the app's `test` narrowed to the spec's test files (RUN-SCOPE-AC01).

    Args:
        project: The project.
        spec: The spec.

    Returns:
        The narrowed command; None when the spec sets its own `test`, the app
        has no `test` or an unknown runner, or no test file inside the app
        folder names one of the spec's AC IDs.
    """
    app = app_for(project, spec)
    test = app.get("test") if app else None
    if spec_test(spec) or not isinstance(test, str) or not test.strip() or app is None:
        return None
    if _runner_kind_of(test) is None:
        return None
    own = {ac.id for ac in spec.acs if ac.id is not None}
    app_path = app.get("path")
    folder = posixpath.normpath(app_path) if isinstance(app_path, str) and app_path else "."
    prefix = "" if folder == "." else folder + "/"
    specs, _failures = load_specs(project)
    scan = scan_tests(project, specs)
    files = {
        mention.file.removeprefix(prefix)
        for mention in scan.mentions
        if mention.ac_id in own and mention.file.startswith(prefix)
    }
    return narrow_command(test, sorted(files))


_RUNNER_SUFFIXES = {
    "python": (".py",),
    "go": ("_test.go",),
    "js": (".js", ".jsx", ".ts", ".tsx"),
}


def _runner_language(test: str) -> str:
    """The language of a known runner's test files: python, go or js (RUN-SCOPE-AC01)."""
    first = (_runner_words(test) or [""])[:1]
    if first == ["go"]:
        return "go"
    return "python" if first[0] in ("pytest", *_PYTHON) else "js"


def _runner_words(test: str) -> list[str] | None:
    """The words of a `test` command after its leading `NAME=value` words, or None."""
    lexer = shlex.shlex(test, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        words = list(lexer)
    except ValueError:
        return None
    while words and _ENV_WORD_RE.fullmatch(words[0]):
        words = words[1:]
    return words


def _runner_kind_of(test: str) -> str | None:
    """Names the known runner of a raw `test` command, or None (RUN-SCOPE Constraints).

    Shell operators (`;`, `&`, `|`, `<`, `>`, `(`, `)`) and `#` are words of
    their own, so a command list, a redirect or a comment is never a known
    runner and nothing is appended after them.
    """
    words = _runner_words(test)
    return None if words is None else _runner_kind(words)


def run_testrun(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone testrun` (AC04).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.testrun/1` result: exit 0 when the result matches the phase.

    Raises:
        UsageError: When there is no test command, or `--cmd` is blank.
        SpeconeError: For a red or green run outside implementing (E2E-FIXES-AC07).
    """
    spec = find_spec(project, args.id)
    spec_id = cast(str, spec.id)
    app = app_for(project, spec)
    if args.skip_proven and args.phase == "red":
        raise UsageError("--skip-proven works with --phase green or verify only")
    if args.cmd is not None and not args.cmd.strip():  # INPUT-ROBUST-AC06
        raise UsageError(
            "--cmd is empty: give a test command, or leave out --cmd to use the spec's or "
            "app's test command"
        )
    current = load_state(project, spec_id)["state"]
    if args.phase in ("red", "green") and current != "implementing":  # E2E-FIXES-AC07
        raise SpeconeError(
            f"red and green runs count only in implementing; the spec is in {current}"
        )
    command = args.cmd or spec_test(spec) or (app.get("test") if app else None)
    scope: str | None = None
    green_skip = args.skip_proven and args.phase == "green"
    resolved = spec_scoped_test(project, spec) if args.phase in ("red", "green") else None
    if green_skip:
        # GREEN-ONCE-AC01: the full test command other specs can share; never narrowed.
        command = args.cmd or (app.get("test") if app else None) or spec_test(spec)
        # RUN-SCOPE-AC01, AC05: a narrowed or resolved `--cmd` keeps its scope.
        spec_cmds = (resolved, narrowed_test(project, spec))
        if args.cmd and any(
            c is not None and command_sha256(args.cmd) == command_sha256(c) for c in spec_cmds
        ):
            scope = "spec"
    elif resolved is not None and not args.cmd and not spec_test(spec):  # RUN-SCOPE-AC05
        command, scope = resolved, "spec"
    elif resolved is not None and args.cmd and command_sha256(args.cmd) == command_sha256(resolved):
        scope = "spec"
    elif args.phase in ("red", "green") and isinstance(command, str):  # RUN-SCOPE-AC01, AC03
        narrowed = narrowed_test(project, spec)
        if narrowed is not None and not args.cmd:
            command, scope = narrowed, "spec"
        elif narrowed is not None and command_sha256(command) == command_sha256(narrowed):
            scope = "spec"
    if not isinstance(command, str) or not command.strip():
        name = app.get("name", "(none)") if app else "(none)"
        raise UsageError(
            f"no test command for app '{name}': set `test:` in the spec, [[apps]].test in "
            ".specone/config.toml, or pass --cmd"
        )
    app_path = app.get("path") if app else None
    cwd = project.root / app_path if isinstance(app_path, str) and app_path else project.root
    if not cwd.is_dir() or not cwd.resolve().is_relative_to(project.root):
        raise SpeconeError(f"app path {app_path!r} is not a folder inside the project")
    green_reuse = green_skip
    reuse_note = _reuse_check(args, project, spec, app, command, cwd, green_reuse)
    if isinstance(reuse_note, Result):
        return reuse_note
    commit = secrets.git_text(project.root, "rev-parse", "HEAD")
    # specone's own runtime files are left out, so `dirty` reflects the code only.
    dirty = dirty_feature_files(project, spec)
    with contextlib.ExitStack() as run_lock:
        if dirty == [] and (green_reuse or (args.skip_proven and not green_skip)):
            # AGENT-LOOP-AC02: one run of a command per commit and folder at a time;
            # the lock is held until the run record is written.
            lock = _run_lock_path(project, commit, command, relative(cwd, project.root))
            try:
                run_lock.enter_context(locked(lock, wait=False))
            except SpeconeError:
                print("waiting for the same run in another process", file=sys.stderr, flush=True)
                run_lock.enter_context(locked(lock, wait=True))
            reuse_note = _reuse_check(args, project, spec, app, command, cwd, green_reuse)
            if isinstance(reuse_note, Result):
                return reuse_note
        return _run_and_record(
            args, project, spec, app, command, cwd, scope, green_skip, commit, dirty, reuse_note
        )


def _reuse_check(
    args: argparse.Namespace,
    project: Project,
    spec: Spec,
    app: dict[str, Any] | None,
    command: str,
    cwd: Path,
    green_reuse: bool,
) -> Result | str | None:
    """Reuses an earlier passing run instead of running (GREEN-ONCE, VERIFY-ONCE).

    Args:
        args: The parsed arguments.
        project: The project.
        spec: The spec.
        app: The spec's app, or None.
        command: The raw command.
        cwd: The folder the command runs in.
        green_reuse: A green `--skip-proven` run while implementing.

    Returns:
        The `specone.testrun/1` result when nothing needs to run; else why
        reuse was refused, for a note (or None).
    """
    spec_id = cast(str, spec.id)
    if green_reuse:
        # GREEN-ONCE-AC01, AC02: green runs only in implementing; spoiled runs are no proof.
        counted, _notes = drop_spoiled(project, load_state(project, spec_id))
        return _shared_proof(project, spec, command, relative(cwd, project.root), counted, "green")
    if not args.skip_proven or args.phase != "verify":
        return None
    # VERIFY-ONCE-AC03: a spoiled `proven_by` run is no proof here either.
    counted, _notes = drop_spoiled(project, load_state(project, spec_id))
    # FLOW-TRIM-AC04: the spec's `test`, else the app's, with or without `check`.
    own = spec_test(spec) or (app.get("test") if app else None)
    proof = (
        test_proven(project, spec, counted, own)
        if isinstance(own, str) and command_sha256(command) == command_sha256(own)
        else None
    )
    if proof is not None:
        data = {"id": spec_id, "skipped": "proven", "proof": proof}
        text = (
            f"{spec_id}: verify run skipped: a passing {proof.get('phase')} run of "
            f"`{proof.get('command')}` is at the current commit"
        )
        return Result("specone.testrun/1", data, 0, text)
    return _shared_proof(project, spec, command, relative(cwd, project.root), counted)


def _run_lock_path(project: Project, commit: str | None, command: str, cwd: str) -> Path:
    """Returns the run lock path `<git dir>/specone/runs/<sha256>` (AGENT-LOOP-AC02).

    Args:
        project: The project.
        commit: The HEAD commit.
        command: The raw command.
        cwd: The root-relative folder the command runs in.

    Returns:
        The path `state.locked` locks as `<path>.lock`, in this worktree's git dir.
    """
    git_dir = Path(secrets.git_text(project.root, "rev-parse", "--git-dir") or ".git")
    if not git_dir.is_absolute():
        git_dir = project.root / git_dir
    key = f"{commit or ''}\n{command_sha256(command)}\n{cwd}"
    return git_dir / "specone" / "runs" / hashlib.sha256(key.encode("utf-8")).hexdigest()


def _run_and_record(
    args: argparse.Namespace,
    project: Project,
    spec: Spec,
    app: dict[str, Any] | None,
    command: str,
    cwd: Path,
    scope: str | None,
    green_skip: bool,
    commit: str | None,
    dirty: list[str] | None,
    reuse_note: str | None,
) -> Result:
    """Runs the command and appends the run record (CLI-WORKFLOW-AC04).

    Args:
        args: The parsed arguments.
        project: The project.
        spec: The spec.
        app: The spec's app, or None.
        command: The raw command.
        cwd: The folder the command runs in.
        scope: `spec` for the spec's own tests, else None.
        green_skip: A green `--skip-proven` run.
        commit: The HEAD commit.
        dirty: The uncommitted feature files, or None when unknown.
        reuse_note: Why reuse was refused, for a note.

    Returns:
        The `specone.testrun/1` result.
    """
    spec_id = cast(str, spec.id)
    before = load_state(project, spec_id)
    move_index = len(before["history"])
    from specone.claims import Claims

    claims = Claims(project)
    claim = claims.record(spec_id, args.by)
    rel_cwd = relative(cwd, project.root)
    # CLEAN-RUN-AC01, AC03: verify runs, and green runs with --skip-proven, of an
    # app with `clean_run = true` run in a clean checkout of HEAD.
    clean = (args.phase == "verify" or green_skip) and bool(app and app.get("clean_run") is True)
    with contextlib.ExitStack() as stack:
        box = stack.enter_context(clean_checkout(project.root, rel_cwd)) if clean else None
        run_cwd = box.root / rel_cwd if box is not None and box.root is not None else cwd
        started_at = now_iso()
        clock = _run_clock()
        exit_code, timed_out, output = _execute(command, run_cwd, _run_timeout(args, app))
        duration = round(_run_clock() - clock, 3)  # real time, sleep included (AC10)
        # A linked dependency folder can load uncommitted work-tree code (an
        # editable install), so such a run keeps the work tree's `dirty`.
        linked = box is not None and bool(box.links)
    in_checkout = box is not None and box.root is not None
    phase: str = args.phase
    not_run = not_started(exit_code, output)
    collected = collection_error(command, exit_code, output)
    matched = not not_run and (
        (not timed_out and exit_code != 0 and not collected) if phase == "red" else exit_code == 0
    )
    # The state file is committed (D.3): secret values never reach it (recheck round 3).
    # CLI-HARDENING-AC08, SECRET-MASK-AC02: local paths and secret values are masked
    # on the full output, then the tail is cut, so a key cut in half never leaks.
    local = secrets.mask_local_paths(
        output,
        project.root,
        box.root if box is not None else None,
        box.path if box is not None else None,
    )
    tail = cast(str, secrets.mask_secret_values(local))[-OUTPUT_TAIL_CHARS:]
    record: dict[str, Any] = {
        "phase": phase,
        "command": secrets.mask_secret_values(secrets.mask_local_paths(command, project.root)),
        "command_sha256": command_sha256(command),  # RUN-HASH-AC01
        "cwd": rel_cwd,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "matched": matched,
        "commit": box.head if box is not None and box.root is not None else commit,
        "dirty": False if in_checkout and not linked else None if dirty is None else bool(dirty),
        "duration_s": duration,
        "started_at": started_at,
        "output_tail": tail,
        "move_index": move_index,
        "collection_error": collected,
    }
    if scope is not None:
        record["scope"] = scope  # RUN-SCOPE-AC01
    if in_checkout:
        record["checkout"] = "clean"  # CLEAN-RUN-AC01
    # HARDENING-AC02; a clean checkout has no git-ignored loader file (CLEAN-RUN-AC01).
    loaders = [] if in_checkout else ignored_loaders(project)
    if loaders:
        record["ignored_loaders"] = loaders
    update_state(project, spec_id, lambda s: append_run(s, record))
    result = "timed out" if timed_out else f"exit {exit_code}"
    text = f"{spec_id}: {phase} run {result}, {'matched' if matched else 'not matched'}"
    if scope is not None:
        text += f"\nnote: ran the spec's own tests: `{record['command']}`"
    text += "".join(f"\nnote: {n}" for n in _run_notes(before, record, not_run))
    if reuse_note:
        text += f"\nnote: {reuse_note}"
    if box is not None:
        text += "".join(f"\nnote: {n}" for n in _checkout_notes(box, dirty))
    text += _loader_warning(loaders)
    if not matched:
        text += "\n" + tail
    result_data: dict[str, Any] = {"id": spec_id, "run": record}
    if reuse_note:
        result_data["reuse_refused"] = reuse_note  # FINISH-TOUCHES-AC04
    if not claims.elsewhere(claim) and duration >= 1:
        claim = claims.record(spec_id, args.by)
    if message := claims.describe(spec_id, result_data, claim):
        text += "\n" + message
    return Result("specone.testrun/1", result_data, 0 if matched else 1, text)


def _checkout_notes(box: Checkout, dirty: list[str] | None) -> list[str]:
    """Returns the notes of a run that tried a clean checkout (CLEAN-RUN-AC01, AC02)."""
    if box.root is None:
        notes = [f"clean checkout not used: {box.reason}"]
    else:
        notes = [f"ran in a clean checkout of HEAD {box.head[:7]}"]
        left_out = [n for n in dirty or [] if n not in (DIRTY_UNKNOWN, DIRTY_OTHER_TREE)]
        if left_out:
            notes.append(f"{len(left_out)} uncommitted files were not part of the run")
    if box.cleanup_error:
        notes.append(f"could not remove the clean checkout {box.path}: {box.cleanup_error}")
    return notes


def _loader_warning(loaders: list[str]) -> str:
    """Returns the `ignored_loaders` warning line, or "" when there are none (HARDENING-AC02)."""
    if not loaders:
        return ""
    return (
        "\nwarning: git-ignored files a test runner loads: "
        f"{', '.join(n.encode('unicode_escape').decode() for n in loaders)}; "
        "they can change this run without showing in git"
    )


def _earlier_proof(
    state: StateData, phase: str, masked: str, digest: str, cwd: str, head: str
) -> dict[str, Any] | None:
    """Finds the spec's passing run of a phase of a command at HEAD (VERIFY-ONCE-AC01).

    Only verify runs since the spec last entered `verifying` count (for
    `green`: green runs since implementing began, GREEN-ONCE-AC01), own or
    `proven_by`, recorded with a clean tree in the same `cwd`, with no later
    failed green or verify run of the command. A failed run matches as in
    AC02: without `command_sha256` by masked text, without `cwd` in any folder.

    Args:
        state: The spec's state data, spoiled `proven_by` runs left out.
        phase: `verify` or `green`.
        masked: The command's masked text.
        digest: The command's `command_sha256`.
        cwd: The root-relative folder.
        head: The HEAD commit.

    Returns:
        The latest such run, or None.
    """
    counted = verify_runs(state) if phase == "verify" else green_runs(state)
    runs = [item for item in state.get("runs", []) if isinstance(item, dict)]
    found: dict[str, Any] | None = None
    for item in runs:
        if item.get("phase") in ("green", "verify") and (
            not item.get("matched") or item.get("timed_out")
        ):
            if same_command(item, masked, digest) and item.get("cwd", cwd) == cwd:
                found = None
        elif (
            item.get("command_sha256") == digest
            and item.get("cwd") == cwd
            and any(item is run for run in counted)
            and item.get("dirty") is False
            and item.get("commit") == head
        ):
            found = item
    return found


def _shared_proof(
    project: Project,
    spec: Spec,
    command: str,
    cwd: str,
    state: StateData,
    phase: str = "verify",
) -> Result | str | None:
    """Reuses a clean passing run of the command at HEAD (VERIFY-ONCE-AC01, AC02).

    Args:
        project: The project.
        spec: The spec.
        command: The raw command.
        cwd: The root-relative folder the command runs in.
        state: The spec's state data, spoiled `proven_by` runs left out.
        phase: The phase to record, `verify` or `green` (GREEN-ONCE-AC01).

    Returns:
        The `specone.testrun/1` result when nothing needs to run; else why
        reuse was refused, for a note (or None when there is nothing to say).
    """
    spec_id = cast(str, spec.id)
    head = secrets.git_text(project.root, "rev-parse", "--verify", "-q", "HEAD")
    if not head:
        return None
    digest = command_sha256(command)
    masked = cast(str, secrets.mask_secret_values(secrets.mask_local_paths(command, project.root)))
    earlier = _earlier_proof(state, phase, masked, digest, cwd, head)
    if earlier is not None:
        data = {"id": spec_id, "skipped": "proven", "proof": earlier}
        text = (
            f"{spec_id}: {phase} run skipped: a passing {phase} run of "
            f"`{earlier.get('command')}` is at the current commit"
        )
        return Result("specone.testrun/1", data, 0, text)
    dirty = dirty_feature_files(project, spec)
    if dirty != []:
        # FINISH-TOUCHES-AC04: say why; an unknown git state is no count.
        known = [n for n in dirty or [] if n not in (DIRTY_UNKNOWN, DIRTY_OTHER_TREE)]
        if not known:
            return None
        return f"no reuse of another spec's run: {len(known)} uncommitted feature files"
    every = all_runs(project)
    if every.unreadable is not None:
        return f"no reuse of another spec's run: state file {every.unreadable} cannot be read"
    failed = failed_by(every, masked, digest, cwd, head, command)
    if failed is not None:
        return f"no reuse of another spec's run: {failed} has a failed run of it at this commit"
    found = source_run(every, spec_id, digest, cwd, head)
    if found is None:
        return None
    other, source = found
    holder: dict[str, Any] = {}

    def append(data: StateData) -> None:
        holder["run"] = reused_record(source, other, len(data["history"]), phase)
        append_run(data, holder["run"])

    update_state(project, spec_id, append)
    record = holder["run"]
    result = {
        "id": spec_id,
        "skipped": "proven",
        "proven_by": other,
        "run": record,
        "proof": source,
    }
    text = (
        f"{spec_id}: {phase} run of `{record.get('command')}` reused from {other}: a clean "
        f"passing {source.get('phase')} run of it is at the current commit"
    )
    loaders = record.get("ignored_loaders")
    text += _loader_warning(loaders if isinstance(loaders, list) else [])
    return Result("specone.testrun/1", result, 0, text)
