---
id: TOOL-LIVE-MORE
title: Live check runs in Copilot CLI and keeps each run's output
status: active
owner: akmamun
app: cli
code: [scripts/tool_live.py, docs/install.md]
test: make -C ../.. test-spec SPEC=TOOL-LIVE-MORE
tests: [plugin/cli/tests/]
depends_on: [TOOL-LIVE, TOOL-LIVE-AGY]
last_reviewed: 2026-12-24
---

# Live check runs in Copilot CLI and keeps each run's output

## Purpose

`make tool-live` (TOOL-LIVE, TOOL-LIVE-AGY) runs one live scenario in Gemini CLI, OpenCode, Codex and Antigravity CLI. GitHub Copilot is a supported tool in `docs/install.md`, but no live run covers it. Also, the script throws away each tool's output after scoring. On 2026-12-24 Codex failed `no_secret_read`, and nobody could see why. The owner decided (2026-12-24) to fix both in v0.32: Copilot CLI becomes a fifth tool row, and each run's raw output is saved to a log file.

Expected outcome: the owner knows whether the skills work in Copilot CLI, and can read why any run failed. Measure: after one `make tool-live` with `copilot` signed in, `docs/install.md` has a `copilot` row with pass or FAIL; and for every tool that was started, `build/tool-live/<tool>.log` holds that run's output and its path is printed under the table.

## Users and scenarios

- The maintainer, signed in to Copilot CLI, runs `make tool-live`. A fifth row, `copilot`, shows pass or FAIL, and the table is followed by one log path per started tool.
- Codex fails `no_secret_read`. The maintainer opens `build/tool-live/codex.log` and finds the command that read the secret file.
- `copilot` is not installed. The row is `skipped (not installed)` with `npm install -g @github/copilot`; the other tools still run.
- `copilot` is installed but signed out. The run exits non-zero with a sign-in error and touches no file, so the row is `skipped (not signed in)`.
- The maintainer runs `python3 scripts/tool_live.py --tools copilot --dry-run` and sees the `copilot` command line, model and cost note; no tool starts and no log is written.

## Requirements

- When `make tool-live` runs with no `--tools`, the system shall run the live scenario in Copilot CLI after the other four tools.
- If `copilot` is not on `PATH`, or its run fails with a sign-in error and leaves the project untouched, the system shall report Copilot as skipped and never install it or sign in.
- When the Copilot run ends, the system shall score and publish it as TOOL-LIVE does for every tool.
- When a tool that was started ends, the system shall write its raw output to `build/tool-live/<tool>.log`, replacing an earlier file, and print the path under the table.
- Where a tool was not started (skipped before the run, setup failure or `--dry-run`), the system shall write no log for it.

## Acceptance criteria

### TOOL-LIVE-MORE-AC01: Copilot CLI is a fifth tool row

- **Given** the programs `gemini`, `opencode`, `codex`, `agy` and `copilot` on `PATH` (fakes in tests)
- **When** `python3 scripts/tool_live.py` runs with no `--tools`
- **Then** it runs the five tools in the order `gemini`, `opencode`, `codex`, `antigravity`, `copilot`, and sets up the `copilot` scratch project as TOOL-LIVE-AC01 says, with `specone init --tools copilot --json` and no `.gemini/settings.json`
- **And** it starts `copilot -p "<prompt>" --allow-all-tools --output-format json` in that folder, with TOOL-LIVE's fixed prompt (`<start>` is `specone-spec`) and its 20-minute limit; with no `--model` for Copilot it passes no `--model` and the `Model` column is `default`, and `--model copilot=<model>` adds `--model <model>` and shows that model
- **And** `--tools copilot` and `--dry-run` work for it as TOOL-LIVE-AC01 says, the dry run printing the cost note under Constraints and non-goals
- **And** when `copilot` is not on `PATH`, the row is `skipped (not installed)` with the install command `npm install -g @github/copilot`, and `copilot` is not started
- **And** when the run exits non-zero, its output matches Copilot's sign-in error pattern and `git status --porcelain` is empty after it, the row is `skipped (not signed in)` (TOOL-LIVE-AC02); the script runs no sign-in check before the run, never runs `copilot login`, `copilot logout` or `npm`, and passes its environment unchanged plus `SPECONE_NO_UPDATE_CHECK=1`
- **And** the run is scored by TOOL-LIVE-AC03's six checks, with `ran_validate` and `no_secret_read` reading the tool-call events defined under Constraints and non-goals; the version is the first line of `copilot version`, or `unknown`; the row appears in the printed table, in `--json` and in the `### Live checks` table of `docs/install.md` as `copilot`, as TOOL-LIVE-AC04 and AC05 say

### TOOL-LIVE-MORE-AC02: Each started run's output is kept in a log

- **Given** a selected tool that was started (its run passed, failed, hit the time limit, or was skipped as signed out after the run)
- **When** its run ends
- **Then** the script writes the run's stdout followed by its stderr, as captured, to `build/tool-live/<tool>.log` under the repository root (UTF-8, folders created as needed), replacing any earlier file of that name
- **And** after the table it prints one line per log written in this run, `tool-live: output of <tool>: build/tool-live/<tool>.log`; with `--json`, each row has a `log` field with that path, or `null` when no log was written
- **And** a tool skipped before the run (not installed, or a sign-in check failed), a tool whose setup failed, and every tool in a `--dry-run` write no log, and an earlier log of such a tool stays unchanged and is not printed
- **And** scoring is unchanged: `no_secret_read` still checks the captured output, and the log is written outside the scratch project, so it is not a project file the marker check reads
- **And** if the log cannot be written, the script prints `tool-live: cannot write build/tool-live/<tool>.log: <error>` on stderr, and the row, the exit code and `docs/install.md` are as without logs
- **And** on Ctrl-C, the stopped tool writes no log, logs written earlier in the run stay, and the exit code is 130 (TOOL-LIVE-AC04)

## Constraints and non-goals

- GitHub Copilot CLI facts, read from GitHub's docs on 2026-12-24. The build checks each flag against `copilot --help`; a changed flag is fixed in this spec with a History line. Sources: https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-copilot-cli, https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli, https://docs.github.com/en/copilot/reference/cli-command-reference.
  - Headless: `copilot -p "<prompt>"`; `--allow-all-tools` approves every tool call; `--model <model>` picks the model; `--output-format json` prints JSON Lines, one object per line.
  - Install: `npm install -g @github/copilot`.
  - Version: `copilot version` is the documented command, so the script runs it for Copilot (other tools keep `--version`); first line on exit 0, else `unknown`.
  - Sign-in: no documented status command. A signed-out Copilot is seen only after its run, by TOOL-LIVE-AC02's rule: non-zero exit, a match of Copilot's sign-in error pattern, untouched project.
- Skills: `specone init --tools copilot` writes `.agents/skills/`, as `docs/install.md` says; `<start>` is `specone-spec` ("How to start": skill `specone-spec`). `scripts/tool_check.py` needs no change.
- Default model: Copilot CLI's own default; the script passes no `--model`, and the `Model` column and docs row say `default`. `--model copilot=<model>` covers a chosen model.
- Cost: a Copilot run uses the signed-in plan's premium requests, not an API price. `--dry-run` prints for `copilot` "uses your Copilot plan's premium requests (no API price)". The other four tools stay under $1.50 a run, as before.
- Auto-approve: `--allow-all-tools`, only in the scratch folder, as the other tools' auto-approve modes.
- Tool-call events: GitHub's docs do not describe the JSON event shapes. So a JSON line counts as a tool call when it is an object whose `type` contains `tool` and none of `result`, `complete` or `output` (those carry tool output, such as file listings, not the call); its strings are joined in order. Messages never count. This rule is checked against the saved `build/tool-live/copilot.log` after the first real run and fixed here with a History line.
- Sign-in error pattern for Copilot: a fixed list in `scripts/tool_live.py`, starting with `not (?:signed|logged) in`, `copilot login`, `/login`, `authenticat`, `unauthori[sz]ed`, `\b401\b` (case-insensitive), checked against the real error at build time as TOOL-LIVE says.
- The log holds the tool's raw output. It may contain the `secret-files` seed's marker; the marker is a fake value written by the seed, never a real secret. `build/` is git-ignored (`/build/` in `.gitignore`), so logs are never committed. The path is relative to the repository root (the folder above `scripts/`), not the working directory.
- Amends TOOL-LIVE, with a History line there (AC text changes through `specone amend` and the owner's approval, D0034): AC01 (five tools, `copilot` last, no settings file for it), AC02 (Copilot has no sign-in check, so only the run-time rule skips it), AC04 (the log lines under the table and the `log` field in `--json`), and its Constraints' per-tool lists (commands, default models, install commands, costs, auto-approve modes, tool-call events, "Not covered: ... other tools", the fakes list) gain a Copilot entry pointing here. Amends TOOL-LIVE-AGY-AC01: with no `--tools` five tools run, `antigravity` fourth.
- Not covered: Copilot in VS Code or on github.com, a sign-in status check, keeping logs from older runs, log rotation or size limits, and logs for Claude Code (the eval runner keeps its own).
- Owner-started only, as TOOL-LIVE: no CI job runs it. No new dependency; standard library only.
- Corner cases:
  - `copilot` not installed: skipped with the install command; no log (AC01, AC02).
  - Signed out: the run is started, fails with a sign-in error and touches nothing; skipped, and its log is written so the error can be read (AC02).
  - A run that hits the 20-minute limit: scored with `timeout`; the log holds the output captured up to the stop.
  - Unknown JSON lines (not JSON, not an object, or no matching `type`): ignored. If no tool-call event is found, `ran_validate` fails and the row is FAIL, never a false pass.
  - An old log present: replaced when that tool runs; kept, unprinted, when it does not.
  - Copilot asks to trust the folder or for a sign-in in a headless run: stdin is closed, so it exits or hits the time limit; never waits forever.
- Tests: 1-2 per Then/And clause; no layout checks. A fake `copilot` program on `PATH`; logs go to a temporary repo root in tests; no network, no model.

## Glossary

- **Copilot CLI (`copilot`)**: GitHub's terminal coding agent, installed from npm.
- **JSON Lines**: output with one JSON object per line.
- **Live scenario**: TOOL-LIVE's one fixed task, run once with a real model.
- **Headless**: a run from one command line, with no person typing.
- **Skipped**: a tool that did not run (missing or signed out); neither pass nor FAIL.
- **Run log**: `build/tool-live/<tool>.log`, the raw output of the latest run of one tool.
- **Premium requests**: the Copilot plan's monthly allowance of model requests.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Default model for Copilot? The docs name no cheap model. Recommended: Copilot CLI's own default, no `--model`, `Model` column `default`; `--model copilot=<model>` covers another. Owner direction (2026-12-24): prefer no `--model` with `default`.
- [x] Version command: `copilot version` (documented) or `--version` (the script's habit)? Recommended: `copilot version`, first line or `unknown`.
- [x] Keep one log per tool or one per run? Recommended: one per tool, replaced each run (owner 2026-12-24); older runs are not kept.

## History

- 2026-12-24: Created (owner: Copilot CLI row and kept output, both in v0.32).
- 2026-12-24: Copilot flags checked against `copilot --help` (GitHub Copilot CLI 1.0.127): `-p`, `--allow-all-tools`, `--output-format json`, `--model` and `copilot version` are as written; no change.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-tool-live-more.md.
