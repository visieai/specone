"""Stability with reuse on: one pull request reviewed again and again (EVAL-SUITE-AC03).

`sequence` uses one `FakeGitHub` (so one findings store) for five steps:
review at head; review the same head again (no LLM call, nothing new);
push a file no spec covers (nothing new); waive the first posted finding
with a `/specone waive` reply from a user with write access; push moved code
(three blank lines at the top of each changed code file) and review: every
earlier finding is found again, the waived one is settled and not posted,
and nothing is re-raised.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from specone_review import markers
from specone_review.evalsuite.corpus import Case, base_files, head_changes
from specone_review.evalsuite.recorded import Repo, build, push
from specone_review.evalsuite.systems import Outcome, Reviewer
from specone_review.fingerprint import short
from specone_review.github_fake import FakeGitHub

NO_WAIVER: Final = "no waiver tested"
WAIVER_USER: Final = "eval-maintainer"
UNRELATED_PUSH: Final = "unrelated"
MOVED_PUSH: Final = "moved"
MOVE_PREFIX: Final = b"\n\n\n"


@dataclass(frozen=True)
class StabilityResult:
    """The AC03 checks of one case.

    Attributes:
        case_id: The case.
        second_llm_calls: LLM calls of the second review of the same head.
        second_new_comments: Comments it newly posted.
        unrelated_new_comments: Comments newly posted after the unrelated push.
        moved_lost: Fingerprints of the first review not found after the move.
        waived: The waived fingerprint; None when nothing was posted.
        waived_posted: Whether the waived finding was posted after the move.
        re_raised: Findings posted again as new after they were posted or settled.
        note: `NO_WAIVER` when no waiver could be tested; else empty.
    """

    case_id: str
    second_llm_calls: int
    second_new_comments: int
    unrelated_new_comments: int
    moved_lost: tuple[str, ...]
    waived: str | None
    waived_posted: bool
    re_raised: int
    note: str


def count_re_raised(runs: Sequence[Outcome]) -> int:
    """Counts fingerprints posted as new that an earlier run had posted or settled."""
    seen: set[str] = set()
    count = 0
    for outcome in runs:
        count += sum(fp in seen for fp in outcome.new_comments)
        seen |= {c.fingerprint for c in outcome.comments}
        seen |= set(outcome.settled) | set(outcome.new_comments)
    return count


def unrelated_files(case: Case) -> dict[str, bytes | None]:
    """Returns the unrelated push: the case's own, or one notes file no spec covers."""
    files = case.pushes.get(UNRELATED_PUSH)
    if files is not None:
        return {p: None if t is None else t.encode("utf-8") for p, t in files.items()}
    return {f"docs/notes-{case.pr_number}.txt": b"Notes that no spec covers.\n"}


def moved_files(case: Case) -> dict[str, bytes | None]:
    """Returns the move push: three blank lines at the top of each changed code file."""
    files = case.pushes.get(MOVED_PUSH)
    if files is not None:
        return {p: None if t is None else t.encode("utf-8") for p, t in files.items()}
    base = base_files(case)
    return {
        path: MOVE_PREFIX + data
        for path, data in sorted(head_changes(case).items())
        if base.get(path) != data and not path.endswith(".md") and not path.startswith(".specone/")
    }


def waive(github: FakeGitHub, pr_number: int, fingerprint: str, lens: str) -> None:
    """Adds a `/specone waive` reply from a user with write access to the finding's thread."""
    bot_id, bot_login = github.account
    github.permissions[WAIVER_USER] = "write"
    reply = {
        "id": 900_000 + len(github.threads.get(pr_number, [])),
        "user": {"id": 900_001, "login": WAIVER_USER},
        "body": f"/specone waive {short(fingerprint, lens)} accepted for the evaluation",
        "created_at": "2026-01-02T00:00:00Z",
    }
    for thread in github.threads.get(pr_number, []):
        first = (thread.get("comments") or [{}])[0]
        if markers.finding_marker(fingerprint) in str(first.get("body", "")):
            thread["comments"].append(reply)
            return
    first = {
        "id": 800_000 + len(github.threads.get(pr_number, [])),
        "user": {"id": bot_id, "login": bot_login},
        "body": f"Finding.\n\n{markers.finding_marker(fingerprint)}",
        "created_at": "2026-01-01T00:00:00Z",
    }
    github.threads.setdefault(pr_number, []).append(
        {"resolved_by": None, "comments": [first, reply]}
    )


def _found(outcome: Outcome) -> set[str]:
    return {c.fingerprint for c in outcome.comments} | set(outcome.settled)


def _after_move(repo: Repo, case: Case) -> str:
    files = moved_files(case)
    return push(repo, files, "move code down") if files else repo.head_sha


def sequence(case: Case, reviewer: Reviewer, workdir: Path) -> StabilityResult:
    """Runs the reuse-on sequence on one case and returns its checks.

    Args:
        case: The case.
        reviewer: The system (specone-review).
        workdir: An empty folder the suite owns.
    """
    target = workdir / "repo"
    target.mkdir(parents=True)
    repo = build(case, target)
    github = FakeGitHub()
    first = reviewer.review(repo, repo.head_sha, github)
    second = reviewer.review(repo, repo.head_sha, github)
    unrelated_sha = push(repo, unrelated_files(case), "notes")
    unrelated = reviewer.review(repo, unrelated_sha, github)
    waived = first.comments[0] if first.comments else None
    if waived is not None:
        waive(github, case.pr_number, waived.fingerprint, waived.lens or "finding")
    moved = reviewer.review(repo, _after_move(repo, case), github)
    posted_after = {c.fingerprint for c in moved.comments}
    return StabilityResult(
        case_id=case.id,
        second_llm_calls=second.llm_calls,
        second_new_comments=len(second.new_comments),
        unrelated_new_comments=len(unrelated.new_comments),
        moved_lost=tuple(sorted(_found(first) - _found(moved))),
        waived=None if waived is None else waived.fingerprint,
        waived_posted=waived is not None and waived.fingerprint in posted_after,
        re_raised=count_re_raised([first, second, unrelated, moved]),
        note="" if waived is not None else NO_WAIVER,
    )


def as_dict(result: StabilityResult) -> Mapping[str, object]:
    """Returns the result as JSON values."""
    return {
        "case_id": result.case_id,
        "second_llm_calls": result.second_llm_calls,
        "second_new_comments": result.second_new_comments,
        "unrelated_new_comments": result.unrelated_new_comments,
        "moved_lost": list(result.moved_lost),
        "waived": result.waived,
        "waived_posted": result.waived_posted,
        "re_raised": result.re_raised,
        "note": result.note,
    }
