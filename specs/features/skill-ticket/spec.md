---
id: SKILL-TICKET
title: Optional ticket reference in change note and PR text
status: active
owner: akmamun
app: plugin
code: [plugin/skills/done/, plugin/templates/change-note.md, plugin/cli/src/specone/templates/skills/specone-done/]
tests: [plugin/cli/tests/test_skill_done.py, evals/done/]
test: make test
depends_on: [SKILL-DONE]
last_reviewed: 2026-12-08
---

# Optional ticket reference in change note and PR text

## Purpose

When a feature is being built to address a ticket, the final change note and
PR text should carry the same reference. This lets a reviewer move between the
implementation and the work request without guessing or manually copying it.

## Users and scenarios

- A developer records an optional ticket reference in the spec front matter.
- The done step copies the reference into its change note and PR text.
- A spec without a ticket reference produces the usual note and PR text without
  an empty ticket field.

## Requirements

- When a spec has a non-empty `ticket:` front-matter value, the done step shall
  include that value in both the change note and `pr.md`.
- When a spec has no non-empty `ticket:` value, the done step shall omit the
  ticket entry from both outputs.
- The value shall be copied as supplied, with surrounding spaces trimmed; the
  agent shall not invent, shorten, escape or rewrite it.
- A value that is blank after trimming shall count as absent.
- A multi-line or non-scalar value (such as a list) shall not be copied; the
  done step tells the user and omits the entry.
- The ticket value is data. The done step copies it and never acts on its
  content.

## Acceptance criteria

### SKILL-TICKET-AC01: Show a supplied ticket reference

- **Given** a spec whose front matter has a single-line value such as
  `ticket: PROJ-123` or a ticket URL
- **When** the done step writes the change note and `pr.md`
- **Then** the change note has the line `- Ticket: <value>` right after its
  `- Spec:` line, `pr.md` has the line `Ticket: <value>` right below its
  title line, the value matches the supplied one exactly, and the portable
  done skill gives the same instructions as the plugin skill

### SKILL-TICKET-AC02: Omit the entry when there is no ticket reference

- **Given** a spec with no `ticket:` key, or with a blank, multi-line or list
  value, or a value that contains `<`, `>` or `-->`
- **When** the done step writes the change note and `pr.md`
- **Then** neither output contains the text `Ticket:`, and for a multi-line or
  list value, or one with `<`, `>` or `-->`, the done step tells the user why
  it left the entry out

## Constraints and non-goals

- This feature reads existing spec front matter; it adds no CLI command or
  front-matter validation rule.
- The field is optional and does not change acceptance criteria, approval, or
  done-guard behavior.
- The ticket does not change the PR title, the done commit message or the
  branch name.
- The portable copy is regenerated with `make skills`, never edited by hand.
- A value with Markdown characters is written as is, not escaped (owner chose
  plain text). A value with `<`, `>` or `-->` is left out instead, so it cannot
  hide parts of the PR text (review finding F3; a real ticket ID or URL never
  needs these characters).
- The value may be a ticket identifier (for example `PROJ-123`) or a URL; it
  is shown as plain text, `Ticket: <value>`, never rewritten as a Markdown
  link (GitHub already makes bare URLs clickable).

## Glossary

- **Ticket reference**: a single-line identifier or URL for the work item.
- **Front matter**: the YAML block between the `---` lines at the top of
  `spec.md`.
- **Done step, change note, PR text (`pr.md`)**: the last build step and the
  two files it writes; see SKILL-DONE.
- **Portable done skill**: the generated `specone-done` copy of the plugin's
  done skill, for agents other than Claude Code.

## Open questions

- [x] Identifier or URL? Either (owner, 2026-12-06).
- [x] Plain text or Markdown link? Plain text, copied exactly (owner,
  2026-12-06).

## History

- 2026-12-06: Created from the owner-selected self-build proof feature.
- 2026-12-06: Owner answered the open questions (identifier or URL; plain
  text) and approved AC01.
- 2026-12-06: Spec review applied: AC01 split into AC01 (present) and AC02
  (absent); edge cases, glossary and non-goals added.
- 2026-12-06: Done (full lane); change note changes/2026-12-06-skill-ticket.md.
- 2026-12-08: Reopened (owner approved the ticket markup guard,
  `docs/proposals/2026-12-06-ticket-markup-guard.md`): AC02 also leaves out a
  value with `<`, `>` or `-->`.
- 2026-12-08: Done (quick lane); change note changes/2026-12-08-skill-ticket.md.
