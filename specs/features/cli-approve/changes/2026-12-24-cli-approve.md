# Change note: Approval and state-aware guards (CLI-APPROVE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/cli-approve/spec.md`
- Commit range: 3eca7329..6844407c
- Review: no findings.

## What changed

Amended only in v0.32, no new behavior in this spec. AC01: an approval records `hash_version: 2` (AC-HASH-FULL), and a spec whose only record is a baseline approval is covered (LEGACY-BASELINE). AC02: a changed wrapped line of a clause in a version 2 approval makes the approval stale; `previous_hash_version` is kept. The behavior was built and tested by AC-HASH-FULL and LEGACY-BASELINE.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLI-APPROVE-AC01 | changed | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_hardening.py` |
| CLI-APPROVE-AC02 | changed | `plugin/cli/tests/test_approve.py` |
| CLI-APPROVE-AC03 | unchanged | `plugin/cli/tests/test_approve.py` |
| CLI-APPROVE-AC04 | unchanged | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_workflow.py` |
| CLI-APPROVE-AC05 | unchanged | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_skill_spec.py` |
| CLI-APPROVE-AC06 | unchanged | `plugin/cli/tests/test_approve_many.py`, `plugin/cli/tests/test_owner_commands_cli.py` |

## Decisions made during the work

- Waivers: none.

## Follow-ups

- None.
