# Design: CLI core: version, launcher, JSON and exit codes (CLI-CORE)

## Approach

Keep the Phase 0 skeleton (`cli.py`, `bin/specone`) and add the plumbing every
command shares: a command registry, global flags that work before or after
the subcommand, one output path for JSON and text, and exit codes 0/1/2.
The shared contract is `plugin/cli/ARCHITECTURE.md`; this spec builds the
`command.py` and `cli.py` parts of it, plus `docs/cli-json.md` and
`docs/schemas/`.

Shared types move to a new `command.py` so command modules can import
`Result` and `SpeconeError` without importing `cli.py` (which imports the
command modules; that would be an import cycle). `cli.py` re-exports
`SpeconeError` and `error_payload`, so the existing test keeps working.

Global flags: one parent parser holds `--json` and `--root` with
`default=argparse.SUPPRESS`; it is a parent of the top-level parser and of
every subparser, so the flag is kept wherever it appears. Usage errors:
a `_Parser` subclass makes `error()` raise `UsageError` (exit 2) instead of
printing usage and exiting, so `--json` usage errors print `specone.error/1`.
`main` decides JSON mode for parse errors from the raw argv.

Rejected: a `Command` class hierarchy (more code than the ACs need);
module-level `Protocol` typing for command modules (registering plain
`register` functions is simpler and fully typed); a JSON Schema library
(D0003: tests use a small stdlib checker for the documented schema subset).

## Architecture

- **Components:**
  - `command.py` (new): `SpeconeError`, `UsageError`, `Result`,
    `error_payload`, `global_flags`, `add_command`, `Subparsers` alias
    (AC02, AC03).
  - `cli.py`: `_Parser`, `COMMANDS`, `build_parser`, `command_names`,
    `main` (AC01, AC02, AC03). `COMMANDS` starts as `()`; CLI-VALIDATE and
    CLI-TRACE append their `register` functions.
  - `bin/specone`: unchanged unless a test shows a gap (AC01).
  - `docs/cli-json.md`, `docs/schemas/error-1.schema.json` (AC02, AC03).
    The architect already wrote these and the validate/trace schemas;
    implementers adjust them if the code must differ, never silently.
  - `tests/support.py` (new, test helper): `run_cli(argv) -> tuple[int, str,
    str]` (exit code, stdout, stderr; catches `SystemExit`) and
    `make_project(tmp: Path, files: dict[str, str | bytes]) -> Path`
    (writes `.specone/config.toml` unless given, then each file).
  - `tests/schema_check.py` (new, test helper): `check(instance: object,
    schema: dict[str, Any]) -> list[str]` (empty = valid) for the subset
    `type` (name or list), `const`, `enum`, `properties`, `required`,
    `additionalProperties: false`, `items`, `minimum`; `load_schema(name:
    str) -> dict[str, Any]` reads `docs/schemas/<name>.schema.json`.
- **Flow:** `main(argv)` → `build_parser()` (registers `COMMANDS`) →
  parse (`UsageError` → 2) → no command: help, 0 → `load_project(root,
  need_config=args.needs_config)` → `args.run(args, project)` → `Result` →
  print payload JSON or text → `result.exit_code`.
- **Data:** `Result(schema, data, exit_code, text)`; `payload()` returns
  `{"schema", "ok": exit_code == 0, **data}`, so `ok` always matches the
  exit code (AC03).
- **Interfaces:** exactly as in `plugin/cli/ARCHITECTURE.md` (command.py,
  cli.py sections).
- **Errors and limits:** `SpeconeError` → its exit code; `UsageError` → 2;
  any other exception → 1 with `internal error: <Type>: <msg>`. With
  `--json`, stdout is only the JSON document (errors included); without it,
  errors go to stderr as `specone: error: <msg>`. `--version`/`--help` keep
  argparse's `SystemExit(0)`.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/command.py` | New: shared types and helpers | CLI-CORE-AC02, CLI-CORE-AC03 |
| `plugin/cli/src/specone/cli.py` | Registry, global flags, `_Parser`, output, exit codes | CLI-CORE-AC01, CLI-CORE-AC02, CLI-CORE-AC03 |
| `plugin/cli/tests/support.py` | New test helpers | CLI-CORE-AC02, CLI-CORE-AC03 |
| `plugin/cli/tests/schema_check.py` | New stdlib schema checker | CLI-CORE-AC03 |
| `plugin/cli/tests/test_cli_core.py` | More tests | CLI-CORE-AC01, CLI-CORE-AC02, CLI-CORE-AC03 |
| `docs/cli-json.md` | Already written; keep in sync | CLI-CORE-AC03 |
| `docs/schemas/error-1.schema.json` | Already written | CLI-CORE-AC02, CLI-CORE-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `argparse` (`parents=`, `SUPPRESS`, subparsers `parser_class` inherits the parent's class) | Python 3.11+ stdlib | Python docs for argparse; existing `cli.py` |
| `json`, `dataclasses`, `typing.TypeAlias` | Python 3.11+ stdlib | Python docs |
| `unittest.mock.patch.object` | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: Shared types

- [x] 1.1 Write failing tests: `Result.payload()` sets `ok` from the exit code; `error_payload` shape stays as is (covers: CLI-CORE-AC02, CLI-CORE-AC03)
- [x] 1.2 Add `command.py`; make `cli.py` import and re-export `SpeconeError`, `error_payload` (covers: CLI-CORE-AC02, CLI-CORE-AC03)

### Phase 2: Parser, dispatch, exit codes

- [x] 2.1 Write failing tests with a fake command patched into `cli.COMMANDS` (`needs_config=False`): success → 0 and `ok: true`; failed check → 1 and `ok: false`; `SpeconeError` → 1 with only `specone.error/1` on stdout; unexpected exception → 1; unknown command and bad argument → 2 with `specone.error/1`; `--json` before and after the subcommand gives the same output; text mode writes errors to stderr (covers: CLI-CORE-AC02, CLI-CORE-AC03)
- [x] 2.2 Add `_Parser`, `global_flags`, `add_command`, `COMMANDS = ()`, `command_names`, and the `main` flow (covers: CLI-CORE-AC02, CLI-CORE-AC03)
- [x] 2.3 Write the old-Python launcher test: run `bin/specone` through `runpy` with `sys.version_info` patched to 3.10; expect non-zero and `3.11` in stderr (covers: CLI-CORE-AC01)

### Phase 3: JSON contract

- [x] 3.1 Add `tests/support.py` and `tests/schema_check.py`, with a test that the checker rejects a wrong type, a missing required key and an extra key (covers: CLI-CORE-AC03)
- [x] 3.2 Test that every error payload satisfies `error-1.schema.json`, every schema file is valid JSON with `$schema` 2020-12, and every name in `command_names()` has a row in `docs/cli-json.md` linking `schemas/<name>-<n>.schema.json` that exists (covers: CLI-CORE-AC03)
- [x] 3.3 Run `make check` (covers: CLI-CORE-AC01, CLI-CORE-AC02, CLI-CORE-AC03)

### Amend (2026-12-23)

- [x] 4.1 CLI-CORE-AC04: the stdin list names `amend --note` and `audit waive --reason`; the generic free-text option handling already reads them (reuse: FREE_TEXT_OPTIONS (plugin/cli/src/specone/cli.py:348)); tests updated in FINISH-TOUCHES (covers: CLI-CORE-AC04)
- [x] 4.2 CLI-CORE-AC05: help groups "you use", "you decide" and "used by the skills", `next` with the skills (reuse: USER_COMMANDS (plugin/cli/src/specone/cli.py:112)); tests updated in FINISH-TOUCHES (covers: CLI-CORE-AC05)

## Risks

- `argparse` behavior with `SUPPRESS` defaults in parents differs between
  Python versions; the before/after flag test guards it on 3.11 and newer.
- `argparse._SubParsersAction` is a private name; it is only used in the
  type alias, which typeshed supports.
- Usage errors found inside a subparser must also raise `UsageError`; this
  relies on subparsers inheriting `_Parser` (default `parser_class`). Tested.
- Speed (300 ms) is measured by QA-MASS-AC05 later, not here.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-CORE-AC01 | `tests/test_cli_core.py` | `test_CLI_CORE_AC01_version_flag_prints_version` (exists) | unit |
| CLI-CORE-AC01 | `tests/test_cli_core.py` | `test_CLI_CORE_AC01_launcher_runs_without_install` (exists) | e2e |
| CLI-CORE-AC01 | `tests/test_cli_core.py` | `test_CLI_CORE_AC01_launcher_rejects_old_python` | e2e |
| CLI-CORE-AC02 | `tests/test_cli_core.py` | `test_CLI_CORE_AC02_error_payload_shape` (exists) | unit |
| CLI-CORE-AC02 | `tests/test_cli_core.py` | `test_CLI_CORE_AC02_success_exits_0` | unit |
| CLI-CORE-AC02 | `tests/test_cli_core.py` | `test_CLI_CORE_AC02_failed_check_exits_1` | unit |
| CLI-CORE-AC02 | `tests/test_cli_core.py` | `test_CLI_CORE_AC02_internal_error_exits_1_with_error_payload` | unit |
| CLI-CORE-AC02 | `tests/test_cli_core.py` | `test_CLI_CORE_AC02_unknown_command_exits_2` | unit |
| CLI-CORE-AC02 | `tests/test_cli_core.py` | `test_CLI_CORE_AC02_invalid_argument_exits_2` | unit |
| CLI-CORE-AC02 | `tests/test_cli_core.py` | `test_CLI_CORE_AC02_json_flag_before_or_after_command` | unit |
| CLI-CORE-AC03 | `tests/test_cli_core.py` | `test_CLI_CORE_AC03_ok_matches_exit_code` | unit |
| CLI-CORE-AC03 | `tests/test_cli_core.py` | `test_CLI_CORE_AC03_error_payload_matches_schema` | unit |
| CLI-CORE-AC03 | `tests/test_cli_core.py` | `test_CLI_CORE_AC03_every_command_listed_in_cli_json_doc` | unit |
| CLI-CORE-AC03 | `tests/test_cli_core.py` | `test_CLI_CORE_AC03_schema_checker_rejects_bad_payloads` | unit |
| CLI-CORE-AC03 | `tests/test_validate.py`, `tests/test_trace.py` | `..._output_matches_schema` (see those designs) | integration |

Edge and failure cases covered beyond the ACs' main path:

- No subcommand prints help and exits 0.
- `--json` after `--` is not treated as the flag.
- With `--json`, nothing but the JSON document reaches stdout, even on
  internal errors (stdout is parsed with `json.loads` in every test).
