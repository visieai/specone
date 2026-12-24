---
id: CLI-CORE
title: CLI core: version, launcher, JSON and exit codes
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/cli.py, plugin/cli/bin/specone, docs/cli-json.md, docs/schemas/]
tests: [plugin/cli/tests/test_cli_core.py]
depends_on: []
last_reviewed: 2026-12-24
---

# CLI core: version, launcher, JSON and exit codes

## Purpose

Every specone command shares the same basic behavior. It has a version flag. It runs from a checkout without being installed. It prints JSON in one fixed shape and uses the same exit codes. AI agents and future products (D0011) read this output, so its shape must never change by surprise. Finding the project root and skipping secret files are in CLI-PROJECT.

## Users and scenarios

- An AI agent runs `specone <command> --json` and reads the result.
- A developer runs specone from a git submodule without installing it.
- CI checks the exit code to decide if a step passed.

## Requirements

- When a user runs `specone --version`, the system shall print `specone <version>` and exit 0.
- When the launcher is run with Python 3.11 or newer, the system shall work without installation.
- When a command is run with `--json`, the system shall print exactly one JSON document on stdout, which names its schema.
- When a command cannot produce its result, the system shall print the `specone.error/1` payload.
- When a command finishes, the system shall exit 0 on success, 1 when a check fails, a guard refuses or an internal error happens, and 2 for usage errors.
- When `validate`, `status`, `context` or `next` runs on a large project, the system shall finish in under 300 ms (D0023).

## Acceptance criteria

### CLI-CORE-AC01: Version flag and launcher

- **Given** a checkout of specone that was never installed
- **When** the user runs `plugin/cli/bin/specone --version` with Python 3.11 or newer
- **Then** stdout is `specone <version>` and the exit code is 0; with an older Python it exits non-zero with a message naming the required version; `--version --json` prints one `specone.version/1` document with the version and the command names (INPUT-ROBUST-AC07)

### CLI-CORE-AC02: Errors and exit codes

- **Given** a command run with `--json`
- **When** it succeeds, a check fails, a guard refuses, or it fails because of an unknown command, invalid arguments or an unexpected internal error
- **Then** the exit code is 0 for success (warnings allowed), 1 for a failed check, a refusal or an internal error, and 2 for an unknown command or invalid arguments; an unknown command's message ends with `see specone --help`; when no result can be produced, stdout is only `{"schema": "specone.error/1", "ok": false, "error": <message>}`; `specone --json` with no command exits 0 with the `specone.version/1` document (INPUT-ROBUST-AC07)

### CLI-CORE-AC03: Every JSON output names its schema

- **Given** any command run with `--json`
- **When** it completes with exit code 0 or 1, including when checks fail or a guard refuses
- **Then** the output has `"schema": "specone.<command>/<n>"`; `"ok"` is true exactly when the exit code is 0; failed checks and refusals are listed inside that payload; the output satisfies the matching schema file in `docs/schemas/`; and `docs/cli-json.md` lists the command with a link to that schema file

### CLI-CORE-AC04: Free text from stdin

- **Given** a free-text option given as `-`: `--note` (`specone state set`, `specone approve`, `specone handoff`, `specone amend`), `--question` (`specone state set`, `specone metrics add`), `--spec-finding` (`specone metrics add`), `--title` (`specone new`), `--reason` (`specone findings waive`, `specone knowledge record`, `specone audit waive`) or `--summary` (`specone knowledge record`)
- **When** the command runs with the text on stdin
- **Then** the value is read from stdin, with one trailing newline removed, and used exactly as if it had been given inline (so the STATE-SIZE-AC01 length limit and the STATE-SIZE-AC03 UTF-8 and control-character checks refuse it with exit 2, as inline); text with `$(...)`, backticks or quotes is stored unchanged; empty stdin is a usage error (exit 2); and two options given as `-` in one command is a usage error (exit 2)

### CLI-CORE-AC05: Help groups the commands

- **Given** the installed CLI
- **When** `specone --help` runs
- **Then** it exits 0 and lists the commands in three groups: "you use" with `init`, `status`, `validate` and `audit` in that order, then "you decide" with `approve`, then "used by the skills" with every other command (`next` included), sorted; each command is listed once

## Constraints and non-goals

- Standard library only (D0003); Python 3.11+.
- With `--json`, stdout holds only the JSON document; messages for people go to stderr.
- The global flags `--json` and `--root <path>` work the same before or after the subcommand name.
- Exit code 2 when no project is found is specified and tested in CLI-PROJECT-AC02, which is built after this spec.
- Speed (D0023): `validate`, `status`, `context` and `next` should finish in under 300 ms on a project with 200 specs. A non-blocking benchmark in the mass-test suite measures it (QA-MASS-AC05).
- This spec owns `docs/cli-json.md` and the `docs/schemas/` folder. A spec that adds a command adds its schema file and its line in `docs/cli-json.md`.
- Adding an error `code` field to the error payload is allowed later, as `specone.error/2`.
- Non-goal: shell completion and colored output.

## Glossary

- **Launcher**: a small script that starts the CLI with the right Python and paths, so nothing needs to be installed.
- **Exit code**: the number a command returns to the shell. 0 means success.
- **stdout / stderr**: the two output streams of a command. Tools read stdout; stderr is for people.
- **Guard**: a rule that refuses a state change, for example moving to `done` while ACs have no tests.
- **JSON Schema**: a file that describes the fields and types a JSON document must have.
- **Usage error**: the command was called wrongly (unknown command, bad arguments, or run outside a project).

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [0], [40], [45]). Root discovery and the secret denylist moved to CLI-PROJECT to stay within 7 ACs.
- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 5 ACs: version and launcher merged into AC01, error payload and exit codes merged into AC02; this spec now owns `docs/cli-json.md` and `docs/schemas/`).
- 2026-11-30: Final consistency pass (removed "no project found" from AC02, which CLI-PROJECT-AC02 tests; AC04 global flags became a Constraints line; AC05 benchmark moved to QA-MASS-AC05 as a non-blocking benchmark; 5 to 3 ACs).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md item 30): new AC04 free-text options read `-` from stdin, so skills pass user text with a quoted heredoc.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section B4)): new AC05 groups `specone --help`; AC04 also covers `--summary` and `--reason` of `specone knowledge record`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.3, recheck round 2): AC04 also reads `--po-finding` and `--title` from stdin, so agent text never goes on the command line.
- 2026-12-04: AC02 unknown-command errors end with the top-level help command (accepted follow-up item 6).
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-22: Amended by COMMAND-CONSISTENCY-AC04: AC05's `--help` has three groups, "you use", "you decide" (`approve`) and "used by the skills"; the epilog names the Codex form `$specone-spec` and the findings owner actions. AC text unchanged.
- 2026-12-23: STATE-SIZE (draft) adds a 10,000-character limit and UTF-8 and control-character checks to AC04 free text; the AC text here changes only through `specone amend` and the owner's approval once STATE-SIZE is approved.
- 2026-12-23: JSON-CONTRACT (draft) makes AC03 hold for `state set`, `state list` and `findings scope` (their schemas gain the keys the CLI already writes) and adds one test that checks each documented command's real `--json` output. AC text unchanged.
- 2026-12-23: To be amended by INPUT-ROBUST (owner 2026-12-23, every fix in v0.32): AC01 `--version --json` prints a `specone.version/1` document; AC02 `specone --json` with no command exits 0 with that document.
- 2026-12-23: CLI-CORE-AC04 amended by STATE-SIZE-AC01 and STATE-SIZE-AC03 (stdin text gets the same limit and UTF-8 and control-character checks as inline); `specone amend` cannot run on this spec (no state file), so the owner re-approves it with STATE-SIZE.
- 2026-12-23: CLI-CORE-AC01, CLI-CORE-AC02 amended by INPUT-ROBUST-AC07 (`--version --json` and `--json` alone print `specone.version/1`); `specone amend` cannot run on this spec (draft), so the owner re-approves it with INPUT-ROBUST.
- 2026-12-23: CLI-CORE-AC04 amended: FINISH-TOUCHES: the stdin option list names `amend --note` and `audit waive --reason`, which already read stdin (text matches the code).
- 2026-12-23: CLI-CORE-AC05 amended: FINISH-TOUCHES-AC03: three groups as the code has them since COMMAND-CONSISTENCY-AC04 ("you decide" with `approve`), and `next` moves from "you use" to "used by the skills" (people type `status`).
- 2026-12-23: CLI-CORE-AC04, CLI-CORE-AC05 amended: FINISH-TOUCHES (2026-12-23): ACs updated to today's behavior; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-core.md.
