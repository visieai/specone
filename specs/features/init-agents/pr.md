fix(INIT-AGENTS): Init sets up every agent it finds in the project

## What changed

INIT-AGENTS-AC03 (unchanged AC, fixed behavior): when appending the specone block to an existing `AGENTS.md` fails at the write or at the flush, init now cuts the file back to its old length by path (`os.truncate`) after the handle is closed. Before, a failed flush left part of the block in the file. The file keeps every old byte and init shows the section to add.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INIT-AGENTS-AC01 | A plain init sets up the agents it finds | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC02 | An explicit or recorded tool list turns detection off | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC03 | An existing AGENTS.md gets the specone section | plugin/cli/tests/test_init_agents.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py, plugin/cli/tests/test_tools.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | make -C ../.. test-spec SPEC=INIT-AGENTS | 2 | 2026-12-24T12:08:35Z |
| green | make -C ../.. test-spec SPEC=INIT-AGENTS | 0 | 2026-12-24T12:10:04Z |
| verify | make -C ../.. check | 0 | 2026-12-24T12:13:32Z |

## Review

Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

The fix review (both lenses) found nothing new.

## Waivers

Waivers: none.

## Change note

[changes/2026-12-24-init-agents-2.md](changes/2026-12-24-init-agents-2.md)
