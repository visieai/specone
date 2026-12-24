# Change note: The README shows what the security check does (README-SECURITY)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/readme-security/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: no findings.

## What changed

The README has a short "Security check" section after Commands (at most 30 lines): what `/specone:security` checks, how to start it in each tool, an example result in the shown format, and where the details are.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| README-SECURITY-AC01 | new | plugin/cli/tests/test_readme_security.py |
| README-SECURITY-AC02 | new | plugin/cli/tests/test_readme_security.py |
| README-SECURITY-AC03 | new | plugin/cli/tests/test_readme_security.py |
| README-SECURITY-AC04 | new | plugin/cli/tests/test_readme_security.py |

## Decisions made during the work

- AC02 amended (owner 2026-12-22) to match AUDIT-NO-FIX and AUDIT-PRIVATE.
- AC01 and AC02 amended in the v0.32 docs pass: the section moves after Commands; the no-fix advisory wording follows AUDIT-NO-FIX and WAIVER-HUMAN.
- No waivers and no forced moves.

## Follow-ups

- None.
