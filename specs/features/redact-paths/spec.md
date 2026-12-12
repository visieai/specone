---
id: REDACT-PATHS
title: Recorded test output never holds local paths
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-WORKFLOW, SECRET-GUARD]
last_reviewed: 2026-12-12
---

# Recorded test output never holds local paths

## Purpose

`specone testrun` stores the end of the test output (`output_tail`) in the
spec's `state.json`, which is committed. Test output often holds absolute paths,
so the file leaked the user's home folder and project folder names: specone's
own repository had 40 such files, one naming a private project (fixed by hand
in PR #87). This change makes specone replace those paths before it stores the
output, for every user.

## Requirements

- When `specone testrun` stores output, the system shall replace the project's
  absolute path with `.` and the user's home folder with `~`.

## Acceptance criteria

### REDACT-PATHS-AC01: Project and home paths are replaced

- **Given** test output that names the project's absolute path and the user's
  home folder (also with Windows separators, and inside quoted strings)
- **When** `specone testrun` records the run
- **Then** the stored `output_tail` holds `.` for the project path and `~` for
  the home folder, and neither absolute path appears in `state.json`

### REDACT-PATHS-AC02: The run's meaning is unchanged

- **Given** a run with the paths replaced
- **When** specone checks it (matched, exit code, collection error, red or
  green)
- **Then** the result is the same as before the replacement, because the checks
  use the full output before it is shortened and stored

## Constraints and non-goals

- Only the stored text changes; the output shown on screen is unchanged.
- Other folders outside the project (for example a virtual environment
  elsewhere) are replaced only when they are under the home folder (`~/...`).
- No new dependency.

## History

- 2026-12-12: Created (privacy: committed test output held local paths).
