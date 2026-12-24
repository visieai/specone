# Change note: Measure every build the same way (METRICS-BASELINE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/metrics-baseline/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: no findings.

## What changed

- Only amended in v0.32 (AC text; code changed under the specs named); the earlier change is in `changes/2026-12-12-metrics-baseline.md`.
- AC03 (METRICS-SINCE): the summary across specs has a `since` field (null without `--since`) and one more text line with `--since <ref>`.
- AC02 (WAIVE-ONE): `accepted` is no longer a finding status; waivers are counted by type.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| METRICS-BASELINE-AC01 Agent runs with tokens | unchanged | `plugin/cli/tests/test_metrics.py`, `plugin/cli/tests/test_metrics_baseline.py` |
| METRICS-BASELINE-AC02 More in the per-spec summary | changed | `plugin/cli/tests/test_metrics_baseline.py` |
| METRICS-BASELINE-AC03 Summary across specs | changed | `plugin/cli/tests/test_metrics_baseline.py` |

## Decisions made during the work

- AC02 and AC03 amended through `specone amend`; owner re-approval (2026-12-23).
- No waived findings and no forced moves.

## Follow-ups

- None.
