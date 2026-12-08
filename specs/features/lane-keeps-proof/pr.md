fix(LANE-KEEPS-PROOF): A lane switch keeps the red and green runs

## What changed

When `specone lane <ID> full` sends a quick-lane spec back to `approved`, its
red and green runs still count after it re-enters `implementing`, so the
change no longer has to be taken out and put back to record them again (this
happened twice on 2026-12-08). Only the move `specone lane` makes counts as a
switch (implementing or verifying to approved, note `lane switch`; `state
set` refuses moves to approved); any other return to `implementing` still
needs its own red and green.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| LANE-KEEPS-PROOF-AC01 | Red and green survive a switch to the full lane | `plugin/cli/tests/test_lane_keeps_proof.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (1 assertion failure) | 2026-12-08T17:14:05Z |
| green | `make -C ../.. test` | 0 | 2026-12-08T17:21:39Z |
| red (review fix) | `make -C ../.. test` | 2 (2 assertion failures) | 2026-12-08T17:28:47Z |
| green (review fix) | `make -C ../.. test` | 0 (1610 + 981 passed) | 2026-12-08T17:34:17Z |

## Review

Findings: 0 blockers, 0 majors, 1 minor (security: the note alone could be
faked on a move to `planned`), fixed test-first; re-review clean. Verify:
`make -C ../.. check` and the spec's test passed; `specone validate
--require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-lane-keeps-proof.md](changes/2026-12-09-lane-keeps-proof.md)
