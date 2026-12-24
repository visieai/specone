# Change note: Clear next steps for advisories with no fixed version (AUDIT-NO-FIX)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/audit-no-fix/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- `/specone:security`: when a picked advisory has no fixed version, the skill asks one question with three plain-word choices: `replace`, `mitigate` or `waive`.
- Each choice is carried out safely: `mitigate` goes through the fix flow (spec, failing test, code); `waive` is kept in the report and stored for 30 days only when the owner types the shown `/specone:waive` command.
- Every open item in the summary has a fix command, and the `Next:` line is that command (no more re-run of the same scan).
- The Claude Code skill and its portable copy say the same.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AUDIT-NO-FIX-AC01 A picked advisory with no fixed version gets three choices | new | `plugin/cli/tests/test_audit_no_fix.py` |
| AUDIT-NO-FIX-AC02 Each choice is carried out safely | new | `plugin/cli/tests/test_audit_no_fix.py` |
| AUDIT-NO-FIX-AC03 Every open item has a fix command, and Next is that command | new | `plugin/cli/tests/test_audit_no_fix.py`, `plugin/cli/tests/test_security_next.py` |
| AUDIT-NO-FIX-AC04 Both copies say the same | new | `plugin/cli/tests/test_audit_no_fix.py` |

## Decisions made during the work

- Owner decision (2026-12-22): the choices are the words `replace`, `mitigate` and `waive`, with no option letters; AC01 and AC02 amended and re-approved.
- AC02 amended by WAIVER-STORE, then WAIVER-HUMAN (2026-12-23, owner re-approval): the waive choice is stored only by the owner's command.
- No waived findings and no forced moves.

## Follow-ups

- None.
