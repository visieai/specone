feat(STALE-MAIN): measure a spec's branch from origin/main when the local main is behind

## What changed

When the local `main` (or `master`) is strictly behind `origin/main`, the branch is measured from the merge base with the remote branch (source `merge_base:origin/main`), so a stale local main no longer inflates the quick-lane count, review scope, verify diff or `map --fill`. All other cases are unchanged.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| STALE-MAIN-AC01 | A local main behind the remote one is not used | plugin/cli/tests/test_stale_main.py |
| STALE-MAIN-AC02 | Other cases are unchanged | plugin/cli/tests/test_stale_main.py |

## Red and green

- red: `make -C ../.. test`, exit 2, 399 s
- green: `make -C ../.. test`, exit 0, 439 s

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[changes/2026-12-10-stale-main.md](changes/2026-12-10-stale-main.md)
