# Design: Close the guard gaps from the v0.31 command check (GUARD-GAPS-TWO)

## Host plan

None.

## Approach

All changes stay in `guard.py`'s single linear pass.

- AC01: a module test `_specone_module(name)`: `specone` or `specone.<anything>`. `_python_module_start` uses it for `-m X` and joined `-<flags>mX`, and also accepts a first non-flag word that is a `specone/__main__.py` path (any case). `_cli_starts` counts the same forms behind any prefix: a joined `-<flags>m<module>`, a module word right after a bare `-m`, and a `specone/__main__.py` path word. `specone_review.cli` and `speconex` fail the module test.
- AC02: `_proof_file` compares the base name and the `specs` folder name in lower case; `_copy_targets` does too; the long-command fallback searches the lower-cased command.
- AC03: `_write_targets` adds `dd` (`of=` values), `truncate` (file arguments, `-s`/`-r` values skipped), `ln` (as `cp` with `-t`; one file argument means `./<basename>`), `rsync` (as `cp`, `-e` value skipped) and `git mv` (as `cp`, after git's `-C`/`-c` values; a `-C` folder is joined to each target).
- AC04: `run` (the `--json` path) captures `hook_main`'s output in a `StringIO` and returns it as `decision` (the parsed deny object, or null), so only one JSON document is printed. `cli.main`'s bare `guard` path is untouched. `guard-1.schema.json` gets an optional `decision` (object or null); `docs/cli-json.md` says what `--json` prints.

Rejected: probing the filesystem's case rule (SECRET-GUARD-AC03); parsing rsync folder sources (non-goal).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/guard.py | module forms, case, write tools, `--json` decision | GUARD-GAPS-TWO-AC01, GUARD-GAPS-TWO-AC02, GUARD-GAPS-TWO-AC03, GUARD-GAPS-TWO-AC04 |
| docs/schemas/guard-1.schema.json | optional `decision` | GUARD-GAPS-TWO-AC04 |
| docs/cli-json.md | `--json` output | GUARD-GAPS-TWO-AC04 |
| plugin/cli/tests/test_guard_gaps_two.py | New: AC tests (functions called in process) | GUARD-GAPS-TWO-AC01, GUARD-GAPS-TWO-AC02, GUARD-GAPS-TWO-AC03, GUARD-GAPS-TWO-AC04 |
| specs/features/human-only/spec.md | amend AC01, AC06; History line | GUARD-GAPS-TWO-AC01, GUARD-GAPS-TWO-AC02, GUARD-GAPS-TWO-AC03 |
| specs/features/guard-gaps/spec.md | History line (submodule constraint) | GUARD-GAPS-TWO-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `re`, `shlex`, `posixpath`, `io` | python >=3.11 | stack.md |
| `specone.cli.main` | in repo | code in plugin/cli/src/specone/cli.py:290 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_guard_gaps_two.py)

- [x] 1.1 Write failing tests for AC01 refused and allowed module forms (covers: GUARD-GAPS-TWO-AC01; reuse: human_only (plugin/cli/src/specone/guard.py:759))
- [x] 1.2 Write failing tests for AC02 case forms and allowed reads (covers: GUARD-GAPS-TWO-AC02; reuse: proof_file_write (plugin/cli/src/specone/guard.py:895))
- [x] 1.3 Write failing tests for AC03 tools and allowed forms (covers: GUARD-GAPS-TWO-AC03; reuse: proof_file_write)
- [x] 1.4 Write failing tests for AC04 one JSON document, schema, bare hook unchanged (covers: GUARD-GAPS-TWO-AC04; reuse: cli.main (plugin/cli/src/specone/cli.py:290))

### 2. Code

- [x] 2.1 Module forms in `_python_module_start` and `_cli_starts` (covers: GUARD-GAPS-TWO-AC01; reuse: _python_module_start (plugin/cli/src/specone/guard.py:647), _cli_starts (plugin/cli/src/specone/guard.py:620))
- [x] 2.2 Case-free proof-file names (covers: GUARD-GAPS-TWO-AC02; reuse: _proof_file (plugin/cli/src/specone/guard.py:815))
- [x] 2.3 `dd`, `truncate`, `ln`, `rsync`, `git mv` in `_write_targets` (covers: GUARD-GAPS-TWO-AC03; reuse: _copy_targets (plugin/cli/src/specone/guard.py:834))
- [x] 2.4 `--json` decision, schema and docs (covers: GUARD-GAPS-TWO-AC04; reuse: hook_main (plugin/cli/src/specone/guard.py:962))

### 3. Records

- [ ] 3.1 Amend HUMAN-ONLY AC01/AC06 and add History lines (covers: GUARD-GAPS-TWO-AC01, GUARD-GAPS-TWO-AC03; reuse: specone amend (plugin/cli/src/specone/amend.py))
