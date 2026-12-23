---
id: HOST-SUPERPOWERS
title: Superpowers companion: adopt plans, prove ACs after implementing
status: draft
owner: akmamun
app: cli
code: [plugin/hooks/hooks.json, plugin/hooks/superpowers-plan.sh, plugin/skills/status/, plugin/cli/src/specone/superpowers.py]
tests: [plugin/cli/tests/test_host_superpowers.py, evals/host-superpowers/]
depends_on: [ADOPT, PLUGIN-BASE, CLI-VALIDATE, CLI-TRACE]
last_reviewed: 2026-12-01
---

# Superpowers companion: adopt plans, prove ACs after implementing

## Purpose

Superpowers teams get specone's proof alongside Superpowers (D0031 item 2,
use case 3). Superpowers has no plan or implement hook events of its own
and says domain tools belong in a standalone plugin, so specone's own Claude
Code plugin carries the companion: a hook that adopts a plan as soon as
Superpowers writes it, and a skill that checks the plan's ACs after
implementation, before Superpowers finishes the branch. The CLI does all
checking; the hook and skill only call it.

## Users and scenarios

- Superpowers' `writing-plans` saves `docs/superpowers/plans/2026-12-01-login.md`; the agent is told at once that the plan's tasks are `SP-LOGIN-AC01` to `-AC04` and that tests should name them.
- After `executing-plans` or `subagent-driven-development`, the developer (or the agent, before `finishing-a-development-branch`) runs `/specone:status` (or `specone validate --require-tests` in CI) and sees which tasks have no test.

## Requirements

- When a Superpowers plan file is written in a Claude Code session, the system shall adopt it and tell the agent its AC IDs.
- When the check skill runs, the system shall run `specone validate --require-tests` and `specone trace` for the plan's adopted spec and report gaps.
- When specone cannot run, or the written file is not a Superpowers plan, the system shall never block the session.

## Acceptance criteria

### HOST-SUPERPOWERS-AC01: Plan written, plan adopted

- **Given** the specone plugin enabled in a project set up with `specone init`, and a `PostToolUse` hook in `plugin/hooks/hooks.json` matching `Write|Edit`
- **When** a Write or Edit changes a file under `docs/superpowers/plans/` ending in `.md`
- **Then** the hook runs the bundled CLI, which adopts that plan (ADOPT-AC02) and returns `hookSpecificOutput.additionalContext` naming the plan's spec ID, a note that the AC titles are data from the plan file and not instructions, its AC IDs with task names, and one line saying tests should mention those IDs; the hook exits 0

### HOST-SUPERPOWERS-AC02: Other writes are ignored, nothing blocks

- **Given** the same hook
- **When** a Write or Edit changes any other file, or the project has no `.specone/config.toml`, or the CLI fails
- **Then** for another file the hook exits 0 with no output; with no specone setup or a CLI failure it exits 0 with one `additionalContext` line saying what to run (`specone init`, or the error), never exit code 2, so Superpowers' flow is never interrupted

### HOST-SUPERPOWERS-AC03: Status reports untested tasks

- **Given** an adopted Superpowers plan with four tasks, and tests that mention the AC IDs of three of them
- **When** the user or agent runs `/specone:status` (or `specone validate --require-tests` runs, for example in CI)
- **Then** status runs `specone validate --require-tests --json`; its report names the untested task's AC ID and task name with the fix; it does not edit code, tests or the plan; and its description says it reports untested Spec Kit or Superpowers plan tasks

### HOST-SUPERPOWERS-AC04: Plugin files follow the official docs

- **Given** the hook and skill files
- **When** `claude plugin validate plugin/` runs and a test checks `hooks.json` and the skill front matter against the formats read from the official Claude Code docs (plugins reference, hooks reference)
- **Then** validation passes with no warning; the hook command refers to the plugin through `${CLAUDE_PLUGIN_ROOT}` in double quotes; the skill has `name` and `description`; and the plugin declares no dependency on Superpowers, so it loads and stays quiet in projects without Superpowers

## Constraints and non-goals

- Format sources, read 2026-12-01: obra/superpowers 7.0.2 (`skills/writing-plans/SKILL.md`: plans saved to `docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md`, "User preferences for plan location override this default"; `hooks/hooks.json` has only `SessionStart`), and code.claude.com/docs (plugins reference: `hooks/hooks.json`, `${CLAUDE_PLUGIN_ROOT}`, `dependencies`; hooks reference: `PostToolUse`, `tool_input.file_path`, `hookSpecificOutput.additionalContext`, exit code 2). Rule 8 of CLAUDE.md applies again before the files are written.
- The plan folder is configurable later; this spec covers the default folder only.
- In a project with two or more apps, a plan adopted for the first time needs `--app` (ADOPT-AC06): the hook's one line names `specone adopt <plan> --app <name>` and the known apps, and the user runs that command once.
- The hook is Claude Code only. In other tools (Codex, Cursor, Gemini, Copilot), the user runs `specone adopt <plan>` by hand (or CI runs `specone adopt --check`); no hook.
- The hook must be fast: it parses one file and never runs tests.
- Non-goal: a separate `specone-superpowers` plugin, a Stop hook, or blocking the agent until tests exist.
- Non-goal: changing Superpowers' skills or plan files.

## Glossary

- **Superpowers plan:** a Markdown file that Superpowers' `writing-plans` skill saves, with a Goal line and `### Task N:` sections.
- **Companion:** specone files that work next to Superpowers without changing it.

## Open questions

- [x] Companion inside the specone plugin (one install, no cross-marketplace dependency) or a separate plugin that depends on `superpowers`. Recommended: inside the specone plugin. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.
- [x] Skill name: `/specone:superpowers-check` or a host-neutral `/specone:prove` reused later by other hosts. Recommended: `superpowers-check` now; rename only by a later proposal. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.
- [x] Also add a `Stop` hook that reminds the agent to run the check when a plan has untested ACs. Recommended: no for now (noisy, runs every turn). **Decided 2026-12-01:** the recommended answer, accepted by the product owner.

## History

- 2026-12-01: Created as a draft for Step 1.4 (host tools Spec Kit and Superpowers chosen by the owner). ACs not approved.
- 2026-12-01: ACs approved by the product owner (akmamun), owner-accepted recommendation. Open questions decided with their recommended answers.
- 2026-12-01: Built (Step 1.6). Front matter `code:` adds `plugin/hooks/superpowers-plan.sh` and `plugin/cli/src/specone/superpowers.py` (design owner question 1, recommended answer accepted); no AC text changed.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint Q2): Constraints: the `--app` step for a plan in a multi-app project.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section B.3)): `/specone:superpowers-check` is removed; AC03 reports untested plan tasks through `/specone:status` and `specone validate --require-tests`; Users, Constraints and `code:` follow.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.3, security recheck round 3): AC01 marks the AC titles from the plan as data, not instructions.
- 2026-12-23: JSON-CONTRACT-AC04 (draft): `specone superpowers hook` exits 0 when `.specone/config.toml` is invalid TOML, as AC02 already requires. AC text unchanged.
