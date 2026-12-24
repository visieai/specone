fix(GUARD-GAPS-TWO): Close the guard gaps from the v0.31 command check

## What changed

- The guard treats `specone` submodules and `__main__.py` forms like `python -m specone` (human-only commands and `--force` refused).
- Proof-file names match in any case; `dd`, `truncate`, `ln`, `rsync`, `git mv`, wrappers and upper-case tools are refused on proof files.
- `specone guard --json` prints one JSON document.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GUARD-GAPS-TWO-AC01 | Every module form that runs the CLI is read as specone | plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_guard_gaps_two.py |
| GUARD-GAPS-TWO-AC02 | Proof-file names match in any letter case | plugin/cli/tests/test_guard_gaps_two.py |
| GUARD-GAPS-TWO-AC03 | More file-writing tools are refused on proof files | plugin/cli/tests/test_guard_gaps_two.py |
| GUARD-GAPS-TWO-AC04 | guard --json prints one document | plugin/cli/tests/test_guard_gaps_two.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-23T07:00:28Z |
| green | `make -C ../.. test-spec SPEC=GUARD-GAPS-TWO` (in `plugin/cli`) | 0 | 2026-12-23T07:10:41Z |

## Review

Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-guard-gaps-two.md](changes/2026-12-24-guard-gaps-two.md)
