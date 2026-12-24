# Change note: Shared batch files never make another spec's proof stale (DONE-SHARED-FILES)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/done-shared-files/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

Committing another spec's done files (its `spec.md` status and History with unchanged AC hashes, its `pr.md` and its change note) no longer makes every other spec's verify run stale, so a batch can close its specs one after another without a new verify round. Every other file still makes the verify run stale, and paths are matched exactly. The end review follows REVIEW-REUSE-AC03 only.
- AC01 amended (owner decision 2026-12-24): another spec's `review.sarif` is a shared batch file, so specs reviewed one after another keep their verify runs current (`_shared_file` in `workflow.py`; test `test_DONE_SHARED_FILES_AC01_other_review_sarif_keeps_verify`, red then green).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| DONE-SHARED-FILES-AC01 | new | plugin/cli/tests/test_done_shared_files.py |
| DONE-SHARED-FILES-AC02 | new | plugin/cli/tests/test_done_shared_files.py, plugin/cli/tests/test_hardening_batch.py |
| DONE-SHARED-FILES-AC03 | new | plugin/cli/tests/test_done_shared_files.py |

## Decisions made during the work

- Owner decision 2026-12-22: one rule; `docs/PROGRESS.md` is no longer a shared file; the spec covers the verify run only (AC01-AC03 amended).
- No waivers and no forced moves.

## Follow-ups

- None.
