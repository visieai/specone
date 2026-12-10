# Change note: A spec's branch is measured from the remote main when the local main is behind it (STALE-MAIN)

- Type: feature
- Date: 2026-12-10
- Spec: `specs/features/stale-main/spec.md`
- Commit range: main..HEAD

## What changed

When the local `main` (or `master`) is behind `origin/main` (`origin/master`), specone now measures a spec's branch from the merge base with the remote branch (source `merge_base:origin/main`). The quick-lane file count, review scope, verify diff, task count and `map --fill` no longer count the commits the local main is missing. Every other case (equal, ahead, diverged, no origin, a valid recorded `branch_base`) is unchanged.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| STALE-MAIN-AC01 | new | `plugin/cli/tests/test_stale_main.py` |
| STALE-MAIN-AC02 | new | `plugin/cli/tests/test_stale_main.py` |

## Decisions made during the work

- None: no waivers, no forced moves.

## Follow-ups

- None.
