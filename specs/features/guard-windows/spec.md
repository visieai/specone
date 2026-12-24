---
id: GUARD-WINDOWS
title: The secret guard reads Windows paths like POSIX ones
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/guard.py, .github/workflows/ci.yml, CONTRIBUTING.md]
test: make -C ../.. test-spec SPEC=GUARD-WINDOWS
tests: [plugin/cli/tests/]
depends_on: [SECRET-LIST, SECRET-GUARD, HUMAN-ONLY, CLI-WINDOWS, CI-SPEED]
last_reviewed: 2026-12-24
---

# The secret guard reads Windows paths like POSIX ones

## Purpose

The first real Windows run of the v0.32 code (the merge queue of PR #151, 2026-12-24) showed that the guard hook (`plugin/cli/src/specone/guard.py`) reads some Windows paths wrongly. It splits `C:\...` at the drive colon, treats `C:/...` as a relative path, and compares backslash paths with `/` paths. So on Windows a `!` allow entry never works, a glob that deletes `.specone` is not refused, a link to a proof file is not followed, and an edit of another project's config is refused. Linux and macOS are not affected. Pull requests never run the Windows tests (CI-SPEED), so nobody saw it before the queue.

Expected outcome: the guard decides the same way on Windows as on Linux and macOS for the same project, and a maintainer can run the Windows and macOS tests on a branch before queueing. Measure: the existing guard tests (SECRET-LIST-AC06, SECRET-GUARD-AC01, SECRET-GUARD-AC03, HUMAN-ONLY-AC06) and this spec's tests pass on the `windows-latest` runner; a manual run of `ci` on a branch runs every Windows and macOS step.

## Users and scenarios

- A Windows user allows one file with `!pip.conf` in `[secrets] files`. The agent may read it, as on Linux.
- An agent on Windows runs `rm -rf .speco?e` or `rm -rf .*`. The guard refuses it, as on Linux.
- An agent on Windows writes through a link to `state.json`. The guard refuses it (HUMAN-ONLY-AC06).
- A Windows user edits another project's `.specone/config.toml` that keeps its secret entries. The guard allows it.
- The maintainer runs the `ci` workflow by hand on a branch and sees the Windows and macOS results before adding the pull request to the queue.

## Requirements

- When the guard reads a path with a drive letter (`C:\...` or `C:/...`), the system shall treat it as an absolute path and keep the drive.
- When the guard compares paths, the system shall compare them with `/` separators, so backslash and slash forms of one path are equal.
- When the maintainer starts the `ci` workflow by hand, the system shall run every step of `check`, `os-tests` and `mass` on each job's own runner OS, as in the merge queue.

## Acceptance criteria

### GUARD-WINDOWS-AC01: Drive paths are absolute paths

- **Given** the guard on any OS and a drive path (a letter in any case, a colon, then `\` or `/`, such as `C:\a\b`, `c:/a/b`) in a tool call, a shell command or a project root
- **When** the guard reads it (a named secret file, a `!` allow entry, another project's config, the project root)
- **Then** the path counts as absolute, with its drive, and is never split at the drive colon; drive letters match in any case
- **And** the decision equals the decision for the same path in POSIX form: `!pip.conf` allows `C:\proj\pip.conf` in project `C:\proj`, and another project's config that keeps its secret entries may be edited
- **And** a path on another drive than the project is outside the project; `C:foo`, a lone `C:` and `\\?\` paths keep today's behavior
- **And** these path-reading cases are tested on every OS

### GUARD-WINDOWS-AC02: Backslash and slash paths match

- **Given** a path the guard resolves (a real path, a link target, the shell's working folder) that comes back with backslashes on Windows
- **When** the guard matches it against its rules (dot-globs such as `.speco?e` and `.*`, link targets, written paths)
- **Then** it matches the path in `/` form, so `rm -rf .speco?e` and `rm -rf .*` at the project root are refused, and a write through a link to a proof file (`ln -s` then a write, or a Write tool call on the link) is refused (HUMAN-ONLY-AC06)
- **And** the matching cases with backslash input are tested on every OS; the cases that need a real link or real path are tested on the `windows-latest` runner

### GUARD-WINDOWS-AC03: A manual CI run tests every OS

- **Given** the `ci` workflow
- **When** a maintainer starts it by hand (`workflow_dispatch`) on any branch
- **Then** every step of `check`, `os-tests` and `mass` runs on its own runner OS, as in the merge queue: the macOS and Windows tests, the matrix, the tool check and the benchmark; `review-smoke` is unchanged
- **And** pull request runs are unchanged (CI-SPEED-AC01): they still skip those steps
- **And** CONTRIBUTING's batch notes say to run it once on the integration branch before queueing a release pull request

## Constraints and non-goals

- No change to which paths are secret, to the rules, or to any decision for a path without a drive letter.
- Amends CI-SPEED-AC01 and CI-FAST-AC03 (the triggers add `workflow_dispatch`) through `specone amend` (D0034).
- The guard stays standard library only.
- Windows UNC paths (`\\server\share`) are out of scope; they keep today's behavior.
- The five test-only Windows fixes found the same day (encoding, `\r\n`, read-only git files, a held lock file, a backslash `endswith`) need no AC; they are committed with this spec.

## Glossary

- **Drive path**: a Windows path that starts with a letter and a colon, such as `C:\proj` or `C:/proj`.
- **Manual run**: a run of the `ci` workflow started with the "Run workflow" button or `gh workflow run ci --ref <branch>`.

## Open questions

- [x] Decided (recommended): a manual run, not running Windows on every pull request, so pull requests stay fast (CI-SPEED).

## History

- 2026-12-24: Created after the v0.32 merge-queue run failed on Windows (owner: all fixes in v0.32).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-guard-windows.md.
- 2026-12-24: Reopened (fix): the manual CI run showed a write to `dl/../login/state.json` (`dl` a link to a spec folder) allowed on Windows; the guard also resolves links before `..`, as bash does (AC02 unchanged).
- 2026-12-24: Done again after the fix (full lane); change note changes/2026-12-24-guard-windows.md.
