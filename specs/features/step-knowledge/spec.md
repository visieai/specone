---
id: STEP-KNOWLEDGE
title: Each build step gets only the knowledge it uses
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/context.py, plugin/skills/]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-CONTEXT, SPEC-CLAIM]
last_reviewed: 2026-12-12
---

# Each build step gets only the knowledge it uses

## Purpose

`specone context` sends the same knowledge files to every build step. A test
writer gets the dependency policy and the product notes; an implementer gets
the whole architecture text. Only the reviewer has a smaller bundle
(`--role review`, CLI-CONTEXT-AC08). The 2026-12-11 audit measured 1-2K tokens
per step spent on files the step does not use. This change gives each step its
own bundle.

## Requirements

- When a skill asks for a step's context with `--role <step>`, the system shall
  include only the knowledge files that step uses.

## Acceptance criteria

### STEP-KNOWLEDGE-AC01: Each step has its own bundle

- **Given** `specone context <ID> --role plan|test|implement|review|verify`
- **When** it runs
- **Then** `knowledge` and `files` hold only that role's files, as documented
  in docs/cli-json.md (for example `test` gets stack.md, conventions and the
  matching module files, not the dependency policy or product notes), and
  `estimated_tokens` counts only them; `--role review` keeps today's bundle

### STEP-KNOWLEDGE-AC02: The skills ask for their role

- **Given** the plan, implement, review and verify skills and their portable
  copies
- **When** a step starts an agent
- **Then** the skill passes that step's `--role`; without `--role` the context
  is unchanged; a test checks every copy

## Constraints and non-goals

- Additive: `--role` gains values; no field is removed (docs/contract.md).
- No new dependency.

## History

- 2026-12-12: Created (owner: "add all 4").
