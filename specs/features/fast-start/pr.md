feat(FAST-START): A command loads only its own code

## What changed

A `specone` command now imports only its own module (and what that module
imports) instead of every command module. When argv names one known command
after only `--json` / `--root`, the parser is built with that command alone;
help, no command, an unknown or misspelled command or any other leading
option still build the full parser, so help, error text and exit codes are
unchanged. The command's module is found by module (D0028) without importing
command modules. No check or guard is dropped: `validate` loads every module
that adds checks on first use (all command modules when no source can be
read), and a state move loads every command module before its guards run.
The waived-blocker check skips loading `findings` when a spec has no
`review.sarif`. `SARIF_NAME` moved to `spec.py`.

`make bench` medians, before (3 runs) -> after (5 runs, middle shown):
validate ~363 -> 299.6 ms, status ~342 -> 288.4, context ~324 -> 265.4,
next ~283 -> 203.5.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FAST-START-AC01 | Running a command imports no other command module | `plugin/cli/tests/test_fast_start.py` |
| FAST-START-AC02 | Help, errors and guarded flags are unchanged | `plugin/cli/tests/test_fast_start.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T16:30:08Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T16:36:23Z |
| red (review fix F1) | `make -C ../.. test` | 2 | 2026-12-09T17:05:55Z |
| green (review fix F1) | `make -C ../.. test` | 0 | 2026-12-09T17:12:18Z |

## Review

Findings by severity: 0 blocker, 0 major, 4 minor, 1 nit. By lens:
spec-compliance 4, security 1. Open 0, fixed 5, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-fast-start.md](changes/2026-12-09-fast-start.md)
