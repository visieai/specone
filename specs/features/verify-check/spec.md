---
id: VERIFY-CHECK
title: One project check command for verify and done
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/context.py, plugin/cli/src/specone/workflow.py, plugin/skills/verify/, plugin/cli/src/specone/templates/skills/specone-verify/, docs/cli-json.md, docs/schemas/context-1.schema.json, .specone/config.toml]
tests: [plugin/cli/tests/]
depends_on: [SKILL-VERIFY, CLI-WORKFLOW, CLI-CONTEXT]
last_reviewed: 2026-12-06
---

# One project check command for verify and done

## Purpose

Most projects already have one command that CI runs before a merge, such as
`make check` or `npm run ci`. Today verify runs the app's separate test, lint
and typecheck commands instead, and it skips any that are not configured. A
change can then pass verify and still fail CI. This spec lets an app name its
CI command as `check`. When it is set, verify and the done step use it, so
local verify runs the same checks CI runs. This is item 5 of the lean build
flow (D0050).

## Users and scenarios

- A team sets `check = "make check"` for its app; verify runs that command
  and the spec can reach done only after it passes at the current commit.
- A team that sets no `check` sees no change: verify runs test, lint and
  typecheck as before.

## Requirements

- When an app sets `check`, the system shall run it as the verify check in
  place of the separate test, lint and typecheck runs.
- When an app sets `check`, the done step shall require a passing verify run
  of `check` at the current commit in place of the separate runs.
- When an app sets no `check`, the system shall behave as before.

## Acceptance criteria

### VERIFY-CHECK-AC01: The app's check command is visible to the steps

- **Given** a spec's app (the one `specone context` resolves) with
  `check = "<command>"` in `.specone/config.toml`, and another app whose
  `check` is missing, blank or not a string
- **When** `specone context <id> --json` runs for a spec of each app
- **Then** the `app` object has `check` with the command for the first app
  and `check: null` for the second; a null `check` counts as not set, and
  the other `app` fields are unchanged

### VERIFY-CHECK-AC02: Verify runs the check command

- **Given** a spec in `verifying` whose app sets `check`
- **When** verify runs
- **Then** the verify skill runs `specone testrun <id> --phase verify --cmd
  "<check>"` once and `specone validate <id> --require-tests`
- **And** it runs the spec's front matter `test` once more with `--phase
  verify` when the spec sets one, and no other test, lint or typecheck
  command; unset lint and typecheck are not reported as `skipped`
- **And** verify passes only when every run passes; a failing run goes
  through the failure loop of SKILL-VERIFY-AC03, named `check` or `test`

### VERIFY-CHECK-AC03: Done needs the check at the current commit

- **Given** a spec in `verifying` whose app sets `check`
- **When** it is moved to `done`
- **Then** the move is refused with the forceable `done_verify_missing`,
  naming `check`, unless a `verify` run of `check` passed at the current
  HEAD commit since the spec last entered `verifying`
- **And** the last `verify` run of `check` passed, and so did the last
  `verify` run of the spec's front matter `test` when it sets one
- **And** no app test, lint or typecheck verify run is needed, and other
  verify runs recorded since entering `verifying` are ignored; the at-HEAD
  rule and the other done conditions of CLI-WORKFLOW-AC03 stay as they are

## Constraints and non-goals

- `check` must include the project's tests; the docs say so. The CLI does
  not inspect what the command runs.
- The red and green runs keep using the test command (the spec's front
  matter `test` or the app's `test`), or the app's `test` narrowed to the
  spec's own test files (`scope: "spec"`, RUN-SCOPE-AC02); `check` never
  counts as a red or green run.
- An app without `check` keeps SKILL-VERIFY-AC01 and CLI-WORKFLOW-AC03
  exactly as they are.
- A fix after review or a failed verify returns through verify, so the
  check also runs on the final code after the last fix (D0050 headline).
- A shared command makes local verify and CI consistent, not identical: CI
  can still differ by platform, environment, secrets and services, and
  stays the final gate.
- A `check` run uses the default testrun timeout of 900 seconds
  (CLI-WORKFLOW-AC04); a run that times out fails verify as `timed_out`.
  A per-app timeout key is a non-goal until a project needs one.
- AC02 is proven by contract tests on the placed verify skill text in
  `plugin/cli/tests/` (as for the other skills); a live eval is optional
  (lean testing).
- `specone stack detect` does not detect or write `check`; it is set by
  hand. Detection is a non-goal for now.
- specone's own `.specone/config.toml` runs the root `make check` for the
  `cli` and `action` apps (owner, 2026-12-06). `specone testrun` runs a
  command from the app folder, so the values are `make -C ../.. check`
  (`plugin/cli`) and `make -C .. check` (`review`).
- Rejected option: `check` replaces only lint and typecheck (runs the tests
  twice when `check` includes them).
- Rejected option: no new key, only lint and typecheck in specone's config
  (users get no single-command option).

## Glossary

- **Check command:** the one command an app's CI runs before a merge, set
  as `check` in the app's `[[apps]]` entry.
- **At HEAD:** recorded at the current commit, by the rule of
  CLI-WORKFLOW-AC03.

## Open questions

## History

- 2026-12-06: Created for D0050 item 5. Owner chose: `check` replaces the
  separate verify runs and the done requirement; specone's `cli` and
  `action` apps set `check = "make check"`.
- 2026-12-06: Spec review applied: refusal reuses `done_verify_missing`;
  blank check counts as unset; the spec's own `test` still runs; other
  verify runs are ignored; timeout and test location stated; AC03 split.
- 2026-12-06: Owner confirmed: the spec's own `test` also runs in verify; `check` keeps the 900 s timeout. ACs approved with the SKILL-VERIFY-AC01 and CLI-WORKFLOW-AC03 pointers.
- 2026-12-06: Done (full lane); change note changes/2026-12-06-verify-check.md.
- 2026-12-12: Changed by RUN-HASH (owner-approved): AC03 matches `check` and `test` runs by `command_sha256`, and by masked text only for runs recorded before it.
- 2026-12-22: Amended by VERIFY-ONCE: AC02 the verify skill passes `--skip-proven` with `check` (owner approval of VERIFY-ONCE, D0034). AC text unchanged.
- 2026-12-23: AC02 and AC03 amended by DONE-LEAN (owner-approved with that spec). AC text unchanged.
- 2026-12-23: Constraints line amended by RUN-SCOPE: red and green may also be the app's `test` narrowed to the spec's own test files (`scope: "spec"`). The owner re-approves with RUN-SCOPE (D0034).
