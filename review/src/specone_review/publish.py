"""One review per run, the summary update and fixed threads (spec: REVIEW-PUBLISH).

`place`, `comment_body`, `read_posted`, `plan` and `review_body` are pure;
`send` makes the writes, one at a time, in a fixed order: the one review
(or the in-place update of the last summary), then the replies and
resolutions of fixed threads. The module takes plain data, so
`mode: both` and `mode: publish` (FORK-PUBLISH) share it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from specone_review import markers, summary
from specone_review.diff import FileDiff, Hunk
from specone_review.findings import Finding
from specone_review.fingerprint import short
from specone_review.github import GitHubClient, GitHubError
from specone_review.limits import Partial
from specone_review.store import Thread
from specone_review.summary import inert as inert

FIXED_REPLY = "Fixed in {sha7}"
"""The one reply on the thread of a fixed finding (REVIEW-PUBLISH-AC05)."""
MAX_BODY = 65_536
"""GitHub's limit for a review body, in characters."""
EVIDENCE_LIMIT = 2_000
"""Evidence longer than this is cut, with "(cut)"."""
TRUNCATED = "(summary truncated)"
REFUSED_LINES_NOTE = (
    "GitHub refused a line of the inline comments, so these findings are listed here only."
)
WAIVE_HOW = "To waive: reply `/specone waive <reason>` or resolve this thread (needs write access)."
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Placement:
    """Where an inline comment goes, on the head side of the diff.

    Attributes:
        path: The file.
        line: The (last) line.
        start_line: The first line of a range inside one hunk; None for one line.
    """

    path: str
    line: int
    start_line: int | None


def _head_lines(hunk: Hunk) -> list[int]:
    """Returns the head-side line numbers of a hunk (added and context lines)."""
    lines: list[int] = []
    number = hunk.new_start
    for text in hunk.lines:
        if text.startswith(("+", " ")):
            lines.append(number)
            number += 1
    return lines


def _added(hunk: Hunk) -> list[tuple[int, str]]:
    """Returns (head line, text) of every added line of a hunk."""
    found: list[tuple[int, str]] = []
    number = hunk.new_start
    for text in hunk.lines:
        if text.startswith("+"):
            found.append((number, text[1:]))
        if text.startswith(("+", " ")):
            number += 1
    return found


def place(
    found: Finding, diff: Sequence[FileDiff], ac_lines: Mapping[str, tuple[int, int]]
) -> Placement | None:
    """Puts a finding on a line of the diff, or returns None (REVIEW-PUBLISH-AC01).

    A code finding goes on its `end_line` when that is a head-side line of a
    hunk of its file (with `start_line` when the range is in that hunk), else
    on the first line of its range that is in a hunk. An AC-level finding
    goes on the first non-blank added line inside its AC section of
    `spec.md` (the first added line when all are blank). None means the
    finding is shown in the summary only.

    Args:
        found: The finding.
        diff: Every changed file.
        ac_lines: AC ID to (heading line, last line) in the head `spec.md`.
    """
    if found.location is not None:
        path, start, end = found.location.path, found.location.start_line, found.location.end_line
        hunks = [_head_lines(h) for d in diff if d.path == path for h in d.hunks]
        for lines in hunks:
            if end in lines:
                return Placement(path, end, start if start < end and start in lines else None)
        for line in range(start, end + 1):
            if any(line in lines for lines in hunks):
                return Placement(path, line, None)
        return None
    section = ac_lines.get(found.ac_id or "")
    if section is None or not found.spec_path:
        return None
    first, last = section
    added = [
        (line, text)
        for d in diff
        if d.path == found.spec_path
        for h in d.hunks
        for line, text in _added(h)
        if first <= line <= last
    ]
    chosen = next(((line, text) for line, text in added if text.strip()), None) or next(
        iter(added), None
    )
    return Placement(found.spec_path, chosen[0], None) if chosen else None


def first_sentences(text: str, limit: int = 3) -> str:
    """Returns the first `limit` sentences of `text` on one line.

    A sentence ends at `.`, `!` or `?` followed by white space, so a
    version such as `v1.2` does not end one.
    """
    parts = _SENTENCE_END_RE.split(" ".join(text.split()))
    return " ".join(parts[:limit])


def _fence(text: str) -> str:
    """Returns `text` in a fenced code block that no backtick run inside it can close."""
    longest = max((len(run) for run in re.findall("`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def comment_body(found: Finding, ac_title: str, reproduce: int) -> str:
    """Returns the inline comment of a finding (REVIEW-PUBLISH-AC02).

    In order: severity, lens, AC ID and title; at most 3 sentences of
    explanation; the evidence in a fenced block; how many passes found it;
    the short fingerprint; how to waive it; and last the hidden marker. All
    pull request and model text is made inert: no marker, mention, HTML,
    link, image or issue backlink can form.

    Args:
        found: The finding.
        ac_title: The AC's title; empty when unknown.
        reproduce: The `reproduce` input (passes asked).
    """
    about = f"{found.ac_id}: {ac_title}" if ac_title else (found.ac_id or "no AC")
    evidence = found.evidence
    if len(evidence) > EVIDENCE_LIMIT:
        evidence = evidence[:EVIDENCE_LIMIT] + " (cut)"
    passes = (
        "Found by a check without LLM."
        if found.origin == "deterministic"
        else f"Found by {found.passes} of {reproduce} passes."
    )
    return "\n\n".join(
        [
            f"**{found.severity.label}** · {found.lens} · {inert(about)}",
            inert(first_sentences(found.summary)),
            _fence(summary.code_safe(evidence)),
            f"{passes} ID: `{short(found.fingerprint, found.lens)}`. {WAIVE_HOW}",
            markers.finding_marker(found.fingerprint),
        ]
    )


@dataclass(frozen=True)
class SummaryReview:
    """The last summary review the action posted on the pull request.

    Attributes:
        review_id: Its ID.
        html_url: Its link.
        summary_marker: Its summary marker as written; None when it has none.
        kept: The finding markers its body holds (after a refused comment line).
        body: Its body as GitHub returned it; a reused run that would write
            the same body sends nothing (REVIEW-PUBLISH-AC04).
    """

    review_id: int
    html_url: str
    summary_marker: str | None
    kept: tuple[str, ...]
    body: str = ""


@dataclass(frozen=True)
class Posted:
    """What the action's own account already posted on the pull request.

    Attributes:
        fingerprints: Fingerprints with a trusted finding marker.
        last_summary: The newest specone-review summary review, or None.
    """

    fingerprints: frozenset[str]
    last_summary: SummaryReview | None


def read_posted(
    comments: Sequence[Mapping[str, Any]], reviews: Sequence[Mapping[str, Any]], bot_id: int
) -> Posted:
    """Returns what the action posted, from its own comments and reviews only (AC04).

    Finding markers count from review comments, conversation comments and
    review bodies written by `bot_id`, and only from their trailing marker
    lines. The summary is the newest review by `bot_id` whose body starts
    with the specone-review title: other actions may post as the same account.

    Args:
        comments: Conversation and inline review comments.
        reviews: The pull request's reviews, oldest first.
        bot_id: The user ID of the account the action posts as.
    """
    found = {m.fingerprint for m in markers.read_markers(comments, bot_id) if m.fingerprint}
    last: SummaryReview | None = None
    for item in reviews:
        if (item.get("user") or {}).get("id") != bot_id:
            continue
        body = str(item.get("body") or "")
        tail = markers.trailing(body)
        fps = markers.fingerprints(tail)
        found.update(fps)
        if body.startswith(summary.TITLE):
            marks = markers.summary_markers(tail)
            last = SummaryReview(
                review_id=int(item["id"]),
                html_url=str(item.get("html_url") or ""),
                summary_marker=marks[-1] if marks else None,
                kept=tuple(markers.finding_marker(fp) for fp in fps),
                body=body,
            )
    return Posted(frozenset(found), last)


@dataclass(frozen=True)
class Plan:
    """What `send` writes.

    Attributes:
        comments: The new inline comments (REST review comment objects).
        comment_fps: Their fingerprints, in the same order.
        summary_only: Fingerprints of selected findings with no line in the diff.
        update: The summary to update in place when there is no new comment.
        create: Whether to create a new review.
        close: Unresolved threads of the action whose finding is now `fixed`.
        replied: IDs of those threads that already have the action's "Fixed in" reply.
    """

    comments: tuple[dict[str, Any], ...]
    comment_fps: tuple[str, ...]
    summary_only: frozenset[str]
    update: SummaryReview | None
    create: bool
    close: tuple[Thread, ...]
    replied: frozenset[str]


def plan(
    inline: Sequence[Finding],
    *,
    posted: Posted,
    diff: Sequence[FileDiff],
    ac_lines: Mapping[str, tuple[int, int]],
    titles: Mapping[str, str],
    threads: Sequence[Thread],
    statuses: Mapping[str, str],
    reproduce: int,
    bot_login: str,
    partial: bool = False,
    needs_review: bool = False,
) -> Plan:
    """Plans the writes of a run (REVIEW-PUBLISH-AC01, AC04, AC05).

    New comments are the inline selection minus findings already posted by
    the action minus findings with no line in the diff. With new comments
    one review is created; without, the last summary is updated in place.
    When there is no summary yet, one review without comments is created
    for a run that has open findings or fails the gate (`needs_review`,
    AC04) and for a partial run, whose review is posted as partial
    (PARTIAL-RUNS-AC01, AC03); any other run writes no review. Fixed
    threads are closed.

    Args:
        inline: The selected findings (`noise.select(...).inline`).
        posted: What the action already posted.
        diff: Every changed file.
        ac_lines: AC ID to its section lines in the head `spec.md`.
        titles: AC ID to its title.
        threads: The action's finding threads.
        statuses: Store status by fingerprint after this run.
        reproduce: The `reproduce` input.
        bot_login: The action's account.
        partial: The run is partial (PARTIAL-RUNS).
        needs_review: The run has open findings or fails the gate.
    """
    comments: list[dict[str, Any]] = []
    fps: list[str] = []
    summary_only: set[str] = set()
    for found in inline:
        placement = place(found, diff, ac_lines)
        if placement is None:
            summary_only.add(found.fingerprint)
            continue
        if found.fingerprint in posted.fingerprints or found.fingerprint in fps:
            continue
        comment: dict[str, Any] = {
            "path": placement.path,
            "line": placement.line,
            "side": "RIGHT",
            "body": comment_body(found, titles.get(found.ac_id or "", ""), reproduce),
        }
        if placement.start_line is not None:
            comment["start_line"] = placement.start_line
            comment["start_side"] = "RIGHT"
        comments.append(comment)
        fps.append(found.fingerprint)
    close = tuple(
        t
        for t in threads
        if t.resolved_by is None and t.thread_id and statuses.get(t.fingerprint) == "fixed"
    )
    prefix = FIXED_REPLY.split("{", 1)[0]
    replied = frozenset(
        t.thread_id
        for t in close
        if any(r.author == bot_login and r.body.strip().startswith(prefix) for r in t.replies)
    )
    create = bool(comments) or ((partial or needs_review) and posted.last_summary is None)
    return Plan(
        comments=tuple(comments),
        comment_fps=tuple(fps),
        summary_only=frozenset(summary_only),
        update=None if create else posted.last_summary,
        create=create,
        close=close,
        replied=replied,
    )


def review_body(
    markdown: str,
    *,
    summary_marker: str | None,
    kept: Sequence[str],
    sarif_marker: str | None = None,
) -> str:
    """Returns the review body: the summary, then its marker lines.

    The marker lines are the kept finding markers, the SARIF marker (the
    digest of the SARIF this run uploads, REVIEW-PUBLISH-AC06), then the
    summary marker. The markdown is cut so the whole body stays under
    GitHub's limit; a cut adds "(summary truncated)" and never drops a
    marker (REVIEW-PUBLISH-AC03).
    """
    marks = [*kept, *([sarif_marker] if sarif_marker else [])]
    tail = "\n".join([*marks, *([summary_marker] if summary_marker else [])])
    room = MAX_BODY - len(tail) - len(TRUNCATED) - 8
    text = markdown.rstrip()
    if len(text) > room:
        text = text[: max(room, 0)].rstrip() + f"\n\n{TRUNCATED}"
    return f"{text}\n\n{tail}\n" if tail else f"{text}\n"


@dataclass(frozen=True)
class Sent:
    """What `send` did.

    Attributes:
        review_url: The created or updated review's link; empty when none.
        notes: Notes for the summary.
        stop: A `github_rate_limit` `Partial` when a write stayed rate
            limited; no later write was sent.
        read_only: A write was refused with a 403 that is not a rate limit
            (ACTION-IO-AC07); no later write was sent.
        unchanged: A reused run would have written the last summary's body
            again, so no review write was sent (REVIEW-PUBLISH-AC04, AC06).
    """

    review_url: str
    notes: tuple[str, ...]
    stop: Partial | None
    read_only: bool
    unchanged: bool = False


def send(
    github: GitHubClient,
    *,
    pr: int,
    head_sha: str,
    plan: Plan,
    markdown: str,
    summary_marker: str | None,
    sarif_marker: str | None = None,
    reused: bool = False,
) -> Sent:
    """Sends the planned writes, one at a time (REVIEW-PUBLISH-AC01, AC04, AC05).

    A 422 on the new review (GitHub refused a comment line) is retried once
    without comments; that body keeps the refused findings' markers, so no
    later run posts them again. An in-place update without a summary marker
    of its own (a partial run) carries the earlier one over. A reused run
    whose body equals the last summary's sends no update and reports
    `unchanged`, so the caller skips the SARIF upload too (the body holds the
    SARIF digest; REVIEW-PUBLISH-AC04, AC06). A fixed thread gets "Fixed in
    <sha7>" unless the action already replied there, and is then resolved.

    Args:
        github: The GitHub API.
        pr: The pull request number.
        head_sha: The head SHA reviewed.
        plan: The plan.
        markdown: The summary markdown for the body.
        summary_marker: The summary marker of a complete run; None otherwise.
        sarif_marker: The SARIF marker of the file this run uploads; None
            without SARIF.
        reused: The run reused the last review (REVIEW-INCREMENTAL-AC04).
    """
    url = ""
    notes: list[str] = []
    unchanged = False
    try:
        if plan.create:
            body = review_body(
                markdown, summary_marker=summary_marker, kept=(), sarif_marker=sarif_marker
            )
            try:
                created = github.create_review(pr, head_sha, body, list(plan.comments))
            except GitHubError as err:
                if err.status != 422 or err.rate_limited:
                    raise
                kept = [markers.finding_marker(fp) for fp in plan.comment_fps]
                text = f"{markdown.rstrip()}\n\n> {REFUSED_LINES_NOTE}\n"
                body = review_body(
                    text, summary_marker=summary_marker, kept=kept, sarif_marker=sarif_marker
                )
                created = github.create_review(pr, head_sha, body, [])
                notes.append(REFUSED_LINES_NOTE)
            url = str(created.get("html_url") or "")
        elif plan.update is not None:
            marker = summary_marker or plan.update.summary_marker
            body = review_body(
                markdown, summary_marker=marker, kept=plan.update.kept, sarif_marker=sarif_marker
            )
            unchanged = reused and body == plan.update.body
            if not unchanged:
                github.update_review_body(pr, plan.update.review_id, body)
            url = plan.update.html_url
        reply = FIXED_REPLY.format(sha7=head_sha[:7])
        for thread in plan.close:
            if thread.thread_id not in plan.replied:
                github.reply(pr, thread.comment_id, reply)
            github.resolve_thread(thread.thread_id)
    except GitHubError as err:
        if err.rate_limited:
            stop = Partial("github_rate_limit", writes=(err.call or str(err),))
            return Sent(url, tuple(notes), stop, False)
        if err.is_forbidden:
            return Sent(url, tuple(notes), None, True)
        raise
    return Sent(url, tuple(notes), None, False, unchanged)
