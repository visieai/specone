# Design: The task-review guard counts only tasks of this build (TASK-REVIEW-SINCE)

## Host plan

None.

## Approach

`workflow.committed_tasks` gets an optional `since` (an ISO time): it then
passes `--since=<time>` to `git log`, which compares the committer date. The
guard in `findings.py` finds the build start with
`workflow.implementing_start(state)` (a return from `blocked` keeps the
build, AC03) and takes the `at` of that history entry. It then counts only
code tasks whose ids are in `committed_tasks(..., since=at)` (AC01, AC02).
Open task-review blockers and majors still refuse the move whatever build
recorded them (AC02). No history entry for `implementing` (an old state)
means no build start: every task commit counts, as today.

Rejected: comparing commits against the commit recorded in the state at the
move (not stored today).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/workflow.py | `committed_tasks(since=...)` | TASK-REVIEW-SINCE-AC01, TASK-REVIEW-SINCE-AC02 |
| plugin/cli/src/specone/findings.py | guard counts this build's task commits | TASK-REVIEW-SINCE-AC01, TASK-REVIEW-SINCE-AC02, TASK-REVIEW-SINCE-AC03 |
| specs/features/cli-findings/spec.md | History line | TASK-REVIEW-SINCE-AC02 |
| plugin/cli/tests/test_findings.py, plugin/cli/tests/test_no_behavior_change.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git `log --since` (committer date) | git 2.x | git-log(1) |

## New dependencies

None.

## Tasks

### Phase 1: guard
- [x] 1.1 Write failing tests: old tasks ignored, mixed old and new, this build's tasks need reviews, blocked return keeps the build (covers: TASK-REVIEW-SINCE-AC01, TASK-REVIEW-SINCE-AC02, TASK-REVIEW-SINCE-AC03)
- [x] 1.2 Count only this build's task commits in the guard (covers: TASK-REVIEW-SINCE-AC01, TASK-REVIEW-SINCE-AC02, TASK-REVIEW-SINCE-AC03; reuse: `committed_tasks` (plugin/cli/src/specone/workflow.py:296), `implementing_start` (plugin/cli/src/specone/workflow.py:783))
