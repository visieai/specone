feat(AUDIT-NO-FIX): Clear next steps for advisories with no fixed version

## What changed

- `/specone:security`: when a picked advisory has no fixed version, the skill asks one question with three plain-word choices: `replace`, `mitigate` or `waive`.
- Each choice is carried out safely: `mitigate` goes through the fix flow (spec, failing test, code); `waive` is kept in the report and stored for 30 days only when the owner types the shown `/specone:waive` command.
- Every open item in the summary has a fix command, and the `Next:` line is that command (no more re-run of the same scan).
- The Claude Code skill and its portable copy say the same.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AUDIT-NO-FIX-AC01 | A picked advisory with no fixed version gets three choices | plugin/cli/tests/test_audit_no_fix.py |
| AUDIT-NO-FIX-AC02 | Each choice is carried out safely | plugin/cli/tests/test_audit_no_fix.py |
| AUDIT-NO-FIX-AC03 | Every open item has a fix command, and Next is that command | plugin/cli/tests/test_audit_no_fix.py, plugin/cli/tests/test_security_next.py |
| AUDIT-NO-FIX-AC04 | Both copies say the same | plugin/cli/tests/test_audit_no_fix.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `PYTHONPATH=src python3 -m unittest tests.test_audit_no_fix` | 1 | 2026-12-22T16:30:02Z |
| green (last) | `make -C ../.. test-spec SPEC=AUDIT-NO-FIX` | 0 | 2026-12-23T11:21:42Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-audit-no-fix.md](changes/2026-12-24-audit-no-fix.md)
