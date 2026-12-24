feat(PARALLEL-CHECK): Two make check runs in one folder both pass

## What changed

Two `make check` runs in one folder both pass. `make coverage` makes its own temporary folder with `mktemp -d`, keeps the CLI and review coverage data there (`COVERAGE_FILE`), and a shell `trap` removes the folder on every exit, including INT and TERM. A failed delete is reported.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| PARALLEL-CHECK-AC01 | Each run uses its own coverage data folder | plugin/cli/tests/test_parallel_check.py |
| PARALLEL-CHECK-AC02 | Two runs at once both pass | plugin/cli/tests/test_parallel_check.py |
| PARALLEL-CHECK-AC03 | The folder is removed on every exit | plugin/cli/tests/test_parallel_check.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T17:56:36Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T07:12:58Z |

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-parallel-check.md](changes/2026-12-24-parallel-check.md)
