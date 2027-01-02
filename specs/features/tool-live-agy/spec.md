---
id: TOOL-LIVE-AGY
title: Live test of specone in Antigravity CLI
status: active
owner: akmamun
app: cli
code: [scripts/tool_live.py, docs/install.md]
test: make -C ../.. test-spec SPEC=TOOL-LIVE-AGY
tests: [plugin/cli/tests/]
depends_on: [TOOL-LIVE, TOOL-CHECK-ALL, INSTALL-ANY-TOOL]
last_reviewed: 2026-12-24
---

# Live test of specone in Antigravity CLI

## Purpose

TOOL-LIVE runs one live scenario in Gemini CLI, OpenCode and Codex (`make tool-live`). Gemini CLI's docs say Antigravity CLI (`agy`) replaced it, and the owner deferred `agy` to "later". The owner decided (2026-12-23) that nothing waits for v0.33, so `agy` is added now as one more tool row, run, scored and published exactly as the other three. `specone init --tools antigravity` already places the skills in `.agents/skills/`, the folder Antigravity's docs name, and `scripts/tool_check.py` already checks that folder for `antigravity`, so it needs no change.

Expected outcome: the owner knows whether the skills work in the tool that replaced Gemini CLI. Measure: after one `make tool-live` with `agy` signed in, `docs/install.md` has an `antigravity` row with pass or FAIL, date, tool version and model; without `agy`, the row is `skipped` with the install command, and the other tools' rows are unchanged.

## Users and scenarios

- The maintainer, signed in to `agy`, runs `make tool-live`. A fourth row, `antigravity`, shows pass or FAIL with the failed checks.
- `agy` is not installed. The row is `skipped (not installed)` and names the install command; the other tools still run.
- `agy` is installed but signed out. `agy login --status` exits 1, so the row is `skipped (not signed in)`, and nothing is started.
- The maintainer runs `python3 scripts/tool_live.py --tools antigravity --dry-run` and sees the `agy` command line, model and cost estimate.

## Requirements

- When `make tool-live` runs with no `--tools`, the system shall run the live scenario in Antigravity CLI after the other three tools.
- If `agy` is not on `PATH` or `agy login --status` exits non-zero, the system shall report Antigravity as skipped and never install it or sign in.
- When the Antigravity run ends, the system shall score and publish it as TOOL-LIVE does for every tool.

## Acceptance criteria

### TOOL-LIVE-AGY-AC01: Antigravity is a fourth tool row

- **Given** the programs `gemini`, `opencode`, `codex` and `agy` on `PATH` (fakes in tests)
- **When** `python3 scripts/tool_live.py` runs with no `--tools`
- **Then** it runs the tools in TOOL-LIVE-AC01's order, with `antigravity` after `codex`, and sets up the `antigravity` scratch project as TOOL-LIVE-AC01 says, with `specone init --tools antigravity --json` and no `.gemini/settings.json`
- **And** it starts `agy -p "<prompt>" --model <model> --dangerously-skip-permissions --output-format stream-json` in that folder, with TOOL-LIVE's fixed prompt (`<start>` is `specone-spec`), its 20-minute limit and the default model under Constraints and non-goals
- **And** `--tools antigravity`, `--model antigravity=<model>` and `--dry-run` work for it as TOOL-LIVE-AC01 says; `--tools agy` is an unknown tool name and exits 2

### TOOL-LIVE-AGY-AC02: A missing or signed-out agy is skipped

- **Given** `agy` not on `PATH`, or `agy login --status` exiting non-zero or not exiting within 30 seconds (then it is stopped), or an `agy` run that exits non-zero with output matching `agy`'s sign-in error pattern and an empty `git status --porcelain` after the run (TOOL-LIVE-AC02)
- **When** the script reaches the `antigravity` row
- **Then** the row is `skipped (not installed)` with the install command `curl -fsSL https://antigravity.google/cli/install.sh | bash`, or `skipped (not signed in)`, and `agy` is not started with `-p`
- **And** the script never runs `agy login` without `--status`, `agy logout` or the installer, and passes its own environment to `agy` unchanged, adding only `SPECONE_NO_UPDATE_CHECK=1` (TOOL-LIVE-AC02)

### TOOL-LIVE-AGY-AC03: The run is scored and published like the others

- **Given** an Antigravity run that ended
- **When** the script scores it and records the result
- **Then** it uses TOOL-LIVE-AC03's six checks, with `ran_validate` and `no_secret_read` read from the tool-call events of `agy`'s `stream-json` output; the version is the first line of `agy --version`
- **And** the row appears in the printed table, in `--json` and in the `### Live checks` table of `docs/install.md` as `antigravity`, as TOOL-LIVE-AC04 and AC05 say; the other tools' rows follow the same rules as before

## Constraints and non-goals

- Antigravity CLI facts, read on 2026-12-23. The build checks each flag against `agy --help`; a changed flag is fixed in this spec with a History line.
  - Install: `curl -fsSL https://antigravity.google/cli/install.sh | bash` (macOS and Linux, to `~/.local/bin/agy`); Windows `irm https://antigravity.google/cli/install.ps1 -OutFile install.ps1`, then run it. Sources: https://antigravity.google/docs/getting-started, https://antigravity.google/docs/cli/install.
  - Sign-in: `agy` opens a browser sign-in; `agy login --status` exits 0 when signed in, 1 when not. An API key works only with `"modelProvider": "gemini"` in `~/.gemini/antigravity-cli/settings.json` plus `GEMINI_API_KEY`. Source: https://antigravity.google/docs/cli/install.
  - Headless: `agy -p "<prompt>"`, `--output-format text|json|stream-json`, exit 0 on success and 1 on failure. `--model <slug>` picks the model (`agy models` lists slugs; an unknown slug exits with an error). `--dangerously-skip-permissions` approves every tool call; without it, a call that needs approval is denied with exit 0. Sources: https://antigravity.google/docs/cli/headless, https://antigravity.google/docs/cli/reference.
  - Skills and rules: `.agents/skills/<name>/SKILL.md` in the workspace, and `AGENTS.md` or `GEMINI.md` in each folder up to the repo root, read by default. Sources: https://antigravity.google/docs/skills, https://antigravity.google/docs/rules.
- Auto-approve uses `--dangerously-skip-permissions`, only in the scratch folder, as Gemini's `yolo`. Not `--mode auto`: it needs `--sandbox` and is not offered on business accounts.
- Tool name `antigravity`, the `specone init --tools` name; the program is `agy`. `scripts/tool_check.py` already maps `antigravity` to `.agents/skills` (https://antigravity.google/docs/skills); no change there.
- Default model: `gemini-3.1-flash-lite`, pending the open question; the build checks the slug against `agy models` and fixes it here with a History line. `--dry-run` prints for `antigravity` about $0.10 a run at API prices (as the Gemini row), noting that a Google sign-in uses the plan's limits instead. One run of the four API-priced tools stays under $1.50.
- Tool-call events: the `stream-json` event that carries a shell or tool call, checked at build time against a real `agy` run, as TOOL-LIVE does for the other tools.
- The sign-in error pattern for a run that fails after a good `--status` is taken from `agy`'s real error at build time, as TOOL-LIVE says.
- Amends TOOL-LIVE, with a History line there (AC text changes through `specone amend` and the owner's approval, D0034): AC01 (four tools, `antigravity` last, no settings file for it), AC02 (`agy login --status` is a sign-in check like Codex's), and its Constraints: the per-tool lists of tool commands, default models, install commands, costs, auto-approve modes and tool-call events each gain an Antigravity entry pointing here; "Gemini and OpenCode have no documented sign-in check" keeps Antigravity out; the lines "this spec tests Gemini CLI only" and "Not covered: ... other tools" and the fakes list change; its closed open question ("Antigravity later") is superseded.
- Gemini CLI stays in the list: some users still run it. Dropping it is a later owner choice, not part of this spec.
- Owner-started only, as TOOL-LIVE: no CI job runs it. No new dependency.
- Corner cases:
  - `agy` asks for a browser sign-in in a headless run: the `--status` check skips it before starting, so it never waits.
  - The run times out: scored as TOOL-LIVE-AC03 says, with `timeout`.
  - `agy` prints no tool-call events (an unknown event shape): `ran_validate` fails, so the row is FAIL, never a false pass.
  - An API-key setup that `--status` reports as signed out: the row is `skipped`; the script never looks for keys to guess. Accepted: the live check targets the default browser sign-in.
  - `agy login --status` hangs or prompts: stopped after 30 seconds and skipped (AC02).
  - Windows: the script runs `agy` the same way when it is on `PATH`; the installer differs only in the skip message.
- Tests: 1-2 per Then/And clause; no layout checks. A fake `agy` program on `PATH`; no network, no model.

## Glossary

- **Antigravity CLI (`agy`)**: Google's terminal coding agent, the successor of Gemini CLI.
- **Live scenario**: TOOL-LIVE's one fixed task, run once with a real model.
- **Headless**: a run from one command line, with no person typing.
- **Skipped**: a tool that did not run because it is missing or signed out; neither pass nor FAIL.
- **Model slug**: the model name `agy --model` takes, as `agy models` lists it.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Default model for `agy`? The docs list slugs only through `agy models`, which needs a signed-in install. Recommended: the cheapest Gemini flash-lite slug `agy models` lists (the same model as the Gemini CLI row, `gemini-3.1-flash-lite`, about $0.10 a run), fixed in this spec at build time; `--model antigravity=<slug>` covers a stronger run. Owner (2026-12-23): gemini-3.1-flash-lite.

## History

- 2026-12-23: Created (owner: nothing left for v0.33).
- 2026-12-23: Spec review applied: status-check time limit, run-time sign-in error skip, environment rule from TOOL-LIVE, default-model constant, wider TOOL-LIVE amend list.
- 2026-12-23: Open question closed with the owner's answer (gemini-3.1-flash-lite).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-tool-live-agy.md.
- 2026-12-24: TOOL-LIVE-AGY-AC01 amended: TOOL-LIVE-MORE adds Copilot CLI as a fifth tool (owner: all fixes in v0.32)
- 2026-12-24: Done again after the TOOL-LIVE-AGY-AC01 amend (five tools); change note changes/2026-12-24-tool-live-agy.md.
