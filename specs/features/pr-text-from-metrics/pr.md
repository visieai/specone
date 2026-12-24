feat(PR-TEXT-FROM-METRICS): the CLI writes the review counts of pr.md and the change note

## What changed

- `specone metrics record` returns `review_text`, one Review line built only from the recorded findings (AC01). After WAIVE-ONE, `accepted` is no longer a status and waivers are counted by type.
- The done step copies that line unchanged into `pr.md` and the change note (AC02).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| PR-TEXT-FROM-METRICS-AC01 | metrics record returns the Review line | plugin/cli/tests/test_pr_text_from_metrics.py |
| PR-TEXT-FROM-METRICS-AC02 | The done step copies the line | plugin/cli/tests/test_pr_text_from_metrics.py, plugin/cli/tests/test_skill_done.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T18:51:52Z |
| green | `make -C ../.. test-spec SPEC=PR-TEXT-FROM-METRICS` | 0 | 2026-12-23T16:56:20Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-pr-text-from-metrics.md](changes/2026-12-24-pr-text-from-metrics.md)
