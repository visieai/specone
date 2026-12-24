feat(SPEC-AMEND): Change an approved AC with one command

## What changed

AC text amended in v0.32 only; the behavior was built and proven by the amending specs. AC01: a `draft` spec whose only record is a baseline approval can be amended (LEGACY-BASELINE), the ACs are compared with the hash version the approval was made with (AC-HASH-FULL-AC03), and `--source` adds its own History line form (AMEND-PROOF). AC02: with `--source`, the build resumes at `verifying` with the source spec's proof, without a new red and green run (AMEND-PROOF). The earlier change note `changes/2026-12-22-spec-amend.md` covers v0.31.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SPEC-AMEND-AC01 | amend records the change and asks for approval | plugin/cli/tests/test_spec_amend.py |
| SPEC-AMEND-AC02 | After approval the build resumes | plugin/cli/tests/test_skill_fix.py, plugin/cli/tests/test_skill_spec_review.py, plugin/cli/tests/test_spec_amend.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| green | `make -C ../.. test-spec SPEC=SPEC-AMEND` (in `plugin/cli`) | 0 | 2026-12-23T11:39:23Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-spec-amend.md](changes/2026-12-24-spec-amend.md)
