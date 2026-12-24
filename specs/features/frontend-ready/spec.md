---
id: FRONTEND-READY
title: Frontend-ready specone
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/stack/, plugin/skills/init/, plugin/cli/src/specone/workflow.py, plugin/skills/spec/, plugin/skills/init/SKILL.md, plugin/cli/src/specone/templates/skills/, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [CLI-STACK, CLI-WORKFLOW, SKILL-SPEC]
last_reviewed: 2026-12-07
---

# Frontend-ready specone

## Purpose

specone already works on JavaScript and TypeScript projects. Three gaps
remain for frontend apps (docs/proposals/2026-12-06-frontend-ready.md,
accepted). A frontend app without a test runner is found only when the
first test run fails. UI acceptance criteria can be written as looks
("the button is blue") that no test can check. And some JavaScript test
runners report a test file that does not load as an ordinary failure.

## Users and scenarios

- A React app has no test runner. `specone init` says so before any build
  and suggests Vitest with Testing Library; nothing is installed without the
  owner's yes.
- A spec for a Save button gets the AC "clicking Save shows 'Saved'"; the
  colour of the button goes under Constraints.

## Requirements

- When a frontend app has no test runner, the system shall say so early and
  suggest the standard setup without installing it.
- UI ACs shall be checkable behaviour.
- A JavaScript test file that does not load shall count as a collection
  error.

## Acceptance criteria

### FRONTEND-READY-AC01: A missing UI test runner is found early

- **Given** an app that `specone stack detect` reports as `kind:
  frontend-web` (CLI-STACK-AC06), with none of these runner packages in the
  dependencies or devDependencies of its `package.json` or the workspace
  root's: `vitest`, `jest`, `@playwright/test`, `cypress`, `mocha`, `karma`,
  `jasmine`, `@web/test-runner`, `ava`; and no `test` script naming a runner
  command (`vitest`, `jest`, `playwright test`, `cypress run`, `mocha`,
  `node --test`, `ng test`, `karma`)
- **When** `specone stack detect` runs
- **Then** that app gets the warning `ui_test_runner_missing` (after
  `no_test_command` in its warnings, `files: ["package.json"]`) with the
  message "no UI test runner for <app> (<framework>); suggested: Vitest
  with Testing Library for components, Playwright for end-to-end"; any
  other app gets no such warning

### FRONTEND-READY-AC02: The skills ask, never install

- **Given** the init skill (at its stack step) and the spec skill (before it
  writes ACs for a `frontend-web` app), and their portable copies
- **When** `specone stack detect --app <app> --json` reports
  `ui_test_runner_missing`
- **Then** the skill shows the suggested setup and asks one question with a
  suggested answer, in place of the `no_test_command` proposal for that
  app; it installs nothing and writes no test command unless the owner
  says yes in this session

### FRONTEND-READY-AC03: UI ACs are checkable behaviour

- **Given** the spec skill and its portable copy
- **When** it writes ACs for a UI feature
- **Then** each AC states what a test can check (a click, a text shown, a
  state reached), and purely visual details (colour, spacing, fonts) go
  under Constraints and non-goals for human review

### FRONTEND-READY-AC04: JavaScript load errors are collection errors

- **Given** a failing test run (not exit 0, and not a command that could not
  start) whose output shows a Vitest or Jest test file that could not load:
  `Failed to load url`, `Failed to parse source for import analysis`,
  `Transform failed`, `No test suite found in file`, or a `SyntaxError` on
  the line right after a file-level header (Vitest `FAIL <file> [ <file> ]`)
- **When** `specone testrun` records it
- **Then** the run has `collection_error: true`, even when other test files
  ran, and the text output says the tests did not run; a `SyntaxError`
  under a test-level header (`FAIL <file> > <test name>`) or from
  `JSON.parse` inside a test does not match, and the run stays red

## Constraints and non-goals

- The framework comes from runtime dependencies, as in CLI-STACK-AC06; test
  runners may be in dependencies or devDependencies. CLI-STACK's
  warning-code list gains `ui_test_runner_missing` (CLI-STACK gets a
  History line); docs/cli-json.md documents it.
- Mocha's load errors are already caught by the Node frames; no new Mocha
  rule.
- Detection reads `package.json` only; it runs nothing.
- Testing stays lean: CI plus the existing Node eval apps, no new paid
  evals.
- No new dependency in specone itself.

## Glossary

- **UI framework:** a library that renders a web interface.
- **Test runner:** the tool that finds and runs test files.
- **Collection error:** a run that stopped before any test ran.
- **Portable copies:** the copies of the skills for AI tools other than
  Claude Code.

## Open questions

## History

- 2026-12-07: Created (owner: "do those left"; accepted proposal
  2026-12-06-frontend-ready; ACs approved in advance by the owner:
  "approval ok").
- 2026-12-07: Spec review applied: trigger tied to `frontend-web`, wider
  runner list and `test` script check, warning order and message, when the
  skills check, exact load-error forms (Mocha dropped), partial loads.
- 2026-12-22: Changed by CLEAR-QUESTIONS (AC02's question ends with `Recommended:`); AC text unchanged.
