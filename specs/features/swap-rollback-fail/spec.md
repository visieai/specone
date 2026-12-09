---
id: SWAP-ROLLBACK-FAIL
title: init says where the old skill copy is when a swap and its undo both fail
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/tools.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [SKILL-UPGRADE]
last_reviewed: 2026-12-09
---

# init says where the old skill copy is when a swap and its undo both fail

## Purpose

When `specone init` updates a skill copy (SKILL-UPGRADE) it swaps the new
copy in and, if that fails, puts the old copy back. If putting it back also
fails, the skill's folder is left empty and the old copy is only in the hidden
staging folder (review finding F14 of SKILL-UPGRADE). The spec does not say
what happens then. This change makes that case safe and clear.

## Acceptance criteria

### SWAP-ROLLBACK-FAIL-AC01: A double failure says how to restore

- **Given** a skill copy being updated, where the swap fails and putting the
  old copy back fails too
- **When** `specone init` runs
- **Then** it exits 1, keeps the hidden staging folder (old and new copies),
  and its error, in text and in `--json`, names the skill, the staging folder
  relative to the project, the folder holding the old copy, the exact move
  that restores it, and the skills already updated in this run

### SWAP-ROLLBACK-FAIL-AC02: The broken skill is never silently recreated

- **Given** the state left by that double failure (the skill folder missing
  or empty, its staging folder present)
- **When** `specone init` runs again
- **Then** it does not write that skill; it reports a conflict naming the
  leftover staging folder and the restore step, and other skills are handled
  as usual

## Constraints and non-goals

- Adds to SKILL-UPGRADE's rollback rule; single failures behave as today.
- Tests cause the failures by patching file moves; no real disk errors.
- No new dependency.

## History

- 2026-12-09: Created (owner: "draft all" follow-ups after v0.17.0).
- 2026-12-09: Spec review applied: what is new named, missing-folder case, second run never recreates the skill, depends on SKILL-UPGRADE.
- 2026-12-09: Done (quick lane); change note changes/2026-12-09-swap-rollback-fail.md.
