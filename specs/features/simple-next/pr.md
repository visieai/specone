feat(SIMPLE-NEXT): The next step is one short command

## What changed

- AC02 amended: help shows no next step (WAIVE-ONE-AC06); skills still ask for one command per reply.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SIMPLE-NEXT-AC01 | next prints one command line | plugin/cli/tests/test_context.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_simple_next.py |
| SIMPLE-NEXT-AC02 | Skills ask for one command per reply | plugin/cli/tests/test_simple_next_skills.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-21T19:24:19Z |
| green | `make -C ../.. test-spec SPEC=SIMPLE-NEXT` (in `plugin/cli`) | 0 | 2026-12-23T17:31:11Z |

The red run is from the first build (2026-12-21); v0.32 added the green run above for the amended AC02.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-simple-next.md](changes/2026-12-24-simple-next.md)
