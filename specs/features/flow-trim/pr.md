feat(FLOW-TRIM): Fewer steps from setup to a shipped PR

## What changed

- Amended only in v0.32: AC01's `Next:` line after a refused owner command is the next step of the spec the owner step acted on (OWNER-NEXT); the accept skill is gone (WAIVE-ONE).
- AC04: `--skip-proven` works for any command, not only `test` (VERIFY-ONCE).
- AC05: the end-review skip rule is `sync_reuse` (EARLY-SYNC-AC04).
- No behavior change in this spec in v0.32: the AC text was amended by later specs, whose own red and green runs prove the behavior; this spec got a green rebuild and a clean end review.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FLOW-TRIM-AC01 | A refused owner command is shown cleanly | plugin/cli/tests/test_flow_trim.py, plugin/cli/tests/test_owner_commands_skills.py |
| FLOW-TRIM-AC02 | Setup gives the commit command | plugin/cli/tests/test_flow_trim.py |
| FLOW-TRIM-AC03 | The owner approves once | plugin/cli/tests/test_flow_trim.py, plugin/cli/tests/test_skill_fix.py, plugin/cli/tests/test_skill_spec.py, plugin/cli/tests/test_skill_spec_review.py |
| FLOW-TRIM-AC04 | Verify reuses a proven test run | plugin/cli/tests/test_flow_trim.py |
| FLOW-TRIM-AC05 | Verify reuses the end review | plugin/cli/tests/test_flow_trim.py |
| FLOW-TRIM-AC06 | Done commits before it moves | plugin/cli/tests/test_flow_trim.py, plugin/cli/tests/test_skill_done.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none in v0.32 (amended AC text only) | | |
| green (last) | `make -C ../.. test-spec SPEC=FLOW-TRIM` | 0 | 2026-12-23T16:39:36Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-flow-trim.md](changes/2026-12-24-flow-trim.md)
