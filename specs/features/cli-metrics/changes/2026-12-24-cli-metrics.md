# Change note: Metrics: add entries and record a summary (CLI-METRICS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/cli-metrics/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

AC text amended only in v0.32; no new behavior of its own. CLI-METRICS-AC01 now states today's behavior: free text in `specone metrics add` has the 10,000-character limit and the size refusal of STATE-SIZE-AC01 and STATE-SIZE-AC06, and `--tokens` and `--agents` above 10^15 exit 2 (FINISH-TOUCHES). CLI-METRICS-AC02 is unchanged; PR-TEXT-FROM-METRICS-AC01 adds `review_text` to the `metrics record` result through an amend line (AC text unchanged).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLI-METRICS-AC01: Add an entry | changed | plugin/cli/tests/test_metrics.py, plugin/cli/tests/test_skill_build.py |
| CLI-METRICS-AC02: Record the summary | unchanged | plugin/cli/tests/test_hardening.py, plugin/cli/tests/test_metrics.py |

## Decisions made during the work

- AC01 amended with STATE-SIZE and FINISH-TOUCHES (2026-12-23); the owner re-approved the spec. The plan stayed unchanged.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
