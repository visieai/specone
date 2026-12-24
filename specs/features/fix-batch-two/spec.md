---
id: FIX-BATCH-TWO
title: Small fixes and improvements found while building v0.22.0
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, plugin/skills/done/SKILL.md, plugin/cli/src/specone/templates/skills/specone-done/SKILL.md, docs/schemas/testrun-1.schema.json, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-help/SKILL.md, plugin/cli/src/specone/templates/skills/specone-implement/SKILL.md, plugin/cli/src/specone/templates/skills/specone-init/SKILL.md, plugin/cli/src/specone/templates/skills/specone-plan/SKILL.md, plugin/cli/src/specone/templates/skills/specone-review/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/SKILL.md, plugin/cli/src/specone/templates/skills/specone-status/SKILL.md, plugin/cli/src/specone/templates/skills/specone-verify/SKILL.md, plugin/skills/fix/SKILL.md, plugin/skills/help/SKILL.md, plugin/skills/implement/SKILL.md, plugin/skills/init/SKILL.md, plugin/skills/plan/SKILL.md, plugin/skills/review/SKILL.md, plugin/skills/security/SKILL.md, plugin/skills/spec/SKILL.md, plugin/skills/status/SKILL.md, plugin/skills/verify/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [INSTALL-ANY-TOOL, DONE-LEAN, NEXT-HINT, SKILL-DONE]
last_reviewed: 2026-12-24
---

# Small fixes and improvements found while building v0.22.0

## Purpose

Building FIX-BATCH, DONE-LEAN and NEXT-HINT (v0.22.0) turned up four small
problems and one improvement (AC05) that no spec covered. None changes what a
user asks specone to do;
each makes an existing behavior correct, clearer or cheaper.

## Requirements

- When `specone testrun --skip-proven` is used with a phase other than
  `verify`, the system shall refuse it before looking for a test command.
- When a skill shows a command in a code span, the system shall keep the
  whole command on one line.
- When a test class reuses another test class's helpers, the system shall not
  run the other class's tests again.
- When the NEXT-HINT test checks that the human step names Claude Code, the
  system shall check the closing Next rule sentence only.
- When `specone testrun` prints either a run or a skip result, its schema
  shall require exactly one of the two shapes.

## Glossary

- **Portable copy**: a `specone-*` `SKILL.md` rendered for tools other than
  Claude Code.
- **Split code span**: an inline code span that opens on one line and closes
  on a later line.
- **Closing Next rule sentence**: the sentence in a user skill that tells the
  agent how to write the `Next:` line.
- **Helper base class**: a test class that holds shared helpers and defines no
  `test_` methods.

## Acceptance criteria

### FIX-BATCH-TWO-AC01: The phase rule comes first

- **Given** an app with no test command
- **When** `specone testrun <id> --phase red --skip-proven` runs
- **Then** it exits 2 with the usage error that `--skip-proven` works with
  `--phase green` or `verify` only, does not report a missing test command,
  and records no run

### FIX-BATCH-TWO-AC02: Shown commands stay on one line

- **Given** the done skill and its portable copy
- **When** they are read
- **Then** no inline code span in the done skill or its portable copy opens
  on one line and closes on a later line, and a test checks every skill under
  `plugin/skills/` and every portable copy under
  `plugin/cli/src/specone/templates/skills/` for split code spans

### FIX-BATCH-TWO-AC03: Shared test helpers do not rerun tests

- **Given** the DONE-LEAN AC01 tests that reuse the HARDENING review helpers
- **When** the test suite runs
- **Then** each HARDENING-AC03 test ID appears exactly once in the collected
  test list, and the DONE-LEAN AC01 test class gets the review helpers from a
  helper base class, not from the HARDENING-AC03 test class

### FIX-BATCH-TWO-AC04: The Claude Code check reads the right sentence

- **Given** the NEXT-HINT test for the human step
- **When** it checks the words "in Claude Code"
- **Then** it checks "in Claude Code" in the closing Next rule sentence only
  (the sentence starting "Always end every reply"), so a skill where only an
  earlier sentence of the paragraph says "in Claude Code" fails the test

### FIX-BATCH-TWO-AC05: The testrun schema requires exactly one shape

- **Given** the test schema checker (`plugin/cli/tests/schema_check.py`) and
  `docs/schemas/testrun-1.schema.json`
- **When** a `specone.testrun/1` payload is checked
- **Then** the checker supports `oneOf`; the schema accepts a payload with
  `run` and no `skipped` or `proof`, and one with `skipped` and `proof` and no
  `run`; it refuses a payload with `run` and `skipped` or `proof`, one with
  `skipped` but no `proof` (or the reverse), and one with none of the three

## Constraints and non-goals

- No new dependency.
- AC01 amends DONE-LEAN-AC02's order of checks only; the rules stay the same.
- Non-goal: restoring a file deleted from a placed skill folder; a changed copy
  is a conflict and is never overwritten (INSTALL-ANY-TOOL); considered and
  rejected for this batch on 2026-12-14.
- Non-goal: a hint-rate eval (docs/proposals/2026-12-14-hint-eval.md).

## History

- 2026-12-14: Created from the v0.22.0 build follow-ups (owner: "fix those in
  next version").
- 2026-12-14: Spec review applied: item count, Glossary, testable Thens for
  AC01-AC05, portable done copy in `code:`, Requirement 5 narrowed.
- 2026-12-14: Done (full lane); change note changes/2026-12-14-fix-batch-two.md.
- 2026-12-23: AC01: GREEN-ONCE-AC01 made `--skip-proven` work with `--phase green`, so the unsupported phase is now `red` and the usage error names green or verify.
- 2026-12-23: FIX-BATCH-TWO-AC01 amended: AC text aligned with the code after the v0.32 integration (merge fixes, 2026-12-23)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-fix-batch-two.md.
