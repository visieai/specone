---
id: SKILL-TRIM
title: A quick build reads less skill text
status: active
owner: akmamun
app: cli
code: [plugin/skills/]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [SKILL-IMPLEMENT, SKILL-VERIFY, SKILL-DONE]
last_reviewed: 2026-12-11
---

# A quick build reads less skill text

## Purpose

The skills audit (2026-12-11) measured about 25K tokens of skill and agent text
per quick-lane build. Much of it is full-lane or failure-only detail that a
quick build never uses (task handoffs, design steps, failure loops). This change
moves that detail into part files read only when needed.

## Acceptance criteria

### SKILL-TRIM-AC01: The quick-lane route reads at least 20% less

- **Given** the skill files a quick-lane build reads in the main session
  (spec, implement, review, verify, done, without parts read on demand)
- **When** their size is measured
- **Then** it is at least 20% smaller than in v0.19.0, and a test fails when the
  route grows back above the new size by more than 10%

### SKILL-TRIM-AC02: Moved text is still read when it is needed

- **Given** the moved full-lane and failure-only text
- **When** a full-lane build runs, or a check fails
- **Then** the skill tells the agent to read the matching part file at that
  point, every moved rule is in exactly one place, and all existing skill-text
  tests pass (updated to read the part file where the text moved)

## Constraints and non-goals

- No behaviour change: the same steps, rules and CLI calls in every lane.
- The common blocks every SKILL.md must hold (PLUGIN-BASE-AC06) stay.
- Read the current Claude Code skills docs before editing skill files.
- No new dependency.

## History

- 2026-12-11: Created from the v0.19.0 pilot tests and optimization audits (owner: "go").
