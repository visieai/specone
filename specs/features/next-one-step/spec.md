---
id: NEXT-ONE-STEP
title: The next step is always one clear step
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/context.py, plugin/skills/, docs/cli-json.md, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-help/SKILL.md, plugin/cli/src/specone/templates/skills/specone-init/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/SKILL.md, plugin/cli/src/specone/templates/skills/specone-status/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [HUMAN-NEXT-STEP]
last_reviewed: 2026-12-24
---

# The next step is always one clear step

## Purpose

The v0.19.0 pilot tests (2026-12-11) found the next step still unclear in three
cases: with a stack not yet confirmed, `specone next` said "nothing to do (...
run specone stack detect --write --confirmed)" and also offered a feature, so
the help skill printed two "Next:" lines; when nothing waited, status and
security showed the raw `specone new <ID> --title "<title>"` instead of the
spec skill; and one reply cut a command mid-line (`!.specone/bin/specone new
<ID> --title "<`).

## Acceptance criteria

### NEXT-ONE-STEP-AC01: An unconfirmed stack is its own single step

- **Given** a project with nothing in progress and a stack.md not confirmed yet
- **When** `specone next` runs
- **Then** its step is to confirm that stack: the reason names the app and says
  to review its stack.md, `cli_command` is the confirm command, and the reason
  names no other step; once confirmed, the step is to start a feature

### NEXT-ONE-STEP-AC02: Skills show the skill, not the raw CLI, for agent steps

- **Given** the user-facing skills except help (WAIVE-ONE-AC06) and their portable copies
- **When** the next step is not human-only (for example starting a feature)
- **Then** each skill tells the agent to show `command` (the skill, such as
  `/specone:spec <idea>`), and to show `cli_command` only for a human-only step;
  a test checks every copy

### NEXT-ONE-STEP-AC03: A shown command is whole and runnable

- **Given** the same skills
- **When** the agent shows a command for the human
- **Then** each skill tells it to write the whole command on one line in a code
  span, with `! ` (a space after `!`) in Claude Code, and to end the reply with
  exactly one `Next:` line; a test checks every copy

## Constraints and non-goals

- `specone next --json` keeps its schema; only the values for these cases
  change (message wording is outside the stable contract).
- No new dependency.

## History

- 2026-12-11: Created from the v0.19.0 pilot tests and optimization audits (owner: "go").
- 2026-12-11: Done (full lane); change note changes/2026-12-11-next-one-step.md.
- 2026-12-23: Amended by OWNER-COMMANDS-AC04 (owner-approved with that spec): NEXT-ONE-STEP-AC03: owner steps show `owner_command` (the slash form in Claude Code), no `! `. AC text unchanged.
- 2026-12-23: NEXT-ONE-STEP-AC02 amended: help shows no next step (WAIVE-ONE-AC06) (v0.32 consistency pass).
- 2026-12-23: NEXT-ONE-STEP-AC02 amended: v0.32 consistency pass (2026-12-23): AC text matches WAIVE-ONE and today's skills; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-next-one-step.md.
