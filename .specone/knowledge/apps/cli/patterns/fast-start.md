# Patterns from FAST-START

## How we make sure import-time registrations (checks, guards) are loaded

- Use: `plugin/cli/src/specone/validate.py:602` (`_load_check_providers`; also `plugin/cli/src/specone/state.py:709` before guards run)
- Helper: `modules_calling(function)` and `import_command_modules()` in `plugin/cli/src/specone/command.py` (source search without importing, and import-all in name order). Never rely on the CLI having imported a provider module.
- Paths: `plugin/cli/src/specone/command.py`, `plugin/cli/src/specone/validate.py`, `plugin/cli/src/specone/state.py`

<!-- source: plugin/cli/src/specone/command.py:179, updated: 2026-12-09 -->

## How we prove a command loads only its own modules

- Use: `plugin/cli/tests/test_fast_start.py:225` (`check_command`: runs argv lazily and eagerly and compares the loaded modules, stdout, stderr and exit code)
- Helper: `run_child` and the `CHILD` script in `plugin/cli/tests/test_fast_start.py` (a fresh `python -c` with `PYTHONPATH` on the CLI source; `FAST_START_EAGER=1` sets `cli.COMMANDS = cli._commands()` as the "same as before" reference; it writes the `specone.*` modules that define `register` from `sys.modules`).
- Paths: `plugin/cli/tests/test_fast_start.py`

<!-- source: plugin/cli/tests/test_fast_start.py:37, updated: 2026-12-09 -->
