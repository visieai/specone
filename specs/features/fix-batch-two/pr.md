feat(FIX-BATCH-TWO): AC01 names --phase red after GREEN-ONCE

## What changed

- Amended only in v0.32 (first done in v0.22, change note `changes/2026-12-14-fix-batch-two.md`); this note covers the v0.32 change.
- AC01 text aligned with the code: GREEN-ONCE-AC01 made `--skip-proven` work with `--phase green`, so the unsupported phase is now `red` and the usage error names green or verify.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FIX-BATCH-TWO-AC01 | The phase rule comes first | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC02 | Shown commands stay on one line | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC03 | Shared test helpers do not rerun tests | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC04 | The Claude Code check reads the right sentence | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC05 | The testrun schema requires exactly one shape | plugin/cli/tests/schema_check.py, plugin/cli/tests/test_fix_batch_two.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-14T05:16:53Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T11:32:54Z |

The red run is from the original v0.22 build; v0.32 rebuilt after the amend with a green run only.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-fix-batch-two.md](changes/2026-12-24-fix-batch-two.md)
