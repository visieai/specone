---
id: INIT-NUDGE
title: specone init adds a rule that points feature work to specone
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/init.py, plugin/cli/src/specone/tools.py, plugin/cli/src/specone/templates/AGENTS.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-INIT, INSTALL-ANY-TOOL]
last_reviewed: 2026-12-12
---

# specone init adds a rule that points feature work to specone

## Purpose

After specone is installed, a user who types "add password reset" may get code
with no spec: Claude Code starts `/specone:spec` only when it chooses to, and
Claude Code reads `AGENTS.md` only when the project has no `CLAUDE.md`. In the
pilots a one-line rule was added to `CLAUDE.md` by hand ("for feature work,
suggest `/specone:spec`"). This change makes `specone init` add that rule.

## Requirements

- When `specone init` sets a project up for Claude Code, the system shall add a
  marked specone rule to the project's `CLAUDE.md`.
- When `specone init` writes the specone section of `AGENTS.md`, the system
  shall include the same rule.
- When the project turned the rule off, the system shall not add it.

## Acceptance criteria

### INIT-NUDGE-AC01: CLAUDE.md gets the rule

- **Given** a project set up for Claude Code (the plugin enabled in
  `.claude/settings.json`, `--tools claude`, or an existing `.claude/` folder)
- **When** `specone init` runs
- **Then** `CLAUDE.md` holds a block between `<!-- specone:rule -->` and
  `<!-- /specone:rule -->` saying: for a new feature or a behaviour change,
  start with `/specone:spec <idea>`; for a bug, `/specone:fix <bug>`; small
  edits (typos, renames, docs) need no spec; the file is created when missing,
  the rest of an existing file is kept as it was, and a re-run replaces only
  the text between the markers

### INIT-NUDGE-AC02: AGENTS.md has the same rule

- **Given** the specone section that `specone init` writes in `AGENTS.md`
- **When** it is written
- **Then** it holds the same rule in the tool-neutral form (the skills
  `specone-spec` and `specone-fix`)

### INIT-NUDGE-AC03: The rule can be turned off

- **Given** `[init] rule = false` in `.specone/config.toml`
- **When** `specone init` runs
- **Then** it adds no rule block, leaves an existing block as it is, and its
  report says the rule is off

## Constraints and non-goals

- The rule only suggests; it never blocks a prompt or a small edit.
- `[init] rule` goes in the settings table of the guide; the new report text is
  documented in docs/cli-json.md if it adds a code.
- No new dependency.

## History

- 2026-12-12: Created (owner: "when anyone writes a prompt after install, does
  specone suggest using it?").
