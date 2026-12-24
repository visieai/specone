feat(MAP-FILL-BRANCH): map --fill uses a spec branch only when it is based on the current base branch

## What changed

`specone map --fill <ID>` uses a spec branch only when it contains the current base branch tip (local `main` or `origin/main`). When no spec branch does, it exits 1, names each branch found and why it was not used, and writes nothing. A fresh branch fills as before, and the first usable branch is taken. AC01 was amended by METRICS-SINCE: an old-branch refusal adds one `fill_refused` entry to the spec's `metrics.json`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| MAP-FILL-BRANCH-AC01 | An old branch adds nothing | plugin/cli/tests/test_map_fill_branch.py, plugin/cli/tests/test_metrics_since.py |
| MAP-FILL-BRANCH-AC02 | Which base the check uses | plugin/cli/tests/test_map_fill_branch.py |
| MAP-FILL-BRANCH-AC03 | A fresh branch fills as before | plugin/cli/tests/test_map_fill_branch.py |
| MAP-FILL-BRANCH-AC04 | The first usable branch is taken | plugin/cli/tests/test_map_fill_branch.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T17:04:06Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T10:27:00Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-map-fill-branch.md](changes/2026-12-24-map-fill-branch.md)
