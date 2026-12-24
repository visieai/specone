# Change note: A review can re-report a known finding under its ID (FINDING-SAME-AS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/finding-same-as/spec.md`
- Commit range: 3eca7329..6844407c
- Review: no findings.

## What changed

Amended only in v0.32, no new behavior in this spec. AC01 gets an And from FIX-FIRST-AC01: `same_as` with `"fixed": true` records a reviewer's fixed claim instead of a re-report. The behavior was built and tested by FIX-FIRST.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FINDING-SAME-AS-AC01 | changed | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC02 | unchanged | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC03 | unchanged | `plugin/cli/tests/test_skill_review.py` |

## Decisions made during the work

- Waivers: none.

## Follow-ups

- None.
