feat(METRICS-SINCE): batch outcome report with metrics summary --since <ref>

## What changed

- `specone metrics summary --since <ref>` picks the specs finished since a git ref (AC01) and gives the batch's medians and totals (AC02).
- A ref that cannot be used gives a clear error (AC03).
- `map --fill` records a `fill_refused` entry when it refuses an old branch, and the summary counts it (AC04).
- METRICS-BASELINE-AC03 and MAP-FILL-BRANCH-AC01 were amended for this.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| METRICS-SINCE-AC01 | Pick the specs finished since a ref | plugin/cli/tests/test_metrics_since.py |
| METRICS-SINCE-AC02 | Medians and totals of the batch | plugin/cli/tests/test_metrics_since.py |
| METRICS-SINCE-AC03 | A ref that cannot be used | plugin/cli/tests/test_metrics_since.py |
| METRICS-SINCE-AC04 | An old-branch refusal is recorded | plugin/cli/tests/test_map_fill_branch.py, plugin/cli/tests/test_metrics_since.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=METRICS-SINCE` | 2 | 2026-12-23T06:33:35Z |
| green | `make -C ../.. test-spec SPEC=METRICS-SINCE` | 0 | 2026-12-23T07:12:21Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-metrics-since.md](changes/2026-12-24-metrics-since.md)
