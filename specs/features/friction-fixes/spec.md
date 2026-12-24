---
id: FRICTION-FIXES
title: Small fixes from the second backend pilot
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/trace.py, plugin/cli/src/specone/context.py, plugin/skills/implement/SKILL.md, plugin/cli/src/specone/templates/skills/specone-implement/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-CORE]
last_reviewed: 2026-12-24
---

# Small fixes from the second backend pilot

## Purpose

The second backend pilot on 0.18.0 (docs/research/pilot-backend-2026-12-10.md)
found small friction: `specone trace` counted one test twice, the next step for
a spec in verifying said only "continue from verifying", and the implement skill
did not say how to get a valid red run when the code under test does not exist
yet.

## Acceptance criteria

### FRICTION-FIXES-AC01: A test is counted once

- **Given** a test function whose `def` line and a comment line inside it both
  name the same AC ID
- **When** `specone trace` lists the tests of that AC
- **Then** the test appears once, at its `def` line

### FRICTION-FIXES-AC02: The verifying step says what happens next

- **Given** a spec in `verifying`
- **When** `specone next <ID>` prints text
- **Then** the reason names the step `specone next` gives in `step`: run the
  review when `step` is `review`, else verify (tests, lint, typecheck and the
  spec check), so the text and the JSON agree

### FRICTION-FIXES-AC03: The implement skill explains a valid red run

- **Given** the implement skill and its portable copies
- **When** tests import code that does not exist yet
- **Then** the skill tells the agent to import inside the test (or add a stub
  that fails), because an import error at file level is a collection error,
  not a valid red run; a test checks every copy

## Constraints and non-goals

- `specone trace --json` keeps its schema; only duplicate entries go.
- No new dependency.

## History

- 2026-12-10: Created from pilot friction 5, 6 and 8 (owner: "do all").
- 2026-12-11: Done (full lane); change note changes/2026-12-11-friction-fixes.md.
- 2026-12-23: FRICTION-FIXES-AC02 amended: the reason follows `step`, so text and JSON agree (v0.32 next-step check).
- 2026-12-23: FRICTION-FIXES-AC02 amended: v0.32 next-step check (2026-12-23): AC follows WAIVE-ONE; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-friction-fixes.md.
