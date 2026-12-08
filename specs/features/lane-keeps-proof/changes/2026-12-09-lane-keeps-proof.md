# Change note: A lane switch keeps the red and green runs (LANE-KEEPS-PROOF)

- Type: fix
- Date: 2026-12-09
- Spec: `specs/features/lane-keeps-proof/spec.md`
- Commit range: 9305231..HEAD

## What changed

When `specone lane <ID> full` moves a quick-lane spec back to `approved`, the
red and green runs it already recorded still count once it re-enters
`implementing`, so it no longer has to take its change out and put it back
to record them again. Only that move counts as a lane switch (from
`implementing` or `verifying` to `approved` with the note `lane switch`,
which `specone state set` cannot make); every other return to
`implementing` still needs its own red and green runs.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| LANE-KEEPS-PROOF-AC01 | new | `plugin/cli/tests/test_lane_keeps_proof.py` |

## Decisions made during the work

- Review F1 (minor, security): the first version matched the note on any
  move out of `implementing`, so `state set <ID> planned --note "lane switch"`
  could keep stale runs; fixed by matching only the move to `approved`, and
  the switch from `verifying` was added at the same time.
- No waivers and no forced moves.

## Follow-ups

- None.
