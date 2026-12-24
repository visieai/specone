feat(CI-WINDOWS-FAST): Faster Windows CI: one queue, biggest first, more workers

## What changed

v0.32 changed only CI-WINDOWS-FAST-AC02's text, amended by CI-SPEED-AC03 (which built and proved it): the Windows test step also passes `--shard <n>/2`, on 2 runners. No code changed for this spec.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-WINDOWS-FAST-AC01 | One queue across projects, biggest first | plugin/cli/tests/test_ci_windows_fast.py |
| CI-WINDOWS-FAST-AC02 | The Windows test jobs use 8 workers | plugin/cli/tests/test_ci_windows_fast.py, plugin/cli/tests/test_windows.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (last, earlier build) | `make -C ../.. test` | 2 | 2026-12-21T20:01:04Z |
| green (last) | `make -C ../.. test-spec SPEC=CI-WINDOWS-FAST` | 0 | 2026-12-23T11:22:08Z |

No new red run in v0.32: only AC text was amended; CI-SPEED built and proved the behavior.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-windows-fast.md](changes/2026-12-24-ci-windows-fast.md)
