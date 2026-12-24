# Design: Faster CI: quick pull request checks, full OS tests in the merge queue (CI-SPEED)

## Host plan

None.

## Approach

- `ci.yml`: a workflow-level `concurrency` with group `${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}` and `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` (AC04). The `changes` job goes. `os-tests` gets `runs-on: ${{ github.event_name == 'pull_request' && 'ubuntu-latest' || matrix.os }}`, an include-only matrix (`macos-latest`; `windows-latest` with `shard: 1` and `2`), no `needs`, no job-level `if:`; every step after checkout gets `if: github.event_name != 'pull_request'` (AC01, AC02). `mass` keeps `ubuntu-latest`, loses `needs`/job `if:`, same step condition. `check` is unchanged.
- The one test step stays one step (its condition must be exactly the event check): `python scripts/par_tests.py ${{ matrix.shard && format('--jobs 8 --shard {0}/2', matrix.shard) || '' }} plugin/cli review`, which renders the Windows and macOS commands of AC03.
- `par_tests.py --shard K/N` (AC03): `shard_arg` parses `K/N` (whole numbers, `1 <= K <= N`, via `whole`) as an argparse type, so a bad value exits 2 naming `--shard` and the value. `run_all` takes `shard`; after `work_list` it keeps positions `i % N == K - 1`; an empty shard prints `par_tests: --shard K/N has no test file` and returns 2 before any worker starts. `report` appends `, shard K/N` to the summary. Jobs, coverage and the slowest list are untouched (they act on the given work).
- `scripts/ci_changes.py` and its tests are deleted (AC01). Old tests of the amended ACs are rewritten to the amended text; CI-CACHE's runner parser learns the new `runs-on` (on a pull request its setup steps are skipped, so only `matrix.os` caches).
- Docs (AC05): job comments in `ci.yml` and a CI paragraph in `CONTRIBUTING.md` (where each check runs; the owner swaps the required Windows check for the two shard names).
- Knowledge patterns `ci-hygiene.md` and `ci-dedup.md` point at the new step condition (they name the deleted script).

Rejected: a job-level `if:` (a skipped matrix job never reports its check names); separate macOS and Windows test steps (each step's condition must be only the event); timing-based shards (no stored file to keep; round robin over the size-sorted list is enough).

## Files to change

| File | Change | ACs |
|---|---|---|
| .github/workflows/ci.yml | concurrency, no `changes`, event-based runner and steps, Windows shards, comments | CI-SPEED-AC01, CI-SPEED-AC02, CI-SPEED-AC03, CI-SPEED-AC04, CI-SPEED-AC05 |
| scripts/par_tests.py | `--shard K/N` | CI-SPEED-AC03 |
| scripts/ci_changes.py | Deleted | CI-SPEED-AC01 |
| CONTRIBUTING.md | where each check runs; required check names | CI-SPEED-AC05 |
| .specone/knowledge/apps/cli/patterns/ci-hygiene.md | new step condition, script gone | CI-SPEED-AC01 |
| .specone/knowledge/apps/cli/patterns/ci-dedup.md | new step condition, script gone | CI-SPEED-AC01 |
| plugin/cli/tests/test_ci_speed.py | New: AC tests | CI-SPEED-AC01, CI-SPEED-AC02, CI-SPEED-AC03, CI-SPEED-AC04, CI-SPEED-AC05 |
| plugin/cli/tests/test_ci_hygiene.py | drop ci_changes tests; amended AC01-AC03, CLI-HARDENING-AC09 | CI-SPEED-AC01 |
| plugin/cli/tests/test_ci_dedup.py | amended AC02 | CI-SPEED-AC01 |
| plugin/cli/tests/test_ci_queue_macos.py | amended AC01 | CI-SPEED-AC02 |
| plugin/cli/tests/test_ci_docs_fast.py | amended AC01, AC02 | CI-SPEED-AC01, CI-SPEED-AC05 |
| plugin/cli/tests/test_ci_windows_fast.py | amended AC02 | CI-SPEED-AC03 |
| plugin/cli/tests/test_ci_fast.py | step condition, matrix, runner | CI-SPEED-AC01 |
| plugin/cli/tests/test_ci_cache.py | runner parser | CI-SPEED-AC01 |
| plugin/cli/tests/test_fetch_release_tag.py | step condition | CI-SPEED-AC01 |
| plugin/cli/tests/test_windows.py | matrix | CI-SPEED-AC02 |
| plugin/cli/tests/test_dist.py | matrix | CI-SPEED-AC02 |
| specs/features/ci-hygiene/spec.md | AC01-AC03 text and History | CI-SPEED-AC01 |
| specs/features/ci-dedup/spec.md | AC02 text and History | CI-SPEED-AC01 |
| specs/features/ci-queue-macos/spec.md | AC01 text and History | CI-SPEED-AC02 |
| specs/features/ci-docs-fast/spec.md | AC01, AC02 text and History | CI-SPEED-AC01, CI-SPEED-AC05 |
| specs/features/ci-windows-fast/spec.md | AC02 text and History | CI-SPEED-AC03 |
| specs/features/ci-fetch-tags/spec.md | AC01 text and History | CI-SPEED-AC01 |
| specs/features/cli-hardening/spec.md | AC09 text and History | CI-SPEED-AC01 |
| specs/features/cli-windows/spec.md | AC03 text and History | CI-SPEED-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| GitHub Actions `concurrency` (workflow level, expression group, `cancel-in-progress` expression) | hosted runners | GitHub docs "Control the concurrency of workflows and jobs" |
| Matrix `include`-only entries and check names `job (v1, v2)` | hosted runners | GitHub docs "Running variations of jobs in a workflow" |
| `format()` and `&&`/`||` in expressions | hosted runners | GitHub docs "Evaluate expressions" |
| argparse `type=` raising `ArgumentTypeError` exits 2 | Python 3.11+ | `jobs_arg` (scripts/par_tests.py:72) |

## New dependencies

None.

## Tasks

### 1. Failing tests

- [x] 1.1 Write failing tests for the workflow shape, matrix, concurrency and docs (covers: CI-SPEED-AC01, CI-SPEED-AC02, CI-SPEED-AC04, CI-SPEED-AC05; reuse: evaluate (plugin/cli/tests/test_ci_docs_fast.py:39), job_block (plugin/cli/tests/test_ci_tool_check.py:17))
- [x] 1.2 Write failing tests for `--shard` and the test step commands (covers: CI-SPEED-AC03; reuse: load (plugin/cli/tests/test_test_fast.py:58), work_list (scripts/par_tests.py:118))
- [x] 1.3 Rewrite the amended ACs' tests (covers: CI-SPEED-AC01, CI-SPEED-AC02, CI-SPEED-AC03; reuse: step_if (plugin/cli/tests/test_ci_hygiene.py:50))

### 2. Code

- [x] 2.1 `par_tests.py --shard K/N` (covers: CI-SPEED-AC03; reuse: whole (scripts/par_tests.py:64), report (scripts/par_tests.py:218))
- [x] 2.2 `ci.yml`, delete `ci_changes.py`, `CONTRIBUTING.md`, knowledge patterns (covers: CI-SPEED-AC01, CI-SPEED-AC02, CI-SPEED-AC03, CI-SPEED-AC04, CI-SPEED-AC05; reuse: the CI-DOCS-FAST skipped-step pattern (.github/workflows/ci.yml:100))

### 3. Records

- [x] 3.1 Amend CI-HYGIENE, CI-DEDUP, CI-QUEUE-MACOS, CI-DOCS-FAST, CI-WINDOWS-FAST, CI-FETCH-TAGS, CLI-HARDENING and CLI-WINDOWS ACs (covers: CI-SPEED-AC01, CI-SPEED-AC02, CI-SPEED-AC03; reuse: specone amend (plugin/cli/src/specone/amend.py))

### 4. Amended AC01 (GUARD-WINDOWS-AC03, v0.32)

- [x] 4.1 Change the AC01 trigger test: `on:` is `pull_request` to `main`, `merge_group` and `workflow_dispatch`; every step after checkout still runs on `workflow_dispatch` (covers: CI-SPEED-AC01; reuse: on_events (plugin/cli/tests/test_ci_fast.py:52))
- [x] 4.2 `ci.yml` already has the `workflow_dispatch` trigger (GUARD-WINDOWS-AC03); no workflow change here (covers: CI-SPEED-AC01; reuse: the trigger block (.github/workflows/ci.yml:3))
