---
id: SKILL-BUILD
title: The build flow inside /specone:spec: run the pipeline after approval
status: draft
owner: akmamun
app: cli
code: [plugin/skills/spec/]
tests: [evals/build/]
depends_on: [SKILL-DONE]
last_reviewed: 2026-11-30
---

# The build flow inside /specone:spec: run the pipeline after approval

## Purpose

After the owner approves the ACs, `/specone:spec` goes on and takes the spec all the way to done in the same run (D0006; owner plan 2026-12-02, section B). It runs the internal steps for the spec's lane: plan, implement, review, verify, knowledge and done, each step's work in fresh agents. It stops only when a human decision is needed. If the work stops, `/specone:spec <id>` picks up where it left off.

## Users and scenarios

- `/specone:spec` continues with the build right after the owner approves PWRESET.
- Resuming `/specone:spec PWRESET` the next day.
- A quick-lane change grows too big, and specone switches it to the full lane.

## Requirements

- When building, the system shall run the internal steps in order for the spec's lane, starting from its current state.
- When a step needs a human decision, the system shall stop and ask, and otherwise continue.
- When a quick-lane change exceeds the quick-lane limits, the system shall switch it to the full lane.
- When the build finishes or stops, the system shall suggest one next step.

## Acceptance criteria

### SKILL-BUILD-AC01: Runs the steps, stops only when needed

- **Given** a spec in `approved`
- **When** `/specone:spec <id>` runs (or goes on after the approval)
- **Then** the full lane runs plan, implement, review, verify and done; the quick lane runs implement, review (one fresh reviewer agent for both lenses where the tool has subagents, SKILL-REVIEW-AC01), verify and done
- **And** specone never asks "continue?"; it stops only for: brainstorm questions the code cannot answer (one batch, each with a recommended answer), the owner's AC approval, a finding that needs the owner's choice, a retry limit (SKILL-IMPLEMENT-AC03 for 3 red attempts, SKILL-IMPLEMENT-AC05 for 3 green failures, SKILL-VERIFY-AC03 for verify still failing after 3 rounds, REVIEW-LOOP for the review fix limit of 3 rounds per task review and 3 per end review), and anything that would install a package, push or touch secrets; a stopped run resumes with the same command

### SKILL-BUILD-AC02: Starts from the current state

- **Given** a spec in any state
- **When** `/specone:spec <id>` runs, for the first time or again
- **Then** it starts at: `approved` → the first step of the lane; `planned` → implement; `implementing` → implement, at the first unchecked task in `design.md` (full lane; a quick-lane spec resumes implement, then review); `reviewing` → review; `verifying` → verify; `blocked` → it asks the recorded question
- **And** for `draft` or `spec_review` it runs the review and approval first (SKILL-SPEC-REVIEW-AC03); for `cancelled` it reports the state and changes nothing; for `done` it asks what should change and reopens the spec

### SKILL-BUILD-AC03: Progress and next step

- **Given** a build in progress
- **When** a step finishes, or the build finishes or stops
- **Then** after each step specone prints one line: step done, new state, next step; when the host reports token use for the step, it is recorded with `specone metrics add <id> --tokens <n> --step <step>` (CLI-METRICS-AC01)
- **And** the last message gives exactly one next step from `specone next --json` and offers to run it (D0023); a human-only step (approve, developer review, a waive) is only shown, never offered

### SKILL-BUILD-AC04: Quick lane outgrown

- **Given** a quick-lane build
- **When** the change exceeds the D0017 `[quick]` thresholds (ACs, files, apps, new dependency)
- **Then** specone names the exceeded limit, runs `specone lane <id> full` without asking, and continues with the plan step

### SKILL-BUILD-AC05: Orchestrator keeps only summaries

- **Given** a full-lane build that runs every step
- **When** the build finishes or stops
- **Then** each step's work (plan, tests, each code task, each review lens, the verify spec sync and the knowledge update) ran in a fresh agent that started only from `specone context <id>` and returned a summary of at most 300 words; the main session has received only each step's structured summary (status, short summary, next), never a subagent's full transcript; and resuming after a new session works from `specone context` and the handoff note alone, as shown by the eval (D0027)
- **And** every agent file says to use only what the context gives or what it reads in the repo, never to invent a version, path, line, API or advisory ID, with versions from `stack.md` (owner plan 2026-12-02, C3)

### SKILL-BUILD-AC06: Ground claims and report checks accurately

- **Given** an agent or skill makes a non-obvious claim about the repository or reports a command or test outcome
- **When** it answers
- **Then** it separates observed facts from inference, supports repository claims with a real `path:line` or command output, says `unknown` when it cannot verify a claim, and says a command or test passed only after running it and observing a successful result

## Constraints and non-goals

- Code tasks inside one feature run one at a time; parallel code tasks in worktrees are a v0.2 idea. Review of a finished task runs next to the next task (SKILL-IMPLEMENT-AC07).
- `/specone:build` is no longer a command (owner plan 2026-12-02, B.3); this spec keeps its ID so its tests and evals stay traced.
- The next step is computed by the CLI (CLI-CONTEXT), never guessed by the skill.

## Glossary

- **Lane:** `full` (every step) or `quick` (for small changes; skips the plan), see D0017.
- **Internal step:** plan, implement, review, verify or done. Users never call these directly.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [30], [35], [38], [42], [51]).
- 2026-11-30: Fixed cross-spec issues and trimmed (corrected retry-limit AC references; added the next-step line; quick-lane resume; merged run and stop rules, and not-approved and resume; 6 to 4 ACs).
- 2026-11-30: Final consistency pass (removed the Phase 2 state `split` from AC02 and noted it in Constraints).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Added summary-only orchestration (D0027), at the product owner's request.
- 2026-12-01: Changed by the approved cleanup proposal (item 17).
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections B, C1, C2 and C3)): the build flow moves into `/specone:spec` (title, Purpose, `code:`); AC01 the C1 stop list and no "continue?"; AC02 resumes with `/specone:spec <id>`; AC04 switches to the full lane without asking; AC05 a fresh agent per step and the no-invention rule.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.2, recheck round 2): the quick lane's review uses fresh reviewer agents where the tool has subagents (wording only here; the rule is SKILL-REVIEW-AC01).
- 2026-12-02: Prose only (owner plan 2026-12-02 (PROGRESS section C.2), recheck round 3): the step list says "Quick lane: implement, review, verify, done" without "inline".
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-06: Added evidence and command-outcome rules for agents and skills at the product owner's request.
- 2026-12-21: SKILL-BUILD-AC02's skill-text test reads `no `command` (`done`)`: a cancelled spec has a next command since HUMAN-COMMANDS-AC03, and the spec skill's Finish says so (FIX-BATCH-FIVE-AC05, owner approval of FIX-BATCH-FIVE). AC text unchanged.
- 2026-12-23: Amended by REVIEW-LOOP-AC04: SKILL-BUILD-AC01: the stop list gains the review fix limit (3 rounds per task review and per end review). Applies only through `specone amend` after the owner approves REVIEW-LOOP. AC text unchanged.
- 2026-12-23: Changed by REVIEW-LOOP-AC04: SKILL-BUILD-AC01: the stop list gains the review fix limit (3 rounds per task review and 3 per end review).
- 2026-12-23: SKILL-BUILD-AC01 updated to today's behavior before baseline approval: the quick-lane review runs one fresh reviewer agent for both lenses (D0047), not two.
- 2026-12-23: SKILL-BUILD-AC03 updated to today's behavior before baseline approval: a human-only next step is only shown, never offered to run (HUMAN-ONLY).
