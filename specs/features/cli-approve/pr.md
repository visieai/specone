feat(CLI-APPROVE): Approval and state-aware guards

## What changed

Amended only in v0.32, no new behavior in this spec. AC01: an approval records `hash_version: 2` (AC-HASH-FULL), and a spec whose only record is a baseline approval is covered (LEGACY-BASELINE). AC02: a changed wrapped line of a clause in a version 2 approval makes the approval stale; `previous_hash_version` is kept. The behavior was built and tested by AC-HASH-FULL and LEGACY-BASELINE.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-APPROVE-AC01 | Approve a spec | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_hardening.py` |
| CLI-APPROVE-AC02 | ACs changed after approval | `plugin/cli/tests/test_approve.py` |
| CLI-APPROVE-AC03 | Untested ACs in late states | `plugin/cli/tests/test_approve.py` |
| CLI-APPROVE-AC04 | Forced override | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_workflow.py` |
| CLI-APPROVE-AC05 | Developer review request closed on approval | `plugin/cli/tests/test_approve.py`, `plugin/cli/tests/test_skill_spec.py` |
| CLI-APPROVE-AC06 | Several specs in one command | `plugin/cli/tests/test_approve_many.py`, `plugin/cli/tests/test_owner_commands_cli.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T07:07:43Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T09:09:33Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-approve.md](changes/2026-12-24-cli-approve.md)
