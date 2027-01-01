---
id: SPEC-CLAIM
title: specone shows who is building a spec and warns about parallel or stalled builds
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/status.py, docs/cli-json.md, docs/guide.md, docs/schemas/handoff-1.schema.json, docs/schemas/move-1.schema.json, docs/schemas/next-1.schema.json, docs/schemas/status-1.schema.json, docs/schemas/testrun-1.schema.json, plugin/cli/src/specone/claims.py, plugin/cli/src/specone/state.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-WORKFLOW, CLI-CONTEXT, NEXT-ONE-STEP]
last_reviewed: 2026-12-17
---

# specone shows who is building a spec and warns about parallel or stalled builds

## Purpose

On 2026-12-12 one AI tool started building a spec in the main checkout and
stopped; ten hours later another tool took it over in a second worktree of the
same repository. specone could not show that a build was already running, where,
or that it had stalled, so the takeover had to be found and written up by hand,
and the two tools could have built the same spec at once. This change records
who is building a spec and warns about parallel and stalled builds. It only
informs; it never blocks or deletes anything.

## Requirements

- When a spec's build starts or records a run, the system shall record the
  build's folder, branch, tool and time in a place every worktree of the
  repository can read.
- When a build of the same spec is active in another folder or branch, the
  system shall warn and name it.
- When a recorded build has had no activity for the stall time, the system shall
  show it as stalled.
- When `specone handoff <ID>` takes over a build, the system shall record the
  takeover.

## Acceptance criteria

### SPEC-CLAIM-AC01: The active build is recorded and shown

- **Given** a spec moved to `planned` or `implementing`, or a `specone testrun`
  of it
- **When** it happens
- **Then** specone records the folder, branch, tool (from `--by`, else
  `unknown`) and time in the repository's git common directory (shared by all
  its worktrees), and `specone status` and `specone next <ID>` show them

### SPEC-CLAIM-AC02: A parallel build is warned about

- **Given** a recorded active build of a spec in one folder or branch
- **When** specone records activity for the same spec from another folder or
  branch, or `specone next <ID>` runs there
- **Then** it warns `build_elsewhere` naming the other folder, branch, tool and
  last activity, and the next step suggests waiting or taking over with
  `specone handoff <ID> --takeover`

### SPEC-CLAIM-AC03: A stalled build is shown

- **Given** a recorded build with no activity for longer than `[agents]
  stall_hours` (default 6)
- **When** `specone status` or `specone next` runs
- **Then** the build is shown as stalled with its last activity time

### SPEC-CLAIM-AC04: A takeover is recorded

- **Given** a stalled or other active build
- **When** the owner or an agent runs `specone handoff <ID> --takeover`
- **Then** the record moves to the current folder and branch, the old build is
  listed as handed over (who, when), and the handoff note says so

## Constraints and non-goals

- Information only: no command is blocked or refused because of a claim.
- Separate clones on other machines see only pushed branches; this change covers
  worktrees of one repository.
- The claim record is local runtime data (never committed); `state.json` is
  unchanged.
- New codes go in docs/cli-json.md; `stall_hours` goes in the settings table.
- No new dependency.

## History

- 2026-12-12: Created (owner: "yes", after a stalled build was taken over by
  hand).
- 2026-12-17: Done (full lane); change note changes/2026-12-17-spec-claim.md.
- 2026-12-20: SPEC-CLAIM-AC01 and SPEC-CLAIM-AC04 amended by FIX-BATCH-FOUR-AC01 (owner approval of FIX-BATCH-FOUR, D0034).
- 2027-01-01: Amended by CLAIM-DONE: SPEC-CLAIM-AC01: a `specone testrun` of a spec in state `done` or `cancelled` records no build. AC text unchanged.
- 2027-01-01: Amended by CLAIM-DONE: SPEC-CLAIM-AC04: a takeover records no build when the spec is `done` or `cancelled` in the current folder (owner, 2027-01-01). AC text unchanged.
