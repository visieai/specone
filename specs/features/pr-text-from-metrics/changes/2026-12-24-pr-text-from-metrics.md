# Change note: The CLI writes the review counts of pr.md and the change note (PR-TEXT-FROM-METRICS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/pr-text-from-metrics/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

- `specone metrics record` returns `review_text`, one Review line built only from the recorded findings (AC01). After WAIVE-ONE, `accepted` is no longer a status and waivers are counted by type.
- The done step copies that line unchanged into `pr.md` and the change note (AC02).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| PR-TEXT-FROM-METRICS-AC01 | new | plugin/cli/tests/test_pr_text_from_metrics.py |
| PR-TEXT-FROM-METRICS-AC02 | new | plugin/cli/tests/test_pr_text_from_metrics.py, plugin/cli/tests/test_skill_done.py |

## Decisions made during the work

- Owner decision 2026-12-22: AC03 (a `done_review_counts` guard) dropped.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
