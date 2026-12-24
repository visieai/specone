feat(CI-QUEUE-MACOS): the merge queue runs macOS on macOS, a pull request on Linux

## What changed

- Amended only in v0.32 (first done in v0.31, change note `changes/2026-12-22-ci-queue-macos.md`); this note covers the v0.32 changes.
- AC01, amended by CI-DOCS-FAST and then CI-SPEED-AC01/AC02: the `os-tests` macOS entry runs on `macos-latest` in the merge queue and on `ubuntu-latest`, steps skipped, on every pull request; the matrix gains two Windows shards. `test_ci_queue_macos.py` follows the new AC text.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-QUEUE-MACOS-AC01 | The merge queue runs macOS on macOS, a pull request on Linux | plugin/cli/tests/test_ci_queue_macos.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-21T17:44:26Z |
| green | `make -C ../.. test-spec SPEC=CI-QUEUE-MACOS` | 0 | 2026-12-23T11:22:06Z |

The red run is from the original v0.31 build; v0.32 rebuilt after the amend with a green run only.

## Review

Review: 5 findings; by severity: blocker 1, major 0, minor 2, nit 2; by lens: security 1, spec-compliance 4; open 0, fixed 5, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-queue-macos.md](changes/2026-12-24-ci-queue-macos.md)
