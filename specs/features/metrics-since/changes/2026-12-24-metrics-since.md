# Change note: Batch outcome report: metrics summary --since <ref> (METRICS-SINCE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/metrics-since/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- `specone metrics summary --since <ref>` picks the specs finished since a git ref (AC01) and gives the batch's medians and totals (AC02).
- A ref that cannot be used gives a clear error (AC03).
- `map --fill` records a `fill_refused` entry when it refuses an old branch, and the summary counts it (AC04).
- METRICS-BASELINE-AC03 and MAP-FILL-BRANCH-AC01 were amended for this.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| METRICS-SINCE-AC01 | new | plugin/cli/tests/test_metrics_since.py |
| METRICS-SINCE-AC02 | new | plugin/cli/tests/test_metrics_since.py |
| METRICS-SINCE-AC03 | new | plugin/cli/tests/test_metrics_since.py |
| METRICS-SINCE-AC04 | new | plugin/cli/tests/test_map_fill_branch.py, plugin/cli/tests/test_metrics_since.py |

## Decisions made during the work

- Owner moved proposals H2 and S4 into v0.32 on 2026-12-23.
- Review F1 (old-branch check by reason text) was fixed.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
