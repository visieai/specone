---
id: CLI-INIT
title: Initialize specone in a project
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/init.py, plugin/cli/src/specone/modules.py, plugin/cli/src/specone/templates/]
tests: [plugin/cli/tests/test_init.py]
depends_on: [CLI-STACK]
last_reviewed: 2026-12-24
---

# Initialize specone in a project

## Purpose

Setting up specone must take one command and must never damage an existing project.
`specone init` finds the apps in the project and writes the config and knowledge files.
It also writes a small launcher script that skills use to run specone.
Files that already exist are left alone.

## Users and scenarios

- A team adds specone as a git submodule and runs `tools/specone/specone init`.
- A user runs `/specone:init`, which calls `specone init` and walks them through the result.

## Requirements

- When initializing, the system shall detect apps and write the config, knowledge files and a launcher.
- When a file already exists, the system shall leave it unchanged and report it as skipped.
- When a common knowledge starter file is missing, the system shall copy it from specone without overwriting existing files.
- When the knowledge mode is app-based, the system shall find each app's modules from its real folder structure and write one module knowledge file per module.

## Acceptance criteria

### CLI-INIT-AC01: Detect apps

- **Given** a project
- **When** `specone init --json` runs
- **Then** every folder at depth 2 or less from the root that contains `pyproject.toml`, `setup.py`, `requirements*.txt` or `package.json` is an app named after its folder (an app at the root always takes the project folder's name), except that in a sub-folder a `package.json` with a `name` gives that name as a slug (scope `@x/` dropped, lowercase, each run of other characters than letters and digits turned into `-`); a folder at the same depth with no manifest that holds a package folder with `__init__.py` and a `tests/` folder of `test_*.py` files is a Python app, unless a Python app holds it (AC08); git submodules, hidden folders, `node_modules` and `.venv` are skipped; `--app <name>=<path>` (repeatable) replaces detection, and a path that does not exist exits with code 2; when no app is found, init still writes the config without `[[apps]]` and warns

### CLI-INIT-AC02: Write config, knowledge files and AGENTS.md

- **Given** detected apps in a project with none of the specone files yet
- **When** `specone init` runs
- **Then** `.specone/config.toml` parses with `tomllib`, holds the defaults from brief section 10 including `[quick]` with `max_acs = 2`, `max_apps = 1`, `max_files = 3` and `allow_new_dependencies = false` (D0017), and has one `[[apps]]` entry per app with `name`, `path`, `kind` (CLI-STACK-AC06) and the `test`, `lint` and `typecheck` commands from CLI-STACK-AC02/AC03 (a key is left out when no command was detected, and an app without a test command gets the warning `no_test_command` naming the app); each app gets `product.md`, `workflow.md`, `stack.md` (written by CLI-STACK-AC04), `architecture.md`, `domain.md`, `integrations.md` and `lessons.md` under `.specone/knowledge/apps/<app>/`, each with a source and date comment; the folders `.specone/state/` (local working files, git-ignored, D0045), `.specone/reports/` and `specs/features/` exist; `AGENTS.md` is created from the template; `.gitattributes` has the line `<specs_dir>/*/state.json merge=specone-state` and the local git config sets the `specone-state` merge driver (STATE-MERGE-AC04)

### CLI-INIT-AC03: Never overwrite

- **Given** a project where some of these files already exist, including `AGENTS.md` and `stack.md`
- **When** `specone init` runs
- **Then** existing files are unchanged and listed as skipped (refreshing `stack.md` is `specone stack detect --write`); for an existing `AGENTS.md` init appends the specone section between markers (INIT-AGENTS-AC03; the output shows the section to add when the file is a link or not UTF-8), unless the file already has the `## specone` heading, a `<!-- specone -->` marker line (the user merged the section in their own words) or names `.specone/bin/specone`; without a `speckit_found` warning, the first next step is to write a spec and the second is to review and confirm the detected stack; the only files ever rewritten are a broken launcher or a specone-written absolute launcher (CLI-INIT-AC05), the `[knowledge] mode` line of the config (CLI-INIT-AC06) the config's `tools` line (INSTALL-ANY-TOOL-AC03), new `[[apps]]` blocks, an existing `AGENTS.md` without the specone section, which gets the marked section appended (INIT-AGENTS-AC03), and an existing `.gitattributes`, which gets the `merge=specone-state` line added at the end when missing (STATE-MERGE-AC04): with `--app <name>=<path>` on an existing config, each named app not yet in `[[apps]]` is appended (name, path, kind and detected commands, as in AC02), its missing knowledge files are created as in AC02, and the config is listed as updated, while existing lines never change; an `--app <name>=<path>` whose name `[[apps]]` already lists with another path is not added and gives the warning `app_name_taken` (INPUT-ROBUST-AC08); with `--dry-run`, nothing is written and the output lists what would be created

### CLI-INIT-AC04: Common knowledge starter files

- **Given** a project where some or all of the common knowledge starter files are missing from `.specone/knowledge/common/`
- **When** `specone init` runs
- **Then** each missing starter file (`README.md`, `conventions.md`, `security.md`, `dependency-policy.md`, `review-checklist.md`, `lessons.md`, `patterns.md`) is copied from the copy that ships inside specone and listed as created; existing files in that folder are unchanged and listed as skipped; with `--dry-run` nothing is written; a second run changes nothing

### CLI-INIT-AC05: Launcher

- **Given** `specone init` run from a plugin, a git submodule, a plain copy of specone or an installed package (uv, pipx)
- **When** init finishes
- **Then** `.specone/bin/specone` exists with mode 0755 and `.specone/bin/specone.cmd` exists as a Windows wrapper that tries `py -3` then `python`; when specone is inside the project, the launcher uses a path relative to itself and still runs `--version` after the project folder is moved; when specone comes from a plugin, the launcher finds the plugin location when it runs (not a fixed, versioned cache path) and still runs after a plugin update; an existing launcher whose target no longer exists is rewritten and reported as updated; and an existing launcher that specone wrote with an absolute path is rewritten to the relative form when specone is inside the project, and reported as updated

### CLI-INIT-AC06: Knowledge mode common or app-based

- **Given** a project, with or without `--knowledge common|apps`
- **When** `specone init --json` runs
- **Then** the config's `[knowledge] mode` is the flag's value; without the flag an existing value is kept, else it is `common`; when the flag differs from an existing config, only that line is set and the config is listed as updated; in `apps` mode each app's modules are found from its real folders by the framework's standard layout (Django: every folder with `apps.py`; other Python: the packages inside the main package, the one holding `main.py` or `app.py` or the only top-level package, looked for at the app root and under `src/` (PyPA `src/<pkg>/` layout), and for a flat app with `main.py` or `app.py` at its root, the top-level packages next to that file; Node: the folders under `app/` or `src/app/`, else `pages/` or `src/pages/`, else `src/features/`, else `src/`; hidden, `_`, test, migration and script folders skipped), and each module gets `.specone/knowledge/apps/<app>/modules/<module>.md` with `paths: [<folder>/**]` and `source: <file that proves it>` in its front matter and only empty headings in its body; module files follow AC03 (create-only, dry-run, listed in the output); an app with no module gets the warning `no_modules`, and an app with more than 50 keeps the first 50 by path with the warning `modules_capped`; `common` mode writes no module files

### CLI-INIT-AC07: Old names are updated after an upgrade

- **Given** spec `state.json` or `metrics.json` files written before specone 0.6 that use the old names `po_review` or `po_finding`
- **When** `specone init --json` runs
- **Then** those values become `spec_review` and `spec_finding`, the rewritten files are listed in `migrated` (with `--dry-run` listed but not written), free text such as notes is left as it is, and a second run migrates nothing

### CLI-INIT-AC08: A package folder inside a Python app is part of that app

- **Given** a folder with no manifest that holds a package folder with `__init__.py` and a `tests/` folder, inside a folder with `pyproject.toml`, `setup.py`, `Pipfile` or `requirements*.txt` (such as a Django app folder `orders/` under a root with `requirements.txt`)
- **When** specone detects apps
- **Then** that folder is part of the app that holds it and is not an app of its own

## Constraints and non-goals

- Clarifications (2026-12-01, from building the D0022 fixtures):
  - `Pipfile` is also an app marker (with `pyproject.toml`, `setup.py`, `requirements*.txt` and `package.json`).
  - A folder whose only manifest cannot be parsed is still an app: its language comes from the manifest type, its kind is `other`, and it has the warning `manifest_invalid`.
  - With no app found, the warning is `no_apps` and the exit code is 0.
- When the project has a `.specify/` folder (Spec Kit), init warns `speckit_found` and names `specone adopt` (ADOPT).
- `.specone/.gitignore` ignores specone's runtime files: `*.lock`, `state/*.review.diff` and `*.handoff.md` (state and metrics JSON and `review.sarif` are committed); a re-run adds a missing line and keeps the user's lines.
- `specone.init/1` lists `knowledge_templates`: each knowledge file that is still identical to its init template, so `/specone:init` need not compare text (SKILL-INIT-AC03).
- Never opens files on the secret denylist (CLI-PROJECT-AC03), such as `.env`. The denylist reaches init through CLI-STACK.
- Windows launcher: non-goal in Phase 1.
- Non-goal: placing skills for other AI tools with `--tools` (INSTALL-ANY-TOOL-AC02) and pulling specone in as a submodule (INSTALL-ANY-TOOL-AC01).

## Glossary

- **App**: one deployable part of the project with its own manifest, such as a backend or a web frontend. A project can have one app or several.
- **Launcher**: the small script `.specone/bin/specone`. Skills always call it, so they work the same however specone was installed (D0007).
- **Knowledge mode**: `common` (one set of knowledge files per app) or `apps` (also one file per module of each app) (D0036).
- **Module**: a part of an app with its own folder, found by the framework's standard layout, such as a Django app.
- **Common knowledge**: `.specone/knowledge/common/`, conventions, security rules and lessons for every app in the project. specone ships starter files; the project owns and edits its copy (D0035).

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [2], [17], [18], [19], [52]).
- 2026-11-30: Fixed cross-spec issues and trimmed (7 -> 5 ACs: config, knowledge files and AGENTS.md creation merged into AC02; existing AGENTS.md folded into "never overwrite"; non-goals now point to INSTALL-ANY-TOOL; denylist cites CLI-PROJECT-AC03).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Amended after the pilot website check and D0026: app kind in config, `no_test_command` warning. Re-approved by the product owner.
- 2026-12-01: Clarifications from the fixture build added to Constraints (no change to approved intent; Pipfile support follows D0022).
- 2026-12-01: CLI-INIT-AC04 changed by the product owner (D0035): common knowledge ships inside specone.
- 2026-12-01: CLI-INIT-AC03 and CLI-INIT-AC06 changed by the product owner (D0036): knowledge mode common or app-based.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 21, 22, 24, 25 and 26): AC03 accepts a `<!-- specone -->` marker and lists the `tools` line; AC06 adds `src/<pkg>/`, flat apps and `pages/`; Constraints add `speckit_found`.
- 2026-12-01: Changed by owner-accepted recommendation (specs/features/plugin-base/design.md owner question 2): AC03 and AC05 upgrade an specone-written absolute launcher to relative.
- 2026-12-01: Changed by owner-accepted recommendation (specs/features/skill-init/design.md open question 2): Constraints add `knowledge_templates` to `specone.init/1`.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint E2E bug 5): Constraints: `.specone/.gitignore` also ignores `state/*.review.diff`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md items 1, 3 and 4): AC01 names a Node app from package.json `name` and detects a stdlib Python package with `tests/`; AC03 appends missing `[[apps]]` blocks for `--app` on an existing config.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (PROGRESS "Settled 2026-12-02" D.3): Constraints: `.specone/.gitignore` also ignores `*.handoff.md`; state, metrics and `review.sarif` stay committed.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section C5)): AC04 adds the `patterns.md` starter file (CLI-KNOWLEDGE-AC04).
- 2026-12-02: Prose only (owner plan 2026-12-02 (PROGRESS sections B.1 and G.1 change request), recheck round 3): the AGENTS.md template sends a change of approved behavior to `specone-spec <id>` and names the user skills.
- 2026-12-04: CLI-INIT-AC03 leads with writing the first spec and makes stack review step 2 (accepted follow-up item 5).
- 2026-12-04: CLI-INIT-AC05 writes a Windows `.cmd` launcher; generated agent instructions and README name it (accepted follow-up item 7).
- 2026-12-04: CLI-INIT-AC05 covers installed-package launchers (uv and pipx; accepted follow-up item 9).
- 2026-12-05: Changed by owner decision D0045 (per-spec files in the spec folder): AC02, `.specone/metrics/` is no longer created and `.specone/state/` holds only local, git-ignored files.
- 2026-12-06: Changed by owner decision D0048 (rename `po_review` to `spec_review`): new AC07, `specone init` updates old state and metrics files once.
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-15: Amended by INIT-NUDGE (INIT-NUDGE-AC01): CLI-INIT-AC03 ("Never overwrite"): the marked rule block (`<!-- specone:rule -->` to `<!-- /specone:rule -->`) in `CLAUDE.md` or `.claude/CLAUDE.md` is one more thing init may write in an existing file; `[init] rule = false` turns it off (INIT-NUDGE-AC03). No AC text changed.
- 2026-12-20: Constraints (`.specone/.gitignore`) amended by FIX-DEPS-INIT-AC07: it also ignores `reports/` (owner approval of FIX-DEPS-INIT, D0034).
- 2026-12-22: fix: AC08 added and AC01 points to it: a Django app folder inside a Python app was detected as an app of its own.
- 2026-12-22: AC01 amended: the root app always takes the project folder's name, so a template default `name` in package.json (such as `my-app`) no longer names it; sub-folder apps keep their package.json name.
- 2026-12-22: Amended by UPDATE-NOTICE and SCHEDULED-AUDIT (84c748df): CLI-INIT-AC03: when specs already exist, init's first next step is `specone next`. No AC text changed.
- 2026-12-22: Amended by FLOW-SHIP-AC03: CLI-INIT-AC02: `specone init --no-pr-check` writes `[ci] pr_check = false` in `.specone/config.toml`. No AC text changed.
- 2026-12-22: Done (full lane); change note changes/2026-12-22-cli-init.md.
- 2026-12-22: Constraints (`.specone/.gitignore`) amended by INIT-CONFLICT-HELP-AC02: it also ignores `backup/` (owner decision 2026-12-22, D0034). AC text unchanged.
- 2026-12-23: To be amended by INPUT-ROBUST (owner 2026-12-23, every fix in v0.32): AC03 `--app NAME=PATH` with a name already in `[[apps]]` at another path warns `app_name_taken`.
- 2026-12-23: CLI-INIT-AC03 amended: INPUT-ROBUST: robust input and clear errors
- 2026-12-23: To be amended by STATE-MERGE (STATE-MERGE-AC04): CLI-INIT-AC02 also writes the `.gitattributes` merge-driver line and the local git config; CLI-INIT-AC03 adds that line to an existing `.gitattributes`. Applies only through `specone amend` after the owner approves STATE-MERGE; AC text unchanged now.
- 2026-12-23: CLI-INIT-AC02 and CLI-INIT-AC03 amended by STATE-MERGE-AC04: init writes the `.gitattributes` merge-driver line (appended to an existing file) and sets the driver in the local git config.
- 2026-12-23: CLI-INIT-AC02, CLI-INIT-AC03 amended: STATE-MERGE-AC04: init also writes the .gitattributes merge-driver line (added to an existing file) and the local git config
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-init.md.
- 2026-12-24: CLI-INIT-AC03 amended by INIT-AGENTS-AC03 (owner decision 2026-12-24): an existing `AGENTS.md` without the specone section gets it appended between markers.
- 2026-12-24: CLI-INIT-AC03 amended: INIT-AGENTS-AC03: an existing AGENTS.md without the specone section gets it appended (owner decision 2026-12-24)
- 2026-12-24: Done again after the INIT-AGENTS-AC03 amend; change note changes/2026-12-24-cli-init.md.
