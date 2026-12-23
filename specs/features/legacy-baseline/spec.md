---
id: LEGACY-BASELINE
title: One-time baseline approval for legacy specs
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py, plugin/cli/src/specone/amend.py, plugin/cli/src/specone/owner.py, plugin/cli/src/specone/status.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/state.py, plugin/skills/approve/SKILL.md, docs/cli-json.md, docs/schemas/approve-1.schema.json, docs/schemas/state-1.schema.json]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [LEGACY-SPECS, CLI-APPROVE, SPEC-AMEND, OWNER-COMMANDS, HUMAN-ONLY, CLI-STATE]
last_reviewed: 2026-12-23
---

# One-time baseline approval for legacy specs

## Purpose

36 specs in this repository were written before the state machine. They have no `state.json`, so specone labels them `legacy` (LEGACY-SPECS). They also have no recorded AC hashes. So `approval_stale` never fires when one of their ACs changes, and `specone amend` refuses them. An agent can rewrite their rules with no check. This spec adds `specone approve --baseline`. The owner runs it once. It records who approved and the hash of each AC, as a real approval does. It does not move the spec, and the spec stays `legacy` in `specone status` and `specone next`. After it, the stability guards and `specone amend` work for these specs. This follows the baseline step of database migration tools: Flyway `baseline` and Alembic `stamp` mark an existing database as known without running the old migrations.

## Users and scenarios

- The owner types `/specone:approve --baseline --dry-run` and sees the 36 specs and the AC IDs each will record. Nothing is written.
- The owner types `/specone:approve --baseline`. Each legacy spec gets a `state.json` in `draft` with a baseline approval. `specone status` still shows them as `legacy`.
- An agent later edits CLI-CORE-AC02. `specone validate` reports `approval_stale` for CLI-CORE, so CI fails until the change goes through `specone amend` and the owner's approval.
- An agent runs `specone approve --baseline`. The hook refuses it, as it refuses every `specone approve`.

## Expected outcome

| Measure | Before | After the owner runs the baseline in this repository |
|---|---|---|
| Legacy specs with recorded AC hashes | 0 of 36 | 36 of 36 |
| Changing an AC of a legacy spec makes `specone validate` report `approval_stale` | no | yes |
| `specone amend` accepts a changed legacy spec | no | yes |
| Legacy specs offered as waiting work by `specone next` | 0 | 0 |
| Specs whose state the baseline moves | not applicable | 0 |
| Files written by a second baseline run | not applicable | 0 |

## Requirements

- When the owner runs `specone approve --baseline` with spec IDs, the system shall record a baseline approval for each named legacy spec and leave its state `draft`.
- When the owner runs `specone approve --baseline` with no spec ID, the system shall do the same for every legacy spec.
- When `--dry-run` is given, the system shall show what it would record and write nothing.
- If a named spec is not a legacy spec, the system shall refuse it and write nothing for it.
- If a spec already has a baseline approval that still matches, the system shall leave it as it is.
- While a spec has only a baseline approval, the system shall show it as `legacy` and skip it in `specone next`.
- When `specone amend` runs on a baselined spec whose ACs changed, the system shall send it to `spec_review`.

## Acceptance criteria

### LEGACY-BASELINE-AC01: The baseline records hashes without moving the spec

- **Given** two legacy specs A and B, each with ACs, no validate errors and no open questions
- **When** the owner runs `specone approve --baseline A B --json` (git `user.name` set)
- **Then** each spec gets a `state.json` with state `draft`, lane `full`, an empty `history`, and `approval` holding `by`, `at`, `hash`, `ac_hashes`, `test_hash`, `test_field_hashes` and `git`, computed as `specone approve` computes them, plus `baseline: true`
- **And** the JSON has `baseline: true`, `dry_run: false` and `results` with one entry per ID in order: `id`, `approved` false, `outcome` `recorded`, `acs` (the AC IDs), `refusals` `[]`, `approval` (the record written) and `state` `draft`; exit 0; the output validates against `approve-1.schema.json`, and the new `state.json` against `state-1.schema.json`
- **And** the text has one line per spec: `<ID>: baseline recorded for <n> ACs by <name>`
- **And** `--by NAME` sets `approval.by` as in `specone approve`; a blank `--by` with no git name is a usage error, exit 2, before anything is written
- **And** with no ID (`specone approve --baseline --json`) it records every legacy spec, in folder path order; specs with a `state.json` that is not a baseline and generated specs (`generated: specone adopt`) are not touched or listed; with no legacy spec it exits 0 with `results` `[]` and the text `no legacy specs`, writing nothing

### LEGACY-BASELINE-AC02: Dry run shows the plan and writes nothing

- **Given** the legacy specs A and B of AC01, not yet baselined
- **When** the owner runs `specone approve --baseline A B --dry-run --json`
- **Then** the output equals the AC01 output except `dry_run: true`, each `outcome` is `would record`, `approval` is the record that would be written (its `at` is the time of the dry run) and `state` is null, and each text line reads `<ID>: baseline would record <n> ACs by <name>`
- **And** no file in the project changes
- **And** `--dry-run` without `--baseline` is a usage error, exit 2

### LEGACY-BASELINE-AC03: Running it again changes nothing

- **Given** specs baselined by AC01, unchanged since
- **When** the owner runs `specone approve --baseline A B --json` again
- **Then** each `outcome` is `unchanged`, the text line reads `<ID>: baseline already recorded by <name> on <at>`, exit 0, and no `state.json` changes (same bytes)
- **And** for a baselined spec whose ACs or `test`/`tests` changed since, the result has `outcome` `refused` with refusal `approval_stale` naming the changed ACs; its `state.json` is not changed and the exit code is 1

### LEGACY-BASELINE-AC04: Non-legacy and broken specs are refused

- **Given** a spec with a `state.json` that is not a baseline (any state), a generated spec, a spec that lost its state (LEGACY-SPECS-AC04), a spec whose `state.json` cannot be read, an unknown ID, and a legacy spec with a validate error or an open question
- **When** the owner names each of them with `specone approve --baseline <ID> --json`
- **Then** each is `refused` and nothing is written for it, with refusal `not_legacy` for the first three, `state_unreadable` for the broken state file, `unknown_spec` for the unknown ID (`approval` and `state` null), and `validation_errors` or `open_questions` (as in `specone approve`) for the last
- **And** with several IDs each is handled on its own, in order; exit 1 when any is refused; a repeated ID is a usage error, exit 2, before anything is written
- **And** `--baseline` with `--pr` or `--note` is a usage error, exit 2

### LEGACY-BASELINE-AC05: A baselined spec stays legacy until it moves

- **Given** a baselined spec (state `draft`, empty `history`, `approval.baseline` true)
- **When** `specone status --json` and `specone next --json` run
- **Then** its status row has state `legacy`, lane `full` and `waiting_for` `none`, and `specone next` skips it, as for a legacy spec without `state.json` (LEGACY-SPECS-AC01, AC02), also when its approval is stale; open blocker findings still show as LEGACY-SPECS says
- **And** `specone state get <ID> --json` shows state `draft` and the baseline approval
- **And** after any move (for example `specone state set <ID> spec_review --by <name>`) it has a history entry and is no longer legacy

### LEGACY-BASELINE-AC06: Guards and amend work for a baselined spec

- **Given** a baselined spec, after one of its ACs is edited
- **When** `specone validate <ID> --json` and then `specone amend <ID> --note -` run
- **Then** validate reports the error `approval_stale` naming the changed AC
- **And** amend adds its History line and moves the spec from `draft` to `spec_review`, as SPEC-AMEND-AC01 does for an approved spec; with no AC changed it exits 1 with "no AC changed since approval"
- **And** amend on a `draft` spec without a baseline approval is still refused as today

### LEGACY-BASELINE-AC07: Only the owner runs it

- **Given** a Claude Code session with the specone plugin
- **When** an agent's Bash call runs `specone approve --baseline` (with or without `--dry-run`), and when the owner types `/specone:approve --baseline [--dry-run] [<ID>...]`
- **Then** the hook refuses the agent's call as HUMAN-ONLY-AC01 says, and `specone owner approve` passes the owner's words `--baseline`, `--dry-run` and the IDs to `specone approve` and prints its output
- **And** the approve skill's `argument-hint` names `--baseline` and `--dry-run`; any other option is still a usage error, exit 2 (OWNER-COMMANDS-AC01)

## Constraints and non-goals

- Owner scope (2026-12-23): proposal P1 in `docs/proposals/2026-12-23-spec-protection.md`, put into v0.32 by the owner.
- Evidence (read 2026-12-23): `specone status` lists 36 `legacy` specs; none has a validate error or an open question. `record` in `plugin/cli/src/specone/approve.py` builds the approval and moves the spec; the baseline reuses its hash functions but not its move. `is_stale` and `_approval_check` in `approve.py` read `approval` in any state, so the stale check needs no change. `AMENDABLE` in `plugin/cli/src/specone/amend.py` holds `approved` to `done` only. Legacy is decided in `status.py` (no `state.json`) and in `next` in `context.py` (`state_path(...).exists()`). `approve_argv` in `owner.py` takes only IDs and `--pr`.
- Standard: Flyway `baseline` and Alembic `stamp` record an existing schema as known without running old steps; Terraform `plan`, `git clean -n` and Flyway's `info` show the change first. The baseline follows them: one explicit command, a dry run, and no state change.
- Human-only: `--baseline` lives on `specone approve`, so the HUMAN-ONLY hook already refuses it for agents; no guard change. `--dry-run` is refused for agents too; the agent shows the owner the slash command instead.
- No state move and no history entry: the state machine keeps its transition table (CLI-STATE). The baseline is written in one atomic write per spec, as `specone state set` writes `state.json`.
- Each spec on its own: a refused spec does not stop the others, as with several IDs in CLI-APPROVE-AC06. The JSON keeps the `specone.approve/1` schema, and always uses `results`, also for one ID. `baseline`, `dry_run`, `outcome`, `acs` and `approval.baseline` are added to `approve-1.schema.json`, and `approval.baseline` to `state-1.schema.json`; nothing is removed or renamed (D0011). `docs/cli-json.md` describes the option, the outcomes and the refusal `not_legacy`.
- A deprecated legacy spec with no AC is recorded with empty `ac_hashes`; adding an AC later makes its approval stale.
- A stale baseline is not re-recorded. A changed AC goes through `specone amend` and the owner's approval; this keeps the protection the baseline gives.
- A stale baselined spec is not offered by `specone next`: `specone validate` reports it as an error and CI fails, so it is not lost, and 36 legacy specs never flood `next`.
- Draft stays draft: a baselined spec is not shown as approved. `specone approve <ID>` without `--baseline` still needs `spec_review`.
- `specone map` already leaves tests out of an approved spec's front matter when an approval exists; a baselined spec is handled the same way, so map never makes its approval stale.
- This repo: after the build, the owner runs the baseline once and commits the 36 `state.json` files. The agent never runs it.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: LEGACY-SPECS (its Glossary "Legacy spec" and AC01, AC02 also cover a spec whose only record is a baseline; its non-goal "writing or changing any `state.json`" stays true for LEGACY-SPECS itself), CLI-APPROVE-AC01 (the `--baseline` and `--dry-run` options), SPEC-AMEND-AC01 (a baselined `draft` spec is amendable) and OWNER-COMMANDS-AC01 (the owner's words take `--baseline` and `--dry-run`). Each has a History line now.
- Not in scope: a baseline for generated specs (their host tool owns them), moving legacy specs to `done`, a way to remove a baseline, and showing "amended by" next to ACs (proposal P2, its own spec).
- No new dependency, no network call.

## Glossary

- **Legacy spec**: a spec from before the state machine, as LEGACY-SPECS defines it; with this spec, also one whose `state.json` holds only a baseline (state `draft`, empty `history`, `approval.baseline` true).
- **Baseline approval**: an `approval` record with `baseline: true`, written by `specone approve --baseline`, that records the ACs as they are now without moving the spec.
- **AC hash**: the hash of one AC's text, kept in `approval.ac_hashes` (CLI-APPROVE).
- **Stale approval**: an approval whose hashes no longer match the spec; `specone validate` reports it as `approval_stale`.
- **Dry run**: a run that shows what would be recorded and writes nothing.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner put proposal P1 into v0.32 on 2026-12-23).
- 2026-12-23: Spec review applied: AC02 (no ID) folded into AC01; results match `approve-1.schema.json` (approved, approval, state), both schemas gain `approval.baseline`, dry run shows the record, broken state file refused, deprecated spec with no AC, stale baselined spec stays out of `next`.
