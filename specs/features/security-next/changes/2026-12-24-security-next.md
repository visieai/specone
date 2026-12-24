# Change note: Security results end with how to fix them (SECURITY-NEXT)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/security-next/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

AC text amended in v0.32 only; the behavior was built and proven by the amending specs. AC01: an advisory with no fixed version gets a fix command; the watch line and the no-command `Next:` fallback are gone (AUDIT-NO-FIX). AC02: advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days and `next` counts only advisories with no stored waiver (WAIVER-STORE). AC03: the fix commands count toward the weekly issue's 60,000-character cap (AUDIT-INPUTS). The earlier change note `changes/2026-12-22-security-next.md` covers v0.31.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SECURITY-NEXT-AC01 | changed | plugin/cli/tests/test_security_next.py |
| SECURITY-NEXT-AC02 | changed | plugin/cli/tests/test_security_next.py |
| SECURITY-NEXT-AC03 | changed | plugin/cli/tests/test_security_next.py |

## Decisions made during the work

- AC01 changed by AUDIT-NO-FIX (owner decision 2026-12-22), AC03 by AUDIT-INPUTS and AC02 by WAIVER-STORE; each re-approved by the owner.
- Rebuilt with `--no-behavior-change`: full suite green.
- Review: no findings. No waivers, no forced moves.

## Follow-ups

- None.
