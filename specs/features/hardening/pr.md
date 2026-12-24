feat(HARDENING): Review and proof hardening

## What changed

- Amended only in v0.32: HARDENING-AC02 lists no `ignored_loaders` and gives no warning for a run in a clean checkout, where those files are absent (CLEAN-RUN-AC01).
- The owner re-approved the spec: the old v1 approval hash did not see AC continuation lines.
- No behavior change in this spec in v0.32: the AC text was amended by later specs, whose own red and green runs prove the behavior; this spec got a green rebuild and a clean end review.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| HARDENING-AC01 | Renamed secret files stay out of review diffs | plugin/cli/tests/test_hardening_batch.py |
| HARDENING-AC02 | Ignored files a test runner loads are reported | plugin/cli/tests/test_hardening_batch.py |
| HARDENING-AC03 | The done step's own edits keep the review current | plugin/cli/tests/test_fix_batch_two.py, plugin/cli/tests/test_hardening_batch.py, plugin/cli/tests/test_skill_review.py |
| HARDENING-AC04 | The quick-lane count sees the spec's branch | plugin/cli/tests/test_hardening_batch.py |
| HARDENING-AC05 | Which files count as tests | plugin/cli/tests/test_trace.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none in v0.32 (amended AC text only) | | |
| green (last) | `make -C ../.. test-spec SPEC=HARDENING` | 0 | 2026-12-23T11:36:58Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-hardening.md](changes/2026-12-24-hardening.md)
