---
id: INSTALL-ANY-TOOL
title: Use specone from any AI tool: pull into the repo, place skills
status: draft
owner: akmamun
app: cli
code: [specone, plugin/cli/src/specone/tools.py, scripts/dist.py]
tests: [plugin/cli/tests/test_tools.py, plugin/cli/tests/test_dist.py, evals/install-any-tool/]
depends_on: [CLI-INIT, PLUGIN-BASE]
last_reviewed: 2026-11-30
---

# Use specone from any AI tool: pull into the repo, place skills

## Purpose

Not every team uses Claude Code. A team using Codex, Cursor, Gemini or Copilot can pull specone into its own repo, for example as a git submodule (D0020). One command then sets specone up and copies or links the specone skills into the folder each AI tool reads. Running it twice is safe: it changes nothing the second time and never overwrites a file it did not create.

## Users and scenarios

- A team adds specone as a git submodule at `tools/specone` and runs `tools/specone/specone init --tools codex,cursor`.
- A developer runs the same command again after an update and expects nothing to break.

## Requirements

- When specone is pulled into a repo, the system shall run the bundled CLI through a launcher at the specone repo root.
- When skills are placed for a tool, the system shall use the skills folder documented by that tool.
- When a target file already exists and differs, the system shall leave it alone and report it.

## Acceptance criteria

### INSTALL-ANY-TOOL-AC01: Pull into the repo

- **Given** specone added as a git submodule at `tools/specone` in a project
- **When** the user runs `tools/specone/specone init --tools claude`
- **Then** the launcher at the specone repo root runs the bundled CLI, and init exits 0

### INSTALL-ANY-TOOL-AC02: Skills placed for each tool

- **Given** a project with specone pulled in
- **When** `specone init --tools <list> --json` runs with any of claude, codex, cursor, gemini, antigravity, copilot, windsurf, cline, opencode, zed (`antigravity` is a second name for the folder `gemini` uses; Antigravity CLI replaced Gemini CLI and both read it)
- **Then** for each tool the skills are symlinked into that tool's documented skills folder, or copied when a symlink fails; the JSON output lists `{tool, path, method}` per item, where method is one of `link`, `copy`, `update`, `unchanged`, `conflict` or `remove`; and an unknown name, such as `--tools vim`, exits 2, writes no file, and lists the valid names

### INSTALL-ANY-TOOL-AC03: Safe to run again

- **Given** a project where `specone init --tools <list>` already ran, and one skill target path now holds a different file
- **When** the same command runs again with `--json`
- **Then** items already in place are reported with method `unchanged`, the different file is left as it is, reported with method `conflict` and named in the warning `skills_conflict` (the exit code stays 0), and without `--replace-skills` no file is modified except that an untouched copy of a skill the release no longer ships is removed (method `remove`); init records the tool names in the config's `tools` line, and a later `specone init` without `--tools` re-checks the skills of the recorded tools and reports them the same way

### INSTALL-ANY-TOOL-AC04: Slim dist branch

- **Given** a specone checkout, with and without a commit
- **When** `make dist` runs
- **Then** with a commit, the local `dist` branch is created or updated to hold only the runtime files (D0029), its commit message names the source branch and commit (`dist: build from <branch> <sha12>`), a run with nothing changed reports `unchanged` and names the tip's source commit, and nothing is pushed; with no commit it exits 1 and no branch is written

### INSTALL-ANY-TOOL-AC05: Portable launcher

- **Given** a project with specone as a git submodule on the `dist` branch at `tools/specone`, where `tools/specone/specone init` ran and its files were committed
- **When** a teammate runs `git clone --recursive` in another folder and then `.specone/bin/specone --version`
- **Then** the launcher finds the submodule's CLI by a path relative to itself and exits 0, without running init again

### INSTALL-ANY-TOOL-AC06: Portable skills name their own commands

- **Given** the plugin skills, which name commands as `/specone:<name>`
- **When** the portable `specone-*` copies are rendered (`make skills`)
- **Then** each `/specone:<name>` in a copy's `SKILL.md` is written as `specone-<name>`, the plugin's conditional "if this skill is named `specone-…`" sentence becomes one plain rule ("The CLI may name a command as `/specone:<name>` …; in this tool always write it as `specone-<name>`"), agent names such as `specone:spec-reviewer` stay as they are, and the plugin's own skills keep `/specone:<name>`
- **And** an owner-only command with no portable copy (a skill with `disable-model-invocation: true`, OWNER-COMMANDS-AC02: `waive`, `approve`) keeps its `/specone:<name>` form in the copies, since only Claude Code has it

## Constraints and non-goals

- The skills folder for each tool is taken from that tool's official docs in Step 1.4, and recorded with the date it was checked.
- Non-goal: installing specone as a package (`pipx`, `uvx`). That is Phase 3 (D0020).
- Windows bootstrap: before init, run `py -3 tools/specone/plugin/cli/bin/specone init --tools <list>` (or use `python` instead of `py -3`); after init, use the generated `.specone/bin/specone.cmd`. The repository-root `specone.cmd` wrapper is not provided.
- More tools (Windsurf, Cline, OpenCode, Aider, Zed): each one with a documented skills or rules folder is added to `--tools` after its official docs are read and recorded (first Constraints line); the others rely on `AGENTS.md`. The README has one "use specone with <tool>" table with the install line, the skills folder, how to start and the support level per tool (easy-on-every-platform items 3 and 4).
- Confirmed by the owner (2026-12-01): a link that init wrote and that the file system turned into a plain file (no symlink support) is replaced by a copy, not reported as `conflict`; the `tools_ignored` check runs only when skills are placed or re-checked.
- When the repository has `core.symlinks=false` and init places linked skills, init warns `symlinks_disabled`: git then shows the links as changed, and `git add -A` would replace them with copies for everyone; add only the paths init prints.
- This spec has `app: plugin` but owns CLI code (`tools.py`, `test_tools.py`). It stays one spec: the root launcher (AC01), placing skills (AC02, AC03) and the install eval test one feature, and a split would leave a one-AC spec.

## Glossary

- **Git submodule**: another git repo kept inside your repo at a fixed version.
- **Launcher**: a small script named `specone` that starts the Python CLI.
- **Symlink**: a file that points to another file, so updates to specone reach the tool without copying again.

## Open questions

## History

- 2026-11-30: Fixed cross-spec issues and trimmed (5 to 4 ACs: merged "second run changes nothing" and "existing file is never overwritten" into one re-run AC; AC02 now names all four method values; eval folder renamed to `evals/install-any-tool/` so it no longer clashes with PLUGIN-BASE).
- 2026-11-30: Created by splitting PLUGIN-BASE after product-owner review (findings [22], [53]). Took over the former PLUGIN-BASE-AC05 (other tools).
- 2026-11-30: Final consistency pass (unknown tool name folded into AC02 (4 to 3 ACs); noted why `tools.py` stays here).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 7, 9 and 25): AC02 adds `antigravity`; AC03 adds the `skills_conflict` warning and the recorded `tools` line.
- 2026-12-01: Changed by owner-accepted recommendation (specs/features/plugin-base/design.md owner question 1): new AC04 (slim dist branch) and AC05 (portable launcher).
- 2026-12-01: Changed by owner-accepted recommendation (specs/features/install-any-tool/design.md open question 4): front matter adds `scripts/dist.py` and `plugin/cli/tests/test_dist.py`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-easy-on-every-platform.md items 1, 3 and 4): Windows `specone.cmd` replaces the Phase 1 non-goal; more tools after a docs check; README tool table.
- 2026-12-01: Changed by owner-accepted recommendation (docs/PROGRESS.md Open for the owner, final end-to-end fixes): Constraints record the two confirmed choices.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-easy-on-every-platform.md item 3): AC02 tool list adds windsurf, cline, opencode and zed (official docs read 2026-12-01, `docs/research/plugin-formats.md`); aider has no skills folder and relies on AGENTS.md.
- 2026-12-04: By owner decision D0042, removed the repository-root Windows `specone.cmd` wrapper; Windows bootstrap uses Python, while init-generated `.specone/bin/specone.cmd` remains.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 26): Constraints: `symlinks_disabled` warning.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-05: Changed by the owner ("fix the Copilot names"): new AC06, the portable skills write `specone-<name>` themselves; Copilot CLI showed `/specone:spec` in a live check.
- 2026-12-21: INSTALL-ANY-TOOL-AC04's test reads the `dist` push in `scripts/slim_tag.sh` (SLIM-TAG-AC01, owner approval of SLIM-TAG): the workflow pushes `dist` and the `dist-vX.Y.Z` tag in one atomic push after `make dist` and before the GitHub Release. AC text unchanged.
- 2026-12-22: INSTALL-ANY-TOOL-AC03 amended by INIT-CONFLICT-HELP (owner approval): "no file is modified" holds only without `--replace-skills`; the `skills_conflict` text now names the exact `--replace-skills` command and each conflict's reason. AC text unchanged.
- 2026-12-22: INSTALL-ANY-TOOL-AC03 narrowed by SKILL-CLEANUP (owner approval): an untouched copy of a skill the release no longer ships is a copy init wrote, so init may remove it (method `remove`); every other existing file is still left as it is. AC text unchanged.
- 2026-12-23: AC06 amended by WAIVER-HUMAN (owner): owner-only commands keep /specone:<name>.
- 2026-12-23: INSTALL-ANY-TOOL-AC06 amended: WAIVE-ONE: the accept skill is removed
- 2026-12-23: AC02 and AC03 updated to today's behavior before baseline approval: AC02 lists the methods `update` (SKILL-UPGRADE) and `remove` (SKILL-CLEANUP, INIT-CONFLICT-HELP); AC03 states the `--replace-skills` and retired-skill exceptions already recorded in History.
