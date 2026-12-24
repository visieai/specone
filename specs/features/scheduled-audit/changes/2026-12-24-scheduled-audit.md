# Change note: A weekly dependency check in GitHub Actions (SCHEDULED-AUDIT)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/scheduled-audit/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

v0.32 changes only (SCHEDULED-AUDIT was done in v0.31, see `changes/2026-12-22-scheduled-audit.md`). AC04's setup question ends with the recommended answer `yes` in the CLEAR-QUESTIONS form. AC03 (`specone audit --issue`): the 60,000-character cap counts the whole text, the "How to fix" section included (AUDIT-INPUTS), and advisories waived in `.specone/audit-waivers.toml` are left out of the issue table and counted in one line (WAIVER-STORE).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SCHEDULED-AUDIT-AC01: init adds the workflow only when asked | unchanged | plugin/cli/tests/test_scheduled_audit.py |
| SCHEDULED-AUDIT-AC02: The workflow is safe by default | unchanged | plugin/cli/tests/test_flow_ship.py, plugin/cli/tests/test_scheduled_audit.py |
| SCHEDULED-AUDIT-AC03: `specone audit --issue` writes the issue text | changed | plugin/cli/tests/test_scheduled_audit.py |
| SCHEDULED-AUDIT-AC04: Setup offers it once | changed | plugin/cli/tests/test_flow_ship.py, plugin/cli/tests/test_scheduled_audit.py |

## Decisions made during the work

- Owner decision 2026-12-22: AC04 amended for CLEAR-QUESTIONS.
- AC03 amended by AUDIT-INPUTS and WAIVER-STORE (v0.32); re-approved and rebuilt.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
