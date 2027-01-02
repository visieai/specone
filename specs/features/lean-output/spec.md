---
id: LEAN-OUTPUT
title: Specone's JSON answers use fewer tokens with no fact lost
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/cli.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/status.py, plugin/skills/status/SKILL.md, plugin/cli/src/specone/templates/skills/specone-status/SKILL.md, docs/cli-json.md, docs/schemas/, CHANGELOG.md, docs/PROGRESS.md, docs/commands.md, plugin/cli/ARCHITECTURE.md, plugin/cli/src/specone/command.py]
tests: [plugin/cli/tests/test_lean_output.py]
depends_on: [CONTEXT-TRIM, PLUGIN-BASE, VERIFY-ONCE, JSON-CONTRACT, LEGACY-SPECS]
last_reviewed: 2027-01-02
---

# Specone's JSON answers use fewer tokens with no fact lost

## Purpose

An AI tool pays for every character specone prints. Measured on this project
on 2027-01-02 (about 4 characters per token): `specone status --json` prints
about 24,300 tokens, and 267 of its 270 rows are finished, old or cancelled
specs; `specone state get` prints about 4,000 tokens, of which about 1,000 are
the log of checks that passed; a full `specone context` prints about 3,800,
about 1,000 of them such a log; and 15 to 30 percent of these outputs is
indentation. No step uses the log of a passed run or the indentation, and the
status reader rarely needs the finished rows. Removing them makes every build
and every status check cheaper, and no step loses a fact it uses.

## Users and scenarios

- A developer runs `/specone:status` in a project with 200 finished specs and
  sees the open ones and one line with the counts.
- A build reads `specone context` several times and no longer loads the log of
  a passed run each time.
- A script that reads `--json` with a JSON parser works as before.

## Requirements

- When a command prints JSON, the system shall print it without indentation.
- When `context`, `handoff` or a `state` command repeats recorded runs, the system shall show a log only for the last run, and only when it did not pass.
- When the status skill runs, the system shall list the specs that are open or wait for the user, with the counts of the others.

## Acceptance criteria

### LEAN-OUTPUT-AC01: JSON answers have no indentation

- **Given** any specone command run with `--json`, also one that fails with `specone.error/1`
- **When** it prints its answer
- **Then** the answer has no indentation and no space after the `,` and `:` between JSON tokens (text inside strings is unchanged)
- **And** each top-level field, and each item of a top-level list, starts on its own line, so a large saved answer can still be paged and searched
- **And** it parses to the same value as before, except for the logs AC02 empties
- **And** files that specone writes (`state.json`, `review.sarif`, reports) and text output keep their layout

### LEAN-OUTPUT-AC02: Only a last run that did not pass shows its log

- **Given** one spec whose last run passed (`exit_code` 0, `matched` true, not timed out) and one whose last run did not, each with both kinds of run in its record
- **When** `specone context` (no role, or `--role implement`), `state get`, `state set`, `state list` and `handoff` run with `--json`
- **Then** each passed run has every field it has today, with an empty text in `output_tail`: in `state.last_run` of `context`, `last_run` of `handoff`, and each item of `runs` in the three `state` commands
- **And** in the three `state` commands each run before the last one also has an empty `output_tail`
- **And** a last run that did not pass keeps its log in `output_tail` in all five commands, including a red run with `exit_code` 0
- **And** the roles `plan`, `test` and `review` still leave out the log of every run (CONTEXT-TRIM-AC03)
- **And** `state.json` still stores every log, and `specone testrun` still prints the log of the run it made
- **And** no field is removed, so the answers validate against the schemas as they are today (docs/contract.md)

### LEAN-OUTPUT-AC03: Status lists the specs that need attention and counts the rest

- **Given** a project with open, done, cancelled and legacy specs, and one done and one legacy spec with an open blocker
- **When** `specone status --open --json` runs
- **Then** `specs` has, in today's order, the rows whose state is not `done`, `cancelled` or `legacy`, plus every row whose `waiting_for` is not `none`, and every row with an unfinished build (the `claim` that `status` shows), also one in another folder
- **And** `counts` maps each state to the number of specs that are not listed, without zero counts, and `warnings` are the same as without `--open`
- **And** without `--json`, `--open` prints the same rows as text, then the `Not listed:` line
- **And** without `--open` the answer is the same as today, apart from AC01's layout, with no `counts`
- **And** the status skill and its copy for other tools run `specone status --open --json`, show one row per listed spec, then `Not listed: <n> done, <n> cancelled, <n> legacy. To see them: specone status`
- **And** the skill says "No specs yet" when `specs` and `counts` are both empty, and "No open specs." when only `specs` is empty

## Constraints and non-goals

- No check, review, test run or approval is removed, and no model changes.
- Amends CONTEXT-TRIM-AC03 (the answers without a role and for `implement` change), PLUGIN-BASE-AC04 (one row per listed spec, then the counts) and VERIFY-ONCE-AC04 (the `proven by` mark shows on listed rows; `specone status --json` keeps it for every spec). Each gets a History line, and this spec's approval is the approval of those changes.
- Adopted specs (Spec Kit, Superpowers) are always listed, because specone does not know when their own tool finished them.
- Kept on purpose: the safety and setup paragraphs that are in every skill. In one full build they repeat about 4,000 tokens, but PLUGIN-BASE-AC06 and SECRET-LIST-AC09 require them, and tools without a hook have no other protection.
- Kept on purpose: both reviewers, the second review pass and the spec sync. Cutting agents needs the paid comparison of D0050 first.
- Non-goals: changing today's text output; a setting for indentation (pipe into `python3 -m json.tool`).
- An empty `output_tail` also means that a run printed nothing. A reader that needs another log reads `state.json`.
- The numbers in Purpose are measured sizes of the printed text, not a promise about a bill.

## Glossary

- **Open spec:** a spec in any state but `done`, `cancelled` and `legacy`.
- **Legacy spec:** a spec that specone did not build: it has no `state.json`, or only a baseline approval.
- **Log of a run:** `output_tail`, the last lines a test or check command printed.

## Open questions

None.

## History

- 2027-01-02: Created (owner, 2027-01-02: review token use without a loss of performance).
- 2027-01-02: Spec review applied: rows that wait for the user are always listed, line breaks kept for paging, all commands that repeat the record, exact "passed" rule, text output, warnings and adopted specs, correct amended ACs.
- 2027-01-02: Review fix: the second Requirement names the commands of AC02 (proof fields of `testrun`, `amend` and `approve` keep the log). AC text unchanged.
- 2027-01-02: AC02 changed (owner, 2027-01-02): `output_tail` stays and is empty for a passed run, because the public contract keeps JSON fields; AC01 names the same exception.
- 2027-01-02: LEAN-OUTPUT-AC01, LEAN-OUTPUT-AC02 amended: AC02: output_tail stays and is empty for a passed run, because the public contract keeps JSON fields (owner, 2027-01-02)
- 2027-01-02: Final batch review (Fable): AC02 also empties the logs of the runs before the last one (`state get` still repeated old red logs, up to 60% of its text), and AC03 also lists a finished spec that another folder builds.
- 2027-01-02: Done (full lane); change note changes/2027-01-02-lean-output.md.
