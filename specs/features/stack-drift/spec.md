---
id: STACK-DRIFT
title: specone notices a new app or language the stack file does not cover
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/stack/, plugin/cli/src/specone/context.py, plugin/cli/src/specone/validate.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-STACK, NEXT-ONE-STEP, GO-STACK]
last_reviewed: 2026-12-12
---

# specone notices a new app or language the stack file does not cover

## Purpose

`specone init` writes each app's stack (language, versions, test and lint
commands) once. If a repository later gains an app in another language, for
example a Go service added to a Python repository, or changes a version in a
manifest, nothing tells the owner: the new app has no test command and no
dependency audit until someone re-runs `specone stack detect` by hand. Tools
such as Dependabot and Renovate find new manifest files on their own; specone
should too, and say so as the next step, without changing files by itself.

## Requirements

- When a folder with its own manifest is not covered by stack.md, the system
  shall warn `stack_new_app` and name the one command that adds it.
- When an app's manifest or lock file no longer matches stack.md, the system
  shall warn `stack_changed`.
- When any command other than `specone stack detect --write` runs, the system
  shall leave stack.md and the config unchanged.

## Acceptance criteria

### STACK-DRIFT-AC01: A new app is noticed

- **Given** a project whose stack.md does not cover a folder that has its own
  manifest (`go.mod`, `package.json`, `pyproject.toml` or another manifest
  specone detects)
- **When** `specone validate`, `specone status` or `specone next` runs
- **Then** validate warns `stack_new_app` naming the folder and language, and,
  when nothing else waits, `specone next` names one step: detect the new app,
  with `cli_command` `specone stack detect --write`

### STACK-DRIFT-AC02: A changed manifest is noticed

- **Given** an app whose manifest or lock file now gives a different language
  version or test command than its stack.md records
- **When** `specone validate` runs
- **Then** it warns `stack_changed` naming the app, the value in stack.md and
  the new one

### STACK-DRIFT-AC03: Nothing changes by itself

- **Given** either warning
- **When** any specone command other than `specone stack detect --write` runs
- **Then** stack.md and the config stay unchanged; the owner confirms the new
  stack as for a first detection

## Constraints and non-goals

- Ignored folders (`node_modules`, `vendor`, `.venv`, build output, git-ignored
  paths) never count as apps.
- The check reuses the single file walk per command (FAST-STATUS); no extra
  tree walk.
- The new warning codes go in docs/cli-json.md (DOCS-MATCH-CLI).
- No new dependency.

## History

- 2026-12-12: Created (owner: "make sure future auto sync ... if same repo add
  other language"; "do what is better, make sure standard").
- 2026-12-12: Requirements reworded to the standard form "When <trigger>, the system shall <response>" (owner).
