---
id: REVIEW-LOOP
title: Pipelined task review with a bounded fix loop
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/context.py, docs/cli-json.md, docs/schemas/findings-1.schema.json, docs/schemas/context-brief-1.schema.json, docs/schemas/state-1.schema.json, plugin/skills/implement/full-lane.md, plugin/skills/review/SKILL.md, plugin/skills/spec/SKILL.md]
test: make -C ../.. test-spec SPEC=REVIEW-LOOP
tests: [plugin/cli/tests/]
depends_on: [SKILL-IMPLEMENT, SKILL-REVIEW, SKILL-BUILD, CLI-STATE, CLI-FINDINGS, TASK-REVIEW-SINCE]
last_reviewed: 2026-12-24
---

# Pipelined task review with a bounded fix loop

## Purpose

In the implement step's full lane, a code task's commit is already reviewed in the background while the next task is coded (SKILL-IMPLEMENT-AC07), and blocker and major findings are fixed without a question (SKILL-REVIEW-AC04). But nothing bounds the fix loop: a finding that keeps coming back can cost fix and review rounds without end, and the CLI does not count them, so a skill can lose count. Since v0.30.0, 11 full-lane specs moved into `reviewing` 22 times (median 2 per spec), and their reviews found 1 blocker and 1 major. This change makes the CLI count fix rounds for each task review and for the end review, and stop the loop after 3 rounds so the owner is asked. Prompts only drive agents; the counting is deterministic, in the CLI. Expected outcome: no review loop goes past 3 fix rounds without an owner question; blocker and major findings that survive to the end review stay at a median of 0 per spec, and moves into `reviewing` stay at a median of 2 or less (`specone metrics summary --since <tag>`).

## Users and scenarios

- The implement step finishes task 2 and starts task 3; a read-only reviewer checks task 2's commit in the background. It finds a major; after task 3's implementer returns, a fresh implementer fixes it, the reviewer checks task 2 again, and the finding closes.
- A finding of task 2 is still open after its third re-review: the step stops and asks the owner what to do.
- The end review sends a spec back to `implementing` for fixes for the third time and still finds a major: the CLI refuses a fourth move back and tells the step to ask the owner.

## Requirements

- When `findings add --task N` records a review at a new commit, the system shall count one more review of task N.
- When task N has been re-reviewed 3 times and a blocker or major of task N is still open, the system shall report the round limit in the `findings add` result.
- When a spec moves from `reviewing` to `implementing` after 3 review fix rounds, the system shall refuse the move until the owner's answer is recorded.
- While a code task's implementer is running, the system shall start no other writer on the spec's files.

## Acceptance criteria

### REVIEW-LOOP-AC01: The CLI counts task review rounds

- **Given** a full-lane spec in `implementing` and a code task N
- **When** `specone findings add <ID> --lens <lens> --task N --json` records a review
- **Then** the stored last review gains, under `task_rounds`, the key N with a list of `{commit, at}` items; an item is added only when HEAD differs from the list's last `commit`, so other lenses of the same round add nothing
- **And** the result has `task_round`: `{task, fix_rounds, open, limit_reached}`, where `fix_rounds` counts the list's items except its first, and only those added after the spec's last move into `approved` and after the latest metrics `question` entry with step `implement` (0 for the first review), `open` lists the open blocker and major finding IDs of task N, and `limit_reached` is true only when `fix_rounds` is 3 or more and `open` is not empty
- **And** with no HEAD commit, nothing is added, as for `task_reviews` today; `task_rounds` written before by an older version, or missing, counts as empty; `task_reviews` and the task review guard (`task_review_missing`) are unchanged
- **And** `specone.findings/1` and `docs/cli-json.md` describe `task_round` as optional (only with `--task`)

### REVIEW-LOOP-AC02: The CLI stops the end review loop after 3 rounds

- **Given** a spec whose history has `reviewing -> implementing` moves
- **When** `specone state get <ID> --json` or `specone context <ID> --brief --json` runs
- **Then** both give `review_fix_rounds`: the number of `reviewing -> implementing` moves after the last move into `approved` and after the latest metrics `question` entry with step `review` (0 with none), counted as `verify_rounds` is (CLI-STATE-AC06)
- **And** a move from `reviewing` to `implementing` while `review_fix_rounds` is 3 or more is refused with code `review_round_limit`, whose message names the 3 rounds and says to ask the owner and record the question with `specone metrics add <ID> --question - --step review --json`; after that question is recorded the count starts again from 0
- **And** the refusal is forceable like the other guards; `review_fix_rounds` is a required whole number of 0 or more in `specone.context-brief/1` and in `specone.state/1`; like `verify_rounds` it is not in the `state list` or `state set` records, and `docs/cli-json.md` describes it

### REVIEW-LOOP-AC03: The implement step runs the task review loop

- **Given** the placed `plugin/skills/implement/full-lane.md`
- **When** it describes the review next to the build (2 or more code tasks)
- **Then** it says task N's reviewer starts in the background as soon as task N's commit exists, while the next task's implementer runs; a fix implementer for task N starts only after the running implementer has returned, so one writer at a time changes the spec's files
- **And** a blocker or major from task N's review is fixed by a fresh implementer and committed, then task N is reviewed again in the background, and the loop repeats while `task_round.open` is not empty
- **And** when `task_round.limit_reached` is true, the step starts no new agent, records the question with `specone metrics add <ID> --question - --step implement --json`, asks the owner with the open finding IDs and a recommended answer, and returns `stopped`

### REVIEW-LOOP-AC04: The review and spec steps stop at the limit

- **Given** the placed `plugin/skills/review/SKILL.md` and `plugin/skills/spec/SKILL.md`
- **When** a review still has blocker or major findings to fix
- **Then** the review skill moves the spec back to `implementing` as today, and when the CLI refuses with `review_round_limit` it records the question (`--step review`), asks the owner with the open finding IDs and a recommended answer, and returns `stopped`; it never forces past `review_round_limit`
- **And** the spec skill's **When to stop and ask** lists the review fix limit (3 rounds per task review and 3 per end review) next to the verify limit

## Constraints and non-goals

- Amends approved ACs. Each gets a History line, and the amend applies only through `specone amend` after this spec is approved (D0034): SKILL-IMPLEMENT-AC07 (a task's blocker or major is fixed in a loop of at most 3 rounds, then the owner is asked; the fix waits for the running implementer), SKILL-REVIEW-AC04 (review fixes stop after 3 rounds) and SKILL-BUILD-AC01 (the stop list gains the review fix limit).
- Not amended: CLI-STATE-AC06 (`verify_rounds` is unchanged; `review_fix_rounds` is a new field next to it), the task review guard of CLI-FINDINGS and TASK-REVIEW-SINCE, and the verify limit (SKILL-VERIFY-AC03).
- A round is one fix plus its re-review. 3 rounds means the first review, then up to 3 fixes each followed by a re-review; a blocker or major still open after the third re-review stops the loop.
- Minor and nit findings never start a round; they follow SKILL-REVIEW-AC04 as today.
- With one code task only the end review runs, as today. The last code task gets no task review; the end review covers it.
- Parallel writers stay out: reviewers are read-only; the build never runs two implementers at once, and never in separate worktrees (one builder per repo).
- Similar tools: Claude Code runs subagents in the background while the main session works (code.claude.com/docs, subagents); Copilot coding agent and other agent loops iterate on review comments with a cap on turns. specone keeps the cap in the CLI, as it does for 3 verify rounds, so a skill cannot lose count. Keep it simple: one fixed limit of 3, not a setting.
- No new dependency.
- Tests: 1-2 per Then/And clause; skill text checked by meaning, not layout.
- Measure, not by a test: `specone metrics summary --since <tag of the release before this change> --json` gives `review_rounds` (moves into `reviewing`; target median 2 or less, baseline median 2 and total 22 over 11 full-lane specs since v0.30.0) and `findings_by_severity` (target: blocker and major median 0 per spec). Blocker and major findings with no `task` in each spec's findings file are the ones that survived to the end review. Specs that hit a limit are counted from their metrics `question` entries with step `review` or `implement`. The metrics `review_rounds` (moves into `reviewing`) differs from this spec's `review_fix_rounds` (moves back to `implementing`).

## Glossary

- **Task review**: a read-only review of one plan task's commits (`specone findings scope <ID> --task N`), run while the next task is coded.
- **End review**: the review step's full review of the whole change.
- **Fix round**: one fix of open blocker or major findings plus the re-review that checks it.
- **Re-review**: a task review of the same task at a new commit.

## Open questions

## History

- 2026-12-23: Created (owner decision 2026-12-23: task reviews run next to the coding of the next task; blocker and major findings are fixed in a loop of at most 3 rounds, then the owner is asked; the CLI counts the rounds).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-review-loop.md.
