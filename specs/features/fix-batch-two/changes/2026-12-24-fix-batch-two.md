# Change note: Small fixes and improvements found while building v0.22.0 (FIX-BATCH-TWO)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/fix-batch-two/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

- Amended only in v0.32 (first done in v0.22, change note `changes/2026-12-14-fix-batch-two.md`); this note covers the v0.32 change.
- AC01 text aligned with the code: GREEN-ONCE-AC01 made `--skip-proven` work with `--phase green`, so the unsupported phase is now `red` and the usage error names green or verify.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FIX-BATCH-TWO-AC01 | changed | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC02 | unchanged | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC03 | unchanged | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC04 | unchanged | plugin/cli/tests/test_fix_batch_two.py |
| FIX-BATCH-TWO-AC05 | unchanged | plugin/cli/tests/schema_check.py, plugin/cli/tests/test_fix_batch_two.py |

## Decisions made during the work

- AC text aligned during the v0.32 integration (2026-12-23) and re-approved by the owner.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
