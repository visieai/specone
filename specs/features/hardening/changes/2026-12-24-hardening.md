# Change note: Review and proof hardening (HARDENING)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/hardening/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: no findings.

## What changed

- Amended only in v0.32: HARDENING-AC02 lists no `ignored_loaders` and gives no warning for a run in a clean checkout, where those files are absent (CLEAN-RUN-AC01).
- The owner re-approved the spec: the old v1 approval hash did not see AC continuation lines.
- No behavior change in this spec in v0.32: the AC text was amended by later specs, whose own red and green runs prove the behavior; this spec got a green rebuild and a clean end review.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| HARDENING-AC01 | unchanged | plugin/cli/tests/test_hardening_batch.py |
| HARDENING-AC02 | changed | plugin/cli/tests/test_hardening_batch.py |
| HARDENING-AC03 | unchanged | plugin/cli/tests/test_fix_batch_two.py, plugin/cli/tests/test_hardening_batch.py, plugin/cli/tests/test_skill_review.py |
| HARDENING-AC04 | unchanged | plugin/cli/tests/test_hardening_batch.py |
| HARDENING-AC05 | unchanged | plugin/cli/tests/test_trace.py |

## Decisions made during the work

- CLEAN-RUN-AC01 amended AC02 (owner approval of CLEAN-RUN, D0034).
- No waivers and no forced moves.

## Follow-ups

- None.
