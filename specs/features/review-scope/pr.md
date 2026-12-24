feat(REVIEW-SCOPE): the review diff holds only the spec's own files

## What changed

- `specone findings scope` without `--task` or `--full` writes a diff of only the spec's own files and reports how many changed files it left out (AC01).
- Kept: the spec's `code` and `tests` files, files its own commits changed, files that name its AC IDs, merge conflict fixes and any change no other spec can be credited with; when git cannot tell, every changed file is kept (AC02).
- `--task` and `--full` reviews stay as they were (AC03).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| REVIEW-SCOPE-AC01 | The default review diff keeps only the spec's files | plugin/cli/tests/test_review_scope.py |
| REVIEW-SCOPE-AC02 | Which changed files are kept | plugin/cli/tests/test_minors_cleanup.py, plugin/cli/tests/test_review_scope.py, plugin/cli/tests/test_review_skip.py |
| REVIEW-SCOPE-AC03 | Other review modes stay as they are | plugin/cli/tests/test_review_scope.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=REVIEW-SCOPE` | 2 | 2026-12-23T09:28:29Z |
| green | `make -C ../.. test-spec SPEC=REVIEW-SCOPE` | 0 | 2026-12-23T09:34:37Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-review-scope.md](changes/2026-12-24-review-scope.md)
