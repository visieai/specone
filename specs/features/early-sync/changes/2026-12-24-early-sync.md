# Change note: The spec sync runs for each spec right after its green run (EARLY-SYNC)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/early-sync/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- The review step runs the spec sync on the whole branch diff right after the green run, unless a clean sync is reusable.
- Only a clean sync is recorded (`last_sync` keeps the commit and the AC hash, through the internal `findings synced`).
- Verify reuses a recorded clean sync and says so in one line; a change to the spec's own files or ACs runs the sync again.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| EARLY-SYNC-AC01 | new | plugin/cli/tests/test_early_sync.py |
| EARLY-SYNC-AC02 | new | plugin/cli/tests/test_early_sync.py |
| EARLY-SYNC-AC03 | new | plugin/cli/tests/test_early_sync.py |
| EARLY-SYNC-AC04 | new | plugin/cli/tests/test_early_sync.py, plugin/cli/tests/test_flow_trim.py |

## Decisions made during the work

- Owner decision 2026-12-22: `last_sync` records the commit (no diff hash); reuse follows REVIEW-REUSE's own-file rule; `diff_sha256` and `--synced` dropped.
- REVIEW-SKIP-AC03 amended AC01: `sync_reuse` uses REVIEW-SKIP's kept-file rule from `last_sync`'s commit.
- No waivers and no forced moves.

## Follow-ups

- None.
