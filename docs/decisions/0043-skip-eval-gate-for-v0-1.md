# 0043: Skip the paid eval gate (H.2) for v0.1.0

- Status: accepted
- Date: 2026-12-05
- Decided by: product owner ("skip the eval gate for v0.1.0")

## Context

The owner plan ([D0040](0040-owner-plan-2026-12-02.md), step H.2) made a
valid passing paid eval run a hard prerequisite for the v0.1.0 release.
Every attempt (2026-12-04) returned Claude's `usage_limit_reached` weekly
limit message, so no valid result exists. All deterministic gates pass
(`make check`, `make mass`, `make tool-check`, `specone validate
--require-tests`).

## Decision

1. v0.1.0 is released without a paid eval result. H.2 is not a release
   gate for v0.1.0.
2. The deterministic release checks still gate the release (H.3).
3. The quota-blocked batches are not product evidence and are not cited as
   such.

## Consequences

- Agent behavior of v0.1.0 is unmeasured by the paid suite at release.
- Run the documented paid suite (`evals/README.md`) after the weekly limit
  resets and record the result in `docs/PROGRESS.md`; regressions it finds
  are fixed in a later release.
- This applies to v0.1.0 only; later releases keep the eval gate unless the
  owner decides otherwise.
