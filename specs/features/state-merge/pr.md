feat(STATE-MERGE): A git merge driver for state.json

## What changed

`specone state merge` is a git merge driver for `state.json`: it joins the runs of both sides, keeps a change made on one side only, keeps the state and approval only when both sides agree, and leaves anything else as a normal git conflict. `specone init` sets the driver up in `.gitattributes` and git config, and its commit step names `.gitattributes` when it changed. A draft with an empty history merges as the initial state.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| STATE-MERGE-AC01 | Runs from both sides are joined | plugin/cli/tests/test_state_merge.py |
| STATE-MERGE-AC02 | A change on one side is kept; agreement is required for the rest | plugin/cli/tests/test_state_merge.py |
| STATE-MERGE-AC03 | Anything else stays a git conflict | plugin/cli/tests/test_state_merge.py |
| STATE-MERGE-AC04 | init sets the driver up | evals/mass/tests/test_runner.py, plugin/cli/tests/test_minors_cleanup.py, plugin/cli/tests/test_state_merge.py, plugin/cli/tests/test_upgrade_release.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=STATE-MERGE` | 2 | 2026-12-23T09:29:33Z |
| green (last) | `make -C ../.. test-spec SPEC=STATE-MERGE` | 0 | 2026-12-23T11:39:44Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-state-merge.md](changes/2026-12-24-state-merge.md)
