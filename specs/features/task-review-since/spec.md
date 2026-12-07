---
id: TASK-REVIEW-SINCE
title: The task-review guard counts only tasks of this build
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py]
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, CLI-WORKFLOW]
last_reviewed: 2026-12-07
---

# The task-review guard counts only tasks of this build

## Purpose

In the full lane, a spec may leave `implementing` only when every finished
code task but the last has a task review (CLI-FINDINGS-AC05). The guard
counts every ticked task in `design.md`. Specs built before task reviews
existed have ticked tasks without task commits. Those tasks can never get a
task review, so every later fix to such a spec is refused with
`task_review_missing`, and only a forced move gets it out (project review
item A11, docs/proposals/2026-12-06-project-review.md). This spec makes the
guard count only the tasks of the current build: those with a task commit
since the build started.

## Users and scenarios

- An older spec is reopened for a fix. Its old tasks 1.1 to 5.0 have no
  task commits. The fix adds task 6.1. Leaving `implementing` is not
  refused for the old tasks.

## Requirements

- When a spec leaves `implementing` in the full lane, the system shall need
  a task review only for this build's code tasks, except the last of them.

## Acceptance criteria

### TASK-REVIEW-SINCE-AC01: Old tasks do not count

- **Given** a full-lane spec without a host plan in `implementing`, whose
  ticked code tasks 1.1 to 5.0 have no task commit in this build, and
  either no other code task or one code task 6.1 with a task commit in
  this build
- **When** it moves to `reviewing` or `verifying`
- **Then** the move is not refused with `task_review_missing`

### TASK-REVIEW-SINCE-AC02: This build's tasks still need reviews

- **Given** a full-lane spec without a host plan, with 2 or more code tasks
  that have a task commit in this build
- **When** it moves to `reviewing` or `verifying`
- **Then** it is refused with the forceable `task_review_missing` naming
  every such task but the last that has no task review; open task-review
  blockers and majors refuse the move whatever build recorded them, as in
  CLI-FINDINGS-AC05

### TASK-REVIEW-SINCE-AC03: A return from blocked keeps the build

- **Given** a spec that went `implementing` -> `blocked` -> `implementing`
  after task commits for tasks 1.1 and 1.2
- **When** it moves to `reviewing`
- **Then** task 1.1 still needs a task review (the build did not restart)

## Constraints and non-goals

- This spec narrows the guard of CLI-FINDINGS-AC05 (owner plan C.6) to the
  current build; CLI-FINDINGS gets a History line.
- A move back from `reviewing` or `verifying` to `implementing` for a fix
  starts a new build: only the fix's tasks then need task reviews.
- "The last" is the last of this build's code tasks in `design.md` order;
  the end review covers it.
- A task commit counts when its committer date is at or after the moment
  the build started. A build start that cannot be read, or lies in the
  future, counts every task commit reachable from HEAD (stricter, never
  weaker). A rebased or cherry-picked commit gets a new committer
  date and counts as this build's.
- A task ticked in `design.md` without a task commit in this build is not
  counted; the `Task:` line stays the only evidence of a task, as in
  CLI-FINDINGS-AC05.
- Non-goal: changing `findings scope --task` or how task reviews are
  recorded.
- No new dependency.

## Glossary

- **Full lane:** the build path with a plan, task reviews and an end
  review; the quick lane skips the plan.
- **Build:** the time since the spec last entered `implementing` from a
  state other than `blocked` (the same point the red/green guard uses,
  CLI-WORKFLOW).
- **Task commit:** a commit for one `design.md` task: subject scope
  `(<ID>)` and a `Task: <N>` line (docs/spec-format.md).
- **Task review:** a review of one task's commits, recorded with
  `specone findings add --task <N>`.
- **Code task:** a `design.md` task that is not a "write failing tests"
  task.
- **Host plan:** a plan written by another tool (Spec Kit, Superpowers)
  that `design.md` points to.
- **Forced move:** a `specone state set ... --force --note` that overrides a
  forceable refusal; it is logged.

## Open questions

## History

- 2026-12-07: Created (owner: "do", gate G1, project review item A11).
- 2026-12-07: Spec review findings applied: mixed old and new tasks
  (AC01), host plan (AC02), build defined and a blocked return kept
  (AC03), rebase note corrected, ticked tasks without commits named,
  old-build findings still block, glossary.
- 2026-12-07: Review: an unreadable or future build start counts every task
  commit (Constraints; no AC change).
