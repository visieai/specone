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

In the full lane, leaving `implementing` needs a task review for every
finished code task but the last (owner plan C.6). The guard counts every
ticked task in `design.md`. A spec built before specone had task reviews
has ticked tasks with no task commits; they can never be reviewed. So every
later fix to such a spec is refused with `task_review_missing`, and only a
forced move gets it out (project review item A11). This spec makes the
guard count only the tasks finished in the current build: those with a task
commit since the spec last entered `implementing`.

## Users and scenarios

- An older spec is reopened for a fix. Its old tasks 1.1 to 5.0 have no
  task commits. The fix adds task 6.1. Leaving `implementing` is not
  refused for the old tasks.

## Requirements

- When a spec leaves `implementing` in the full lane, the system shall need
  a task review only for code tasks with a task commit made since the spec
  last entered `implementing`, except the last of them.

## Acceptance criteria

### TASK-REVIEW-SINCE-AC01: Old tasks do not count

- **Given** a full-lane spec in `implementing` whose ticked code tasks have
  no task commit since it last entered `implementing` (older builds, or no
  task commits at all)
- **When** it moves to `reviewing` or `verifying`
- **Then** the move is not refused with `task_review_missing` for those
  tasks

### TASK-REVIEW-SINCE-AC02: This build's tasks still need reviews

- **Given** a full-lane spec with 2 or more code tasks that have a task
  commit (subject scope `(<ID>)`, a `Task: <N>` line) dated at or after the
  spec last entered `implementing`
- **When** it moves to `reviewing` or `verifying`
- **Then** it is refused with the forceable `task_review_missing` naming
  every such task but the last that has no task review; open task-review
  blockers and majors still refuse the move as before

## Constraints and non-goals

- This spec narrows the guard of CLI-FINDINGS (task reviews, owner plan
  C.6) to the current build; CLI-FINDINGS gets a History line.
- "The last" is the last of this build's code tasks in `design.md` order;
  the end review covers it.
- A commit's date is its committer date; a commit whose date is older than
  the move into `implementing` (for example a rebased one) does not count.
- Non-goal: changing `findings scope --task` or how task reviews are
  recorded.
- No new dependency.

## Glossary

- **Task commit:** a commit for one `design.md` task: subject scope
  `(<ID>)` and a `Task: <N>` line (docs/spec-format.md).
- **Task review:** a review of one task's commits, recorded with
  `specone findings add --task <N>`.
- **Code task:** a `design.md` task that is not a "write failing tests"
  task.

## Open questions

## History

- 2026-12-07: Created (owner: "do", gate G1, project review item A11).
