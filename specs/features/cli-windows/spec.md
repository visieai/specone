---
id: CLI-WINDOWS
title: specone runs and is tested on Windows and macOS
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/secrets.py, .github/workflows/ci.yml, .gitattributes, docs/install.md, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/map.py, plugin/cli/src/specone/templates/launcher.tmpl]
tests: [plugin/cli/tests/, review/tests/]
depends_on: [INSTALL-ANY-TOOL, CLI-CORE]
last_reviewed: 2026-12-24
---

# specone runs and is tested on Windows and macOS

## Purpose

specone says it works on Windows and macOS, but CI only tests Linux. The
first macOS and Windows CI run (PR #37) showed that most specone commands
fail on Windows: the CLI reads the output of `git` in a way Windows does not
support, so every command that asks git for the file list stops with an
internal error. This spec makes the CLI work on Windows and adds macOS and
Windows to CI, so a change that breaks either one fails its pull request.
It ends the Windows waiver (D0041).

## Users and scenarios

- A developer on Windows runs `specone init`, `specone validate` and the
  build steps in a git project; each command works as on Linux.
- A maintainer opens a pull request; CI runs both test suites on macOS and
  Windows as well as Linux, and a failure on any of them fails the check.

## Requirements

- When the CLI runs `git` on Windows, the system shall read its output and
  return the same result as on Linux.
- When a pull request to `main` is opened, CI shall run the CLI tests and
  the review Action tests on macOS and Windows.

## Acceptance criteria

### CLI-WINDOWS-AC01: Commands that use git work on Windows

- **Given** a git project on Windows that includes a file whose name has
  spaces and non-ASCII letters
- **When** a user runs `specone init`, `specone stack detect --write
  --confirmed`, `specone validate` or `specone state set`
- **Then** each exits with the same code and prints the same schema, `ok`
  value, keys and values as the same test on Linux (path values may use the
  OS path separator); no run prints `internal error`; that file is listed
  with its exact name; and the git process has ended when the command
  returns, so the project folder can be deleted right after

### CLI-WINDOWS-AC02: Same bytes on every checkout

- **Given** a clone of the specone repository on Windows with git's default
  line-ending settings
- **When** `make dist` or a test compares the portable skills, templates or
  other text files byte for byte
- **Then** the files match, because the repository stores and checks out its
  text files with LF line endings (`* text=auto eol=lf`), except `*.cmd`
  files, which keep CRLF (cmd.exe needs it); binary files are not converted

### CLI-WINDOWS-AC03: macOS and Windows in CI

- **Given** a pull request to `main` in the merge queue (`merge_group`)
- **When** CI runs
- **Then** a job on `macos-latest` and 2 jobs on `windows-latest` (2
  shards, CI-SPEED-AC03), each with Python 3.11 (the oldest supported
  version) and the dev tools from `requirements-dev.txt` installed with
  `--require-hashes`, run the CLI tests and the review Action tests with
  `python -m unittest` workers (no `make` needed), and the workflow run
  fails when any job fails
- **And** on a `pull_request` run these checks report from `ubuntu-latest`
  with their steps skipped (CI-SPEED-AC01)

### CLI-WINDOWS-AC04: git missing, slow or loud

- **Given** a git project on Windows, macOS or Linux
- **When** git is not on `PATH`, runs longer than the git timeout, or
  prints more than 64 KiB on stdout and stderr
- **Then** the command behaves the same on every OS: with git missing it
  falls back to the folder walk; on a timeout the git process is killed and
  has ended before the command returns; large output is read in full; no
  command hangs

## Constraints and non-goals

- A test that checks something only POSIX has (a shell script launcher,
  file modes such as `0o755`, symlinks, `/bin/sh` scripts) is skipped on
  Windows with `unittest.skipIf(sys.platform == "win32", "POSIX only
  (CLI-WINDOWS-AC03)")`, so every skip can be found by searching for the AC
  ID. Every other test runs on every OS. Tests that start the CLI start it
  as `python <path>/bin/specone`, never the script itself.
- No new dependency. The fix for AC01 uses the standard library only.
- The git runner still opens no file (no `open`, not even `os.devnull`) on
  every OS, as today: the secret-skipping walker relies on it.
- The new jobs run the tests only: lint and type checks do not depend on
  the OS and stay on the Linux job. Python 3.15 stays on the Linux job.
- The coverage floor (D0025) stays on the Linux job only; the macOS and
  Windows jobs run the tests without coverage.
- Making the new jobs required for merging is a GitHub branch setting for
  the owner, outside this spec.
- Non-goal: the review Action as a GitHub Action on Windows runners
  (`review-smoke` stays Linux and macOS); its tests still run on Windows.
- Non-goal: a Windows `.cmd` launcher change; `.specone/bin/specone.cmd`
  stays as it is (D0041, D0042).

## Glossary

- **CI**: the automatic checks GitHub runs on every pull request and push
  to `main`.
- **Windows waiver**: D0041, which let v0.x skip Windows CI.
- **POSIX**: Linux and macOS, systems with shell scripts, file modes and
  symlinks that Windows handles differently.
- **LF line endings**: lines end with one newline byte; Windows tools often
  write CRLF (two bytes).

## Open questions

## History

- 2026-12-07: Created (owner: "fix Windows", after the first macOS and
  Windows CI run on PR #37).
- 2026-12-07: Spec review findings applied: AC01 made testable (non-ASCII
  names), new AC04 (git missing, slow or loud), AC02 keeps CRLF for `*.cmd`,
  AC03 names Python 3.11 and `unittest`; the opens-no-file rule kept.
- 2026-12-12: Changed by CI-HYGIENE (owner-approved): AC03 runs on a pull request that changes more than docs (CI-HYGIENE-AC01); for a docs-only pull request the macOS and Windows jobs still run and report but skip their test steps.
- 2026-12-18: Changed by CI-FAST (owner-approved with CI-FAST): the macOS and Windows jobs run both suites with `python scripts/par_tests.py plugin/cli review` instead of `python -m unittest` (CI-FAST-AC01), and CI no longer runs on a push to `main` (CI-FAST-AC03); AC text kept.
- 2026-12-23: Amended by CI-SPEED-AC01/AC02: CLI-WINDOWS-AC03: the macOS and Windows tests run in the merge queue; a pull request reports their checks with the steps skipped. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CLI-WINDOWS-AC03 amended by CI-SPEED-AC01/AC02: the macOS and Windows tests run in the merge queue; a pull request reports their checks with the steps skipped.
- 2026-12-23: CLI-WINDOWS-AC03 amended: CI-SPEED-AC01/AC02: the macOS and Windows tests run in the merge queue; a pull request reports their checks with the steps skipped
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-windows.md.
