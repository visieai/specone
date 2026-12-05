"""The `fail-on` gate (ACTION-IO-AC05).

Counted findings are open findings from a check without the LLM and open
LLM findings that passed reproduction, whatever `min-severity` and
`max-comments` say. Reused runs pass their carried-over findings here too.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from specone_review.findings import Finding, Severity


def counted(
    findings: Sequence[Finding], *, statuses: Mapping[str, str], reproduce: int
) -> list[Finding]:
    """Returns the findings the gate looks at.

    Args:
        findings: Findings of this run (or carried over by a reused run).
        statuses: Store status by fingerprint; a missing fingerprint is open.
        reproduce: Passes an LLM finding needs (the `reproduce` input).

    Returns:
        The counted findings, in input order.
    """
    return [
        found
        for found in findings
        if statuses.get(found.fingerprint, "open") == "open"
        and (found.origin == "deterministic" or found.passes >= reproduce)
    ]


def failing(counted_findings: Sequence[Finding], fail_on: Severity | None) -> list[Finding]:
    """Returns the counted findings at or above `fail_on` (none for "never")."""
    if fail_on is None:
        return []
    return [found for found in counted_findings if found.severity >= fail_on]


def exit_code(
    counted_findings: Sequence[Finding], fail_on: Severity | None, *, fail_closed: bool = False
) -> int:
    """Returns the job's exit code.

    Args:
        counted_findings: The counted findings.
        fail_on: The `fail-on` severity; None for "never".
        fail_closed: The run is partial for an LLM error or a GitHub rate
            limit, so it fails unless `fail-on` is "never" (PARTIAL-RUNS-AC01, AC02).

    Returns:
        1 when failing closed, or when a counted finding is at or above
        `fail_on`; else 0.
    """
    if fail_closed and fail_on is not None:
        return 1
    return 1 if failing(counted_findings, fail_on) else 0
