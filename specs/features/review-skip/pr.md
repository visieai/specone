feat(REVIEW-SKIP): Skip a re-review when nothing of the spec changed

## What changed

A spec's last review is now reused when no file changed since it is one of the spec's kept files (REVIEW-SCOPE's rule), also for specs with empty `code` and `tests` lists: `specone findings scope` returns `reuse: true` and no reviewer or spec sync agent starts. Uncommitted work outside the spec's lists does not stop the reuse. The done guard and the spec sync use the same rule. Expected outcome: 0 agent runs per no-change re-review.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| REVIEW-SKIP-AC01 | Reuse when no kept file changed | plugin/cli/tests/test_done_shared_files.py, plugin/cli/tests/test_review_reuse.py, plugin/cli/tests/test_review_skip.py |
| REVIEW-SKIP-AC02 | Uncommitted work outside the spec's lists | plugin/cli/tests/test_review_skip.py |
| REVIEW-SKIP-AC03 | The done guard and the spec sync use the same rule | plugin/cli/tests/test_early_sync.py, plugin/cli/tests/test_review_skip.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=REVIEW-SKIP` (in `plugin/cli`) | 2 | 2026-12-23T09:37:33Z |
| green | `make -C ../.. test-spec SPEC=REVIEW-SKIP` (in `plugin/cli`) | 0 | 2026-12-23T09:43:01Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test-spec SPEC=REVIEW-SKIP` (in `plugin/cli`) | 0 | 2026-12-24T01:03:21Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-review-skip.md](changes/2026-12-24-review-skip.md)
