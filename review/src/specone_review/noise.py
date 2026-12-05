"""Noise controls: `min-severity`, `max-comments` and two-pass reproduction.

COST-NOISE-AC01 to AC03, with the budget stop of AC04 ending the passes.
`select` and `reproduce` are pure; `run_passes` calls the LLM through the
`ask` it is given.
"""

from __future__ import annotations

import dataclasses
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from specone_review.errors import Stopped, StopReason
from specone_review.findings import Finding, Severity
from specone_review.llm import LlmError


@dataclass(frozen=True)
class Selection:
    """Which open findings are posted inline, listed or only counted.

    Attributes:
        inline: At most `max-comments` findings that can be inline comments,
            worst first, with the findings that have no line in the diff
            ranked among them (shown "summary only", no comment slot).
        over_limit: The other findings at or above `min-severity`, worst
            first; listed in the summary.
        below: Count per severity of the findings below `min-severity`
            (only severities that occur).
    """

    inline: tuple[Finding, ...]
    over_limit: tuple[Finding, ...]
    below: dict[Severity, int]


def _order(found: Finding) -> tuple[int, str, int, str]:
    """Sort key: worst severity first, then path, start line and fingerprint.

    An AC-level finding sorts by its spec path at line 0.
    """
    if found.location is not None:
        path, line = found.location.path, found.location.start_line
    else:
        path, line = found.spec_path or "", 0
    return (-found.severity, path, line, found.fingerprint)


def select(
    findings: Sequence[Finding],
    min_severity: Severity,
    max_comments: int,
    *,
    placeable: Callable[[Finding], bool] | None = None,
) -> Selection:
    """Splits open, confirmed findings by `min-severity` and `max-comments` (AC01, AC02).

    The gate is not affected: it counts findings whatever this returns.

    Args:
        findings: Open, confirmed findings.
        min_severity: The `min-severity` input.
        max_comments: The `max-comments` input.
        placeable: Whether a finding has a line in the diff to comment on.
            A finding without one is shown in the summary table ("summary
            only") among the selected ones but takes no comment slot, so the
            slots go to findings that can be inline comments. None: every
            finding takes a slot.

    Returns:
        The selection; the order is total, so the input order never matters.
    """
    below = Counter(f.severity for f in findings if f.severity < min_severity)
    ranked = sorted((f for f in findings if f.severity >= min_severity), key=_order)
    inline: list[Finding] = []
    over: list[Finding] = []
    slots = max_comments
    for found in ranked:
        if placeable is not None and not placeable(found) and slots > 0:
            inline.append(found)
        elif slots > 0:
            inline.append(found)
            slots -= 1
        else:
            over.append(found)
    return Selection(
        inline=tuple(inline),
        over_limit=tuple(over),
        below=dict(sorted(below.items(), reverse=True)),
    )


def _same(first: Finding, second: Finding) -> bool:
    """Whether two findings of different passes report the same thing (AC03).

    Same fingerprint, or same lens, same AC, same file and overlapping line
    ranges. A finding without an AC matches only by fingerprint, so one lens
    never confirms another.
    """
    if first.fingerprint == second.fingerprint:
        return True
    a, b = first.location, second.location
    return (
        a is not None
        and b is not None
        and first.lens == second.lens
        and first.ac_id is not None
        and first.ac_id == second.ac_id
        and a.path == b.path
        and a.start_line <= b.end_line
        and b.start_line <= a.end_line
    )


def reproduce(
    first: Sequence[Finding], second: Sequence[Finding]
) -> tuple[list[Finding], list[Finding]]:
    """Splits the findings of two passes into confirmed and unconfirmed (AC03).

    Args:
        first: Findings of pass 1.
        second: Findings of pass 2.

    Returns:
        The confirmed findings (pass-1 copies with `passes=2`) and the
        findings either pass reported alone.
    """
    confirmed = [
        dataclasses.replace(f, passes=2) for f in first if any(_same(f, s) for s in second)
    ]
    unconfirmed = [f for f in first if not any(_same(f, s) for s in second)]
    unconfirmed += [s for s in second if not any(_same(f, s) for f in first)]
    return confirmed, unconfirmed


@dataclass(frozen=True)
class Review:
    """One pass over one AC: its findings and, when the model gave one, its verdict."""

    findings: tuple[Finding, ...] = ()
    verdict: str | None = None


Ask = Callable[[str], Review]
"""Reviews one AC in one pass; raises `Stopped` or `LlmError` when no call could be made."""


@dataclass(frozen=True)
class Passes:
    """The outcome of the LLM passes over the ACs.

    Attributes:
        confirmed: Findings to post and count.
        unconfirmed: Findings one pass reported alone; summary only.
        not_reviewed: The AC a stop hit and every later one, in the given order.
        stop: Why the passes stopped early; None when every AC was reviewed.
        verdicts: AC ID to the verdict of pass 1, for the ACs reviewed.
    """

    confirmed: tuple[Finding, ...]
    unconfirmed: tuple[Finding, ...]
    not_reviewed: tuple[str, ...]
    stop: StopReason | None
    verdicts: dict[str, str] = dataclasses.field(default_factory=dict)


def run_passes(ac_ids: Sequence[str], ask: Ask, passes: int) -> Passes:
    """Asks about each AC `passes` times back to back and confirms the findings (AC03).

    A `Stopped` limit (AC04) or an `LlmError` after its retries
    (PARTIAL-RUNS-AC01) ends the passes; that AC's findings so far are
    dropped, so an AC is reviewed by every pass or not at all.

    Args:
        ac_ids: The ACs to review, in review order.
        ask: Reviews one AC in one pass.
        passes: The `reproduce` input (1 or 2).

    Returns:
        The passes' outcome.
    """
    confirmed: list[Finding] = []
    unconfirmed: list[Finding] = []
    verdicts: dict[str, str] = {}
    for index, ac in enumerate(ac_ids):
        try:
            runs = [ask(ac) for _ in range(passes)]
        except (Stopped, LlmError) as err:
            reason: StopReason = err.reason if isinstance(err, Stopped) else "llm_error"
            return Passes(
                tuple(confirmed), tuple(unconfirmed), tuple(ac_ids[index:]), reason, verdicts
            )
        if runs[0].verdict is not None:
            verdicts[ac] = runs[0].verdict
        if passes == 1:
            confirmed += [dataclasses.replace(f, passes=1) for f in runs[0].findings]
        else:
            both, once = reproduce(runs[0].findings, runs[1].findings)
            confirmed += both
            unconfirmed += once
    return Passes(tuple(confirmed), tuple(unconfirmed), (), None, verdicts)
