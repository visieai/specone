# Design: Faster CI with no duplicate runs (CI-FAST)

## Host plan

None.

## Approach

Edit `.github/workflows/ci.yml` only; no script change.

- AC01: the `os-tests` test step runs `python scripts/par_tests.py plugin/cli review` from the repo root, as `make test` does (`Makefile:19`). par_tests.py resolves each folder, uses it as cwd and adds `<project>/src` to PYTHONPATH (`scripts/par_tests.py:62-66`, `:112`), so the step's `PYTHONPATH: src` env, the two background subshells and the log files go. The step keeps its `if:`.
- AC02: `cache: pip` and `cache-dependency-path: requirements-dev.txt` on the setup-python steps of `check` and `os-tests`.
- AC03: drop `push:` from `on:`; README badge to `badge.svg?event=merge_group`.
- Tests read ci.yml as text, as test_ci_hygiene.py does.

Rejected:
- `make test` in os-tests: no make on Windows runners.
- A separate `actions/cache` step: a second way; setup-python has it built in.
- `--jobs` option in CI: the spec keeps the default.
- A YAML parser in tests: new dependency; text helpers exist.

Risks: strict mode (`-X dev`, ResourceWarning fatal) may find macOS- or Windows-only leaks; the fix is in this spec (task 3.1).

## Files to change

| File | Change | ACs |
|---|---|---|
| `.github/workflows/ci.yml` | par_tests step, pip cache, no `push` trigger, comments | CI-FAST-AC01, CI-FAST-AC02, CI-FAST-AC03 |
| `README.md` | Line 3 badge: `?event=merge_group` | CI-FAST-AC03 |
| `plugin/cli/tests/test_ci_fast.py` | New: ci.yml, README and release.yml text tests | CI-FAST-AC01, CI-FAST-AC02, CI-FAST-AC03 |
| `plugin/cli/tests/test_windows.py` | Lines 192-194: assert par_tests.py, not `unittest discover` | CI-FAST-AC01 |
| `specs/features/cli-windows/spec.md` | History line | CI-FAST-AC01, CI-FAST-AC03 |
| `specs/features/ci-hygiene/spec.md` | History line | CI-FAST-AC03 |
| `specs/features/ci-fast/spec.md` | `tests:` and `code:` frontmatter, History | CI-FAST-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| python (argparse, pathlib, unittest, re) | >=3.11 | stack.md |
| `scripts/par_tests.py` CLI (`[PROJECT...]`, summary line) | in repo | code in `scripts/par_tests.py:101-113` |
| `actions/setup-python` inputs `cache`, `cache-dependency-path` | v7.1.0 (pinned SHA `6d4fd22b`) | `action.yml` at that SHA, lines 10 and 27 (`gh api`, 2026-12-18) |
| GitHub Actions `on: pull_request`, `merge_group` | hosted | code in `.github/workflows/ci.yml:6-8` |
| Workflow badge `badge.svg?event=` | hosted | not verified; spec CI-FAST-AC03 names it |

## New dependencies

None.

## Tasks

### Phase 1: tests

- [x] 1.1 Write failing tests in `plugin/cli/tests/test_ci_fast.py` for the os-tests step: runs `scripts/par_tests.py` with `plugin/cli` and `review`, no `python -m unittest discover`, step `if` kept, matrix, Python 3.11, `--require-hashes` install (covers: CI-FAST-AC01; reuse: `job_block`, `steps` (plugin/cli/tests/test_ci_tool_check.py:17, :37), `step_if`, `STEP_IF` (plugin/cli/tests/test_ci_hygiene.py:50, :30))
- [x] 1.2 Update `test_CLI_WINDOWS_AC03_os_tests_job_runs_both_suites` (plugin/cli/tests/test_windows.py:192-194) to assert the par_tests.py command (covers: CI-FAST-AC01; reuse: the job regex in that test (plugin/cli/tests/test_windows.py:186))
- [x] 1.3 Write failing tests: setup-python steps of `check` and `os-tests` have `cache: pip` and `cache-dependency-path: requirements-dev.txt`; `changes` and `mass` have no `cache:`; every `pip install` line has `--require-hashes` (covers: CI-FAST-AC02; reuse: `job_block`, `steps` (plugin/cli/tests/test_ci_tool_check.py:17, :37))
- [x] 1.4 Write failing tests: `on:` has `pull_request` to `main` and `merge_group`, no `push`; README badge has `badge.svg?event=merge_group` and no `?branch=main`; release.yml still has `push` with `tags: ["v*"]` (covers: CI-FAST-AC03; new pattern: no helper reads the top-level `on:` block, one small regex in the test file)

### Phase 2: change

- [x] 2.1 ci.yml os-tests: replace the test step body with `python scripts/par_tests.py plugin/cli review`, drop its `PYTHONPATH` env, update the job comments (covers: CI-FAST-AC01; reuse: `make test` command (Makefile:19))
- [x] 2.2 ci.yml: add the two cache keys to the setup-python steps of `check` and `os-tests` (covers: CI-FAST-AC02; new pattern: built-in setup-python option, no cache used before)
- [x] 2.3 ci.yml: remove `push:` from `on:`; README.md line 3 badge to `?event=merge_group`; add the History lines to cli-windows and ci-hygiene specs (covers: CI-FAST-AC03; reuse: History-line precedent (specs/features/cli-windows/spec.md:124))

### Phase 3: evidence

- [ ] 3.1 On the pull request: both `os-tests` jobs green, log shows `OK: <n> modules, <n> tests, <n> workers`, pip cache step ran; fix any OS-only strict warning and add its files to `code:`; record macOS and Windows job times before and after in the change note (covers: CI-FAST-AC01, CI-FAST-AC02; reuse: summary line (scripts/par_tests.py:101))

### Phase 4: Amended AC03 (GUARD-WINDOWS-AC03, v0.32)

- [x] 4.1 Change the AC03 trigger test: `on:` is `pull_request` to `main`, `merge_group` and `workflow_dispatch`, and no `push` (covers: CI-FAST-AC03; reuse: on_events (plugin/cli/tests/test_ci_fast.py:52))
- [x] 4.2 `ci.yml` already has the `workflow_dispatch` trigger (GUARD-WINDOWS-AC03); no workflow change here (covers: CI-FAST-AC03; reuse: the trigger block (.github/workflows/ci.yml:3))
