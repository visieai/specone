feat(LEGACY-SPECS): Specs from before the state machine are not shown as waiting work

## What changed

Amended only in v0.32, no new behavior in this spec. A spec whose `state.json` holds only a baseline approval (state `draft`, empty history) is still legacy: `specone next` skips it (AC01) and `status` labels it (AC02). The behavior was built and tested by LEGACY-BASELINE.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| LEGACY-SPECS-AC01 | next skips legacy specs | `plugin/cli/tests/test_context.py`, `plugin/cli/tests/test_legacy_baseline.py`, `plugin/cli/tests/test_legacy_specs.py` |
| LEGACY-SPECS-AC02 | status labels legacy specs | `plugin/cli/tests/test_legacy_baseline.py`, `plugin/cli/tests/test_legacy_specs.py`, `plugin/cli/tests/test_workflow.py` |
| LEGACY-SPECS-AC03 | an explicit ID still works | `plugin/cli/tests/test_legacy_specs.py` |
| LEGACY-SPECS-AC04 | a spec that lost its state file still shows | `plugin/cli/tests/test_lost_state.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-16T00:23:43Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T10:26:53Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-legacy-specs.md](changes/2026-12-24-legacy-specs.md)
