feat(LEAN-OUTPUT): JSON answers use fewer tokens with no fact lost

## What changed

- LEAN-OUTPUT-AC01: every `--json` answer is printed without indentation, one line per top-level field and list item. It parses to the same data; files specone writes keep their layout.
- LEAN-OUTPUT-AC02: in `context`, `handoff` and the `state` commands only the last run shows its log, and only when it did not pass. Other runs have an empty `output_tail`; no field is removed, and `state.json` keeps every log.
- LEAN-OUTPUT-AC03: `specone status --open` lists the specs that are open, adopted, wait for the user or are still being built, and counts the others in `counts`. The status skill uses it.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| LEAN-OUTPUT-AC01 | Compact JSON answers | `plugin/cli/tests/test_lean_output.py` |
| LEAN-OUTPUT-AC02 | Only a last run that did not pass shows its log | `plugin/cli/tests/test_lean_output.py` |
| LEAN-OUTPUT-AC03 | The status skill reads only what is open | `plugin/cli/tests/test_lean_output.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=LEAN-OUTPUT` | 2 | 2027-01-02T02:24:38Z (2.2 s) |
| green | `make -C ../.. test-spec SPEC=LEAN-OUTPUT` | 0 | 2027-01-02T02:24:41Z (2.0 s) |

The verify run is in `state.json`.

## Review

Review: 6 findings; by severity: blocker 0, major 0, minor 5, nit 1; by lens: security 1, spec-compliance 5; open 0, fixed 6, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2027-01-02-lean-output.md](changes/2027-01-02-lean-output.md)
