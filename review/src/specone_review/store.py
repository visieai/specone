"""Findings store on a git ref (FINDINGS-STORE-AC03 to AC07).

`store.json` on `state-ref` holds, per fingerprint, status, who, reason,
SHA and date, plus what the status rules need without holding code: lens,
origin, AC ID, path, and a hash of the normalized code with its line count.
It never holds code. Saving is a fast-forward ref update with re-read,
merge and retry.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from specone_review import markers
from specone_review.errors import ReviewError
from specone_review.findings import Finding
from specone_review.fingerprint import normalize
from specone_review.github import GitHubClient

SCHEMA = "specone-review.store/1"
STORE_FILE = "store.json"
TOOL = "specone-review"
Status = Literal["open", "fixed", "accepted", "waived"]
RANK: Mapping[str, int] = {"open": 0, "fixed": 1, "accepted": 2, "waived": 3}
WRITE_PERMISSIONS = frozenset({"admin", "maintain", "write"})
SETTLED = frozenset({"accepted", "waived"})
_WAIVE_RE = re.compile(r"^\s*/specone waive\s+(\S.*?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Entry:
    """The recorded status of one fingerprint.

    Attributes:
        fingerprint: The finding's fingerprint.
        status: `open`, `fixed`, `accepted` or `waived`.
        who: Who set the status (a login, or `specone-review`).
        reason: The waiver reason; empty otherwise.
        sha: The head SHA of the run that set the status.
        date: The date (YYYY-MM-DD) the status was set.
        lens: The lens that raised it.
        origin: `deterministic` or `llm`.
        ac_id: The AC it is about; empty when none.
        path: Code findings: the file; empty for AC-level findings.
        code_hash: Code findings: `<non-blank lines>:<SHA-256 of the normalized
            code>`; empty for AC-level findings. Every field is a string.
        pr: The pull request number that last saw it open; empty for entries
            written before this field. Only a run of that pull request may
            mark it fixed, so pull requests sharing a fingerprint (an
            AC-level one) never flip each other's findings.
    """

    fingerprint: str
    status: Status
    who: str
    reason: str
    sha: str
    date: str
    lens: str = ""
    origin: str = ""
    ac_id: str = ""
    path: str = ""
    code_hash: str = ""
    pr: str = ""


@dataclass(frozen=True)
class PrState:
    """What the store keeps per pull request (REVIEW-INCREMENTAL).

    Attributes:
        last_reviewed_sha: Head SHA of the last complete run.
        reuse_key: That run's reuse key; empty when none was recorded.
        merge_base: The merge base that run used; empty for an R1 state or
            one rebuilt from markers, which then counts as no earlier result.
        findings: That run's LLM findings, encoded by `incremental.encode`
            (string-only dicts without code).
        verdicts: That run's AC verdicts by AC ID.
        settings_key: The hash of that run's settings (`incremental.settings_key`);
            findings made under other settings are never carried.
    """

    last_reviewed_sha: str
    reuse_key: str
    merge_base: str = ""
    findings: tuple[dict[str, str], ...] = ()
    verdicts: dict[str, str] = field(default_factory=dict)
    settings_key: str = ""


@dataclass(frozen=True)
class Store:
    """Every recorded fingerprint, and the review state of each pull request."""

    entries: dict[str, Entry]
    prs: dict[int, PrState]

    def statuses(self) -> dict[str, str]:
        """Returns status by fingerprint (the gate's view)."""
        return {fp: entry.status for fp, entry in self.entries.items()}

    def to_json(self) -> str:
        """Returns the store file text: sorted keys, schema `specone-review.store/1`."""
        data = {
            "schema": SCHEMA,
            "entries": {fp: asdict(entry) for fp, entry in self.entries.items()},
            "prs": {str(number): asdict(pr) for number, pr in self.prs.items()},
        }
        return json.dumps(data, sort_keys=True, indent=1) + "\n"

    @classmethod
    def from_json(cls, text: str) -> Store:
        """Parses a store file.

        The ref is only as trusted as anyone with `contents: write`, so every
        entry must have a known status and string fields (FINDINGS-STORE-AC06).

        Raises:
            ReviewError: The text is not a store of this schema.
        """
        try:
            data = json.loads(text)
            if data["schema"] != SCHEMA:
                raise ValueError(data["schema"])
            entries = {fp: Entry(**entry) for fp, entry in data["entries"].items()}
            prs = {int(number): _pr_state(pr) for number, pr in data["prs"].items()}
            for fp, entry in entries.items():
                if entry.fingerprint != fp or entry.status not in RANK:
                    raise ValueError(f"entry {fp!r}")
            if not all(_all_str(asdict(entry)) for entry in entries.values()):
                raise ValueError("a field is not a string")
            return cls(entries, prs)
        except (ValueError, KeyError, TypeError, AttributeError) as err:
            raise ReviewError(f"findings store is not readable: {err}") from None


def _all_str(data: Any) -> bool:
    """Whether `data` is a dict whose keys and values are all strings."""
    return isinstance(data, dict) and all(
        isinstance(key, str) and isinstance(value, str) for key, value in data.items()
    )


def _pr_state(data: Any) -> PrState:
    """Parses one pull request's state; R1 states have only SHA and key.

    Raises:
        ValueError: A field is missing, unknown or not made of strings.
    """
    if not isinstance(data, dict):
        raise ValueError("a pull request state is not an object")
    findings = data.get("findings", [])
    verdicts = data.get("verdicts", {})
    scalars = {k: v for k, v in data.items() if k not in ("findings", "verdicts")}
    if not (
        _all_str(scalars)
        and isinstance(findings, list)
        and all(_all_str(item) for item in findings)
        and _all_str(verdicts)
    ):
        raise ValueError("a field is not a string")
    return PrState(
        **scalars, findings=tuple(dict(item) for item in findings), verdicts=dict(verdicts)
    )


@dataclass(frozen=True)
class Reply:
    """A reply in a review thread.

    Attributes:
        author: The replier's login.
        body: The reply text.
        date: When it was written (YYYY-MM-DD).
    """

    author: str
    body: str
    date: str


@dataclass(frozen=True)
class Thread:
    """The review thread of a posted finding.

    Attributes:
        fingerprint: The finding the thread's first comment is about.
        resolved_by: Who resolved the thread, or None while it is open.
        replies: The replies after the first comment.
        thread_id: The thread's GraphQL node ID, used to resolve it
            (REVIEW-PUBLISH-AC05); empty when unknown.
        comment_id: The first comment's ID, used to reply to it; 0 when unknown.
    """

    fingerprint: str
    resolved_by: str | None
    replies: tuple[Reply, ...]
    thread_id: str = ""
    comment_id: int = 0


@dataclass(frozen=True)
class StatusContext:
    """What the status rules read besides the store and the found findings.

    Attributes:
        pr_number: The pull request of this run.
        sha: The head SHA of this run.
        date: Today (YYYY-MM-DD).
        head: The head tree directory.
        checked: `(lens, AC ID)` pairs the checks that need no LLM evaluated.
        threads: The pull request's threads of posted findings.
        permissions: GitHub permission by login; a missing login has none.
        bot_login: The account the action posts as.
        partial: The run is partial (PARTIAL-RUNS), so the pull request's
            `PrState` is kept as it was.
    """

    pr_number: int
    sha: str
    date: str
    head: Path
    checked: frozenset[tuple[str, str]]
    threads: tuple[Thread, ...]
    permissions: Mapping[str, str]
    bot_login: str
    partial: bool = False


def waive_reason(body: str) -> str | None:
    """Returns the reason of a `/specone waive <reason>` reply, or None."""
    match = _WAIVE_RE.search(body)
    return match.group(1) if match else None


def _code_hash(code: str) -> str:
    """Returns `<non-blank lines>:<SHA-256 of the normalized code>`."""
    lines = sum(1 for line in code.splitlines() if line.strip())
    return f"{lines}:{hashlib.sha256(normalize(code).encode('utf-8')).hexdigest()}"


def _new_entry(finding: Finding, ctx: StatusContext) -> Entry:
    location = finding.location
    return Entry(
        fingerprint=finding.fingerprint,
        status="open",
        who=TOOL,
        reason="",
        sha=ctx.sha,
        date=ctx.date,
        lens=finding.lens,
        origin=finding.origin,
        ac_id=finding.ac_id or "",
        path=location.path if location else "",
        code_hash=_code_hash(location.code) if location else "",
        pr=str(ctx.pr_number),
    )


def _code_at_head(entry: Entry, head: Path) -> bool:
    """Whether some window of the entry's count of non-blank lines has its `code_hash`."""
    root = head.resolve()
    target = (root / entry.path).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        return False
    text = target.read_text("utf-8", errors="replace")
    lines = [line for line in text.splitlines() if line.strip()]
    size = max(int(entry.code_hash.split(":", 1)[0]), 1)
    return any(
        _code_hash("\n".join(lines[start : start + size])) == entry.code_hash
        for start in range(len(lines) - size + 1)
    )


def _is_fixed(entry: Entry, ctx: StatusContext) -> bool:
    """Whether an open finding that was not found this run is fixed (AC04).

    Only a run of the pull request that last saw it open decides: another
    pull request's head tree and checks say nothing about it.
    """
    if entry.pr not in ("", str(ctx.pr_number)):
        return False
    if entry.origin == "deterministic" and (entry.lens, entry.ac_id) in ctx.checked:
        return True
    return bool(entry.path) and not _code_at_head(entry, ctx.head)


def _thread_status(thread: Thread, entry: Entry, ctx: StatusContext) -> Entry | None:
    """Returns the entry a thread settles, or None when it changes nothing (AC04)."""

    def may_settle(login: str | None) -> bool:
        return login != ctx.bot_login and ctx.permissions.get(login or "") in WRITE_PERMISSIONS

    for reply in thread.replies:
        reason = waive_reason(reply.body)
        if reason is not None and may_settle(reply.author):
            return replace(
                entry,
                status="waived",
                who=reply.author,
                reason=reason,
                sha=ctx.sha,
                date=reply.date,
            )
    if thread.resolved_by is not None and may_settle(thread.resolved_by):
        return replace(
            entry, status="accepted", who=thread.resolved_by, reason="", sha=ctx.sha, date=ctx.date
        )
    return None


def _apply_threads(entries: dict[str, Entry], ctx: StatusContext) -> None:
    """Accepts or waives entries from threads of users with write access (AC04)."""
    for thread in ctx.threads:
        entry = entries.get(thread.fingerprint)
        if entry is None:
            continue
        new = _thread_status(thread, entry, ctx)
        if new is not None and RANK[new.status] > RANK[entry.status]:
            entries[thread.fingerprint] = new


def next_statuses(store: Store, found: Sequence[Finding], ctx: StatusContext) -> Store:
    """Returns the store after this run's findings and threads (AC04, AC05).

    A new finding is open; a fixed one found again is open; an open one not
    found becomes fixed only when its code is gone at head or the check that
    needs no LLM evaluated its AC and no longer raises it. Threads resolved
    and `/specone waive` replies by users with write access (never the
    action's own account) accept or waive. The pull request's last reviewed
    SHA becomes `ctx.sha`, unless the run is partial: then its `PrState`
    (or its absence) is kept, so no reuse key moves (PARTIAL-RUNS). `run`
    keeps the loaded `prs` instead and lets `incremental.advance` set the
    new state (REVIEW-INCREMENTAL-AC06).

    Args:
        store: The loaded store.
        found: This run's findings.
        ctx: Run, head tree, threads and permissions.

    Returns:
        The updated store; `store` is not changed.
    """
    entries = dict(store.entries)
    seen = {finding.fingerprint for finding in found}
    pr = str(ctx.pr_number)
    for finding in found:
        entry = entries.get(finding.fingerprint)
        if entry is None:
            entries[finding.fingerprint] = _new_entry(finding, ctx)
        elif entry.status == "fixed":
            entries[finding.fingerprint] = replace(
                entry, status="open", who=TOOL, reason="", sha=ctx.sha, date=ctx.date, pr=pr
            )
        elif entry.status == "open" and entry.pr != pr:
            entries[finding.fingerprint] = replace(entry, pr=pr)
    for fp, entry in list(entries.items()):
        if entry.status == "open" and fp not in seen and _is_fixed(entry, ctx):
            entries[fp] = replace(entry, status="fixed", who=TOOL, sha=ctx.sha, date=ctx.date)
    _apply_threads(entries, ctx)
    if ctx.partial:
        return Store(entries, dict(store.prs))
    previous = store.prs.get(ctx.pr_number)
    state = replace(previous, last_reviewed_sha=ctx.sha) if previous else PrState(ctx.sha, "")
    return Store(entries, {**store.prs, ctx.pr_number: state})


def split_settled(store: Store, found: Sequence[Finding]) -> tuple[list[Finding], list[Finding]]:
    """Splits found findings into those to post and those settled (AC05).

    Returns:
        (to post, settled): settled ones are `accepted` or `waived` in `store`.
    """
    to_post: list[Finding] = []
    settled: list[Finding] = []
    for finding in found:
        entry = store.entries.get(finding.fingerprint)
        (settled if entry is not None and entry.status in SETTLED else to_post).append(finding)
    return to_post, settled


def merge(ours: Store, theirs: Store, base: Store | None = None) -> Store:
    """Merges two stores (AC07).

    With `base` (the store both started from), a fingerprint or pull
    request only one side changed takes that side, so a change of ours that
    the rank rule would lose (a fixed finding reopened) survives a
    concurrent write that did not touch it. When both changed it, or
    without `base`, per fingerprint the higher of
    `waived > accepted > fixed > open` wins, and for the same status the
    newer date (ours on a tie); for a pull request in both, ours wins.
    Every fingerprint of both is kept.
    """
    old = base if base is not None else Store({}, {})
    entries = dict(theirs.entries)
    for fp, entry in ours.entries.items():
        other = entries.get(fp)
        if base is not None and other == old.entries.get(fp):
            entries[fp] = entry
        elif base is not None and entry == old.entries.get(fp) and other is not None:
            continue
        elif other is None or (RANK[entry.status], entry.date) >= (
            RANK[other.status],
            other.date,
        ):
            entries[fp] = entry
    prs = dict(theirs.prs)
    for number, state in ours.prs.items():
        if base is None or state != old.prs.get(number) or number not in prs:
            prs[number] = state
    return Store(entries, prs)


def read_threads(raw: Sequence[Mapping[str, Any]], bot_id: int) -> list[Thread]:
    """Returns the threads whose first comment is a trusted finding comment.

    Args:
        raw: `GitHubClient.review_threads` items (`id`, `resolved_by`, `comments`).
        bot_id: The user ID of the account the action posts as.

    Returns:
        One `Thread` per finding thread, replies dated YYYY-MM-DD.
    """
    threads: list[Thread] = []
    for item in raw:
        comments = list(item.get("comments") or [])
        found = markers.read_markers(comments[:1], bot_id)
        if not found or found[0].fingerprint is None:
            continue
        replies = tuple(
            Reply(
                str((c.get("user") or {}).get("login") or ""),
                str(c.get("body") or ""),
                str(c.get("created_at") or "")[:10],
            )
            for c in comments[1:]
        )
        resolved_by = item.get("resolved_by")
        threads.append(
            Thread(
                fingerprint=found[0].fingerprint,
                resolved_by=None if resolved_by is None else str(resolved_by),
                replies=replies,
                thread_id=str(item.get("id") or ""),
                comment_id=found[0].comment_id,
            )
        )
    return threads


def rebuild_from_markers(found: Sequence[markers.Marker], ctx: StatusContext) -> Store:
    """Rebuilds a store from trusted markers and their threads (AC06).

    Each finding marker gives an open entry, which its thread may accept or
    waive; the last summary marker gives the pull request's last reviewed SHA
    and reuse key.
    """
    entries = {
        m.fingerprint: Entry(m.fingerprint, "open", TOOL, "", ctx.sha, ctx.date)
        for m in found
        if m.fingerprint is not None
    }
    _apply_threads(entries, ctx)
    summaries = [PrState(m.sha, m.key or "") for m in found if m.sha is not None]
    return Store(entries, {ctx.pr_number: summaries[-1]} if summaries else {})


class StoreRepo:
    """Reads and writes the store on a ref through `GitHubClient`."""

    def __init__(self, gh: GitHubClient, ref: str) -> None:
        """Creates the repo for `ref` (the `state-ref` input)."""
        self._gh = gh
        self._ref = ref

    def load(self) -> tuple[Store, str | None]:
        """Returns the store and the ref's commit, or an empty store and None.

        Raises:
            ReviewError: The store file cannot be parsed.
            GitHubError: The ref cannot be read.
        """
        commit = self._gh.get_ref(self._ref)
        if commit is None:
            return Store({}, {}), None
        content = self._gh.read_blob_at(commit, STORE_FILE)
        return (Store({}, {}) if content is None else Store.from_json(content.decode())), commit

    def save(
        self, store: Store, parent: str | None, retries: int = 3, *, base: Store | None = None
    ) -> bool:
        """Commits the store on top of `parent` with a fast-forward ref update (AC07).

        When the ref moved, re-reads it, merges and retries, up to `retries`
        times. `base` is the store `store` was made from (what `load`
        returned); with it the merge is three-way (`merge`). The ref is
        never forced. A ref that now holds an unreadable store is never
        overwritten: the save gives up (FINDINGS-STORE-AC06).

        Returns:
            True when an update succeeded, False when every one failed.
        """
        message = "specone-review: update findings store"
        for attempt in range(retries + 1):
            if attempt:
                try:
                    theirs, parent = self.load()
                except ReviewError:
                    return False
                store, base = merge(store, theirs, base), theirs
            commit = self._gh.create_commit(parent, STORE_FILE, store.to_json().encode(), message)
            if self._gh.set_ref(self._ref, commit, create=parent is None):
                return True
        return False
