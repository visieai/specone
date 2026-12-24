---
id: RUN-SCOPE
title: Red and green run only the spec's own tests
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/trace.py, plugin/cli/src/specone/project.py, docs/guide.md, docs/contract.md, .specone/config.toml, scripts/test_spec.py, docs/cli-json.md, docs/schemas/testrun-1.schema.json, docs/schemas/context-1.schema.json, docs/schemas/handoff-1.schema.json, docs/schemas/state-1.schema.json, docs/schemas/state-list-1.schema.json, docs/schemas/move-1.schema.json, plugin/skills/implement/SKILL.md, plugin/skills/implement/when-stuck.md, plugin/skills/fix/SKILL.md]
test: make -C ../.. test-spec SPEC=RUN-SCOPE
tests: [plugin/cli/tests/]
depends_on: [CLI-WORKFLOW, RUN-HASH, VERIFY-CHECK, VERIFY-ONCE, FLOW-TRIM, TEST-FAST]
last_reviewed: 2026-12-24
---

# Red and green run only the spec's own tests

## Purpose

Every spec records a failing red run and a passing green run before review. Today both must use the app's whole test command (CLI-WORKFLOW-AC05), so each spec runs the full suite at least twice. In specone's own repo that is about 2 minutes per run (median of 331 red and 474 green runs), and parallel builds overloaded the machine. Red and green only need to prove the spec's own tests fail and then pass. The full suite already runs in verify, where one passing run proves every spec at that commit (VERIFY-ONCE) and still blocks done. This change makes red and green run only the test files that cite the spec's ACs, as TDD and other spec tools do. Expected outcome: full-suite runs per spec in red and green drop from 2 or more to 0; red and green take seconds, not minutes.

## Users and scenarios

- An agent builds a spec: `specone testrun <ID> --phase red` runs only the spec's test files; the green run does the same; verify runs the full `check` once for the batch.
- A spec whose app runner specone cannot narrow (for example `make test`) keeps today's full run, unless the spec's front matter sets its own `test`.
- A spec built before this change keeps its recorded red and green runs valid.

## Requirements

- When `testrun` records a red or green run with no `--cmd` and no front matter `test`, and the app's `test` is a known runner, the system shall run that runner on the spec's test files only and mark the run `scope: "spec"`.
- When a spec leaves `implementing`, the system shall accept red and green runs marked `scope: "spec"` as well as runs of a configured test command.
- When an app sets `test_spec` and `testrun` records a red or green run with no `--cmd` and no front matter `test`, the system shall run `test_spec` with `{id}` replaced by the spec ID and mark the run `scope: "spec"`.
- When `testrun` records a verify run, the system shall never narrow the command.

## Acceptance criteria

### RUN-SCOPE-AC01: Red and green run the spec's own tests

- **Given** a spec with no front matter `test`, whose app's `test` is a known runner (see Glossary), and test files inside the app folder that name one of the spec's AC IDs (found as `specone trace` finds them)
- **When** `specone testrun <ID> --phase red` or `--phase green` runs without `--cmd`
- **Then** it runs the app's `test` with those files' paths (relative to the app folder, sorted, each quoted for the shell) as the runner's arguments, and records the run with `scope: "spec"`
- **And** the text line and the `run` in the JSON name the narrowed command, as for any run
- **And** a `--cmd` whose `command_sha256` equals the narrowed command's also records `scope: "spec"`; any other `--cmd` records no `scope`
- **And** it runs the app's whole `test`, with no `scope`, as today, when: the front matter sets `test` (that command runs, as today); the runner is not a known runner; no test file names an AC ID of the spec; or the narrowed command is longer than 8,000 characters
- **And** `scope` is an optional string in every schema that carries a run record (`specone.testrun/1`, `specone.context/1`, `specone.handoff/1`, `specone.state/1`, `specone.state-list/1`, `specone.move/1`), and `docs/cli-json.md` lists it

### RUN-SCOPE-AC02: The red-green guard accepts spec-scoped runs

- **Given** a spec in `implementing`
- **When** it moves to `reviewing` or `verifying`
- **Then** a matched red run counts when it used a configured test command (the front matter `test` or the app's `test`, by `command_sha256` as RUN-HASH-AC02) or has `scope: "spec"`
- **And** a later passing green run counts when it used the red run's command (as CLI-WORKFLOW-AC05), a configured test command, or has `scope: "spec"`, also when its narrowed file list differs from the red run's (tests added between them)
- **And** a run with `scope: "spec"` but `phase` `verify` never counts as red or green; runs recorded before this change, with no `scope`, count exactly as today (CLI-WORKFLOW-AC05)
- **And** a red run that ran no test never counts: when no test file names the spec, `make test-spec` (`scripts/test_spec.py`) prints a line containing `No tests found` (an existing no-tests signature, FIX-BATCH-FOUR-AC04) and exits 2, so the run has `collection_error` true

### RUN-SCOPE-AC03: Verify and done keep the full command

- **Given** any spec
- **When** `specone testrun <ID> --phase verify` runs, or the spec moves to `done`
- **Then** verify runs `--cmd`, else the front matter `test`, else the app's whole `test`, never narrowed and never with `scope`
- **And** the done guard is unchanged (CLI-WORKFLOW-AC03, VERIFY-CHECK-AC03, VERIFY-ONCE-AC03): a `scope: "spec"` run never counts as a verify run, as a `--skip-proven` proof (FLOW-TRIM-AC04) or as a VERIFY-ONCE source run of the app's whole `test`

### RUN-SCOPE-AC04: The skills stop asking for the full suite in red and green

- **Given** the placed implement skill (`plugin/skills/implement/SKILL.md` and `when-stuck.md`) and fix skill (`plugin/skills/fix/SKILL.md`)
- **When** they describe the red and green runs
- **Then** they say the run covers the spec's own tests (`specone testrun <ID> --phase red|green --json`, no `--cmd`), and that the full suite runs once, in verify
- **And** no step tells an agent to run the full suite, `check` or `make test` before verify

### RUN-SCOPE-AC05: An app may set a spec-scoped test command

- **Given** an app in `.specone/config.toml` whose `test_spec` is a command containing `{id}` (for example `make -C ../.. test-spec SPEC={id}`), and the resolved command: `test_spec` with every `{id}` replaced by the spec ID
- **When** `specone testrun <ID> --phase red` or `--phase green` runs without `--cmd` for a spec with no front matter `test`
- **Then** it runs the resolved command, in place of AC01's narrowed command, and records the run with `scope: "spec"`
- **And** a red or green `--cmd` whose `command_sha256` equals the resolved command's also records `scope: "spec"`, also when the front matter sets `test` (which still runs by default)
- **And** the red-green guard (AC02) counts a red or green run whose `command_sha256` equals the resolved command's as a `scope: "spec"` run, also when it was recorded before this change with no `scope`
- **And** verify never runs `test_spec` (AC03); a `test_spec` that is not a string containing `{id}` is a config error that names `test_spec`

## Constraints and non-goals

- Amends CLI-WORKFLOW-AC04 (the command order gains the narrowed command; the run record gains `scope`), CLI-WORKFLOW-AC05 (red and green may be `scope: "spec"`), RUN-HASH-AC02 (a green run counts by a configured hash or by `scope`) and VERIFY-CHECK (Constraints line "red and green keep using the test command"). Each gets a History line; amend runs later (D0034). SKILL-IMPLEMENT and SKILL-FIX ACs do not name the command and stay as they are.
- Known runners, after optional leading `NAME=value` words: `pytest`, `python -m pytest` and `python3 -m pytest`, with only `-` options after them; `python -m unittest` and `python3 -m unittest` with nothing after them (unittest accepts file paths); `go test ./...` (the `./...` is replaced by the package folders of the files, `./<dir>`); `npx jest`, `npx vitest run`, `jest` and `vitest run`. A `npm test` or other script runner is not narrowed. Reason: its script is unknown; narrowing could run nothing or everything.
- A test file shared by many specs runs whole. Reason: running a few other tests is safe and cheap; splitting files is not specone's job.
- A spec with an empty `tests:` list still narrows: the files are found by AC citation, not by the `tests:` globs (the globs only widen where `trace` looks).
- A spec with several apps narrows the app `testrun` already uses (the first listed, as `configured_tests`). Test files in other app folders are not added; when none of the spec's files are in that app, the whole `test` runs, as in AC01.
- Quick lane and fix specs use the same rules; there is no lane switch.
- `--no-behavior-change` (NO-BEHAVIOR-CHANGE-AC03) counts a spec-scoped green run (`scope: "spec"` or the resolved `test_spec`) as the red/green guard does.
- specone's own repo: its `cli` app's `test` (`make -C ../.. test`) is not a known runner, so the app sets `test_spec = "make -C ../.. test-spec SPEC={id}"` (AC05); specs keep their front matter `test` and verify still runs the full `check` (VERIFY-CHECK). The `action` app's `test` (`PYTHONPATH=src python3 -m unittest`) narrows by itself.
- `test_spec` IDs need no shell quoting: spec IDs use only `A-Z`, `0-9`, `-` and `.`.
- A front matter `test` that is narrower than the suite also replaces the app's `test` in verify, as today; for an app with no `check`, verify then never runs the full suite. Accepted: the front matter `test` is the owner's explicit choice per spec.
- No new dependency. Path quoting uses the standard library (`shlex.quote` on POSIX, `subprocess.list2cmdline` on Windows).
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- Measure: for specs built after this change, count red and green runs without `scope` (full runs) per spec in `state.json`, and their `duration_s`; target 0 full runs when the runner is known.

## Glossary

- **Known runner**: an app `test` command that specone knows how to point at single files (see Constraints).
- **Resolved command**: an app's `test_spec` with `{id}` replaced by the spec ID (AC05).
- **Narrowed command**: the app's `test` with the spec's test file paths added.
- **Spec's test files**: test files inside the app folder that name one of the spec's AC IDs.
- **`scope: "spec"`**: a run record field meaning specone ran the narrowed command.
- **Full suite**: the app's whole `test` or `check` command.

## Open questions

## History

- 2026-12-23: Created (owner decision 2026-12-23: red and green run only the spec's own tests; the full suite runs once per verify round).
- 2026-12-23: Spec review applied: `make test-spec` with no file prints `No tests found` (script change); green may still use the red run's command; several apps narrow the first app.
- 2026-12-23: Redundancy pass: no overlap with TEST-WORKERS (worker count), SLOW-TESTS or PARALLEL-CHECK; test budget line added.
- 2026-12-23: AC05 added (owner decision 2026-12-23): an app may set `test_spec`, a spec-scoped red and green command with `{id}`; its runs count by hash, also runs recorded before this change. Constraints line on setting `test: make test-spec` per spec removed.
- 2026-12-23: RUN-SCOPE-AC05 amended: AC05 added (owner decision 2026-12-23): app test_spec setting for spec-scoped red and green; runs of it count by hash
- 2026-12-23: Constraints line on `--no-behavior-change` changed (owner decision 2026-12-23, audit): a spec-scoped green run satisfies it, as NO-BEHAVIOR-CHANGE-AC03 now says.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-run-scope.md.
