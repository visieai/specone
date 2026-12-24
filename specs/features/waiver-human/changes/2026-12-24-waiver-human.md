# Change note: Only the owner stores an advisory waiver (WAIVER-HUMAN)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/waiver-human/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- `specone audit waive <advisory ID> --reason <reason>` (owner) stores one advisory waiver in `.specone/audit-waivers.toml` for 30 days.
- `specone audit --sarif --input` keeps a run's waivers in the report only.
- `/specone:waive` also takes an advisory ID and reason; the guard refuses an agent's `specone audit waive`.
- The security skill shows the owner the command that stores a waiver.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| WAIVER-HUMAN-AC01 | new | plugin/cli/tests/test_json_contract.py, plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC02 | new | plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC03 | new | plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC04 | new | plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC05 | new | plugin/cli/tests/test_waiver_human.py |

## Decisions made during the work

- Created from docs/proposals/2026-12-23-human-only-waiver-store.md (owner).
- WAIVE-ONE amended AC03: the finding form takes a reason type; waive takes several findings.
- No waivers and no forced moves.

## Follow-ups

- None.
