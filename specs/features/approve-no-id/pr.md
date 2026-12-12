feat(APPROVE-NO-ID): specone approve without an ID approves the one spec waiting

## What changed

`specone approve` takes an optional ID: the one spec in `spec_review`, or the one the current branch names when several wait; refusals `no_spec_waiting` and `several_waiting` (with `candidates`). `--pr` without an ID picks the same way. `specone next` shows the short command when one spec waits. New user-only `/specone:approve` skill with a `PreSkillShellCommand` hook.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| APPROVE-NO-ID-AC01 | One spec waiting is approved without its ID | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC02 | Several waiting: the current branch decides | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC03 | The human-only guard is unchanged | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC04 | Nothing waiting is refused | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC05 | --pr without an ID uses the same rule | plugin/cli/tests/test_approve_no_id.py |
| APPROVE-NO-ID-AC06 | /specone:approve, only if the AI cannot trigger it | plugin/cli/tests/test_approve_no_id.py |

## Red and green

- red: `make -C ../.. test`, exit 2 (27 failing tests before the code)
- green: `make -C ../.. test`, exit 0 (981 CLI tests)
- verify: `make -C ../.. check`, exit 0

## Review

1 nit (security), open. Spec-compliance: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-12-approve-no-id.md](changes/2026-12-12-approve-no-id.md)
