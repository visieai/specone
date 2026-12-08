---
id: LANE-KEEPS-PROOF
title: A lane switch keeps the red and green runs
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-08
---

# A lane switch keeps the red and green runs

## Purpose

A quick-lane spec that turns out bigger than the quick lane allows is moved
to the full lane (`specone lane <ID> full`). The CLI sends it back to
`approved`, so it is planned and enters `implementing` again. Leaving
`implementing` needs a red run and a green run since it last entered that
state, so the red and green runs already recorded before the switch no longer
count. On 2026-12-08 this happened twice (a pilot feature and
FILL-KEEPS-APPROVAL): the fix was taken out and put back only to record red
and green again. This change keeps those runs when the spec re-enters
`implementing` because of a lane switch.

## Users and scenarios

- An agent builds a quick-lane spec test-first, then the lane check moves it
  to the full lane: after the plan, the spec can leave `implementing` with
  the red and green runs it already has.
- Any other return to `implementing` (for example a review fix) still needs
  its own runs, as before.

## Requirements

- When a spec re-enters `implementing` after a lane switch, the system shall
  count the red and green runs recorded since it entered `implementing`
  before the switch.

## Acceptance criteria

### LANE-KEEPS-PROOF-AC01: Red and green survive a switch to the full lane

- **Given** a quick-lane spec with a matched red run and then a matched green
  run recorded since it entered `implementing`
- **When** `specone lane <ID> full` moves it back to `approved`, it is moved
  to `planned` and to `implementing` again, and then moved to `reviewing`
- **Then** the move is not refused with `red_green_missing`; a spec that
  re-enters `implementing` in any other way still needs a red run and a green
  run since that entry

## Constraints and non-goals

- Only the rework that `specone lane` records (note `lane switch`) keeps the
  runs; the move to `approved` stays in the history as before.
- The green run must still be the last run and pass on committed files, as
  the existing guards require; only where the round starts changes.
- No new dependency.

## Open questions

## History

- 2026-12-08: Created (pilot friction, `docs/research/pilot-website-2026-12-08.md`).
- 2026-12-09: Done (quick lane); change note changes/2026-12-09-lane-keeps-proof.md.
