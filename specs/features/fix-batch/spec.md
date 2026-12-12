---
id: FIX-BATCH
title: Three small bugs from real use
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/cli/src/specone/tools.py, plugin/cli/src/specone/knowledge.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, INSTALL-ANY-TOOL, CLI-KNOWLEDGE]
last_reviewed: 2026-12-12
---

# Three small bugs from real use

## Purpose

Three bugs cost real time on 2026-12-11 and 2026-12-12. A build recorded its
review under the lens `spec` instead of `spec-compliance`: specone accepted it,
and the done step then failed again and again with a confusing message. Setting
up a project for Claude Code that already uses the specone plugin also wrote 11
copied skills, so every command showed twice. And a finished spec failed
`specone validate` because its old plan cited a line that later moved.

## Requirements

- When a finding names a lens specone does not know, the system shall refuse it
  and list the known lenses.
- When a project already enables the specone plugin for Claude Code, the system
  shall not write copied skills for Claude Code.
- When a finished spec's plan cites a line that no longer exists, the system
  shall warn instead of failing.

## Acceptance criteria

### FIX-BATCH-AC01: An unknown review lens is refused

- **Given** `specone findings add` input whose `lens` is not one specone knows
  (`spec-compliance`, `security`)
- **When** it runs
- **Then** it records nothing and exits 2 with the code `unknown_lens`, naming
  the wrong lens and the known ones

### FIX-BATCH-AC02: No copied skills next to the plugin

- **Given** a project whose `.claude/settings.json` enables `specone@specone`
- **When** `specone init --tools claude` runs
- **Then** it writes no skill copies into `.claude/skills`, keeps the settings
  work (deny rules, prompt suggestions), does not add `claude` to `tools`, and
  its report says the plugin provides the skills

### FIX-BATCH-AC03: Old plan citations do not fail finished specs

- **Given** a spec in `done` or `cancelled` whose `design.md` cites a
  `reuse:` line that no longer exists
- **When** `specone validate` runs
- **Then** it is the warning `plan_source_stale`, not the error
  `plan_source_missing`; specs still being planned or built keep the error

## Constraints and non-goals

- The new codes go in docs/cli-json.md (DOCS-MATCH-CLI).
- No new dependency.

## History

- 2026-12-12: Created (owner: "fix those bugs").
