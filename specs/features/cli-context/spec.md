---
id: CLI-CONTEXT
title: One-call context and next-step suggestions
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/context.py]
tests: [plugin/cli/tests/test_context.py]
depends_on: [CLI-WORKFLOW, CLI-FINDINGS]
last_reviewed: 2026-12-02
---

# One-call context and next-step suggestions

## Purpose

When a skill starts, it needs to know a lot: the spec, its state, which ACs have tests, the app's commands and which knowledge files to read. Asking for each item separately is slow and costs tokens. `specone context` returns all of it in one call. After each step, the user should also see one clear next step, such as "approve the spec" or "build it now". `specone next` computes that step from fixed rules, so the AI does not have to guess it (D0023). Both commands only read; they never change files.

## Users and scenarios

- A skill starts and runs `specone context PWRESET --json` once.
- `/specone:help` and every user command end with the result of `specone next`.
- A user opens a project after a week and `specone next` says which spec needs them first.

## Requirements

- When context is requested, the system shall return the spec, its state, trace, app settings and relevant knowledge files in one JSON document.
- When a next step is requested, the system shall derive it from the project's state with a fixed, documented rule order.

## Acceptance criteria

### CLI-CONTEXT-AC01: Context bundle

- **Given** a project with common knowledge files and knowledge files for two apps, and a spec of one of those apps
- **When** `specone context <id> --json` runs
- **Then** one JSON document contains the parsed spec (front matter, ACs, open questions), state and lane, trace per AC, the app's configured commands, the allowed next states, and the paths of the common knowledge files and that app's files (never the other app's), each with its size in approximate tokens (characters / 4); with `[knowledge] mode = "apps"` (CLI-INIT-AC06) the app's files also include each module file whose `paths` globs overlap the spec's `code` or `tests` entries (none when the spec has neither), and a module file without valid `paths` is named in a warning and not loaded; in `common` mode module files are never loaded

### CLI-CONTEXT-AC02: Next step for one spec

- **Given** a spec in any state
- **When** `specone next <id> --json` runs
- **Then** it returns one action (for example `approve`, `build`, `answer blocked question`, `fix blockers`, `done`) with a one-line reason and the command to run; open blocker findings are reported (`fix blockers`) for a spec in `done` too; and for an unknown ID, `specone next` and `specone context` exit 1 with the list of known IDs
- **And** when a portable specone skill is placed, the command uses its entry point (`/specone-<name>` for a Claude Code skill, or `the skill specone-<name>` for an Agent Skills folder); otherwise it uses `/specone:<name>`

### CLI-CONTEXT-AC03: Next step for the project

- **Given** a project with several specs, or a folder where specone is not set up
- **When** `specone next --json` runs without an ID
- **Then** it returns the single most urgent action using this order: not initialized (action `init`, command `/specone:spec <idea>`, exit 0), a project whose state or metrics files still use names from before specone 0.6 (action `init`, command the init skill, `cli_command` `specone init`, CLI-INIT-AC07), blocked questions, open review blockers, waiting approvals, specs in progress, approved specs not started, nothing to do (suggest the installed `specone-spec` entry point, otherwise `/specone:spec`)

### CLI-CONTEXT-AC04: Handoff note and context budget

- **Given** a spec in `implementing` with two tasks checked off in `design.md`, one recorded test run and changed files
- **When** `specone handoff <id> --note "stopped at task 1.3" [--task 1.3] --json` runs, and `specone context <id> --task 1.3 --json` runs
- **Then** `.specone/state/<id>.handoff.md` is written with the lane and state, tasks done and the next task (a task counts as done when its box is checked or a commit since the merge base with `main` or `master` has the spec's scope and its `Task: <n>` trailer; the context's `design.tasks` uses the same rule), with `--task` a `## Current task` section and `task` in the output (an unknown task exits 1), files changed since the last green run, the last test run result, open questions and the note; and the context output has `handoff` (that file's path, or null when there is none) and its `files` lists the handoff file and what the task needs: the task's own files, the existing test files that mention one of the task's AC IDs, the app's shared test helpers (`conftest.py` and the files in its test folders that are not test files) and, in `apps` mode, the module knowledge files whose `paths` overlap those files; it has `estimated_tokens` (characters / 4 of those files) and `over_budget` set to true when it exceeds `[agents] max_context_tokens` (default 40000) (D0027)

### CLI-CONTEXT-AC05: Plan data in the context bundle

- **Given** a full-lane spec whose `design.md` Tasks miss one AC ID, mention another AC ID twice in one task, and whose Files to change table lists two files
- **When** `specone context <id> --json` runs
- **Then** `design.missing_acs` lists the AC IDs the plan guard (CLI-WORKFLOW-AC03) would name, computed by the guard's own function (empty when it passes); `design.files` lists each row of Files to change as `{path, acs}`; and each task's `covers` lists each AC ID once, in the order first mentioned

### CLI-CONTEXT-AC06: Start step in the next-step output

- **Given** specs in `approved` (full lane without `design.md`, and quick lane), `planned`, `implementing` (with unchecked tasks, and with every task checked and a passing green run), `reviewing` and `verifying`
- **When** `specone next <id> --json` runs
- **Then** the output has `step`: the build step `/specone:spec <id>` starts with (`plan`, `implement`, `review`, `verify` or `done`), computed from the lane, the `design.md` tasks, the last test run and the last review by the rule documented in `docs/cli-json.md`, and null for a spec in any other state

### CLI-CONTEXT-AC07: Adopted specs and host-tool projects

- **Given** a generated spec (`generated: specone adopt`, ADOPT-AC04) with no state file, and a project with `.specify/` or `docs/superpowers/plans/` but no specs
- **When** `specone next <id> --json` and `specone next --json` run
- **Then** the generated spec is never sent to `/specone:spec`: `next <id>` returns action `prove` with the reason that its host tool owns the flow, `command` is the host check (`/speckit.specone.verify` for Spec Kit, the installed `specone-status` entry point for Superpowers, otherwise `/specone:status`) and `cli_command` runs `specone adopt <source>` then `specone validate --require-tests <ID>`; the project-wide rule order (AC03) skips generated specs; a project with host files returns action `adopt` with `specone adopt` (instead of suggesting `/specone:spec`) only when it has no specs or `specone adopt --check` (ADOPT-AC07) would change something; with adopted specs and a current adoption it returns action `prove` with the host check as `command` and `specone validate --require-tests` as `cli_command`

### CLI-CONTEXT-AC08: Smaller context for reviewers

- **Given** a spec whose knowledge has `stack.md`, `conventions.md` and other files
- **When** `specone context <id> --role review --json` runs
- **Then** `role` is `review`, and `knowledge`, `files` and `estimated_tokens` keep only the `stack.md` and `conventions.md` files and the module files AC01 loads; `patterns` is unchanged; without `--role`, `role` is null and the bundle is the one of AC01

## Constraints and non-goals

- Read-only: these commands never change files.
- The rule order is documented in `docs/cli-json.md` and is a public contract (D0011).
- An unknown ID exits 1, the same as `specone state get` (CLI-STATE-AC04) and `specone validate`.
- `specone next` must work where no `.specone/config.toml` exists, so CLI-PROJECT lists it among the commands that do not need a project.
- Review blockers are the open blocker findings in each spec's `review.sarif` (CLI-FINDINGS-AC03). They count as zero while that file does not exist.
- Commands in the `reason` text and in `cli_command` name `.specone/bin/specone` when the project has that launcher, else `specone`.
- For a spec in `spec_review` without `review-request.md`, `command` is `/specone:spec <ID>` (the spec review comes before approval) and `cli_command` is the `specone approve` command; with `review-request.md` the reason is "the spec waits for a developer to review and approve it".

## Glossary

- **Context**: everything a skill needs to know about one spec before it starts work.
- **Trace**: for each AC, the tests that mention its ID (CLI-TRACE).
- **Knowledge files**: short notes about the project (stack, conventions), stored in `.specone/knowledge/`. Common files apply to every app.
- **Token**: the unit AI models count text in; about 4 characters of English.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised for plain language (D0024). An unknown ID now exits 1, to match CLI-STATE-AC06 and finding [8] for validate (findings [8], [13]).
- 2026-11-30: Fixed cross-spec issues and trimmed (5 to 3 ACs: relevant knowledge merged into the context bundle; unknown ID merged into AC02; "no specone gives `init`" merged into AC03; added CLI-FINDINGS dependency for review blockers).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Added handoff note and context budget (D0027), at the product owner's request.
- 2026-12-01: CLI-CONTEXT-AC01 changed by the product owner (D0036): knowledge mode common or app-based.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 5 and 14): Constraints name the project launcher in `reason` and `cli_command`; AC02 reports open blockers for `done` specs.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-5-followups.md items 12 and 13): Constraints: `po_review` next step is `/specone:spec <ID>`; developer-review reason reworded.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md items 1, 6, 14, 21 and 35; Phase 1 checkpoint E2E bug 4 and UX item): new AC05 `design.missing_acs`, `design.files` and de-duplicated `covers`; new AC06 `step` in `specone.next/1`; new AC07 adopted specs never sent to `/specone:spec`, `adopt` suggested for host-tool projects.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md items 5 and 17): AC04 task `files` add the tests, test helpers and module files; AC07 project `next` returns `prove` after a current adoption.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section C2)): AC04 `handoff --task` and the handoff file in the context, so a fresh agent starts only from `specone context`.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section B.3)): AC06 and AC07 name `/specone:spec <id>` and `/specone:status` instead of the removed `/specone:build` and `/specone:superpowers-check`; AC03 (section B.2): the `init` action's command is `/specone:spec <idea>`, which sets up on first use.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.2, recheck round 3): AC04 a task with a `Task: <n>` commit on the branch counts as done, so a resumed run never redoes it.
- 2026-12-04: AC02 and AC03 name placed portable skill entry points (accepted follow-up items 2 and 26).
- 2026-12-04: AC07 uses the placed `specone-status` entry point for Superpowers projects (accepted follow-up items 2 and 26).
- 2026-12-05: Renamed by owner decision D0046: the `product-owner` agent is now `spec-reviewer` (name only; the state `po_review` and `--po-finding` stay).
- 2026-12-05: Changed by owner approval of `docs/proposals/2026-12-05-fewer-agent-calls.md` item 4: new AC08, reviewers get a smaller context (`--role review`).
- 2026-12-06: Changed by owner decision D0048 (upgrade notice): AC03 `specone next` asks for `specone init` while old state names remain.
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-21: Changed by CONTEXT-TRIM (owner decision D0056 item 2): AC04's task bundle lists a data fixture only when the task's tests, task line or plan rows (or a listed `conftest.py` or helper module) name it (CONTEXT-TRIM-AC02); AC text unchanged.
- 2026-12-22: The `specone next` text test follows SIMPLE-NEXT-AC01 (one `run:` line, no `cli:` line, no note on other tools); AC text unchanged.
- 2026-12-22: Amended by COMMAND-CONSISTENCY-AC02/AC03: `specone next` keeps one `command` (portable skills rewrite it to their tool's form); a stale approval of an active spec has `command` `<skill spec> <ID>` (a done spec keeps its CLI line); the upgrade reason names the init skill, or `specone init` in a terminal. AC text unchanged.
- 2026-12-23: Amended by AMENDED-BY-AC02: CLI-CONTEXT-AC01: each row of `spec.acs` gains `amended_by`, the specs that amend that AC, read from History lines. AC text unchanged.
