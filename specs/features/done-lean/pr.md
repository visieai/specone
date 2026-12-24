feat(DONE-LEAN): The done step needs no second review and verify runs tests once

## What changed

AC text amended in v0.32 only; the behavior was built and proven by GREEN-ONCE. DONE-LEAN-AC02's `specone testrun --skip-proven` now also works with `--phase green` as GREEN-ONCE-AC01 says; only `--phase red` stays a usage error. The earlier change note `changes/2026-12-14-done-lean.md` covers v0.25.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DONE-LEAN-AC01 | Done-step files do not make the review stale | plugin/cli/tests/test_done_shared_files.py, plugin/cli/tests/test_hardening_batch.py |
| DONE-LEAN-AC02 | Verify runs the spec's test only when needed | plugin/cli/tests/test_done_lean.py, plugin/cli/tests/test_skill_verify.py, plugin/cli/tests/test_verify_once.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T11:24:43Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-24T00:51:22Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-done-lean.md](changes/2026-12-24-done-lean.md)
