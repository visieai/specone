fix(GUARD-WINDOWS): The secret guard reads Windows paths like POSIX ones

## What changed

On Windows the secret guard now reads paths as it does on Linux and macOS: a drive path (`C:\proj\pip.conf` or `c:/proj/pip.conf`) is an absolute path with its drive and is never split at the drive colon, and real paths, link targets and the shell's working folder are compared in `/` form. So a `!` allow entry works, `rm -rf .speco?e` and `rm -rf .*` at the project root are refused, a write through a link to a proof file is refused, and another project's config that keeps its secret entries may be edited. On Linux and macOS a real folder named like a drive (`C:`) is still a folder whose links are followed. The `ci` workflow can now be started by hand (`gh workflow run ci --ref <branch>`), which runs the macOS and Windows tests on a branch before the merge queue; CONTRIBUTING's batch notes say to do it once before queueing a release pull request. Five tests that failed only on Windows (encoding, `\r\n`, read-only git files, a held lock file, a backslash `endswith`) were fixed in the tests themselves.
- 2026-12-24: fix after the manual CI run: on Windows the guard also follows links and junctions before `..`, as bash does, and keeps the drive at a drive root and after a link to another drive (review F2-F5).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GUARD-WINDOWS-AC01 | Drive paths are absolute paths | plugin/cli/tests/test_guard_windows.py |
| GUARD-WINDOWS-AC02 | Backslash and slash paths match | plugin/cli/tests/test_guard_windows.py |
| GUARD-WINDOWS-AC03 | A manual CI run tests every OS | plugin/cli/tests/test_ci_cache.py, plugin/cli/tests/test_ci_fast.py, plugin/cli/tests/test_ci_speed.py, plugin/cli/tests/test_guard_windows.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=GUARD-WINDOWS` (in `plugin/cli`) | 2 | 2026-12-24T12:09:59Z |
| green | `make -C ../.. test-spec SPEC=GUARD-WINDOWS` (in `plugin/cli`) | 0 | 2026-12-24T12:13:26Z |
| red (review F1) | `make -C ../.. test-spec SPEC=GUARD-WINDOWS` (in `plugin/cli`) | 2 | 2026-12-24T12:15:46Z |
| green (review F1) | `make -C ../.. test-spec SPEC=GUARD-WINDOWS` (in `plugin/cli`) | 0 | 2026-12-24T12:18:00Z |

## Review

Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; by lens: security 1; open 0, fixed 1, waived 0.

F1 (security, major, fixed): a real folder named like a drive (`C:`) on Linux or macOS stopped following links; fixed before verify.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-guard-windows.md](changes/2026-12-24-guard-windows.md)
