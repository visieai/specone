# Change note: Review diff holds only the spec's own files (REVIEW-SCOPE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/review-scope/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

- `specone findings scope` without `--task` or `--full` writes a diff of only the spec's own files and reports how many changed files it left out (AC01).
- Kept: the spec's `code` and `tests` files, files its own commits changed, files that name its AC IDs, merge conflict fixes and any change no other spec can be credited with; when git cannot tell, every changed file is kept (AC02).
- `--task` and `--full` reviews stay as they were (AC03).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| REVIEW-SCOPE-AC01 | new | plugin/cli/tests/test_review_scope.py |
| REVIEW-SCOPE-AC02 | new | plugin/cli/tests/test_minors_cleanup.py, plugin/cli/tests/test_review_scope.py, plugin/cli/tests/test_review_skip.py |
| REVIEW-SCOPE-AC03 | new | plugin/cli/tests/test_review_scope.py |

## Decisions made during the work

- Owner: all 8 improvements in v0.32 (2026-12-23).
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
