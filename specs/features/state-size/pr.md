fix(STATE-SIZE): State and metrics files stay readable

## What changed

- Free text over 10,000 characters, titles over 200, non-UTF-8 input and control characters are refused (exit 2), nothing written.
- Run history in `state.json` stays bounded without changing any guard's decision.
- Writes that would make `state.json` or `metrics.json` unreadable are refused; a bad `config.toml` gives a clear error.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| STATE-SIZE-AC01 | Free text has a length limit | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC02 | `new` refuses a title that is too long | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC03 | Titles and free text must be valid UTF-8 without control characters | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC04 | The run history stays bounded | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC05 | Trimming never changes a guard's decision | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC06 | No write makes a file the CLI cannot read | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC07 | A non-UTF-8 config file gives a clear error | plugin/cli/tests/test_state_size.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=STATE-SIZE` (in `plugin/cli`) | 2 | 2026-12-23T00:59:49Z |
| green | `make -C ../.. test-spec SPEC=STATE-SIZE` (in `plugin/cli`) | 0 | 2026-12-23T13:09:39Z |

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-state-size.md](changes/2026-12-24-state-size.md)
