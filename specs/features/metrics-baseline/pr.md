feat(METRICS-BASELINE): Measure every build the same way

## What changed

- Only amended in v0.32 (AC text; code changed under the specs named); the earlier change is in `changes/2026-12-12-metrics-baseline.md`.
- AC03 (METRICS-SINCE): the summary across specs has a `since` field (null without `--since`) and one more text line with `--since <ref>`.
- AC02 (WAIVE-ONE): `accepted` is no longer a finding status; waivers are counted by type.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| METRICS-BASELINE-AC01 | Agent runs with tokens | plugin/cli/tests/test_metrics.py, plugin/cli/tests/test_metrics_baseline.py |
| METRICS-BASELINE-AC02 | More in the per-spec summary | plugin/cli/tests/test_metrics_baseline.py |
| METRICS-BASELINE-AC03 | Summary across specs | plugin/cli/tests/test_metrics_baseline.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test` | 2 | 2026-12-12T11:28:50Z |
| green (last) | `make -C ../.. test-spec SPEC=METRICS-BASELINE` | 0 | 2026-12-23T16:55:48Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-metrics-baseline.md](changes/2026-12-24-metrics-baseline.md)
