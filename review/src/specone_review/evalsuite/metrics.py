"""Scoring against the labels, medians, agreement and the release gate (EVAL-SUITE-AC02, AC04).

Pure functions. A comment matches a label when AC, lens and file are equal
and their line ranges overlap; with `location_only`, file and lines are
enough. No model or person judges a comment during a run.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Final

from specone_review.evalsuite.corpus import Case, Label
from specone_review.evalsuite.systems import Comment, Outcome

if TYPE_CHECKING:
    from specone_review.evalsuite.stability import StabilityResult

MIN_PRECISION: Final = 0.80
MIN_RECALL: Final = 0.60
MIN_AGREEMENT: Final = 0.80


def matches(comment: Comment, label: Label, *, location_only: bool = False) -> bool:
    """Whether `comment` hits `label` (same AC, lens and file, overlapping lines)."""
    if comment.path != label.path:
        return False
    if comment.start_line > label.end_line or label.start_line > comment.end_line:
        return False
    return location_only or (comment.ac_id == label.ac_id and comment.lens == label.lens)


@dataclass(frozen=True)
class RunScore:
    """The scores of one run over the corpus.

    Attributes:
        precision: Correct posted comments / all posted comments, pooled;
            1.0 when nothing is posted.
        recall: Defect kind to labels hit / labels of that kind.
        verdict_accuracy: Labelled verdicts the run gave / labelled verdicts;
            None when no outcome has any verdict.
        comments: Case ID to posted comments.
        cost_usd: Case ID to cost (None when unknown).
        seconds: Case ID to wall time.
    """

    precision: float
    recall: Mapping[str, float]
    verdict_accuracy: float | None
    comments: Mapping[str, int]
    cost_usd: Mapping[str, Decimal | None]
    seconds: Mapping[str, float]


@dataclass(frozen=True)
class Summary:
    """The median of K runs (AC02).

    Attributes:
        precision: Median precision.
        recall: Defect kind to median recall.
        verdict_accuracy: Median verdict accuracy; None when no run has one.
        comments_per_pr: Mean over cases of the per-case median comments.
        cost_per_pr_usd: Mean over cases of the per-case median cost; None
            when a case's cost is unknown.
        seconds_per_pr: Mean over cases of the per-case median wall time.
        comments: Case ID to median comments.
    """

    precision: float
    recall: Mapping[str, float]
    verdict_accuracy: float | None
    comments_per_pr: float
    cost_per_pr_usd: Decimal | None
    seconds_per_pr: float
    comments: Mapping[str, int]


def score(
    cases: Sequence[Case],
    outcomes: Mapping[str, Outcome],
    *,
    location_only: bool = False,
    makes_verdicts: bool = False,
) -> RunScore:
    """Scores one run; cases without an outcome (a stopped run) are left out.

    Args:
        cases: The corpus cases.
        outcomes: Case ID to the run's outcome.
        location_only: Match comments by location only.
        makes_verdicts: The system is meant to give verdicts (specone-review and
            the plain prompt): with labelled verdicts, giving none scores 0.0
            instead of n/a, so a total verdict failure is never hidden.
    """
    scored = [case for case in cases if case.id in outcomes]
    posted = correct = 0
    hit: dict[str, int] = {}
    labels: dict[str, int] = {}
    right = asked = 0
    any_verdicts = any(outcomes[case.id].verdicts for case in scored)
    for case in scored:
        outcome = outcomes[case.id]
        for comment in outcome.comments:
            posted += 1
            correct += any(matches(comment, x, location_only=location_only) for x in case.labels)
        for item in case.labels:
            labels[case.kind] = labels.get(case.kind, 0) + 1
            found = any(matches(c, item, location_only=location_only) for c in outcome.comments)
            hit[case.kind] = hit.get(case.kind, 0) + found
        for ac, verdict in case.verdicts.items():
            asked += 1
            right += outcome.verdicts.get(ac) == verdict
    return RunScore(
        precision=correct / posted if posted else 1.0,
        recall={kind: hit[kind] / count for kind, count in sorted(labels.items())},
        verdict_accuracy=right / asked if asked and (any_verdicts or makes_verdicts) else None,
        comments={case.id: len(outcomes[case.id].comments) for case in scored},
        cost_usd={case.id: outcomes[case.id].cost_usd for case in scored},
        seconds={case.id: outcomes[case.id].seconds for case in scored},
    )


def _median_cost(values: Sequence[Decimal | None]) -> Decimal | None:
    if not values or any(v is None for v in values):
        return None
    return statistics.median([v for v in values if v is not None])


def summarize(runs: Sequence[RunScore]) -> Summary:
    """Returns the medians of the runs (K = 3 in the suite)."""
    if not runs:
        return Summary(1.0, {}, None, 0.0, None, 0.0, {})
    kinds = sorted({kind for r in runs for kind in r.recall})
    accuracies = [r.verdict_accuracy for r in runs if r.verdict_accuracy is not None]
    case_ids = sorted({case_id for r in runs for case_id in r.comments})
    comments = {
        case_id: int(
            statistics.median_low([r.comments[case_id] for r in runs if case_id in r.comments])
        )
        for case_id in case_ids
    }
    costs = [
        _median_cost([r.cost_usd[case_id] for r in runs if case_id in r.cost_usd])
        for case_id in case_ids
    ]
    seconds = [
        statistics.median([r.seconds[case_id] for r in runs if case_id in r.seconds])
        for case_id in case_ids
    ]
    known = [cost for cost in costs if cost is not None]
    return Summary(
        precision=statistics.median([r.precision for r in runs]),
        recall={
            kind: statistics.median([r.recall[kind] for r in runs if kind in r.recall])
            for kind in kinds
        },
        verdict_accuracy=statistics.median(accuracies) if accuracies else None,
        comments_per_pr=statistics.fmean(comments.values()) if comments else 0.0,
        cost_per_pr_usd=sum(known, Decimal(0)) / len(known)
        if costs and len(known) == len(costs)
        else None,
        seconds_per_pr=statistics.fmean(seconds) if seconds else 0.0,
        comments=comments,
    )


def agreement(a: Mapping[str, Outcome], b: Mapping[str, Outcome]) -> float:
    """Returns shared / all (case ID, fingerprint) pairs posted by two runs (AC04).

    1.0 when neither run posts anything.
    """
    first = {(case_id, c.fingerprint) for case_id, o in a.items() for c in o.comments}
    second = {(case_id, c.fingerprint) for case_id, o in b.items() for c in o.comments}
    union = first | second
    return len(first & second) / len(union) if union else 1.0


def _stability_reasons(result: StabilityResult) -> list[str]:
    where = f"stability of case {result.case_id}"
    reasons = []
    if result.second_llm_calls:
        reasons.append(
            f"{where}: the second review of the same head made {result.second_llm_calls} "
            "LLM calls; the maximum is 0"
        )
    if result.second_new_comments:
        reasons.append(
            f"{where}: the second review of the same head posted {result.second_new_comments} "
            "new comments; the maximum is 0"
        )
    if result.unrelated_new_comments:
        reasons.append(
            f"{where}: the review after an unrelated push posted "
            f"{result.unrelated_new_comments} new comments; the maximum is 0"
        )
    if result.moved_lost:
        reasons.append(
            f"{where}: {len(result.moved_lost)} findings were lost after moving code; "
            "the maximum is 0"
        )
    if result.waived_posted:
        reasons.append(f"{where}: the waived finding was posted again")
    if result.re_raised:
        reasons.append(f"{where}: re-raised {result.re_raised} findings; the maximum is 0")
    return reasons


def gate(
    summary: Summary,
    cases: Sequence[Case],
    *,
    agreement: float,
    stability: Sequence[StabilityResult],
) -> list[str]:
    """Returns why specone-review fails the release gate; empty means it passes.

    Each reason names the metric, its value and the threshold.
    """
    reasons: list[str] = []
    if summary.precision < MIN_PRECISION:
        reasons.append(
            f"precision {summary.precision:.2f} is below the minimum {MIN_PRECISION:.2f}"
        )
    for kind, value in sorted(summary.recall.items()):
        if value < MIN_RECALL:
            reasons.append(f"recall of {kind} {value:.2f} is below the minimum {MIN_RECALL:.2f}")
    for case in cases:
        median = summary.comments.get(case.id, 0)
        if case.kind == "clean" and median > 0:
            reasons.append(
                f"clean case {case.id} has a median of {median} comments; the maximum is 0"
            )
    if agreement < MIN_AGREEMENT:
        reasons.append(f"agreement {agreement:.2f} is below the minimum {MIN_AGREEMENT:.2f}")
    for result in stability:
        reasons += _stability_reasons(result)
    return reasons
