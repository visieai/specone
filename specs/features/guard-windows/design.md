# Design: The secret guard reads Windows paths like POSIX ones (GUARD-WINDOWS)

## Host plan

None.

## Approach

- One drive-aware helper in `guard.py`: `DRIVE` matches a letter, a colon and `\` or `/`; `_absolute(path)` is true for a `/` path or a drive path; `_join(base, path)` returns a drive path in `/` form and otherwise `posixpath.join` (so a path without a drive decides as today). `_full` uses `_absolute` and returns a drive path in `/` form (AC01).
- `secret_name` splits a word at `:` with `_colon_pieces`, which never splits at a drive colon (a letter at the start of the word or after `=`, `@`, `<` or `:`, followed by `\` or `/`), so `C:\proj\pip.conf` stays one absolute path with its drive. `C:foo`, a lone `C:` and `\\?\C:\x` still split as today (AC01).
- `_other_config` and `_proof_file` test `_absolute` instead of `posixpath.isabs`, so another project's config at `C:\...` is read and a link at `C:\...` is followed (AC01, AC02).
- `_realpath` returns its result in `/` form on Windows; a drive path on another OS is not resolved against the current folder but kept as an absolute path in `/` form (AC01, AC02).
- `_bash_writes` turns the hook's working folder into `/` form once, so link targets, `cd` folders and written paths are compared in one form; `_link_made`, `_proof_name`, `cd` and the written path use `_join` (AC02).
- `ci.yml` gets `workflow_dispatch:` under `on:`; the step conditions (`github.event_name != 'pull_request'`) already run every step on any other event, and `review-smoke` keeps its `pull_request` condition. CONTRIBUTING's batch notes get one line: run `gh workflow run ci --ref <branch>` once before queueing a release pull request (AC03).
- The CI-CACHE-AC01 test that pinned `ci.yml`'s triggers accepts the new manual trigger (that AC's "ci.yml is unchanged" was about the warm workflow's change); a History line in that spec says so. CI-SPEED-AC01 and CI-FAST-AC03 tests are updated in their own builds.
- The five test-only Windows fixes (no AC) are committed separately with this spec.

Rejected: normalizing every path in `secrets.py` (not in scope; `secrets._split` already handles drive paths in `/` form); converting to `PureWindowsPath` (changes decisions for POSIX names with `\`).

Risk: a POSIX file name that starts with a letter and `:/` now reads as a drive path; the AC defines that form as a drive path on every OS.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/guard.py | drive helper, colon split, `/` form for real paths and the bash folder | GUARD-WINDOWS-AC01, GUARD-WINDOWS-AC02 |
| .github/workflows/ci.yml | `workflow_dispatch` trigger, comment | GUARD-WINDOWS-AC03 |
| CONTRIBUTING.md | batch note: manual run before queueing a release PR | GUARD-WINDOWS-AC03 |
| plugin/cli/tests/test_guard_windows.py | New: AC tests | GUARD-WINDOWS-AC01, GUARD-WINDOWS-AC02, GUARD-WINDOWS-AC03 |
| plugin/cli/tests/test_ci_cache.py | trigger list accepts `workflow_dispatch` | GUARD-WINDOWS-AC03 |
| specs/features/ci-cache/spec.md | History line | GUARD-WINDOWS-AC03 |
| plugin/cli/tests/test_init_conflict_help.py | test-only Windows fix | none (no AC) |
| plugin/cli/tests/test_clean_run.py | test-only Windows fixes | none (no AC) |
| plugin/cli/tests/test_map_fill_branch.py | test-only Windows fix | none (no AC) |
| plugin/cli/tests/test_ci_speed.py | test-only Windows fix | none (no AC) |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `os.path.realpath` returns backslashes on Windows | Python 3.11+ | Windows CI log of 2026-12-24 (`C:\\Users\\...`) |
| `posixpath.isabs("C:/x")` is False | Python 3.11+ | posixpath source: only a leading `/` |
| GitHub Actions `workflow_dispatch` trigger, `github.event_name == 'workflow_dispatch'` | hosted runners | GitHub docs "Events that trigger workflows" |

## New dependencies

None.

## Tasks

### 1. Failing tests

- [x] 1.1 Write failing tests for drive paths and backslash matching on every OS (covers: GUARD-WINDOWS-AC01, GUARD-WINDOWS-AC02; reuse: secret_name (plugin/cli/src/specone/guard.py:203), setting_write (plugin/cli/src/specone/guard.py:1823), proof_file_write (plugin/cli/src/specone/guard.py:1964))
- [x] 1.2 Write failing tests for the manual trigger and the batch note (covers: GUARD-WINDOWS-AC03; reuse: on_events (plugin/cli/tests/test_ci_fast.py:52), steps (plugin/cli/tests/test_ci_tool_check.py:37), step_if (plugin/cli/tests/test_ci_hygiene.py:45))

### 2. Code

- [x] 2.1 Drive helper, colon pieces, `_realpath` and bash folder in `/` form (covers: GUARD-WINDOWS-AC01, GUARD-WINDOWS-AC02; reuse: _full (plugin/cli/src/specone/guard.py:103), _bash_writes (plugin/cli/src/specone/guard.py:1718))
- [x] 2.2 `ci.yml` trigger, CONTRIBUTING note, CI-CACHE test and History (covers: GUARD-WINDOWS-AC03; reuse: the event step condition (.github/workflows/ci.yml:98))
- [x] 2.3 Five test-only Windows fixes (covers: GUARD-WINDOWS-AC02; new pattern: test-only fixes with no AC, named in the spec's constraints)

### Fix (2026-12-24)

- [x] 5.1 Test: a write to `dl/../login/state.json` is refused with Windows path resolution simulated (covers: GUARD-WINDOWS-AC02; reuse: `test_GUARD_WINDOWS_AC02_write_through_a_link_from_a_drive_folder_is_refused` (plugin/cli/tests/test_guard_windows.py:102))
- [x] 5.2 Code: on Windows `_proof_file` also resolves links before `..`, as bash does (covers: GUARD-WINDOWS-AC02; reuse: `_realpath` (plugin/cli/src/specone/guard.py:127))
- [x] 5.3 Test: a junction before `..` is refused; `..` at a drive root keeps the drive (covers: GUARD-WINDOWS-AC01, GUARD-WINDOWS-AC02; review F2, F3; reuse: `test_GUARD_WINDOWS_AC02_link_before_dotdot_as_bash_does` (plugin/cli/tests/test_guard_windows.py))
- [x] 5.4 Code: `_links_first` follows junctions and keeps the drive at its root (covers: GUARD-WINDOWS-AC01, GUARD-WINDOWS-AC02; reuse: `_links_first` (plugin/cli/src/specone/guard.py))
- [x] 5.5 Test: `..` after a link to another drive stays on that drive (covers: GUARD-WINDOWS-AC01; review F4; reuse: `test_GUARD_WINDOWS_AC01_dotdot_at_a_drive_root_keeps_the_drive` (plugin/cli/tests/test_guard_windows.py))
- [x] 5.6 Code: `_links_first` takes the root from the current drive (covers: GUARD-WINDOWS-AC01; reuse: `_links_first` (plugin/cli/src/specone/guard.py))
- [x] 5.7 Test: a rooted link target with no drive keeps the link's drive (covers: GUARD-WINDOWS-AC01; review F5; reuse: `test_GUARD_WINDOWS_AC01_dotdot_after_a_link_to_another_drive_stays_there` (plugin/cli/tests/test_guard_windows.py))
- [x] 5.8 Code: a rooted target takes the drive of the current path (covers: GUARD-WINDOWS-AC01; reuse: `_links_first` (plugin/cli/src/specone/guard.py))
