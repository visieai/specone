---
id: JSON-CONTRACT
title: Every JSON output matches its schema; two commands keep their exit promises
status: active
owner: akmamun
app: cli
code: [docs/schemas/move-1.schema.json, docs/schemas/state-list-1.schema.json, docs/schemas/findings-scope-1.schema.json, docs/cli-json.md, plugin/cli/src/specone/superpowers.py, plugin/cli/src/specone/cli.py, plugin/cli/src/specone/findings.py]
tests: [plugin/cli/tests/test_json_contract.py]
depends_on: [CLI-CORE, CLI-STATE, CLI-FINDINGS, EARLY-SYNC, CLI-APPROVE, NO-BEHAVIOR-CHANGE, HOST-SUPERPOWERS]
last_reviewed: 2026-12-24
---

# Every JSON output matches its schema; two commands keep their exit promises

## Purpose

Tools and skills read specone's `--json` output and trust the schema files
in `docs/schemas/` (CLI-CORE-AC03). The v0.31 command check found outputs
that break their schema: `state set` and `state list` print `last_sync`
after a clean spec sync, but `move-1` and `state-list-1` do not allow it;
`state-list-1` also lacks `approval.test_hash`,
`approval.test_field_hashes` and `history[].no_behavior_change`; and
`findings scope` prints `last_review.task_reviews` after a per-task review,
which `findings-scope-1` does not allow. The existing tests never ran these
commands with those fields present. The same check found two broken exit
promises: `specone superpowers hook` exits 1 when `.specone/config.toml` is
invalid TOML, although it must always exit 0 (HOST-SUPERPOWERS-AC02); and
`specone findings add` writes `review.sarif`, then exits 1 when the spec's
`state.json` cannot be read, so a failed command leaves a changed file.

## Users and scenarios

- A tool validates `specone state list --json` against `state-list-1` and
  no longer rejects a spec that had a clean spec sync.
- A Superpowers user with a typo in `.specone/config.toml` edits a file and
  the hook does not report a failure.
- An agent runs `findings add` on a spec with a broken `state.json`; the
  command fails and `review.sarif` is as it was.

## Requirements

- When a command prints a state record (`state get`, `state set`,
  `state list`), the system shall print only keys its schema allows.
- When `findings scope` prints a last review with `task_reviews`, the
  system shall match `findings-scope-1`.
- When `specone superpowers hook` cannot load `.specone/config.toml`, the
  system shall exit 0.
- When `specone findings add` exits non-zero, the system shall leave
  `review.sarif` and `state.json` unchanged.

## Acceptance criteria

### JSON-CONTRACT-AC01: State outputs match their schemas with every field set

- **Given** a spec whose `state.json` holds at least these optional
  fields: `last_sync` (from `findings synced`), an approval with `test_hash` and
  `test_field_hashes`, a history entry with `no_behavior_change` true,
  `last_review`, `knowledge`, `branch_base`, `previous_ac_hashes` and a run
- **When** `specone state get`, `specone state list` and `specone state set`
  (a move allowed from that state) run with `--json`
- **Then** each output passes the test schema checker against `state-1`,
  `state-list-1` and `move-1`
- **And** the record in `move-1` `state` and in each `state-list-1`
  `specs[]` item allows exactly the keys `state-1` allows, except `schema`,
  `ok`, `verify_rounds` and `review_fix_rounds` (`state get` only,
  REVIEW-LOOP-AC02), at the top level and inside
  `approval`, `history[]`, `runs[]` and `last_review`; a test compares
  the three schemas, so a key added to one fails the test until it is
  added to the others

### JSON-CONTRACT-AC02: findings scope allows task_reviews

- **Given** a spec with an end review and then a per-task review
  (`findings add --lens task --task 1`)
- **When** `specone findings scope <ID> --json` runs
- **Then** its output has `last_review.task_reviews` as an object of task
  number to commit (a string or null) and passes the checker
  against `findings-scope-1`

### JSON-CONTRACT-AC03: One test checks each documented command's real output

- **Given** the `docs/cli-json.md` table of `specone.<name>/1` schemas
  whose command is a `specone` command
- **When** the test suite runs
- **Then** one test runs, in a temporary git project, at least one command
  for each of those schemas with `--json`, and checks each output with
  the existing standard-library schema checker
  (`plugin/cli/tests/schema_check.py`): every required key is present, no
  key outside `properties` appears where `additionalProperties` is false,
  and `ok` is true exactly when the exit code is 0
- **And** a command that needs the network, `gh` or a push (`pr`, `audit`)
  runs its offline path or a refusal; a `specone` schema in the table with
  no run in the test fails the test, naming the schema

### JSON-CONTRACT-AC04: superpowers hook exits 0 with an invalid config

- **Given** a project whose `.specone/config.toml` is not valid TOML (for
  example `[[[`)
- **When** `specone superpowers hook` reads a hook input on stdin for a file
  that is not a Superpowers plan, and again for a plan file under
  `docs/superpowers/plans/`
- **Then** both runs exit 0; for the other file it prints nothing; for the
  plan file it prints one `hookSpecificOutput.additionalContext` line that
  names the config error, and adopts nothing
- **And** with `--json` both runs print a `specone.superpowers/1` payload
  with exit 0, never `specone.error/1`

### JSON-CONTRACT-AC05: findings add writes nothing when it fails

- **Given** a spec with stored findings in `review.sarif` and a `state.json`
  that cannot be read (empty or not JSON)
- **When** `specone findings add <ID> --lens security` runs with one new
  finding and without one finding it stored before
- **Then** it exits 1 with `specone.error/1` naming `state.json`, and
  `review.sarif` and `state.json` are byte-identical to before: no finding
  is added and none is marked fixed
- **And** the same holds for a per-task review (`--task 1`)

## Expected outcome

- 0 schema errors across the AC03 command matrix, measured by the AC03
  test; before this fix, 3 schemas fail it (`move-1`, `state-list-1`,
  `findings-scope-1`).
- `specone superpowers hook` exits 0 in 100% of the AC04 runs (today 0%).
- `review.sarif` changes in 0 failed `findings add` runs (today 1 of 1).

## Constraints and non-goals

- `docs/cli-json.md` names `task_reviews` in the `last_review` record of
  `findings scope` and `last_sync` in the state records of `state set` and
  `state list`; a doc line, with no test of its own.
- A `state.json` over the size limit, and a write that would make it too
  large, are STATE-SIZE-AC06's; AC05 covers only an unreadable file and
  does not restate them.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency: no `jsonschema` package. The test reuses
  `plugin/cli/tests/schema_check.py` (D0003).
- Schema files change only by adding keys the CLI already writes. No
  output key is renamed or removed, and the schema names stay `/1`.
- `verify_rounds` stays only in `state-1` (`state get` computes it).
- The eval runner schemas (`mass-run`, `corpus-run`, `fuzz-run`,
  `bench-run`) are not `specone` commands and stay outside AC03.
- AC05 checks the state file before it writes `review.sarif`. A disk error
  between the two writes is out of scope.
- AC04 changes only the CLI command. The plugin wrapper
  `plugin/hooks/superpowers-plan.sh` already exits 0 and stays as it is.
- Other findings of the same command check (state size limit, `map --fill`
  on broken front matter, duplicate IDs, duplicate findings in one input,
  `testrun --cmd` with spaces, the `blocked` to `blocked` message) are
  separate fixes, not this spec.

## Glossary

- **Schema checker**: `plugin/cli/tests/schema_check.py`, the test helper
  that checks a JSON value against the JSON Schema subset specone uses.
- **State record**: the fields of a spec's `state.json` as `state get`
  prints them.
- **Per-task review**: `findings add --task N`, a review of one plan task.

## Open questions

## History

- 2026-12-23: Created.
- 2026-12-23: fix: from the v0.31 command check (flow findings 2 to 5).
  Behavior stays as approved in CLI-CORE-AC03 (outputs satisfy their
  schema) and HOST-SUPERPOWERS-AC02 (the hook never fails); this spec only
  makes the code and schemas meet them, so no approved AC text changes.
- 2026-12-23: Redundancy pass: AC05 no longer names the over-size state file (STATE-SIZE-AC06 owns it) or restates today's readable-state result; AC02 docs And-line moved to an untested Constraint.
- 2026-12-23: JSON-CONTRACT-AC01 amended: v0.32 final audit: REVIEW-LOOP-AC02 also keeps `review_fix_rounds` out of the `state list` and `state set` records, as the test's `STATE_ONLY` set already says.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-json-contract.md.
