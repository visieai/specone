feat(DONE-SHARED-FILES): Shared batch files never make another spec's proof stale

## What changed

Committing another spec's done files (its `spec.md` status and History with unchanged AC hashes, its `pr.md` and its change note) no longer makes every other spec's verify run stale, so a batch can close its specs one after another without a new verify round. Every other file still makes the verify run stale, and paths are matched exactly. The end review follows REVIEW-REUSE-AC03 only.
- AC01 amended (owner decision 2026-12-24): another spec's `review.sarif` is a shared batch file, so specs reviewed one after another keep their verify runs current (`_shared_file` in `workflow.py`; test `test_DONE_SHARED_FILES_AC01_other_review_sarif_keeps_verify`, red then green).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DONE-SHARED-FILES-AC01 | Shared batch files keep the verify run current | plugin/cli/tests/test_done_shared_files.py |
| DONE-SHARED-FILES-AC02 | Every other file still makes the verify run stale | plugin/cli/tests/test_done_shared_files.py, plugin/cli/tests/test_hardening_batch.py |
| DONE-SHARED-FILES-AC03 | Paths are matched exactly | plugin/cli/tests/test_done_shared_files.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make test-spec SPEC=DONE-SHARED-FILES` | 2 | 2026-12-22T16:01:31Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T06:31:55Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-done-shared-files.md](changes/2026-12-24-done-shared-files.md)
