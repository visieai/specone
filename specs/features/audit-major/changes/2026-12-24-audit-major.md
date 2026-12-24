# Change note: Flag major-version security upgrades (AUDIT-MAJOR)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/audit-major/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

Amended in v0.32 only. AC02 changed with CLEAR-QUESTIONS and SECURITY-CLARITY (owner decision 2026-12-22): the security skill says "recommended" instead of "suggested", and a non-major upgrade is asked in the one upgrade plan, not in one question per package. A major upgrade is still asked separately. The skill test follows the new wording.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AUDIT-MAJOR-AC01 | unchanged | plugin/cli/tests/test_audit.py |
| AUDIT-MAJOR-AC02 | changed | plugin/cli/tests/test_skill_contract.py, plugin/cli/tests/test_skill_secure.py |
| AUDIT-MAJOR-AC03 | unchanged | plugin/cli/tests/test_audit.py |
| AUDIT-MAJOR-AC04 | unchanged | plugin/cli/tests/test_audit.py |

## Decisions made during the work

- Owner decision 2026-12-22 (CLEAR-QUESTIONS, SECURITY-CLARITY): AC02 text amended and re-approved by the owner.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
