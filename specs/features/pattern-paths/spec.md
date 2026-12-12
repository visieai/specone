---
id: PATTERN-PATHS
title: Patterns name the files they apply to
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/knowledge.py, plugin/skills/done/SKILL.md, docs/cli-json.md, plugin/agents/knowledge-curator.md, plugin/cli/src/specone/templates/skills/specone-done/SKILL.md, plugin/cli/src/specone/templates/skills/specone-done/references/knowledge-curator.md, plugin/cli/src/specone/templates/skills/specone-init/references/knowledge-curator.md, plugin/cli/src/specone/validate.py, specs/features/next-one-step/spec.md, specs/features/skill-trim/spec.md, specs/features/test-fast/spec.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-KNOWLEDGE, PATTERNS-PER-SPEC]
last_reviewed: 2026-12-11
---

# Patterns name the files they apply to

## Purpose

The specs audit (2026-12-11) found most pattern entries had `Paths` set to the
whole source tree (`plugin/cli/src/specone/**/*.py`), so `specone context` sent
almost every pattern to every spec: 23 entries for FAST-START, 2 of them its
own. The data was fixed by hand; this change stops it coming back.

## Acceptance criteria

### PATTERN-PATHS-AC01: A whole-tree pattern glob is warned about

- **Given** a pattern entry whose `Paths` glob matches more than 10 files of the
  project
- **When** `specone validate` runs
- **Then** it warns `pattern_paths_broad` with the pattern file, line and how
  many files the glob matches

### PATTERN-PATHS-AC02: The done step writes narrow paths

- **Given** the done skill and the knowledge-curator agent (and their portable
  copies)
- **When** they write a pattern entry
- **Then** they tell the agent to list in `Paths` only the files the pattern is
  about, never a whole folder tree; a test checks every copy

## Constraints and non-goals

- `specone context` selection is unchanged (CLI-KNOWLEDGE-AC04); only data and
  a warning change. The new warning code goes in docs/cli-json.md.
- No new dependency.

## History

- 2026-12-11: Created from the v0.19.0 pilot tests and optimization audits (owner: "go").
- 2026-12-11: Done (full lane); change note changes/2026-12-11-pattern-paths.md.
