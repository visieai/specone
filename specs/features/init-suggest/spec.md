---
id: INIT-SUGGEST
title: specone init turns on Claude Code prompt suggestions
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/init.py, README.md, docs/install.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [SECRET-GUARD, HUMAN-NEXT-STEP]
last_reviewed: 2026-12-11
---

# specone init turns on Claude Code prompt suggestions

## Purpose

specone ends every reply with one `Next:` step (HUMAN-NEXT-STEP). Claude Code can
show the user's likely next prompt as grey text in the input box, accepted with
the right arrow or Tab, but only when prompt suggestions are on. The owner wants
this on by default, so the next step is one key away. `specone init` already
writes the project's `.claude/settings.json` (the secret-file deny rules); this
change also turns prompt suggestions on there, unless the project already chose.

## Acceptance criteria

### INIT-SUGGEST-AC01: init turns prompt suggestions on

- **Given** a project set up for Claude Code whose `.claude/settings.json` has
  no `promptSuggestionEnabled` key (or no such file)
- **When** `specone init` runs
- **Then** the file has `"promptSuggestionEnabled": true`, every other key is
  kept as it was, and the init report lists the change

### INIT-SUGGEST-AC02: An existing choice is kept

- **Given** a `.claude/settings.json` that already sets `promptSuggestionEnabled`
  (true or false), or a file that is not a JSON object or is a symlink
- **When** `specone init` runs
- **Then** that value and the file are left as they are (a file init cannot
  safely edit is reported as for the deny rules)

## Constraints and non-goals

- Only projects set up for Claude Code get the key; other tools are unchanged.
- Each person can still turn it off in `/config`; specone never sets the
  environment variable or user-level settings.
- The README and install guide say what it does and how to turn it off.
- No new dependency.

## History

- 2026-12-11: Created (owner: "by default ON").
- 2026-12-11: Done (quick lane); change note changes/2026-12-11-init-suggest.md.
