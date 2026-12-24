feat(FLOW-SHIP): From approval to an open PR without extra steps

## What changed

- After approve, a fix spec continues with the fix skill at its reproduce step (AC01).
- The fix skill resumes with the bug and fix AC source; a spec ID alone is never too vague.
- AC02 and AC03 questions use the CLEAR-QUESTIONS form with recommended `yes`; AC01 follows WAIVE-ONE (accept removed).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FLOW-SHIP-AC01 | The build goes on after approval | plugin/cli/tests/test_flow_ship.py |
| FLOW-SHIP-AC02 | Push and PR on the user's yes | plugin/cli/tests/test_flow_ship.py |
| FLOW-SHIP-AC03 | An optional pull request check | plugin/cli/tests/test_amended_by.py, plugin/cli/tests/test_flow_ship.py |
| FLOW-SHIP-AC04 | Fixed findings are not errors in SARIF | plugin/cli/tests/test_flow_ship.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-23T00:44:01Z |
| green | `make -C ../.. test-spec SPEC=FLOW-SHIP` (in `plugin/cli`) | 0 | 2026-12-23T16:39:16Z |

## Review

Review: 3 findings; by severity: blocker 0, major 0, minor 2, nit 1; by lens: spec-compliance 1, task 2; open 0, fixed 3, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-flow-ship.md](changes/2026-12-24-flow-ship.md)
