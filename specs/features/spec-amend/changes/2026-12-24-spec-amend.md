# Change note: Change an approved AC with one command (SPEC-AMEND)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/spec-amend/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

AC text amended in v0.32 only; the behavior was built and proven by the amending specs. AC01: a `draft` spec whose only record is a baseline approval can be amended (LEGACY-BASELINE), the ACs are compared with the hash version the approval was made with (AC-HASH-FULL-AC03), and `--source` adds its own History line form (AMEND-PROOF). AC02: with `--source`, the build resumes at `verifying` with the source spec's proof, without a new red and green run (AMEND-PROOF). The earlier change note `changes/2026-12-22-spec-amend.md` covers v0.31.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SPEC-AMEND-AC01 | changed | plugin/cli/tests/test_spec_amend.py |
| SPEC-AMEND-AC02 | changed | plugin/cli/tests/test_skill_fix.py, plugin/cli/tests/test_skill_spec_review.py, plugin/cli/tests/test_spec_amend.py |

## Decisions made during the work

- SPEC-AMEND-AC01 amended by LEGACY-BASELINE; AC01 and AC02 by AMEND-PROOF; re-approved by akmamun 2026-12-23. AC-HASH-FULL-AC03 changed AC01's behavior with no AC text change.
- Rebuilt with `--no-behavior-change`: spec tests green (scoped green counts, owner 2026-12-23).
- Review: no findings. No waivers, no forced moves.

## Follow-ups

- None.
