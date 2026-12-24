---
id: HUMAN-NEXT-STEP
title: A human step is shown as one copy-ready command
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/context.py, plugin/skills/, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-help/SKILL.md, plugin/cli/src/specone/templates/skills/specone-init/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/SKILL.md, plugin/cli/src/specone/templates/skills/specone-status/SKILL.md, specs/features/stale-main/spec.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [HUMAN-ONLY, CLI-APPROVE]
last_reviewed: 2026-12-24
---

# A human step is shown as one copy-ready command

## Purpose

In the second backend pilot (2026-12-10) the owner could not find the right
approve command: the agent showed the long plugin path, and `specone next`
printed `run: the skill specone-spec <ID>` under the approve step, which reads
as if the agent could approve. The next step should be one clear, copy-ready
command, and the agent should end every reply with it.

## Acceptance criteria

### HUMAN-NEXT-STEP-AC01: next shows only the human's command for a human step

- **Given** a spec whose next step is human-only (`approve`, `re-approve`,
  `developer review`)
- **When** `specone next <ID>` prints text
- **Then** it prints the reason and one `you run:` line with `cli_command`, and
  no `run:` line; other steps print as before, and the `--json` payload is
  unchanged

### HUMAN-NEXT-STEP-AC02: Skills show the human the command specone gives

- **Given** the user-facing skills (spec, fix, status, init, security; help shows no next step, WAIVE-ONE-AC06)
  and their portable copies
- **When** a step needs the human
- **Then** each skill tells the agent to show the exact `cli_command` from
  `specone next` (in Claude Code prefixed with `!`), never its own full CLI
  path; a test checks the instruction in every copy

### HUMAN-NEXT-STEP-AC03: Every reply ends with one next step

- **Given** the same skills
- **When** the agent ends a reply
- **Then** each skill tells it to end with one line `Next:` naming the next
  step: the human's command when the step is theirs, else what the agent will
  do next; a test checks the instruction in every copy

### HUMAN-NEXT-STEP-AC04: The full CLI path is only for the agent's own commands

- **Given** every plugin skill and its portable copy
- **When** the skill tells the agent to write the CLI path in full
- **Then** the same sentence says this is for the commands the agent runs
  itself, and that a command shown to the human is the `cli_command` from
  `specone next` (such as `specone approve <ID>`), never that path; help,
  which never runs `specone next` (WAIVE-ONE-AC06), says instead to write
  `specone` in a command shown to the user; a test checks the sentence in
  every copy

## Constraints and non-goals

- The agent still writes the full CLI path in the commands it runs itself;
  only commands shown to the human change.
- `specone next --json` and its schema do not change (stable contract).
- No new dependency.

## History

- 2026-12-10: Created from pilot findings #2 to #4 (owner: "fix it").
- 2026-12-10: Done (full lane); change note changes/2026-12-10-human-next-step.md.
- 2026-12-21: Constraint "`specone next --json` and its schema do not change" narrowed to the schema by HUMAN-COMMANDS-AC03 (D0056 item 6): for a cancelled spec `command` is `/specone:spec <idea>` and `cli_command` is `specone new <NEW-ID> --title "<title>"` (both were null). AC text unchanged.
- 2026-12-22: Fix: AC04 added. An agent showed `! <full plugin path>/specone approve <ID>` because the line to write the path in full did not say it covers only the agent's own commands.
- 2026-12-22: Done (full lane, fix); change note changes/2026-12-22-human-next-step.md.
- 2026-12-22: SIMPLE-NEXT-AC01 amends AC01 "other steps print as before": they now print one `run:` line (no `cli:` line, no note on other tools); the next text test follows SIMPLE-NEXT-AC01. AC text unchanged.
- 2026-12-22: Amended by OWNER-COMMANDS (owner approval): HUMAN-NEXT-STEP-AC01, HUMAN-NEXT-STEP-AC02: in Claude Code an owner step is shown as its slash command (`owner_command` in `specone next --json`, such as `/specone:approve`), not `! <cli_command>`; `specone.next/1` gains the optional field `owner_command`, so the schema changes. AC text unchanged.
- 2026-12-22: Amended by COMMAND-CONSISTENCY-AC03: a stale approval of an active spec is no longer human-only (`run: <skill spec> <ID>`); a done spec's re-approve still is. AC text unchanged.
- 2026-12-23: HUMAN-NEXT-STEP-AC02 amended: help shows no next step (WAIVE-ONE-AC06) (v0.32 consistency pass).
- 2026-12-23: HUMAN-NEXT-STEP-AC02 amended: v0.32 consistency pass (2026-12-23): AC text matches WAIVE-ONE and today's skills; owner re-approval
- 2026-12-23: HUMAN-NEXT-STEP-AC04 amended: v0.32 final audit: help never runs `specone next` (WAIVE-ONE-AC06), so its sentence names `specone` for a command shown to the user instead of the `cli_command` from `specone next`.
- 2026-12-23: HUMAN-NEXT-STEP-AC04 amended: v0.32 final audit (2026-12-23): AC text follows the audit fixes and owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-human-next-step.md.
