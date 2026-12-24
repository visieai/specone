---
id: OWNER-COMMANDS
title: The owner's steps are slash commands too
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [HUMAN-ONLY, HUMAN-NEXT-STEP, SIMPLE-NEXT]
last_reviewed: 2026-12-24
---

# The owner's steps are slash commands too

## Purpose

In Claude Code every step is a slash command (`/specone:spec <ID>`) except the owner's own steps, which are shell lines with `!` and a path that differs by project (`! .specone/bin/specone approve <ID>` or `! specone approve <ID>`). The owner asked for one simple, consistent form. The owner's steps become slash commands that only a person can run: `/specone:approve`, `/specone:waive`, `/specone:accept`.

## Users and scenarios

- The owner sees `Next: /specone:approve HANDOFF-SIGNIN-CONFIRM`, presses Tab to fill it and Enter; the spec is approved under their git name. No `!`, no path, the same in every project.
- An agent, or text it read, asks to run `/specone:approve`: Claude Code refuses, as the skill cannot be started by the model.

## Requirements

- When the owner types `/specone:approve`, `/specone:waive` or `/specone:accept` with its words, the system shall run the matching owner command with those words, without a shell reading them.
- When an agent tries to start one of these skills or to run `specone owner`, the system shall refuse.
- When a step is the owner's, the system shall show it in Claude Code as one of these slash commands, so every command a Claude Code user types is a slash command.

## Acceptance criteria

### OWNER-COMMANDS-AC01: specone owner runs the owner's words safely

- **Given** a project with a spec waiting for approval, and one with open findings
- **When** `specone owner approve` or `specone owner waive` reads the owner's words on stdin
- **Then** `approve [<ID>...] [--pr <N>] [--baseline]` does what `specone approve` does (several IDs approved in order, CLI-APPROVE-AC06; `--baseline` as LEGACY-BASELINE-AC07); `waive <ID> <finding>... <type> <reason...>` does what `specone findings waive <ID> <finding>... --type <type> --reason <reason>` does (WAIVE-ONE-AC01; the findings are the words before the first type word), the reason being the rest of the words exactly as typed (quotes and apostrophes kept, line breaks joined by one space), and `waive <advisory ID> <reason...>`, when the first word is not a spec ID, does what `specone audit waive <ID> --reason <reason>` does (WAIVER-HUMAN-AC03); words are split on whitespace only and never read by a shell; any other option, a missing word, an empty reason or a reason still holding a `<...>` placeholder exits 2 and writes nothing, with the usage written as the slash command; the output is the same as the CLI command's, followed by the next step as `specone next` gives it; and the guard refuses `specone owner` when an agent runs it, as it refuses `specone approve`

### OWNER-COMMANDS-AC02: Three owner skills only a person can start

- **Given** the Claude Code plugin
- **When** its skills are read
- **Then** `approve` and `waive` exist with `disable-model-invocation: true`; each runs, when it loads, the project launcher `.specone/bin/specone` when it exists (on Windows the plugin CLI runs the step itself, as the launcher is a shell script), else `"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone"`, as `owner <action>` with `$ARGUMENTS` inside a heredoc quoted with the fixed end word `SPECONE_OWNER_WORDS_END`; `allowed-tools` names only those commands; the skill tells the agent to show the output and exit status as they are, run nothing else, and end with the `Next:` line the output names (on failure: the error and no other command); the portable copies for other tools have no such skills

### OWNER-COMMANDS-AC03: next names the slash command for owner steps

- **Given** a spec waiting for approval (alone and among others), a spec waiting for a developer review, a spec with an open blocker, and a stale approval
- **When** `specone next --json` runs
- **Then** `owner_command` is `/specone:approve` (with the ID unless the spec waits alone) for approval and developer review, `/specone:waive <ID> <finding> <type> <reason>` for an open blocker, and null for every other step, a stale approval included, and null in a project with copied Claude Code skills (`.claude/skills/specone-spec`), which have no owner skills (the agent reopens it with `/specone:spec <ID>`); the `reason` no longer names a CLI approve command; `cli_command` and the other fields are unchanged; docs/cli-json.md documents the field

### OWNER-COMMANDS-AC04: One form in Claude Code

- **Given** the plugin skills, their portable copies, the guard's refusal text and the user docs (README.md, docs/guide.md, docs/install.md, docs/troubleshooting.md)
- **When** a step is the owner's
- **Then** in Claude Code the `Next:` line is the `owner_command` (no `!`, no path), except for an open blocker, where it stays the build command and `/specone:waive <ID> <finding> <type> <their reason>` is shown only after the owner chooses to waive; in other tools it is the bare `cli_command` as before; the guard's refusal names the matching slash command; no skill, refusal or user doc tells a Claude Code user to type `! specone ...` or `! .specone/bin/specone ...`

## Constraints and non-goals

- Amends HUMAN-NEXT-STEP (the `! <cli_command>` form for owner steps in Claude Code, and its constraint that the `--json` schema does not change: `specone.next/1` gains the optional field `owner_command`), SIMPLE-NEXT-AC02's Next-line rule for owner steps, and HUMAN-ONLY-AC01's refusal text; each gets a History line. HUMAN-ONLY stays: only a person approves, waives or accepts.
- Owner decisions 2026-12-22: the project launcher first; developer review shows `/specone:approve <ID>`; a multi-line reason is joined into one line.
- Claude Code facts this relies on (checked 2026-12-22 in a real run and in code.claude.com/docs/en/skills): `disable-model-invocation: true` stops the model from starting the skill; `!` commands run when the skill loads, before the model sees it, and the PreToolUse hook does not run for them; `${CLAUDE_PLUGIN_ROOT}` and `$ARGUMENTS` are filled in; inside a quoted heredoc `$(...)` and backticks stay text. A line equal to the end word ends the heredoc early: that is the owner's own typing, the same trust as a `!` line today.
- Other tools keep the CLI form; the plain CLI commands stay. No new dependency.

## Glossary

- **Owner step**: a step only a person may take: approving ACs, waiving or accepting a review finding.
- **Owner command**: the slash command for an owner step in Claude Code, such as `/specone:approve`; `owner_command` in `specone next --json`.
- **Launcher**: `.specone/bin/specone`, the project's script that runs the specone version the project chose.
- **Portable copies**: the skill copies `specone init` writes for other AI tools.
- **Quoted heredoc**: shell input between `<<'WORD'` and a line `WORD`, passed as text; nothing in it runs.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-21: Created.
- 2026-12-22: Spec review; owner chose the launcher first, `/specone:approve <ID>` for developer review, multi-line reasons joined.
- 2026-12-22: Owner decisions: Codex and other tools keep the terminal command for owner steps; a Claude Code project with copied skills (no plugin) gets `owner_command` null and runs the `cli_command` in a terminal, documented in docs/cli-json.md. Known limit: a line `SPECONE_OWNER_WORDS_END` in the owner's own words would end the heredoc early (the owner types them; no permission boundary).
- 2026-12-22: The owner skills run the plugin CLI, and `specone owner` itself hands the step to the project launcher when it exists (AC02's launcher-first choice), except on Windows, where the plugin CLI runs it. With an open blocker the `Next:` after an owner step is the build command (AC04). `owner_command` is null only with copied Claude Code skills; `.agents/skills` copies for other tools leave it set.
- 2026-12-22: Amended by FLOW-TRIM-AC01 (the approve, waive and accept skills pass `--exit-zero` and show a refusal with one `Next:` line) and FLOW-SHIP-AC01 (a successful approve without `--pr` goes on with the build of that spec in the same reply). AC text unchanged.
- 2026-12-22: OWNER-COMMANDS-AC02, OWNER-COMMANDS-AC03 amended: verify spec sync: the AC now names behavior the code already has (owner, v0.31)
- 2026-12-22: Done (full lane); change note changes/2026-12-22-owner-commands.md.
- 2026-12-22: OWNER-COMMANDS-AC01 amended: owner (v0.31): the slash command approves several IDs, as specone approve does (CLI-APPROVE F1)
- 2026-12-22: Changed by OWNER-NEXT (OWNER-NEXT-AC01): the next step after an owner step is now the next step of the spec it acted on, in the plugin form (OWNER-COMMANDS-AC01's "the next step as `specone next` gives it"). AC text unchanged.
- 2026-12-23: To be amended by LEGACY-BASELINE (LEGACY-BASELINE-AC07): the owner's approve words take `--baseline`; AC01 changes through `specone amend` after the owner approves LEGACY-BASELINE.
- 2026-12-23: OWNER-COMMANDS-AC01 amended: LEGACY-BASELINE covers specs whose only record is a baseline approval
- 2026-12-23: To be amended by WAIVER-HUMAN (draft): OWNER-COMMANDS-AC01's `waive` also takes `<advisory ID> <reason...>` and stores it as `specone audit waive`. AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: OWNER-COMMANDS-AC01 amended: WAIVER-HUMAN: owner waive also takes <advisory ID> <reason> and runs specone audit waive (AC01)
- 2026-12-23: OWNER-COMMANDS-AC01 amended: WAIVE-ONE: one waive command with a reason type; owner accept removed; waive takes several findings
- 2026-12-23: OWNER-COMMANDS-AC02 amended: WAIVE-ONE: the accept skill is removed
- 2026-12-23: OWNER-COMMANDS-AC03 amended: WAIVE-ONE: the waive command takes a reason type
- 2026-12-23: OWNER-COMMANDS-AC04 amended: WAIVE-ONE: the waive command takes a reason type
- 2026-12-23: OWNER-COMMANDS-AC01, OWNER-COMMANDS-AC02, OWNER-COMMANDS-AC03, OWNER-COMMANDS-AC04 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-owner-commands.md.
