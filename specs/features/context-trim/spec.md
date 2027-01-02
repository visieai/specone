---
id: CONTEXT-TRIM
title: Leaner context with a short main-session output and role bundles
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/context.py, plugin/cli/src/specone/cli.py, plugin/skills/spec/SKILL.md, plugin/skills/plan/SKILL.md, plugin/skills/implement/full-lane.md, plugin/skills/review/SKILL.md, plugin/skills/verify/failures.md, plugin/cli/src/specone/templates/skills/, docs/cli-json.md, docs/schemas/]
tests: [plugin/cli/tests/test_context_trim.py, plugin/cli/tests/test_context.py]
depends_on: [CLI-CONTEXT, STEP-KNOWLEDGE, SKILL-REVIEW, HUMAN-NEXT-STEP]
last_reviewed: 2026-12-21
---

# Leaner context with a short main-session output and role bundles

## Purpose

The v0.30.0 token audit measured where specone spends tokens it does not
need, in the specone repository itself:

- The main session reads the full context bundle (about 16,000 tokens)
  after every step only to learn the state and lane: about 100,000 to
  150,000 tokens per full-lane spec.
- Before each task it fetches the task bundle (about 8,000 tokens) only to
  read `over_budget`, and the agent fetches it again.
- A task bundle lists every data fixture under the test folders: 13 unused
  files, about 16,000 tokens, for one task.
- A full-lane review starts a second-pass reviewer even for a lens with
  only minor findings.

D0056 items 2, 3 and 4 decide these cuts. No red or green run, approval,
guard or finding format changes.

## Users and scenarios

- The main session checks the state after a step with a short output.
- A test-writer agent gets only the data files its tests use.
- A review with only minor findings records them without a second agent.

## Requirements

- When `specone context <ID> --brief --json` runs, the system shall print
  only the fields the main session reads.
- When a task bundle is built, the system shall list a data fixture only
  when the task's tests, task line or plan rows name it.
- When a role bundle is built, the system shall leave out the last run's
  output outside the implement role, test line numbers in the plan role's
  trace and, with `--task`, the design's other tasks.
- When a lens has only minor and nit findings, the system shall record
  them without a second pass.

## Glossary

- **Main session**: the conversation that runs the skills and talks to the
  user, as opposed to the agents it starts.
- **Context bundle**: the output of `specone context <ID> --json`.
- **Task bundle**: the context bundle with `--task <n>`.
- **Role bundle**: the context bundle with `--role <role>` for one step
  (plan, test, implement or review).
- **Data fixture**: a file in an app's `tests`, `test` or `__tests__`
  folders that is not a test file, not `conftest.py`, and whose extension
  is not `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, `.go` or `.sh`.
- **Helper module**: a code file in a test folder that is not a test file.
- **Lens**: one review viewpoint (spec-compliance or security).
- **Second pass**: a fresh reviewer in verify mode that must reproduce a
  finding before it is recorded.

## Acceptance criteria

### CONTEXT-TRIM-AC01: A short context output for the main session

- **Given** a spec in any state
- **When** `specone context <ID> --brief --json` runs, with or without
  `--task <n>` and `--role <role>`
- **Then** it prints `schema` `specone.context-brief/1` with `spec_id`,
  `state`, `lane`, `question`, `verify_rounds`, `step` (as `specone next
  <ID> --json` gives it), and `design` as `{tasks_total, tasks_done,
  missing_acs}` (null without `design.md`)
- **And** with `--task <n>` it also has `task` as `{id, done, covers}` and
  `estimated_tokens` and `over_budget` equal to those of `specone context
  <ID> --task <n> [--role <role>] --json` for the same arguments
- **And** the output is at most 2,000 characters for a spec with 20 tasks
  and a null `question`; an unknown ID or task (also without `design.md`)
  exits 1 as without `--brief`; `--brief` writes no file; `--brief`
  without `--json` prints the same fields as text
- **And** without `--brief`, the output is unchanged

### CONTEXT-TRIM-AC02: Task bundles list only the data fixtures their task uses

- **Given** a task in an app whose test folders hold several data fixtures
  (two with the same file name in different folders, one named only in
  `conftest.py`), a `conftest.py` and a helper module
- **When** `specone context <ID> --task <n> --json` runs
- **Then** `files` lists `conftest.py`, the helper modules, and each data
  fixture named by the task's test files (the existing test files that
  mention one of its AC IDs), by its task line in `design.md`, by a Files
  to change row, or by a listed `conftest.py` or helper module; no other
  data fixture is listed, and `estimated_tokens` counts only listed files
- **And** a name matches when the text contains the fixture's file name
  (exact, case-sensitive) or its path relative to the test folder; two
  fixtures with that file name are both listed; a path ending in a
  folder's name and `/` lists that folder's files, recursively
- **And** a task with no existing test file and no name in its task line
  or plan rows lists no data fixture

### CONTEXT-TRIM-AC03: Role bundles leave out what the role does not read

- **Given** a spec with a recorded test run, a `design.md` and tested ACs
- **When** `specone context <ID> --role <role> --json` runs, with and
  without `--task <n>`
- **Then** for `--role plan`, `test` and `review`, `state.last_run` keeps
  every field but `output_tail`; for `--role implement` it is unchanged
- **And** the `plan` role's `trace` rows keep each test's `file` and drop
  its line numbers
- **And** with `--task <n>` and a role, `design.tasks` holds only task n,
  and `design.tasks_done` and `design.tasks_total` still count all tasks
- **And** without `--role` the bundle is unchanged, with or without
  `--task` (except for AC02), and every role's output validates against
  the context schema, where these fields are optional

### CONTEXT-TRIM-AC04: Skills read the short output in the main session

- **Given** the skill texts and their portable copies
- **When** one of these main-session steps runs: `spec/SKILL.md` "After
  each step" item 1; `plan/SKILL.md` step 7 (`design.missing_acs`, from
  `planned` or `implementing`) and step 8 Report; `implement/full-lane.md`
  Tests, first bullet (a task's `over_budget`); `verify/failures.md` step 2
  (`verify_rounds`)
- **Then** it runs `specone context <ID> --brief --json` (with `--task <n>
  --role <role>` for `over_budget`) in place of the full bundle or
  `specone state get`
- **And** every other `specone context` and `specone state get` call in
  the skills is unchanged

### CONTEXT-TRIM-AC05: The second review pass runs only for blockers and majors

- **Given** the review skill, in both lanes, with or without subagents
- **When** a lens returns findings
- **Then** only its blocker and major findings go to the second
  (verify-mode) pass; a lens with no blocker or major finding starts no
  second reviewer; its minor and nit findings are recorded as found with
  `"verified": false`; the count of dropped findings covers only blockers
  and majors

## Constraints and non-goals

- Changes, by D0056: CLI-CONTEXT-AC04 (data fixtures); STEP-KNOWLEDGE-AC02
  (`state.last_run.output_tail`, the plan role's trace lines and, with
  `--task`, `design.tasks` differ from the output without `--role`; every
  other field still equals it); STEP-KNOWLEDGE-AC04 (the calls named in
  AC04); and the SKILL-REVIEW constraint "recorded only when a second
  independent pass reproduces it", for minor and nit findings. Each gets a
  History line.
- No change to red and green runs, approvals, guards or the finding
  format; the one change to what is recorded is that minor and nit
  findings are recorded without a second pass.
- The removed role-bundle fields become optional in the context schema;
  `docs/cli-json.md` says which roles leave them out.
- Skill-text ACs (AC04, AC05) are proven by a test that reads
  `plugin/skills/` and the copies under
  `plugin/cli/src/specone/templates/skills/`.
- Patterns in role bundles are not cut here (gated by the token plan's
  paid A/B, `docs/proposals/2026-12-12-token-plan.md`, D0050).
- No change to `specone next`, `specone state get`, the task-mode review
  or the fix skill.

## Spec review

- 2026-12-20: Written from the v0.30.0 token audit (owner choices D0056
  items 2, 3 and 4).
- 2026-12-20: Spec review: 16 findings applied (real `depends_on`, the
  STEP-KNOWLEDGE and SKILL-REVIEW changes named, fixture matching rule and
  fallback, `--role` in `--brief`, exact role-bundle shapes, the named
  skill places, glossary).

## History

- 2026-12-20: Draft.
- 2026-12-21: Done (full lane); change note changes/2026-12-21-context-trim.md.
- 2027-01-02: Amended by LEAN-OUTPUT-AC02: CONTEXT-TRIM-AC03: without a role and for `implement`, the log of a passed run is left out too. AC text unchanged.
