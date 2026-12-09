# Design: A command loads only its own code (FAST-START)

## Host plan

None.

## Approach

`main` looks at argv before building the parser. When argv names one known
command after only `--json` / `--root` (no help flag, no other option, no
unknown name), it imports only the module that registers that command and
builds the parser with that one `register`. Help, no command, an unknown or
misspelled command, or any other leading option builds the full parser as
before, so help and error text stay the same (AC02). The `COMMANDS` test
hook still wins when set.

The command's module is found without importing command modules: the module
named like the command first, then a search of every module's source for its
`add_command(..., "<name>")` call. Discovery stays by module (D0028); no
hand-kept table.

Lazy loading must never drop a check or a guard. `validate()` imports, once,
every module whose source calls `register_check`; `apply_move` imports every
command module, once and in name order (as the full CLI did), before it runs
the guards. approve's waived-blocker check returns early when the spec has
no `review.sarif`, so a plain `validate` does not load `findings` (and
`branch`) for nothing; a spec with the file is checked as before.

Rejected: a hand-kept name-to-module table (goes stale, against D0028);
importing every module on `validate` (no speed gain). Risk: a guard or
check module that is never imported; covered by the unchanged HUMAN-ONLY,
SECRET-GUARD, CLI-CORE and workflow suites plus the side-effect tests.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/cli.py | pick one command's register from argv; `command_module` lookup | FAST-START-AC01, FAST-START-AC02 |
| plugin/cli/src/specone/command.py | module listing, source search, import-all helper | FAST-START-AC01 |
| plugin/cli/src/specone/validate.py | load check providers on use | FAST-START-AC01 |
| plugin/cli/src/specone/state.py | load every guard module before guards run | FAST-START-AC01 |
| plugin/cli/src/specone/approve.py | skip loading findings when no review.sarif | FAST-START-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `pkgutil.iter_modules`, `importlib.import_module` (stdlib) | Python 3.11+ | already used by `cli._commands` before this change |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for FAST-START-AC01, FAST-START-AC02 (covers: FAST-START-AC01, FAST-START-AC02)
- [ ] 1.2 Load only the running command's module; keep every check and guard (covers: FAST-START-AC01, FAST-START-AC02; reuse: `register_check` (plugin/cli/src/specone/validate.py:175), `register_guard` (plugin/cli/src/specone/state.py:144))
