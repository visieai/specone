feat(EARLY-SYNC): The spec sync runs for each spec right after its green run

## What changed

- The review step runs the spec sync on the whole branch diff right after the green run, unless a clean sync is reusable.
- Only a clean sync is recorded (`last_sync` keeps the commit and the AC hash, through the internal `findings synced`).
- Verify reuses a recorded clean sync and says so in one line; a change to the spec's own files or ACs runs the sync again.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| EARLY-SYNC-AC01 | The full scope reports a reusable clean sync | plugin/cli/tests/test_early_sync.py |
| EARLY-SYNC-AC02 | Only a clean sync is recorded | plugin/cli/tests/test_early_sync.py |
| EARLY-SYNC-AC03 | Review runs the sync right after green | plugin/cli/tests/test_early_sync.py |
| EARLY-SYNC-AC04 | Verify reuses a clean sync | plugin/cli/tests/test_early_sync.py, plugin/cli/tests/test_flow_trim.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `PYTHONPATH=src ../../.venv/bin/python -m unittest tests.test_early_sync tests.test_flow_trim` | 1 | 2026-12-22T16:51:22Z |
| green (last) | `make -C ../.. test-spec SPEC=EARLY-SYNC` | 0 | 2026-12-23T11:27:48Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-early-sync.md](changes/2026-12-24-early-sync.md)
