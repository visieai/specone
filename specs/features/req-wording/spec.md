---
id: REQ-WORDING
title: validate warns about requirements not in the standard form
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/validate.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-VALIDATE]
last_reviewed: 2026-12-12
---

# validate warns about requirements not in the standard form

## Purpose

docs/spec-format.md asks each requirement to read "When <trigger>, the system
shall <response>." Nothing checks it, so drafts drift from the form; on
2026-12-12 two new specs had no Requirements section and one had a vague
"should". This change makes `specone validate` warn about it.

## Requirements

- When a spec that is not done or cancelled has a requirement line not in the
  form "When/While/If/Where <trigger>, the system shall <response>", the system
  shall warn `requirement_form`.

## Acceptance criteria

### REQ-WORDING-AC01: A requirement in another form is warned about

- **Given** a spec in `draft`, `spec_review` or later but not `done` or
  `cancelled`, whose Requirements has a line (joined over wrapped lines) that
  does not start with When, While, If or Where, or has no "the system shall"
- **When** `specone validate` runs
- **Then** it warns `requirement_form` with the file and line; a line in the
  form gives no warning

### REQ-WORDING-AC02: Old specs are left alone

- **Given** a `done` or `cancelled` spec with requirements in another form
- **When** `specone validate` runs
- **Then** it gives no `requirement_form` warning

## Constraints and non-goals

- A warning, never an error. The code goes in docs/cli-json.md.
- No new dependency.

## History

- 2026-12-12: Created (owner: "add all 4").
