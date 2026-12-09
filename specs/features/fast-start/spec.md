---
id: FAST-START
title: A command loads only its own code
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/cli.py, plugin/cli/src/specone/approve.py, plugin/cli/src/specone/command.py, plugin/cli/src/specone/findings.py, plugin/cli/src/specone/spec.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/validate.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-CORE, HUMAN-ONLY, SECRET-GUARD]
last_reviewed: 2026-12-09
---

# A command loads only its own code

## Purpose

Every `specone` command except the guard hook imports all command modules
to build its argument parser. After FAST-STATUS, starting Python and these
imports are the largest part of `specone validate` (307 ms against a 300 ms
goal on `make bench`). This change loads only the module of the command that
runs.

## Acceptance criteria

### FAST-START-AC01: Running a command imports no other command module

- **Given** `specone validate`, `specone status` and `specone context` run in a
  fresh process
- **When** each command runs
- **Then** no `specone.*` module that defines `register` is imported other
  than the running command's own module and the modules it imports itself (a
  test checks `sys.modules` in the child process); output and exit codes are
  the same as before

### FAST-START-AC02: Help, errors and guarded flags are unchanged

- **Given** `specone`, `specone --help`, `specone <command> --help`, an unknown
  or misspelled command, a shortened human-only flag (`--forc`) and the global
  flags `--json` and `--root`
- **When** they run
- **Then** output, error text (the list of valid commands included) and exit
  codes are the same as before; `--help` and errors may import every command
  module

## Constraints and non-goals

- Commands are still found by module (D0028): a test checks every command
  module maps to the name it registers, so no hand-kept table can go stale.
- `specone guard` still imports no command module, and the HUMAN-ONLY,
  SECRET-GUARD and CLI-CORE tests pass unchanged; the `COMMANDS` test hook
  stays.
- Goal, not an AC: `make bench` medians under 300 ms, before and after in the
  change note.
- No new dependency.

## History

- 2026-12-09: Created (owner: "draft all" follow-ups after v0.17.0).
- 2026-12-09: Spec review applied: precise import rule, help may import all, guarded flags and errors unchanged, discovery stays by module.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-fast-start.md.
