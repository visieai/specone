feat(OWNER-NEXT): Owner steps name the next step of the spec they acted on

## What changed

After an owner step such as `/specone:approve A`, the `Next:` line names the next step of spec A, not another waiting spec, and uses one command form (the plugin form in Claude Code). AC01 was amended by WAIVE-ONE (accept removed; waive takes a reason type and several findings).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| OWNER-NEXT-AC01 | The next step is the acted-on spec's | `plugin/cli/tests/test_owner_next.py` |
| OWNER-NEXT-AC02 | One command form for the owner | `plugin/cli/tests/test_owner_next.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T16:11:53Z |
| green | `make -C ../.. test-spec SPEC=OWNER-NEXT` | 0 | 2026-12-23T16:56:16Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-owner-next.md](changes/2026-12-24-owner-next.md)
