---
id: COMMAND-CONSISTENCY
title: Every command shown to the user has one form per tool; fewer repeated calls
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [OWNER-COMMANDS, SIMPLE-NEXT, HUMAN-NEXT-STEP, CLI-CONTEXT, CLI-CORE, SKILL-HELP, PLUGIN-BASE]
last_reviewed: 2026-12-24
---

# Every command shown to the user has one form per tool; fewer repeated calls

## Purpose

An audit (2026-12-22) found commands shown to users in several forms for the same step, a help reply that breaks prompt autofill, CLI messages that name a CLI command where a skill exists, and repeated CLI calls in skills. The owner asked that every command be simple and consistent. Each tool gets one form: Claude Code `/specone:<name>` (plugin) or `/specone-<name>` (copied skills), Codex `$specone-<name>`, other tools the skill `specone-<name>`, and the plain `specone ...` command in a terminal.

## Users and scenarios

- A Claude Code user asks `/specone:help`; the reply ends with one `Next:` command, which fills the prompt.
- A Codex user runs `specone init --tools codex`; it says `$specone-spec`, as README does.
- An agent finishing a spec makes one `specone context` call where it made four.

## Requirements

- When a reply names the next step, the system shall put it in the last line only, as one command in the user's tool form.
- When the CLI or a skill names a skill for the user, the system shall use the form of the user's tool.
- When a step can reuse data it already has, the system shall not call the CLI again for it.

## Acceptance criteria

### COMMAND-CONSISTENCY-AC01: Help ends with one Next line

- **Given** the help skill (plugin and portable copy)
- **When** it answers, also when specone is not set up
- **Then** it does not run `specone next` and its reply has no `Next:` line; the next step is shown by `/specone:status` (WAIVE-ONE-AC06)
- **And** help names `specone adopt` and `specone validate --require-tests` without a launcher path, and `/specone:help all` in Claude Code lists `/specone:init`, as SKILL-HELP-AC02 already requires

### COMMAND-CONSISTENCY-AC02: One skill name per tool

- **Given** `specone init` with `--tools claude`, `--tools codex` and `--tools cursor`, `specone --help`, and the portable skills
- **When** init prints its last step, `--help` prints its epilog, and a portable skill shows a `command` from `specone next`
- **Then** init names `/specone-spec` for claude, `$specone-spec` for codex and the skill `specone-spec` for other tools; the epilog lists `/specone:spec`, `$specone-spec` and the skill `specone-spec`; no output says "skill specone-spec in codex"
- **And** `specone next` keeps one `command` value; each portable skill rewrites `/specone:<name>`, `/specone-<name>` and `the skill specone-<name>` to its own tool's form (`$specone-<name>` in Codex)

### COMMAND-CONSISTENCY-AC03: CLI messages name the step the user takes

- **Given** a stale approval of an active spec, a project with no config, and an upgrade step
- **When** `specone next` runs, and another command runs without a config
- **Then** a stale approval of an active spec has `command` `<skill> <ID>` (the agent moves it to spec_review) and is no longer a human-only step, so the text says `run:`; a stale `done` spec keeps its CLI line, as its move to draft is the owner's
- **And** the no-config error says to start with `<skill spec> <idea>`, or `specone init` in a terminal; the upgrade reason names `<skill init>`, or `specone init` in a terminal; `<skill>` is the `skill_ref` form
- **And** the adopt step keeps `specone adopt` (owner decision: there is no adopt skill), and `specone adopt` itself ends with `next: specone validate --require-tests <IDs>`, with no launcher path

### COMMAND-CONSISTENCY-AC04: CLI help and docs agree

- **Given** `specone --help`, plugin/skills/help/SKILL.md step 3, README.md and docs/install.md
- **When** they list the commands a person runs
- **Then** `--help` has three groups: "you use" (as today), "you decide" (`approve`; `findings` stays with the skills, its owner actions named in the epilog) and "used by the skills"; help step 3 and README list the same groups
- **And** README and install.md say the same upgrade sentence ("update with `/specone:init`, or `specone init` in a terminal") and the same prompt-suggestion sentence ("setup turns on prompt suggestions in Claude Code")

### COMMAND-CONSISTENCY-AC05: Skills make no repeated CLI calls

- **Given** the done, verify, spec and status skills (plugin and portable copies)
- **When** they read the spec's state, lane, trace and verify rounds
- **Then** done reads state, lane and trace from one `specone context` call and uses `specone state get` only for `runs`; verify reuses its first `context` result; spec reads `verify_rounds` from the `context` call it already makes; status runs `specone trace --json` once for all specs; a test checks each copy names those calls as stated

## Constraints and non-goals

- Amends, each with a History line: CLI-CORE-AC05 (help groups), SKILL-HELP-AC01 and PLUGIN-BASE (help's first line and Next line), CLI-CONTEXT-AC02 (portable skills rewrite the form), SIMPLE-NEXT-AC01 (re-approve of an active spec prints `run:`), HUMAN-NEXT-STEP (re-approve no longer human-only for active specs).
- Owner decisions 2026-12-22: the no-config error points to the spec skill; each skill rewrites the form; adopt keeps `specone adopt`; CI and test speed-ups go to CI-DEDUP; Codex keeps the terminal command for owner steps; the safety rules stay in every skill.
- AGENTS.md keeps the tool-neutral `specone-spec <idea>`; the INIT-NUDGE rule block is unchanged. No new dependency; no command changes what it does.

## Glossary

- **Tool form**: how a user starts a specone skill: `/specone:<name>` (plugin), `/specone-<name>` (copied Claude Code skills), `$specone-<name>` (Codex), the skill `specone-<name>` (other tools).
- **Portable copy**: the skill copies `specone init` writes for other AI tools.
- **Owner step**: a step only a person takes (approve, waive, accept); see OWNER-COMMANDS.
- **Verify rounds**: how many verify runs failed in a row; the CLI counts them.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-21: Created.
- 2026-12-22: Spec review; owner chose the spec skill for the no-config error, rewrite by each skill, `specone adopt` kept, CI and test work moved to CI-DEDUP.
- 2026-12-22: AC01 amended (owner decision): an owner step outside Claude Code ends help with the bare `cli_command`, as in every other skill; re-approval needed.
- 2026-12-22: COMMAND-CONSISTENCY-AC03 amended: verify spec sync: the AC now names behavior the code already has (owner, v0.31)
- 2026-12-22: Done (full lane); change note changes/2026-12-22-command-consistency.md.
- 2026-12-23: COMMAND-CONSISTENCY-AC01 amended: WAIVE-ONE: help lists commands only; the next step is shown by /specone:status
- 2026-12-23: COMMAND-CONSISTENCY-AC01 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-23: COMMAND-CONSISTENCY-AC04 amended: the help skill's command groups are now in step 3 (WAIVE-ONE renumbered it) (v0.32 consistency pass).
- 2026-12-23: COMMAND-CONSISTENCY-AC04 amended: v0.32 consistency pass (2026-12-23): AC text matches WAIVE-ONE and today's skills; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-command-consistency.md.
