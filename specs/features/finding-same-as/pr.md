feat(FINDING-SAME-AS): A review can re-report a known finding under its ID

## What changed

Amended only in v0.32, no new behavior in this spec. AC01 gets an And from FIX-FIRST-AC01: `same_as` with `"fixed": true` records a reviewer's fixed claim instead of a re-report. The behavior was built and tested by FIX-FIRST.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FINDING-SAME-AS-AC01 | A re-reported finding keeps its ID | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC02 | A wrong same_as is refused before any change | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC03 | The review step passes known IDs | `plugin/cli/tests/test_skill_review.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T16:39:32Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T11:27:57Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-finding-same-as.md](changes/2026-12-24-finding-same-as.md)
