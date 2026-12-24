---
id: CLI-TRACE
title: Trace acceptance criteria to tests
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/trace.py]
tests: [plugin/cli/tests/test_trace.py]
depends_on: [CLI-VALIDATE, CLI-PROJECT]
last_reviewed: 2026-12-24
---

# Trace acceptance criteria to tests

## Purpose

The core promise of specone is that every AC is covered by a test. Tracing finds which test files mention which AC IDs. This way, code proves the coverage instead of a model claiming it.

## Users and scenarios

- Verify runs `specone validate --require-tests` before a spec can be done.
- A developer runs `specone trace LOGIN` to see which tests cover each AC.

## Requirements

- When tracing, the system shall find test files and record every AC ID they mention, with file and line.
- When a test mentions an AC ID that no spec defines, the system shall report an error.
- When an AC has no test, the system shall report a warning, or an error when `--require-tests` is given, except for a spec in state `cancelled`, which gets no `untested_ac` issue.
- When tracing walks the project, the system shall never open files on the secret denylist (CLI-PROJECT-AC03).

## Acceptance criteria

### CLI-TRACE-AC01: Test file discovery

- **Given** a project with files in many folders, including `.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `dist`, `build` and `.specone`; files named `.env.test`, `server.key` and `id_rsa` inside a `tests` folder; and a test-pattern file over 1 MB and one that is not valid UTF-8
- **When** tracing runs
- **Then** exactly the files that match a default pattern (`**/test_*.py`, `**/*_test.py`, `**/tests/**/*.py`, `**/*.test.js`, `**/*.test.ts`, `**/*.test.jsx`, `**/*.test.tsx`, `**/*.spec.js`, `**/*.spec.ts`, `**/*.spec.jsx`, `**/*.spec.tsx`) or any spec's `tests` globs are scanned, except files under the specs folder (`specs_dir`) and Markdown (`.md`) files, which never count as tests (`specone validate` reports a `tests` glob that matches only such files as an error); no file inside the listed folders is scanned; the secret files are never opened, even inside a test folder (CLI-PROJECT-AC03); and the large file and the non-UTF-8 file are skipped with a warning, without a crash

### CLI-TRACE-AC02: Hyphen and underscore forms

- **Given** a test file that mentions `LOGIN-AC03` in a comment, `test_LOGIN_AC04_...` in a function name and `CLI_CORE_AC03` inside a longer identifier, and a spec `CORE` exists
- **When** tracing runs
- **Then** all three ACs are counted as covered, each with file and line (an underscore before or after the ID counts as a boundary); `LOGIN-AC031` does not count as `LOGIN-AC03`; and matches are taken leftmost-longest without overlap, so `CLI_CORE_AC03` counts only for `CLI-CORE-AC03`, never for `CORE-AC03`

### CLI-TRACE-AC03: Unknown and untested ACs

- **Given** a test that mentions an AC ID that no spec defines, and an AC that no test mentions
- **When** `specone validate` runs, with and without `--require-tests`
- **Then** the unknown AC ID is an error with the file and line; the untested AC is a warning, and an error with `--require-tests`; and with `--require-tests --from-state implementing`, the untested AC is an error only for a spec in `implementing` or a later state (`reviewing`, `verifying`, `done`, or `blocked` from one of them) and stays a warning for every other spec, so CI can run it while draft specs exist

### CLI-TRACE-AC04: Trace report

- **Given** a project with specs and tests
- **When** the user runs `specone trace [ids] --json`
- **Then** the output lists, per AC, the tests that cover it (file and line) and the later specs that amend it (`amended_by`, AMENDED-BY-AC03), plus tested and total counts per spec

### CLI-TRACE-AC05: Cited Python test file that does not parse

- **Given** a Python test file that mentions an AC ID and has a syntax error, and a JavaScript test file with a syntax error
- **When** `specone validate --require-tests` runs
- **Then** the Python file gets the warning `test_syntax_error` with its file and the line of the error, found by parsing its text with `ast.parse` only (it is never imported, compiled to bytecode or run); the AC it mentions still counts as tested; the warning never changes the exit code; JavaScript and other files get no syntax check; and without `--require-tests` no syntax check runs

### CLI-TRACE-AC06: Cancelled specs need no tests

- **Given** a spec in state `cancelled` whose ACs no test mentions, and a spec in `draft` whose ACs no test mentions
- **When** `specone validate --json` runs, with or without `--require-tests`, `--from-state` or spec IDs
- **Then** the cancelled spec gets no `untested_ac` issue (neither error nor warning), so it never changes the exit code; the draft spec's untested ACs are still reported as CLI-TRACE-AC03 says (an error with `--require-tests` once its state is reached, a warning otherwise); and a test that mentions a cancelled spec's AC still counts as known (no `unknown_ac`)

## Constraints and non-goals

- Matching is by pattern only: an AC ID mentioned in a test counts as that exact ID even when no spec defines its prefix, so `CLI_CORE_AC03` never counts as `CORE-AC03` (it becomes an `unknown_ac` error if CLI-CORE does not exist).
- A mention anywhere in a test file counts; specone does not parse test frameworks in Phase 1.
- A spec `tests` entry that ends in `/` (a folder) means every file under it (`dir/` is read as `dir/**`), the same rule `specone map` uses (CLI-MAP); trace and map share one function for it.
- AC03 is reported by `specone validate`: trace.py registers its checks with validate through the same hook approve.py uses (CLI-VALIDATE Constraints), so CLI-VALIDATE does not depend on this spec.
- Stricter rules that depend on a spec's state (untested ACs are errors in `reviewing`, `verifying` and `done`) belong to CLI-APPROVE-AC03.
- Non-goal: measuring code coverage.

## Glossary

- **Trace**: the link from an AC ID to the test files and lines that mention it.
- **Glob**: a path pattern with wildcards. `**` matches any number of folders, `*` matches any text in a name.
- **Leftmost-longest**: when reading a line, specone takes the match that starts earliest, and of those the longest, then continues after it.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [9], [10], [39], [52]).
- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 5 ACs: the secret-file check merged into discovery AC01, unknown and untested AC checks merged into AC03; state-dependent rules now point to CLI-APPROVE-AC04).
- 2026-11-30: Final consistency pass (large and binary files folded into AC01 (5 to 4 ACs); state-aware rule now cites CLI-APPROVE-AC03; trace checks register with validate; AC02 example uses CLI_CORE_AC03).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Clarification from the Step 1.1 review added to Constraints (owner may object).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md item 17): AC03 adds `--from-state implementing` (chosen over changing `--require-tests` itself, so ADOPT-AC04 and HOST-SPECKIT-AC02 keep their meaning).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-5-followups.md items 4 and 9): Constraints: folder entries in `tests` trace every file under them.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint Q4b, specone-review request): new AC05 syntax-only warning `test_syntax_error` for a cited Python test file under `--require-tests`; project code is never imported or run.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-06: Fixed by owner approval (project review, group A: A3): AC01 files under `specs_dir` and Markdown files never count as tests.
- 2026-12-06: Done (full lane); change note changes/2026-12-06-cli-trace.md.
- 2026-12-07: HARDENING-AC05 states AC01's "under the specs folder" exactly: a spec's own folder never counts; files under `specs_dir` never count when it is not the project root (no behavior change).
- 2026-12-12: GO-STACK-AC03 adds the default pattern `**/*_test.go` and treats a leading `Test` as a word boundary (`TestCLI_CORE_AC03` reads as `CLI-CORE-AC03`); AC text unchanged.
- 2026-12-19: Fixed by owner approval (fix: `validate --require-tests` reported `untested_ac` errors for cancelled specs): new AC06, a cancelled spec gets no `untested_ac` issue in any `validate` run; Requirements line names the exception.
- 2026-12-19: Done (full lane); change note changes/2026-12-19-cli-trace.md.
- 2026-12-22: TRACE-TIMING: the linear-time test of AC02 now compares a small and a 4 times larger input instead of a fixed 5 s limit; test changed, AC text unchanged.
- 2026-12-23: Amended by AMENDED-BY-AC03: CLI-TRACE-AC04: each AC row gains `amended_by`, the specs that amend that AC, read from History lines; the text line ends with `(amended by ...)`. AC text unchanged.
- 2026-12-23: CLI-TRACE-AC04 amended: AMENDED-BY-AC03: each AC row of the trace report gains amended_by, the later specs that amend that AC.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-trace.md.
