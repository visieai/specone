feat(CI-DOCS-FAST): A docs-only pull request runs the macOS check on Linux

## What changed

The required `os-tests` CI checks no longer wait for a macOS or Windows runner on a pull request: the OS entries run on `ubuntu-latest` with their test steps skipped, and the job says why. The merge queue still runs them on `matrix.os`. Built as a docs-only rule, then widened in this release by CI-SPEED-AC01/AC05 to every pull request (AC01 and AC02 amended).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-DOCS-FAST-AC01 | The OS runner follows the event | `plugin/cli/tests/test_ci_docs_fast.py` |
| CI-DOCS-FAST-AC02 | The job says why | `plugin/cli/tests/test_ci_docs_fast.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T16:44:31Z |
| green | `make -C ../.. test-spec SPEC=CI-DOCS-FAST` | 0 | 2026-12-23T11:21:57Z |

## Review

Review: 2 findings; by severity: blocker 0, major 1, minor 0, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-docs-fast.md](changes/2026-12-24-ci-docs-fast.md)
