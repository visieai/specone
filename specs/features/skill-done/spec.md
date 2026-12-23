---
id: SKILL-DONE
title: Done step: change note, knowledge, metrics, PR text
status: draft
owner: akmamun
app: cli
code: [plugin/skills/done/]
tests: [evals/done/]
depends_on: [SKILL-VERIFY, CLI-METRICS, SKILL-INIT]
last_reviewed: 2026-11-30
---

# Done step: change note, knowledge, metrics, PR text

## Purpose

Done is the last step of the build in `/specone:spec`. It finishes a feature so the project learns from it. It marks the spec as describing current behavior, writes a change note, and records the required knowledge update. It also records metrics for the run and writes a PR description. The user opens and merges the PR; specone never pushes.

## Users and scenarios

- The build reaches the done step after verify passes.
- A quick-lane fix finishes, and nothing new was learned.

## Requirements

- When done finishes, the system shall move the spec to `done` only through the CLI done guard.
- When a spec is done, the system shall mark it `active` and write a change note.
- When a feature is done, the system shall write the knowledge it taught, with real sources, and record that step before done.
- When finishing, the system shall record metrics, write the PR text, and never push or open a PR itself.

## Acceptance criteria

### SKILL-DONE-AC01: Spec, change note and the move to done

- **Given** a verified spec
- **When** done runs
- **Then** the spec status becomes `active`, `last_reviewed` is today, History has an entry, `specone map --fill <id>` (CLI-MAP-AC05) adds the files the spec's branch changed to the front matter `code:` and `tests:`, `changes/<date>-<slug>.md` is written from the template (a note of that name from an earlier done is never overwritten: the new one gets a `-2`, `-3`, ... suffix), and after AC02 to AC04 the spec moves to `done` through the CLI done guard (CLI-WORKFLOW-AC03)
- **And** if the guard refuses, the spec stays in `verifying`, specone shows the guard's reasons and stops, and the next `/specone:spec <id>` runs verify again (SKILL-BUILD-AC02)
- **And** the files the step wrote and the spec's state, metrics and `review.sarif` are committed on the spec's branch as `docs(<id>): done, change note and knowledge` (made just before the move, with the state files of the move amended into it after), and the last message says the branch is ready to push with `pr.md` as the PR description

### SKILL-DONE-AC02: Required knowledge update

- **Given** a finished spec
- **When** the knowledge step runs
- **Then** in both lanes a fresh knowledge-curator agent, started with the model `[models] light` when set, proposes items, among them "how we do X here" pattern entries when the change added a reusable helper or a new way (written to the app's `patterns/<id-lower>.md`, never into its `patterns.md`); app items are written without a question to the app's knowledge files, each with a real source (`path:line` or an AC ID) and a date; an item meant for the shared common knowledge is shown as a proposal only, and nothing is written in `.specone/knowledge/common`
- **And** every cited source that does not exist (`knowledge_source_missing` from `specone validate`) is corrected or dropped; the step is recorded with `specone knowledge record <id>` (a summary, or `--nothing-new` with a reason, when specone prints "no knowledge updates") before the move to done, which the CLI refuses without it (CLI-KNOWLEDGE)

### SKILL-DONE-AC03: Stack re-detect

- **Given** a finished spec
- **When** done runs
- **Then** `specone stack detect --app <app> --json` runs without `--write`; each entry of its `changed` list (CLI-STACK-AC04) is shown with old value, new value and source; and when something changed (or there is no `stack.md` yet), `stack.md` is rewritten with `--write --confirmed` without a question

### SKILL-DONE-AC04: Metrics and PR text

- **Given** a finished spec
- **When** done runs
- **Then** `specone metrics record <id>` runs and writes `<spec folder>/metrics.json` (content defined in CLI-METRICS-AC02); `pr.md` next to the spec has a Conventional Commit title (`feat(<id>): ...` or `fix(<id>): ...`) and lists ACs with their tests, the red and green runs, review results and waivers; the knowledge update, change note and PR text are made in parallel; specone does not push or open the PR

## Constraints and non-goals

- The metrics file, its schema and the `specone metrics add` and `specone metrics record` commands are owned by CLI-METRICS; this step only calls them.
- Token budgets per knowledge file apply (default 1,500).
- Phase 1 writes knowledge in app scope only. Common knowledge is a plain folder the project owns (D0035); writing approved common-knowledge updates there is Phase 3 (roadmap).
- The `knowledge-curator` agent file is owned by SKILL-INIT, which is built first; this step reuses it.
- Checking that every AC has a test is done by verify (SKILL-VERIFY-AC01) and again by the CLI done guard; this step does not run it a third time.
- Metrics trends are Phase 3 (`/specone:status --metrics`).

## Glossary

- **Change note:** a short Markdown file under `changes/` that says what changed and why.
- **Knowledge-curator:** the agent that proposes updates to `.specone/knowledge/` from what this feature taught.
- **PR text:** the pull request description the user pastes when opening the PR.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [34], [36], [42], [44], [51]).
- 2026-11-30: Fixed cross-spec issues and trimmed (metrics code moved to CLI-METRICS, done calls `specone metrics record`; merged tests-first into AC01, quick-lane knowledge into AC02, metrics and PR text into AC04; 7 to 4 ACs).
- 2026-11-30: Final consistency pass (dropped the repeated `validate --require-tests` from AC01 and said what happens when the done guard refuses; Phase 1 knowledge scope is app, common updates only proposed; stack diff shown before writing via CLI-STACK-AC04; `knowledge-curator.md` moved to SKILL-INIT, which this spec now depends on).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Constraints (common knowledge note) changed by the product owner (D0035): common knowledge ships inside specone.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint E2E bug 5): AC01 never overwrites an earlier done's change note of the same day (suffix).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 9): AC01 runs `specone map --fill` to fill `code:` and `tests:`.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections C1, C3, C4, C5, C7 and E2)): AC02 the knowledge update is required in both lanes, written without a question with real sources, adds patterns and is recorded with `specone knowledge record`; AC03 writes `stack.md` without a question; AC04 the PR text has a Conventional Commit title and red/green evidence, and the outputs are made in parallel; AC01 and Purpose name `/specone:spec`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS sections C.1, C.3, D.3 and E.2, recheck round 3): AC01 done commits its files as `docs(<id>): ...` after the move and names the real next step (push, PR with `pr.md`); AC02 every missing knowledge source is corrected, as the CLI refuses the record and done while one is open.
- 2026-12-05: Changed by owner decision D0045 (per-spec files in the spec folder): AC04, the metrics file is `<spec folder>/metrics.json`.
- 2026-12-05: Changed by owner approval of `docs/proposals/2026-12-05-fewer-agent-calls.md` item 5: AC02 the knowledge-curator runs on the light model.
- 2026-12-06: Changed by owner approval (v0.8.0 plan: "yes add them, do v0.8"): the spec's build branch is `feat/<id-lower>` or `fix/<id-lower>`, chosen by `specone branch` (CLI-WORKFLOW-AC09).
- 2026-12-12: Changed by SKILL-WORDING-AC04 (owner, v0.21.0 plan): done step 0 also reads `specone findings list <ID> --json` and stops with `refused` on an open major finding, before it writes anything (AC text unchanged).
- 2026-12-22: Amended by FLOW-TRIM-AC06 (commit while `verifying`, then the move, then amend or a new commit) and FLOW-SHIP-AC02 (the done step never pushes; the spec and fix skills offer `specone pr <ID>`). AC text unchanged.
- 2026-12-23: Amended by PR-TEXT-FROM-METRICS-AC02: SKILL-DONE-AC04: the `## Review` section of `pr.md` and the change note copy `review_text` from `specone metrics record`, which now runs before the change note. AC text unchanged.
- 2026-12-23: SKILL-DONE-AC01 updated to today's behavior before baseline approval: the done commit is made just before the move to done and the move's state files are amended into it.
- 2026-12-23: SKILL-DONE-AC02 updated to today's behavior before baseline approval: pattern entries go to the app's `patterns/<id-lower>.md`, never into `patterns.md`.
