---
id: HUMAN-COMMANDS
title: Short human commands: git name default and no full CLI path
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/state.py, plugin/skills/spec/review-and-approval.md, plugin/skills/fix/SKILL.md, plugin/skills/review/findings.md, plugin/cli/src/specone/templates/skills/specone-spec/review-and-approval.md, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-review/findings.md, docs/cli-json.md]
tests: [plugin/cli/tests/test_human_commands.py]
depends_on: [HUMAN-NEXT-STEP, HUMAN-ONLY, FINDINGS-CLOSE]
last_reviewed: 2026-12-24
---

# Short human commands: git name default and no full CLI path

## Purpose

The owner runs three commands by hand: approve, waive and accept. In a pilot
(2026-12-20) the agent asked the owner to run a 90-character command with
the plugin cache path.

Three skill texts still say "write the CLI path in full", against
HUMAN-NEXT-STEP-AC02. `findings waive` and `findings accept` also need
`--by "<name>"`, which `approve` takes from git. A short, exact command is
easier to read and works as Claude Code's prompt suggestion. A cancelled
spec also gives no next step. D0056 items 1 and 6.

## Users and scenarios

- The owner approves with `! .specone/bin/specone approve <ID>`, the
  command `specone next` prints, or accepts it as the prompt suggestion.
- The owner waives a finding without typing their own name.
- A developer who cancelled a spec is told to start a new one.

## Requirements

- When `findings waive` or `findings accept` runs without `--by`, the
  system shall use `git config user.name`.
- When a skill asks the human to run a command, the system shall show the
  `cli_command` from `specone next`, never a full CLI path.
- When a spec is cancelled, the system shall name starting a new spec as
  the next step.

## Glossary

- **cli_command**: the plain CLI command in `specone next --json`; inside a
  project it starts with the launcher.
- **Launcher**: the script `.specone/bin/specone` in a project; it runs the
  CLI without the plugin's long path.
- **Portable copies**: the skill copies for other AI tools, in
  `plugin/cli/src/specone/templates/skills/`.
- **Waive / accept**: the owner's two ways to close a finding without a fix
  (HUMAN-ONLY).
- **Prompt suggestion**: the command Claude Code offers in the prompt, taken
  from the reply's `Next:` line.
- **Cancelled**: the end state of a spec that will not be built; no move
  leaves it.

## Acceptance criteria

### HUMAN-COMMANDS-AC01: waive and accept take the name from git

- **Given** a project whose `git config user.name` is set
- **When** the owner runs `specone findings waive <ID> <finding>... --reason
  <text>` (with `--type <type>`, WAIVE-ONE-AC01) without `--by`
- **Then** each named finding is waived, and `waiver.by` in the `--json` output and in `review.sarif` is the
  trimmed git name, as with `--by "<that name>"`
- **And** when `--by` is missing or blank and there is no usable git name
  (unset, only spaces, no git repository, or git not found), the command
  exits 2 with a message that names `--by` with an example, and
  `review.sarif` is unchanged
- **And** a non-blank `--by` wins over the git name
- **And** every waive command the CLI prints (the `cli_command`
  of `specone next` for open blockers, and the hints in refusal messages)
  has no `--by`; the waive command keeps `--reason <text>` and has `--type <type>`

### HUMAN-COMMANDS-AC02: Skills never show a full CLI path to the human

- **Given** the skill texts in `plugin/skills/` and their portable copies
- **When** a skill asks the human to run approve or waive
- **Then** it tells the agent to show the `cli_command` from `specone
  next`, and, when `specone next` gives no matching command, to build it
  with the launcher `.specone/bin/specone`; with `! ` before it in Claude
  Code and without `!` in the portable copies
- **And** a test checks that no skill file or portable copy contains
  "write the CLI path in full", that each shown approve or waive
  command starts with `.specone/bin/specone` or `specone` (after `! ` in
  Claude Code), and that no shown waive command has `--by`

### HUMAN-COMMANDS-AC03: A cancelled spec names the next step

- **Given** a spec in `cancelled`
- **When** `specone next <ID>` runs
- **Then** `action` stays `cancelled`, `reason` contains "start a new
  spec", `command` is `/specone:spec <idea>` and `cli_command` is exactly
  `specone new <NEW-ID> --title "<title>"` (literal placeholders, never the
  cancelled spec's ID; with the launcher inside a project), and the text
  output prints one `run:` line
- **And** when `specone state set <ID> <state>` is refused because the spec
  is cancelled, it still exits 1 with the `not_allowed` refusal and adds
  one line `next: <cli_command>`; a forced move out of `cancelled` is
  still refused, and the state file is unchanged

## Constraints and non-goals

- `specone approve` is unchanged: it already takes the git name.
- `findings waive` still needs a reason the owner typed; the reason is never
  defaulted.
- A blank `--by` no longer fails when a git name exists, as in `specone
  approve`. The hook still refuses `findings waive` and `findings accept`
  run by an agent, with or without `--by` (HUMAN-ONLY-AC01).
- The agent rule to write that path out in full in the commands it runs
  itself stays (worded by HUMAN-NEXT-STEP-AC04).
- This spec amends HUMAN-ONLY-AC05 (D0056 item 1): the shown waive command
  has no `--by` and uses the launcher, not the full CLI path. HUMAN-ONLY
  gets a History line.
- For a cancelled spec, `command` and `cli_command` change from null to a
  string; the `specone.next/1` schema already allows both. This narrows
  HUMAN-NEXT-STEP's "does not change" to the schema (D0056 item 6).
- The waive step of `specone next` stays an agent step (`run:`), not a
  human-only one.
- From D0056 item 6, only the cancelled next step is here; the validate
  multi-app warning and the `.specone/reports/` ignore rule are in
  FIX-DEPS-INIT.

## Spec review

- 2026-12-20: Written from the v0.30.0 audit (owner choices D0056 items 1
  and 6).
- 2026-12-20: Spec review: 11 findings applied (new-ID placeholder, the
  CLI's own waive hints, HUMAN-ONLY-AC05 amend, AC01 edge cases, exact
  AC02 test, AC03 outputs, portable copies, glossary).

## History

- 2026-12-20: Draft.
- 2026-12-21: Done (full lane); change note changes/2026-12-21-human-commands.md.
- 2026-12-22: Constraint wording follows the new "Find the CLI" sentence (HUMAN-NEXT-STEP-AC04); meaning unchanged.
- 2026-12-23: Amended by OWNER-COMMANDS-AC04 (owner-approved with that spec): HUMAN-COMMANDS-AC02: owner steps show `owner_command` (the slash form in Claude Code), no `! `. AC text unchanged.
- 2026-12-23: HUMAN-COMMANDS-AC01 amended: WAIVE-ONE: findings accept removed; waive takes a reason type; waive takes several findings
- 2026-12-23: HUMAN-COMMANDS-AC02 amended: WAIVE-ONE: findings accept removed
- 2026-12-23: HUMAN-COMMANDS-AC01, HUMAN-COMMANDS-AC02 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-human-commands.md.
