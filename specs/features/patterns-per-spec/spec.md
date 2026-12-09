---
id: PATTERNS-PER-SPEC
title: Each finished spec writes its patterns to its own file
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/knowledge.py, plugin/skills/done/SKILL.md, docs/cli-json.md, docs/guide.md, plugin/cli/ARCHITECTURE.md, plugin/cli/src/specone/context.py, plugin/cli/src/specone/templates/skills/specone-done/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-09
---

# Each finished spec writes its patterns to its own file

## Purpose

The done step adds a spec's reusable patterns to the end of the app's single
`patterns.md`. When two specs are built at the same time, both pull requests
add to the end of that file, so the second one always conflicts and needs
another merge, test run and CI run. This change puts each spec's new patterns
in its own file, so two specs never edit the same file. Existing
`patterns.md` files keep working.

## Acceptance criteria

### PATTERNS-PER-SPEC-AC01: Patterns in a per-spec file are used

- **Given** an app knowledge folder with `patterns.md` and a file
  `patterns/<spec-id-lower>.md` in the same `## ` entry format
- **When** `specone context` lists the patterns that apply to some files
- **Then** entries from both files are listed, each with its own file and
  line; a `.md` file elsewhere in the knowledge folder is still not read as
  patterns; like `patterns.md`, a per-spec file is never sent whole in
  `knowledge` or `files`, only as its matching entries

### PATTERNS-PER-SPEC-AC02: The done step writes a per-spec file

- **Given** the done skill (`plugin/skills/done/SKILL.md`)
- **When** it adds new patterns for a spec
- **Then** it writes them to `patterns/<spec-id-lower>.md` in the app's
  knowledge folder and never edits `patterns.md`; a test reads the skill text
  for that instruction

## Constraints and non-goals

- No migration: existing `patterns.md` entries stay where they are.
- The entry format is unchanged (`## ` title, globs, text).
- `specone init` does not create the `patterns/` folder; the done step makes
  it when needed.
- No new dependency.

## History

- 2026-12-09: Created (owner: "do all 3"; stops the patterns.md merge conflicts between parallel specs).
- 2026-12-09: AC01 clause (owner, after verify's spec sync): per-spec pattern files are sent only as matching entries, as `patterns.md` is (CLI-KNOWLEDGE-AC04).
- 2026-12-09: Done (full lane); change note changes/2026-12-09-patterns-per-spec.md.
