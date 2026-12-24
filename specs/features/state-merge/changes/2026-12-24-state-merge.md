# Change note: A git merge driver for state.json (STATE-MERGE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/state-merge/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

`specone state merge` is a git merge driver for `state.json`: it joins the runs of both sides, keeps a change made on one side only, keeps the state and approval only when both sides agree, and leaves anything else as a normal git conflict. `specone init` sets the driver up in `.gitattributes` and git config, and its commit step names `.gitattributes` when it changed. A draft with an empty history merges as the initial state.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| STATE-MERGE-AC01 | new | plugin/cli/tests/test_state_merge.py |
| STATE-MERGE-AC02 | new | plugin/cli/tests/test_state_merge.py |
| STATE-MERGE-AC03 | new | plugin/cli/tests/test_state_merge.py |
| STATE-MERGE-AC04 | new | evals/mass/tests/test_runner.py, plugin/cli/tests/test_minors_cleanup.py, plugin/cli/tests/test_state_merge.py, plugin/cli/tests/test_upgrade_release.py |

## Decisions made during the work

- CLI-INIT-AC02 and CLI-INIT-AC03 were amended.
- AC04 was amended during the v0.32 integration to match the built behavior (merge fixes, 2026-12-23).
- No waivers and no forced moves.

## Follow-ups

- None.
