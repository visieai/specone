fix(REVIEW-BASE): A reopened spec's review covers only its own branch

## What changed

`specone findings scope <ID>` now starts the review at the branch's merge
base with `main` when the spec's last review is older than that merge base
(a finished spec reopened on a new branch). The review then reads only the
spec's own change instead of everything merged into `main` since the last
review. A last review on the branch, or at the merge base, stays the base;
`--base`, `--task` and `--full` are unchanged; any git error keeps the old
behaviour.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| REVIEW-BASE-AC01 | An older last review does not widen the review | `plugin/cli/tests/test_review_base.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (1 assertion failure) | 2026-12-08T05:03:27Z |
| green | `make -C ../.. test` | 0 | 2026-12-08T05:08:54Z |

## Review

Findings: 0 blockers, 0 majors, 0 minors, 1 nit (spec-compliance: a
squash-merged earlier branch keeps the review wide, as before); security:
none. Verify: `make -C ../.. check` and the spec's test passed;
`specone validate --require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-08-review-base.md](changes/2026-12-08-review-base.md)
