feat(SCHEDULED-AUDIT): A weekly dependency check in GitHub Actions

## What changed

- AC04: the setup question uses the CLEAR-QUESTIONS form with recommended `yes`.
- AC03: the issue text cap counts the whole text (AUDIT-INPUTS); waived advisories are left out of the table and counted in one line (WAIVER-STORE).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SCHEDULED-AUDIT-AC01 | init adds the workflow only when asked | plugin/cli/tests/test_scheduled_audit.py |
| SCHEDULED-AUDIT-AC02 | The workflow is safe by default | plugin/cli/tests/test_flow_ship.py, plugin/cli/tests/test_scheduled_audit.py |
| SCHEDULED-AUDIT-AC03 | `specone audit --issue` writes the issue text | plugin/cli/tests/test_scheduled_audit.py |
| SCHEDULED-AUDIT-AC04 | Setup offers it once | plugin/cli/tests/test_flow_ship.py, plugin/cli/tests/test_scheduled_audit.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T18:37:40Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T10:08:28Z |

The red run is the last one recorded (amended AC04); the code changes for AC03 came with AUDIT-INPUTS and WAIVER-STORE.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-scheduled-audit.md](changes/2026-12-24-scheduled-audit.md)
