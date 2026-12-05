# Design: Map changed files to specs and ACs (CLI-MAP)

## Approach

`map.py` is one small read-only command built from modules that already
exist (`plugin/cli/ARCHITECTURE.md`):

1. **Paths.** Each argument is joined to the current folder, normalized by
   text with `os.path.normpath` (no `resolve`, so nothing is opened and
   symlinks are not followed), and made relative to `project.root`. If the
   result is not under the root, `run` raises
   `SpeconeError("path outside the project root: <arg>")` (exit 1,
   `specone.error/1`) before any output. Duplicates are dropped, first
   occurrence kept (AC03, AC04).
2. **Globs.** `load_specs(project)` gives the specs. For every spec with an
   ID, each `code` and `tests` entry is compiled with
   `specone.trace.compile_glob`; an entry ending in `/` is compiled as
   `<entry>**`, which in trace's matcher means one or more segments below
   the folder (AC01).
3. **Report.** A file maps to every spec with a matching entry (IDs
   sorted). Matched specs are listed once with their file and ACs (ID and
   title, spec order). Files with no match go to `unmapped`. Always exit 0
   on success (AC02, AC03).

Rejected: a separate glob matcher in map.py (the proposal and AC01 require
trace's, so `map` and `trace` never disagree); `Path.resolve()` (touches
the file system and follows symlinks); reading `git diff` (non-goal).

## Architecture

- **Components:** new `map.py` (AC01 to AC04). The command is found by
  `cli._commands()` because the module defines `register` (D0028), so
  `cli.py` does not change. New `docs/schemas/map-1.schema.json` (AC03).
- **Flow:** `run` → `_relative_paths(args.files, project.root)` (outside →
  `SpeconeError`) → `load_specs` (load errors ignored) → `_spec_globs(specs)`
  → per file, matching spec IDs → `Result("specone.map/1", data, 0)`.
- **Data:** payload `specone.map/1`:
  `{"files": [{"file", "specs": [id]}], "specs": [{"id", "file", "acs":
  [{"id", "title"}]}], "unmapped": [file]}`. `files` holds only mapped
  files, in input order; `specs` is sorted by ID.
- **Interfaces:**
  ```python
  def register(subparsers: Subparsers) -> None   # "map <files...>" (nargs="+")
  def run(args: argparse.Namespace, project: Project) -> Result
  def map_files(files: Sequence[str], specs: Sequence[Spec]) -> dict[str, Any]
  ```
  `map_files` takes root-relative POSIX paths and is pure, so tests can
  call it directly.
- **Errors and limits:** no arguments → argparse usage error (exit 2);
  outside the root → exit 1 with `specone.error/1`; no file is written or
  opened other than the spec files `load_specs` reads (AC04).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/map.py` | New: path handling, glob mapping, command | CLI-MAP-AC01, CLI-MAP-AC02, CLI-MAP-AC03, CLI-MAP-AC04 |
| `plugin/cli/tests/test_map.py` | New tests | CLI-MAP-AC01, CLI-MAP-AC02, CLI-MAP-AC03, CLI-MAP-AC04 |
| `docs/schemas/map-1.schema.json` | New JSON schema `specone.map/1` | CLI-MAP-AC03 |
| `docs/cli-json.md` | Schema table row and `specone.map/1` example | CLI-MAP-AC03 |
| `plugin/cli/ARCHITECTURE.md` | Module map row for `map.py` | CLI-MAP-AC01, CLI-MAP-AC02, CLI-MAP-AC03, CLI-MAP-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `os.path.normpath`, `os.path.join`, `PurePath.relative_to`, `as_posix` | Python 3.11+ stdlib | Python docs |
| `specone.trace.compile_glob`, `Glob.fullmatch` | this repo | `plugin/cli/src/specone/trace.py` |
| `specone.spec.load_specs`, `Spec.list_field`, `Spec.acs` | this repo | `plugin/cli/ARCHITECTURE.md` |
| `specone.command.Result`, `SpeconeError`, `add_command` | this repo | `plugin/cli/ARCHITECTURE.md` |

## New dependencies

None.

## Tasks

### Phase 1: Mapping

- [x] 1.1 Write failing tests for `map_files`: exact path, `*` (does not cross `/`), `**`, folder entry ending in `/`, a file matched by `code` of one spec and `tests` of another lists both IDs sorted (covers: CLI-MAP-AC01)
- [x] 1.2 Write failing tests: each matched spec listed once with file and ACs (ID, title, spec order) (covers: CLI-MAP-AC02)
- [x] 1.3 Implement `_spec_globs` and `map_files` using `trace.compile_glob` (covers: CLI-MAP-AC01, CLI-MAP-AC02)

### Phase 2: Command and contract

- [x] 2.1 Write `docs/schemas/map-1.schema.json` (covers: CLI-MAP-AC03)
- [x] 2.2 Write failing tests through `main(["map", "--json", ...])`: unmapped and missing files listed under `unmapped`, input order, duplicates removed, exit 0, output satisfies the schema (covers: CLI-MAP-AC03)
- [x] 2.3 Write failing tests: `../x.py` and an absolute path outside the root → exit 1 with `specone.error/1` naming the path; a snapshot of the project tree (paths, sizes, mtimes) is unchanged after runs, and the given files are never opened (patch `open`/`Path.read_bytes` to fail on them) (covers: CLI-MAP-AC04)
- [x] 2.4 Implement `_relative_paths`, `register` and `run` (covers: CLI-MAP-AC03, CLI-MAP-AC04)
- [x] 2.5 Run `make check` (covers: CLI-MAP-AC01, CLI-MAP-AC02, CLI-MAP-AC03, CLI-MAP-AC04)

## Risks

- `map.py` shadows the builtin name `map` only as `specone.map`; inside the
  package import it as `from specone import map as map_cmd` if ever needed.
- Folder entries ending in `/` are handled here, not in trace's
  `_test_globs`; a `tests:` folder entry therefore maps in `map` but may
  not be scanned by trace. Out of scope here (D0034). Follow-up: a
  proposal to move the rewrite into trace (for example a shared
  `trace.entry_glob(entry)`) so both commands call one function.
- `project.root` is resolved, but path arguments are not. On macOS, a cwd
  reached through a symlink (`/tmp` vs `/private/tmp`) could make an
  inside path look outside. Mitigation: join to `Path.cwd()` (already the
  real path from `getcwd`). The same holds for absolute arguments: an
  absolute path that reaches the root only through a symlinked prefix
  (`/var/...` vs `/private/var/...`), or that differs only in letter case
  on a case-insensitive file system, is refused as outside the root. This
  is the documented behaviour ("symlinks are not followed") and is tested
  (`test_CLI_MAP_AC04_symlinked_absolute_prefix_refused`). Accepting such
  paths would need `os.path.realpath`, which follows symlinks, so it needs
  a spec proposal (D0034).
- An argument that normalizes to the root itself (`.`, `src/..`, empty)
  is refused with "not a file inside the project root: <arg>".
- Test files must not write sample AC IDs as literals (see CLI-TRACE design
  Risks); fixtures build them from parts.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-MAP-AC01 | `tests/test_map.py` | `test_CLI_MAP_AC01_exact_star_and_double_star_globs` | unit |
| CLI-MAP-AC01 | `tests/test_map.py` | `test_CLI_MAP_AC01_folder_entry_matches_files_below` | unit |
| CLI-MAP-AC01 | `tests/test_map.py` | `test_CLI_MAP_AC01_file_in_several_specs_lists_all_sorted` | unit |
| CLI-MAP-AC02 | `tests/test_map.py` | `test_CLI_MAP_AC02_matched_specs_list_their_acs_once` | unit |
| CLI-MAP-AC03 | `tests/test_map.py` | `test_CLI_MAP_AC03_unmapped_and_missing_files` | integration |
| CLI-MAP-AC03 | `tests/test_map.py` | `test_CLI_MAP_AC03_output_matches_schema` | integration |
| CLI-MAP-AC04 | `tests/test_map.py` | `test_CLI_MAP_AC04_path_outside_root_refused` | integration |
| CLI-MAP-AC04 | `tests/test_map.py` | `test_CLI_MAP_AC04_read_only` | integration |
| CLI-MAP-AC01 | `tests/test_map.py` | `test_CLI_MAP_AC01_uses_trace_glob_matcher` | unit |
| CLI-MAP-AC01 | `tests/test_map.py` | `test_CLI_MAP_AC01_spec_that_fails_to_load_is_left_out` | integration |
| CLI-MAP-AC02 | `tests/test_map.py` | `test_CLI_MAP_AC02_cli_lists_each_matched_spec_once` | integration |
| CLI-MAP-AC03 | `tests/test_map.py` | `test_CLI_MAP_AC03_paths_normalized_against_current_folder` | integration |
| CLI-MAP-AC03 | `tests/test_map.py` | `test_CLI_MAP_AC03_no_files_is_a_usage_error` | integration |
| CLI-MAP-AC04 | `tests/test_map.py` | `test_CLI_MAP_AC04_refusal_payload_is_only_output` | integration |
| CLI-MAP-AC04 | `tests/test_map.py` | `test_CLI_MAP_AC04_project_root_itself_refused` | integration |
| CLI-MAP-AC04 | `tests/test_map.py` | `test_CLI_MAP_AC04_symlinked_absolute_prefix_refused` | integration |

Edge and failure cases covered beyond the ACs' main path:

- No file arguments → exit 2 (usage error).
- A spec whose `spec.md` fails to load is ignored, no crash.
- `./a/../b.py` inside the root maps as `b.py`.
- An absolute path inside the root is accepted.
- An absolute path through a symlinked prefix of the root is refused (exit 1).
- An argument naming the root itself (`.`, `src/..`, empty) is refused (exit 1).
