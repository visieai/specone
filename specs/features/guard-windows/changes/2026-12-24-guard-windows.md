# Change note: The secret guard reads Windows paths like POSIX ones (GUARD-WINDOWS)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/guard-windows/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; by lens: security 1; open 0, fixed 1, waived 0.

## What changed

On Windows the secret guard now reads paths as it does on Linux and macOS: a drive path (`C:\proj\pip.conf` or `c:/proj/pip.conf`) is an absolute path with its drive and is never split at the drive colon, and real paths, link targets and the shell's working folder are compared in `/` form. So a `!` allow entry works, `rm -rf .speco?e` and `rm -rf .*` at the project root are refused, a write through a link to a proof file is refused, and another project's config that keeps its secret entries may be edited. On Linux and macOS a real folder named like a drive (`C:`) is still a folder whose links are followed. The `ci` workflow can now be started by hand (`gh workflow run ci --ref <branch>`), which runs the macOS and Windows tests on a branch before the merge queue; CONTRIBUTING's batch notes say to do it once before queueing a release pull request. Five tests that failed only on Windows (encoding, `\r\n`, read-only git files, a held lock file, a backslash `endswith`) were fixed in the tests themselves. GUARD-WINDOWS-AC01, GUARD-WINDOWS-AC02 and GUARD-WINDOWS-AC03 are new.
- 2026-12-24: fix after the manual CI run: on Windows the guard also follows links and junctions before `..`, as bash does, and keeps the drive at a drive root and after a link to another drive (review F2-F5).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GUARD-WINDOWS-AC01 | new | plugin/cli/tests/test_guard_windows.py |
| GUARD-WINDOWS-AC02 | new | plugin/cli/tests/test_guard_windows.py |
| GUARD-WINDOWS-AC03 | new | plugin/cli/tests/test_ci_cache.py, plugin/cli/tests/test_ci_fast.py, plugin/cli/tests/test_ci_speed.py, plugin/cli/tests/test_guard_windows.py |

## Decisions made during the work

- Review F1 (security, major, fixed): the first version kept every drive path unresolved outside Windows, so a real `C:` folder holding a link to a secret file was no longer followed. Fixed: the drive form is kept only when no entry named like the drive exists; otherwise links are followed as before (test `test_GUARD_WINDOWS_AC01_real_folder_named_like_a_drive_follows_links`).
- The CI-CACHE-AC01 test that pinned `ci.yml`'s triggers accepts the manual trigger (History line in CI-CACHE; AC text unchanged). CI-SPEED-AC01 and CI-FAST-AC03 were amended through `specone amend` before approval.
- The five test-only Windows fixes need no AC (spec constraints). No waivers, no forced moves.

## Follow-ups

- Run `gh workflow run ci --ref <branch>` on the integration branch and confirm both Windows shards and macOS pass before queueing.
