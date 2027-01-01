---
id: CLAIM-DONE
title: A finished spec shows no stalled build
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/claims.py, CHANGELOG.md, docs/cli-json.md]
tests: [plugin/cli/tests/test_claims.py]
depends_on: [SPEC-CLAIM, FIX-BATCH-FOUR]
last_reviewed: 2027-01-01
---

# A finished spec shows no stalled build

## Purpose

`specone status` warns when a spec is being built in another folder, or when
that build has stalled. Today it can give this warning for a spec that is
already done. Running the tests of a done spec opens its build record again, and
nothing closes it. The warning then stays, even after the folder is deleted. A
false warning teaches people to ignore the real ones.

## Users and scenarios

- A developer finishes a spec, then runs its tests once more in the same
  worktree. The worktree is removed later. `specone status` in the main folder
  stays quiet about that spec.
- A developer upgrades specone. A false warning left by the older version goes
  away by itself.

## Requirements

- When a test run or a handoff happens for a spec that is done or cancelled, the
  system shall not record an active build for it.
- While a spec is done or cancelled, the system shall show no build activity
  for it.

## Acceptance criteria

### CLAIM-DONE-AC01: A finished spec never shows a build

- **Given** a spec in state `done` or `cancelled`, and a second worktree of the
  same repository
- **When** `specone testrun <ID>` or `specone handoff <ID>`, also with
  `--takeover`, runs for it in one worktree
- **Then** `specone status` and `specone next <ID>` in the other worktree show
  no build activity and no `build_elsewhere` warning for it, as text and with
  `--json`
- **And** the same holds for an open build record that an older specone version
  left behind for a finished spec, also when its folder no longer exists
- **And** the output and exit code of the test run itself are otherwise as
  before

### CLAIM-DONE-AC02: A spec that is built again shows its build again

- **Given** a finished spec that is reopened and reaches `implementing` again
- **When** `specone status` runs in another worktree
- **Then** it shows the build with its folder and branch and the
  `build_elsewhere` warning, as for any spec being built
- **And** a spec whose state cannot be read is treated as not finished, so its
  build record is still shown

## Constraints and non-goals

- No new command, flag, setting or dependency.
- The build record only informs; it still blocks nothing.
- Amends SPEC-CLAIM-AC01 (a test run of a finished spec records no build) and
  SPEC-CLAIM-AC04 (a takeover of one does not either).
- Non-goal: deleting old record files.

## Glossary

- **Build record**: the note of who builds a spec, in which folder and branch
  (the "claim" of SPEC-CLAIM). It is local and never committed.
- **Finished**: in state `done` or `cancelled`.

## Open questions

## History

- 2027-01-01: Created.
- 2027-01-01: Done (full lane); change note changes/2027-01-01-claim-done.md.
