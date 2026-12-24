---
id: SKILL-IMPLEMENT
title: Implement step: failing tests first, then code until they pass
status: draft
owner: akmamun
app: cli
code: [plugin/skills/implement/, plugin/agents/test-writer.md, plugin/agents/implementer.md]
tests: [evals/implement/]
depends_on: [SKILL-PLAN]
last_reviewed: 2026-11-30
---

# Implement step: failing tests first, then code until they pass

## Purpose

Tests that prove the ACs are written before any code. In the full lane
without a host plan, a test-writer agent writes them, and a separate
implementer agent writes the code, so one misunderstanding does not end up
in both. When the host tool has its own plan, its tasks run as it plans
them, and specone's job is the evidence (D0031). specone first proves
the tests fail for the right reason (red), then the implementer makes them
pass (green) without touching the tests. When an agent is stuck, specone asks
the user instead of guessing.

## Users and scenarios

- The build flow of `/specone:spec` reaches the implement step for a planned full-lane spec.
- The build flow of `/specone:spec` reaches the implement step for an approved quick-lane spec.
- The implementer thinks a test is wrong and asks the user.

## Requirements

- When implementing, the system shall work on a feature branch and never push.
- When tests are written, the system shall prove they fail for the right reason before code is written.
- When implementing, the implementer shall not change test files.
- When implementing a full-lane spec, the system shall change only the files the plan lists, plus their tests.
- When the green run passes, the system shall record it and check off finished tasks.
- When the work cannot start safely, an agent is stuck, or a run keeps failing, the system shall stop and ask the user.

## Acceptance criteria

### SKILL-IMPLEMENT-AC01: Feature branch

- **Given** a spec ready for implementation (planned, or approved in the quick lane)
- **When** the step starts in a git repository
- **Then** work happens on the spec's branch from `specone branch <id>` (`feat/<id-lower>`, or `fix/<id-lower>` for a fix), created if needed, and the spec enters `implementing` through the CLI. Nothing is committed to the base branch, and nothing is pushed. Every commit uses Conventional Commits with the spec ID as the scope (`test(<id>): failing tests for <AC IDs>`, `feat(<id>): ...`, `fix(<id>): ...`), and a plan task's commit has the trailer line `Task: <n>`. Each commit also stages the spec's `<spec folder>/state.json`, so the recorded runs survive a git reset, and a code task's commit checks off that task in `design.md`, so a resumed run never redoes it.
- **And** in a project that is not a git repository, it writes nothing and asks the user what to do. Changes in the spec's own folder (which holds `state.json` and `metrics.json`, D0045) are carried to that branch and committed there first; any other uncommitted change is the user's: it comes along untouched, is named once, and is never staged, committed or undone (no question).

### SKILL-IMPLEMENT-AC02: Tests for every AC

- **Given** a full-lane spec in `planned`
- **When** the test-writer agent finishes
- **Then** `specone trace <id>` shows every AC referenced by at least one test, and no non-test file has changed.

### SKILL-IMPLEMENT-AC03: Red for the right reason

- **Given** the new tests
- **When** `specone testrun <id> --phase red` runs
- **Then** the run fails. If the run failed at collection or import (`run.collection_error`, CLI-WORKFLOW-AC04), or the output shows a syntax error instead of assertion failures, the run does not count: the tests are fixed and the red run is repeated, at most 3 attempts in total, and then the skill stops and asks the user. A new test that passes on the red run is reported as "behavior may already exist"; the test is kept and the code for that AC is skipped. In a change request, an AC that already has tests gets those tests changed to the new AC text so they fail now; a test that proves the old behavior is never kept.

### SKILL-IMPLEMENT-AC04: Implementer leaves tests alone, stays in scope, and blocked agents ask

- **Given** failing tests and the implementer agent at work
- **When** a test seems wrong to the implementer, or any agent returns `{"status": "blocked", ...}`
- **Then** test files are unchanged by the implementer (a change is undone and a fresh implementer goes on). A `blocked` agent's reason is shown to the user, and a fresh agent resumes with the user's answer.
- **And** in the full lane, no file outside the plan's Files to change, plus their tests, is changed (D0034 item 3); a change outside them is undone, and the step returns `replan` with the reason, so the plan step revises the plan (SKILL-PLAN-AC02) before the work resumes, without a question; a file the replan guard catches (REPLAN-GUARD: a sensitive file, a file already auto-replanned, a fourth auto-replan, or more than one file at once) is asked instead

### SKILL-IMPLEMENT-AC05: Green run and retry limit

- **Given** an implementation
- **When** `specone testrun <id> --phase green` runs
- **Then** on a pass the result is recorded, finished tasks are checked off in `design.md` (full lane), and commits follow AC01 (`Task:` trailer). The spec then moves on to `reviewing` (full lane) or `verifying` (quick lane) through the CLI. After 3 failed green runs the skill stops with the spec in `implementing`, shows the failing output, and asks the user.

### SKILL-IMPLEMENT-AC06: Quick lane

- **Given** a quick-lane spec in `approved`
- **When** the step runs
- **Then** in a tool with subagents a fresh test-writer writes the tests and, after the red run, a fresh implementer writes the code; without subagents the session does both. `specone trace <id>` shows every AC referenced by a test, and a red run is recorded before any non-test file changes.

### SKILL-IMPLEMENT-AC07: One fresh agent per task, with handoff

- **Given** a planned spec with no host plan and several tasks, one of them estimated over budget by `specone context --task`
- **When** the implement step runs
- **Then** each task runs in a fresh agent that starts from `specone context <id> --task <n>` and the latest handoff note only; the over-budget task is first split into smaller tasks in `design.md`; an agent that reaches `[agents] max_tool_calls` (default 60) returns `handoff`, the skill runs `specone handoff`, and a new agent continues; each agent returns a summary of at most 300 words (D0027)
- **And** with 2 or more code tasks, when task N is green and committed, a fresh read-only reviewer checks its diff (`specone findings scope <id> --task N`: ACs, patterns, security) while a fresh implementer runs task N+1; its findings are recorded with `specone findings add <id> --lens task --task N`; a blocker or major finding is fixed by a fresh implementer that starts only after the running implementer has returned, then task N is reviewed again, in a loop of at most 3 fix rounds counted by the CLI (`task_round`, REVIEW-LOOP-AC01); when `task_round.limit_reached` is true the owner is asked; the full review still runs at the end (SKILL-REVIEW-AC01)

### SKILL-IMPLEMENT-AC08: Coding agents follow the written conventions

- **Given** a project whose knowledge has a `conventions.md` with a rule
- **When** the test-writer or implementer writes code for a task
- **Then** its prompt tells it to read every `conventions.md` in the `knowledge` paths of `specone context` and follow the rules, with the edited file's own style winning where the two differ

## Constraints and non-goals

- When the skill changes `.specone/config.toml` (for example the test command), it tells the user to commit that change on the main branch too (or in a separate small pull request), so other branches get it.
- The retry limits (3 red attempts in AC03, 3 green failures in AC05) are defined here; other specs refer to them.
- Recording runs and the state guards that need red then green are in CLI-WORKFLOW; this spec checks only that the skill calls them in order.
- With a host plan (SKILL-PLAN-AC02), the host's tasks run as the host plans them. Tests for every AC (AC02), the red run before code (AC03) and the green run (AC05) still apply; separate test-writer and implementer agents and one fresh agent per task (AC07) apply only without a host plan (D0031 item 3, D0016 item 2, D0027 item 1). Finished task lines in `design.md` are still checked off, so work resumes at task level.

## Glossary

- **Red run:** a test run that is expected to fail, because the code does not exist yet.
- **Green run:** a test run that is expected to pass, after the code is written.
- **Collection error:** the test tool could not even load the tests, for example because of a broken import.
- **Trailer:** a `Key: value` line at the end of a git commit message, for example `Spec: PWRESET`.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [30], [31]). Moved the implementer, green run, green retry limit and blocked protocol to SKILL-IMPLEMENT-CODE to stay within 7 ACs; ACs renumbered.
- 2026-11-30: Fixed cross-spec issues and trimmed (SKILL-IMPLEMENT 5 + SKILL-IMPLEMENT-CODE 4 = 9 to 6 ACs: merged SKILL-IMPLEMENT-CODE back in, with `plugin/agents/implementer.md`; merged "no safe place" into the branch AC, "blocked protocol" into the implementer AC, and the green retry limit into the green AC).
- 2026-11-30: Final consistency pass (AC01 enters `implementing`; AC05 moves on to `reviewing` or `verifying` on green).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Added one-fresh-agent-per-task with handoff (D0027), at the product owner's request.
- 2026-12-01: Changed by the approved cleanup proposal (item 18).
- 2026-12-01: Changed by the approved cleanup proposal (item 22).
- 2026-12-01: Changed by the approved cleanup proposal (item 29).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md items 5 and 38): AC01 carries the spec's own uncommitted files to the branch; AC04 an approved out-of-plan file revises the plan through the plan step.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 13): Constraints: a config change is also committed on the main branch.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections C1, C6, D1 and E2)): AC01 Conventional Commit messages and no question for the user's uncommitted changes; AC03 reads `run.collection_error` and keeps a test that already passes; AC04 an out-of-plan change returns `replan` without a question; AC05 commit trailers follow AC01; AC07 per-task review next to the next task.
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS section B.3)): names the build flow of `/specone:spec` and `/specone:security` instead of the removed `/specone:build` and the old `/specone:secure`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS sections C.1, D.3 and G.1 change request, recheck round 3): AC01 each commit stages the state file and a code task's commit checks off its task; AC03 in a change request the existing tests of a changed AC are changed to fail first.
- 2026-12-05: Changed by owner decision D0045 (per-spec files in the spec folder): AC01, the spec's own folder holds `state.json` and `metrics.json`.
- 2026-12-05: Changed by owner-accepted proposal (docs/proposals/2026-12-05-agents-follow-conventions.md): new AC08, the test-writer and implementer follow the written conventions.
- 2026-12-06: Changed by owner approval (v0.8.0 plan: "yes add them, do v0.8"): the spec's build branch is `feat/<id-lower>` or `fix/<id-lower>`, chosen by `specone branch` (CLI-WORKFLOW-AC09).
- 2026-12-12: Changed by owner-approved spec IMPLEMENTER-WORDING (D0027 amendment 2026-12-12), AC text unchanged: AC04 a full-lane `blocked` naming a file outside the plan goes to `replan` once without a question; AC07 the agents' `maxTurns` is 80 (its test asserts 80, not 60).
- 2026-12-23: Amended by REVIEW-LOOP-AC03: SKILL-IMPLEMENT-AC07: a task's blocker or major is fixed after the running implementer returns, in a loop of at most 3 fix rounds counted by the CLI, then the owner is asked. Applies only through `specone amend` after the owner approves REVIEW-LOOP. AC text unchanged.
- 2026-12-23: Changed by REVIEW-LOOP-AC03: SKILL-IMPLEMENT-AC07's And: a task's blocker or major is fixed after the running implementer returns, in a loop of at most 3 fix rounds counted by the CLI, then the owner is asked.
- 2026-12-23: SKILL-IMPLEMENT-AC04 updated to today's behavior before baseline approval: a file the replan guard catches is asked, not replanned (REPLAN-GUARD).
- 2026-12-23: SKILL-IMPLEMENT-AC06 updated to today's behavior before baseline approval: in the quick lane a fresh test-writer then a fresh implementer run where the tool has subagents; the session does both only without them.
