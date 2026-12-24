# Change note: Skip a re-review when nothing of the spec changed (REVIEW-SKIP)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/review-skip/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

A spec's last review is now reused when no file changed since it is one of the spec's kept files (REVIEW-SCOPE's rule), also for specs with empty `code` and `tests` lists: `specone findings scope` returns `reuse: true` and no reviewer or spec sync agent starts. Uncommitted work outside the spec's lists does not stop the reuse. The done guard and the spec sync use the same rule. Expected outcome: 0 agent runs per no-change re-review.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| REVIEW-SKIP-AC01 | new | plugin/cli/tests/test_done_shared_files.py, plugin/cli/tests/test_review_reuse.py, plugin/cli/tests/test_review_skip.py |
| REVIEW-SKIP-AC02 | new | plugin/cli/tests/test_review_skip.py |
| REVIEW-SKIP-AC03 | new | plugin/cli/tests/test_early_sync.py, plugin/cli/tests/test_review_skip.py |

## Decisions made during the work

- Owner: all 8 improvements in v0.32 (2026-12-23); CLI reuse only, review models and lenses unchanged.
- REVIEW-REUSE and EARLY-SYNC ACs amended to match (266af173).
- Review: no findings. No waivers, no forced moves.

## Follow-ups

- Count agent runs per no-change re-review in the next batch (target 0).
