# Design: Trace acceptance criteria to tests (CLI-TRACE)

## Approach

`trace.py` does three things, using the shared modules from
`plugin/cli/ARCHITECTURE.md`:

1. **Discovery.** `walk_files(project.root)` (CLI-PROJECT) already skips the
   ignored folders and never yields secret names. Each yielded path, made
   relative and POSIX, is a test file when it matches a default glob or a
   glob/path in any spec's `tests` field. Globs are compiled with a small
   `glob_to_regex` (stdlib `fnmatch` lets `*` cross `/` and does not
   understand `**/`). Before reading, `stat` the size; over 1 MiB is skipped
   (`too_large`). Files are read as bytes and decoded as strict UTF-8;
   failures are skipped (`not_utf8`, or `unreadable` on `OSError`).
2. **Mentions.** One regex per line with `finditer`, which is leftmost and
   non-overlapping; greedy segments make each match the longest at its
   start. Boundaries: no letter or digit just before or after the ID, so
   `_` and `-` count as boundaries. Matched IDs are normalized to hyphen
   form (`CLI_CORE_AC03` → `CLI-CORE-AC03`).
3. **Reporting.** `specone trace [ids]` builds the per-AC table
   (`specone.trace/1`). For `specone validate`, trace.py calls
   `register_check(_trace_check)` at import; `cli.py` imports trace.py to
   register the command, so validate gets the trace checks without
   importing trace.py.

Rejected: parsing test frameworks (non-goal); matching only known AC IDs
(unknown IDs must be found to report them, AC03); `pathlib.PurePath.match`
(no `**` support in 3.11).

## Architecture

- **Components:** `trace.py` (AC01 to AC04); `cli.py` adds `trace.register`
  to `COMMANDS` (AC04), which also imports the module and registers the
  checks (AC03).
- **Flow (trace):** `run` → `load_specs` → `select(ids)` (unknown ID →
  `SpeconeError("unknown spec: <id>")`, exit 1) → `scan_tests(project, all
  specs)` → group mentions by AC ID → per selected spec, per AC with an ID:
  sorted unique `(file, line)` → `Result("specone.trace/1", ..., exit 0)`.
  Skipped files are listed in `skipped`, and in text mode printed as
  warnings.
- **Flow (validate check):** `_trace_check(ctx)` → `scan_tests(ctx.project,
  ctx.specs)` → issues:
  - `unknown_ac` (error): a mention whose ID no spec defines; `file`,
    `line` of the mention; `spec_id` null. With ID arguments, only mentions
    whose prefix (part before `-AC`) is the root ID of a selected spec.
  - `untested_ac` (warning; error when `ctx.require_tests`): each AC of a
    selected spec with no mention; spec file and AC heading line.
  - `test_file_skipped` (warning): each skipped file, only when no ID
    arguments are given.
- **Data:** `Mention`, `SkippedFile`, `Scan`; payload as in
  `docs/schemas/trace-1.schema.json`. `tested` = ACs with at least one
  test; `total` = ACs with an ID. Specs whose `spec.md` failed to load are
  left out of the trace report (validate reports them).
- **Interfaces:** as in `plugin/cli/ARCHITECTURE.md` (trace.py section).
  Regex: `(?<![A-Za-z0-9])([A-Z][A-Z0-9]*(?:[-_][A-Z][A-Z0-9]*)*)[-_]AC(\d{2,3})(?![A-Za-z0-9])`.
  `glob_to_regex`: `**/` → `(?:.*/)?`, a trailing `/**` → `/.*`, `*` →
  `[^/]*`, `?` → `[^/]`, other characters `re.escape`d; full match.
- **Errors and limits:** no file is opened unless it is a test file that is
  not secret; `MAX_TEST_FILE_BYTES = 1024 * 1024`; read errors never crash.

### Fix 2026-12-06 (D0051, project review A3)

In `scan_tests`, after a path matches a test glob (`is_test_file`) and before it is read, skip it when it is a Markdown file (any case), inside a spec's own folder, or under the resolved `specs_dir` when that is not the project root (compared by path segments, so a symlinked folder works): it never counts as a test, even when a spec `tests` glob matches it. While scanning, record each spec `tests` pattern that matched at least one file but only excluded ones; `_trace_check` reports each as an error (`tests_glob_not_tests`, with spec ID and file), so `specone validate` fails on it. Rejected: filtering inside `_test_globs` (the default globs need the same filter, and validate needs per-pattern results).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/trace.py` | New: discovery, mentions, command, validate checks | CLI-TRACE-AC01, CLI-TRACE-AC02, CLI-TRACE-AC03, CLI-TRACE-AC04 |
| `plugin/cli/src/specone/cli.py` | Add `trace.register` to `COMMANDS` | CLI-TRACE-AC03, CLI-TRACE-AC04 |
| `plugin/cli/tests/test_trace.py` | New tests | CLI-TRACE-AC01, CLI-TRACE-AC02, CLI-TRACE-AC03, CLI-TRACE-AC04 |
| `docs/schemas/trace-1.schema.json` | Already written by the architect; keep in sync | CLI-TRACE-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `re` lookbehind / lookahead, `finditer` (leftmost, non-overlapping) | Python 3.11+ stdlib | Python docs |
| `os.stat`, `Path.read_bytes`, `bytes.decode("utf-8")` strict | Python 3.11+ stdlib | Python docs |
| `specone.secrets.walk_files`, `specone.spec.load_specs`, `specone.validate.register_check` | this repo | `plugin/cli/ARCHITECTURE.md` |

## New dependencies

None.

## Tasks

### Phase 1: Discovery

- [x] 1.1 Write failing tests for `glob_to_regex` / `is_test_file` with every default pattern, root-level `test_x.py`, and a spec `tests` path (covers: CLI-TRACE-AC01)
- [x] 1.2 Write failing test with the full AC01 tree: ignored folders, `.env.test`, `server.key`, `id_rsa` in `tests/`, a >1 MiB test file, a non-UTF-8 test file; assert the exact scanned set, the two skipped entries, and (by patching `Path.read_bytes`/`open`) that no secret file is opened (covers: CLI-TRACE-AC01)
- [x] 1.3 Implement `DEFAULT_TEST_GLOBS`, `glob_to_regex`, `is_test_file`, `scan_tests` (covers: CLI-TRACE-AC01)

### Phase 2: Mentions

- [x] 2.1 Write failing tests for `find_ac_refs`: `LOGIN-AC03` in a comment, `test_LOGIN_AC04_x`, `x_CLI_CORE_AC03_y` → only `CLI-CORE-AC03` (not `CORE-AC03`, with a `CORE` spec present), `LOGIN-AC031` ≠ `LOGIN-AC03`, two IDs on one line (covers: CLI-TRACE-AC02)
- [x] 2.2 Implement `AC_REF_RE` and `find_ac_refs`, and record `Mention`s with file and line (covers: CLI-TRACE-AC02)

### Phase 3: Validate checks

- [x] 3.1 Write failing tests through `main(["validate", ...])`: unknown AC mention → `unknown_ac` error with file and line; untested AC → `untested_ac` warning (exit 0) and error with `--require-tests` (exit 1) (covers: CLI-TRACE-AC03)
- [x] 3.2 Implement `_trace_check` and `register_check(_trace_check)` at import; add `trace.register` to `cli.COMMANDS` (covers: CLI-TRACE-AC03)

### Phase 4: Trace report

- [x] 4.1 Write failing tests: `specone trace --json` and `specone trace LOGIN --json` list per AC the tests (file, line) and per spec `tested`/`total`; output satisfies `trace-1.schema.json`; unknown ID → exit 1 with `specone.error/1` (covers: CLI-TRACE-AC04, CLI-CORE-AC03)
- [x] 4.2 Implement `register`, `run` and the text report (covers: CLI-TRACE-AC04)
- [x] 4.3 Run `make check` (covers: CLI-TRACE-AC01, CLI-TRACE-AC02, CLI-TRACE-AC03, CLI-TRACE-AC04) (done; `make check` has passed in CI since)


### Phase 5 (existing AC05)

- [x] 5.0 Existing tests in `test_trace.py` cover CLI-TRACE-AC05 (covers: CLI-TRACE-AC05)

### Phase 6 (fix 2026-12-06, D0051 A3)

- [x] 6.1 Write failing tests for CLI-TRACE-AC01: a `.md` file and a file under `specs_dir` that match a spec `tests` glob (and a default glob, e.g. `specs/x/test_a.py`) are not scanned and their mentions do not count; `main(["validate"])` reports an error and exits 1 for a `tests` glob that matches only such files, and no error for a glob that also matches a real test (covers: CLI-TRACE-AC01)
- [x] 6.2 Implement the exclusion in `scan_tests`, the excluded-only pattern record in `Scan`, and the error in `_trace_check` (covers: CLI-TRACE-AC01; reuse: `relative` (plugin/cli/src/specone/spec.py:172), `Project.specs_dir` (plugin/cli/src/specone/project.py:35), `entry_glob`/`compile_glob` as in `_test_globs` (plugin/cli/src/specone/trace.py:440), `Issue` in `_trace_check` (plugin/cli/src/specone/trace.py:541))

## Risks

- A test file mentioning example IDs that no spec defines (for example a
  test of the regex itself) gets `unknown_ac` errors. That is the rule in
  AC03; specone's own trace tests build their fixtures in temporary folders
  and should write example IDs into fixture files, not as literals that
  look like real IDs in `test_trace.py`. Where a literal is unavoidable,
  build it from parts (`"LOGIN" + "-AC03"`) so the scan of this repo stays
  clean.
- An ID glued to a lowercase word (`testLOGIN_AC03`) is not found: the
  letter before it is not a boundary. Documented, matches AC02.
- `validate` scans tests on every run; for 200 specs this must stay under
  the 300 ms budget (QA-MASS-AC05). The scan is one walk plus one regex per
  line.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-TRACE-AC01 | `tests/test_trace.py` | `test_CLI_TRACE_AC01_default_globs_match` | unit |
| CLI-TRACE-AC01 | `tests/test_trace.py` | `test_CLI_TRACE_AC01_spec_tests_globs_added` | unit |
| CLI-TRACE-AC01 | `tests/test_trace.py` | `test_CLI_TRACE_AC01_ignored_folders_and_secrets_never_scanned` | integration |
| CLI-TRACE-AC01 | `tests/test_trace.py` | `test_CLI_TRACE_AC01_large_and_non_utf8_skipped_with_warning` | integration |
| CLI-TRACE-AC02 | `tests/test_trace.py` | `test_CLI_TRACE_AC02_hyphen_and_underscore_forms` | unit |
| CLI-TRACE-AC02 | `tests/test_trace.py` | `test_CLI_TRACE_AC02_longer_number_does_not_match` | unit |
| CLI-TRACE-AC02 | `tests/test_trace.py` | `test_CLI_TRACE_AC02_leftmost_longest_no_overlap` | unit |
| CLI-TRACE-AC02 | `tests/test_trace.py` | `test_CLI_TRACE_AC02_mentions_have_file_and_line` | integration |
| CLI-TRACE-AC03 | `tests/test_trace.py` | `test_CLI_TRACE_AC03_unknown_ac_is_error_with_location` | integration |
| CLI-TRACE-AC03 | `tests/test_trace.py` | `test_CLI_TRACE_AC03_untested_ac_warning` | integration |
| CLI-TRACE-AC03 | `tests/test_trace.py` | `test_CLI_TRACE_AC03_untested_ac_error_with_require_tests` | integration |
| CLI-TRACE-AC04 | `tests/test_trace.py` | `test_CLI_TRACE_AC04_report_per_ac_and_counts` | integration |
| CLI-TRACE-AC04 | `tests/test_trace.py` | `test_CLI_TRACE_AC04_selected_ids_only` | integration |
| CLI-TRACE-AC04 | `tests/test_trace.py` | `test_CLI_TRACE_AC04_output_matches_schema` (also covers CLI-CORE-AC03) | integration |

Edge and failure cases covered beyond the ACs' main path:

- An unreadable test file (permission denied) is skipped as `unreadable`.
- The same AC mentioned twice on one line is listed once for that line.
- A project with no test files reports every AC as untested, no crash.
- `specone trace NOPE` exits 1 with `specone.error/1`.
