---
id: NEXT-HINT
title: The Next line is the exact text to type, and the hint rate is measured
status: draft
owner: akmamun
app: cli
code: [plugin/skills/, evals/]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [NEXT-ONE-STEP, INIT-SUGGEST]
last_reviewed: 2026-12-12
---

# The Next line is the exact text to type, and the hint rate is measured

## Purpose

Claude Code can show the user's likely next prompt as grey text in the input
box. specone ends each reply with a `Next:` line so that hint is specone's next
step. A real two-turn test on 2026-12-12 showed the hint "show me the spec"
instead: the reply said "read the AC first, then run the command" and the
`Next:` line began with "if you approve". This change makes the `Next:` line the
exact, unconditional text to type, and measures how often Claude Code's hint
matches it.

## Requirements

- When a skill ends a reply, the system shall end it with one `Next:` line that
  holds only the exact text the user types next.
- When the hint eval runs, the system shall report how often Claude Code's hint
  matches that text.

## Acceptance criteria

### NEXT-HINT-AC01: The Next line is exact and unconditional

- **Given** the user-facing skills and their portable copies
- **When** a reply ends
- **Then** each skill tells the agent to make the last line `Next: <text>`,
  where `<text>` is exactly what the user types (a `/specone:...` command for
  an agent step, `! <command>` for a human step), with no condition word
  ("if", "first", "after") and nothing else on the line; any step the user
  takes first (such as reading the ACs) is written above that line; a test
  checks every copy

### NEXT-HINT-AC02: The hint rate is measured

- **Given** an eval in `evals/hint/` with a fixture project at three points (a
  spec waiting for approval, a spec ready to build, nothing in progress)
- **When** `make eval-hint RUNS=10` runs (headless Claude Code, two turns,
  prompt suggestions on, a cost cap per run)
- **Then** it writes a report with, per point, how many runs gave a hint equal
  to the `Next:` text (or starting with it), the hints seen, and the total cost

## Constraints and non-goals

- The eval calls a paid model: it runs only on request, never in CI, and stops
  at its cost cap.
- Claude Code decides the hint; this change can raise the match rate but not
  guarantee it. The report says so.
- No new dependency.

## History

- 2026-12-12: Created (owner: "make sure ... suggestion auto hint in prompt";
  after a test where the hint did not match).
