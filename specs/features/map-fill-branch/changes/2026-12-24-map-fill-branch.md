# Change note: map --fill uses a spec branch only when it is based on the current base branch (MAP-FILL-BRANCH)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/map-fill-branch/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

`specone map --fill <ID>` uses a spec branch only when it contains the current base branch tip (local `main` or `origin/main`). When no spec branch does, it exits 1, names each branch found and why it was not used, and writes nothing. A fresh branch fills as before, and the first usable branch is taken. AC01 was amended by METRICS-SINCE: an old-branch refusal adds one `fill_refused` entry to the spec's `metrics.json`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| MAP-FILL-BRANCH-AC01 | new (amended) | plugin/cli/tests/test_map_fill_branch.py, plugin/cli/tests/test_metrics_since.py |
| MAP-FILL-BRANCH-AC02 | new | plugin/cli/tests/test_map_fill_branch.py |
| MAP-FILL-BRANCH-AC03 | new | plugin/cli/tests/test_map_fill_branch.py |
| MAP-FILL-BRANCH-AC04 | new | plugin/cli/tests/test_map_fill_branch.py |

## Decisions made during the work

- Built as v0.32 plan item C2.
- Review fix F1: the repeated outside-git check in `--fill` removed.
- Owner approval of METRICS-SINCE (2026-12-23): AC01 amended.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
