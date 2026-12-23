---
id: CLI-STACK
title: Detect the stack (Python first, then Node)
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/stack/]
tests: [plugin/cli/tests/test_stack.py]
depends_on: [CLI-CORE, CLI-PROJECT]
last_reviewed: 2026-12-02
---

# Detect the stack (Python first, then Node)

## Purpose

AI agents make version mistakes when they guess which versions a project uses.
`specone stack detect` reads the project's manifests and lockfiles instead.
It records each version together with the file and line it came from.
Plans and reviews can then check against facts, not guesses.

## Users and scenarios

- `specone init` runs detection once and writes `stack.md` for each app.
- At done, specone runs detection again, shows which versions changed, and rewrites `stack.md` once the user confirms.
- Pilot project: a FastAPI backend. It has a fully pinned `requirements.txt`, and its Python version appears only in the Dockerfile.

## Requirements

- When detecting a Python app, the system shall find the Python version and every direct dependency with its resolved version.
- When detecting a Node app, the system shall find the Node version, the package manager and every direct dependency with its resolved version.
- When reporting any value, the system shall name the file and line it came from.
- When the project has a test, lint or typecheck tool, the system shall suggest the command that runs it.
- When an older `stack.md` exists, the system shall list the versions that changed, whether or not it writes a new one.
- When walking the app folder, the system shall never open a file on the secret denylist.

## Acceptance criteria

### CLI-STACK-AC01: Python version

- **Given** a Python app with any of `.python-version`, `runtime.txt`, a Dockerfile line `FROM python:<version>`, `requires-python` under `[project]` in `pyproject.toml`, or `python` under `[tool.poetry.dependencies]`
- **When** `specone stack detect --json` runs
- **Then** each value found is listed as `{value, source, line}`; `runtime` is taken from the first source present in this order: `.python-version`, `runtime.txt`, Dockerfile, `[project].requires-python`, `[tool.poetry.dependencies].python`; when two exact versions disagree, a warning names both files; when no source exists, `runtime` is `null` with a warning; in the pilot-shaped fixture (only a pinned `requirements.txt` and a Dockerfile with `FROM python:3.14-slim`), `runtime` is `3.14` with the Dockerfile as its source

### CLI-STACK-AC02: Python dependencies and commands

- **Given** dependencies declared in `requirements*.txt`, `[project]` in `pyproject.toml` or `[tool.poetry]`, and optionally a lockfile (`uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock` or `pylock.toml`, in that order per folder) in the app folder or a parent folder up to the project root
- **When** `specone stack detect --json` runs
- **Then** each direct dependency is listed with its group, its declared constraint and its resolved version; the resolved version comes from the lockfile first, else from an exact `==` pin (so the pilot fixture's FastAPI version is its `==` pin), else it is `null`; names are normalized as in PEP 503; the suggested commands are `pytest` when pytest is a dependency, `ruff check .` for ruff and `mypy .` for mypy, and a tool that is not present gives no command; the output has `interpreter`, the first of `python3` and `python` (on Windows `py`, then `python`) that answers `--version`, or null; and an app without pytest whose `tests/` folder holds `test_*.py` files gets the test command `<interpreter> -m unittest`

### CLI-STACK-AC03: Node

- **Given** a Node app with `package.json` and optionally `.nvmrc`, `.node-version`, a Dockerfile line `FROM node:<version>` (in any build stage), `engines`, `packageManager`, `npm-shrinkwrap.json`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock` or `bun.lock` (in that order per folder)
- **When** `specone stack detect --json` runs
- **Then** the Node runtime is taken from the first source present in this order: `.nvmrc`, `.node-version`, Dockerfile `FROM node:<version>`, `engines.node` (in the website-shaped fixture, with no `engines` and `FROM node:26.13.1-alpine`, it is `26.13.1` from the Dockerfile); the package manager (`bun` for `bun.lock`; `npm` when no lockfile and no `packageManager` field name another) and every direct dependency with its resolved version are listed, each as `{value, source, line}`; the `package.json` scripts `test`, `lint` and `typecheck` become suggested commands `<package manager> run <script>` (`npm test` for the test script with npm), and a missing script gives no command

### CLI-STACK-AC04: Write stack.md

- **Given** detection results for an app
- **When** `specone stack detect --app <name> --json` runs, with or without `--write`
- **Then** when a previous `stack.md` exists, the JSON output has `changed: [{name, old, new, source}]` (empty when nothing changed); without `--write` nothing is written; with `--write`, `.specone/knowledge/apps/<app>/stack.md` is created, or replaced if it exists, listing every value except the dependency list with its `source file:line`, the detection date and `status: unconfirmed`, and the full dependency list with sources is written the same way to `stack-deps.md` in the same folder, which `specone context` does not load; and with `--confirmed`, both writes end with `status: confirmed <date>`; a committed `stack.md` or `stack-deps.md` that is a symlink is replaced, never written through, and a knowledge folder that leads outside the project is refused (exit 1)

### CLI-STACK-AC07: Set a confirmed test command

- **Given** an app in `.specone/config.toml`, with or without a `test` command
- **When** `specone stack detect --app <name> --test-command "<cmd>" --json` runs, with or without `--replace`
- **Then** a missing `test` is set to `<cmd>` and the config is listed as updated; an existing `test` is replaced only with `--replace`, otherwise it is kept and the output says so; the output's `test_command` has `command` (the command in use after the run), `requested` (`<cmd>`) and `action`; no other line of the config changes; and an unknown app name exits 1 with the known names

### CLI-STACK-AC05: Secret files and broken manifests

- **Given** an app folder that contains `.env`, `server.key` and a `pyproject.toml` that is not valid TOML
- **When** `specone stack detect --json` runs
- **Then** `.env` and `server.key` are never opened (they match the denylist in CLI-PROJECT-AC03); the output has a warning naming `pyproject.toml`; values from the other files are still listed; the exit code is 0

### CLI-STACK-AC06: App kind (detect first)

- **Given** detected dependencies for an app
- **When** detection runs
- **Then** the output has `kind` and `frameworks` for the app: `frontend-web` when it depends on next, react, vue, nuxt, svelte, @angular/core, astro or vite; else `backend-api` for fastapi, django, flask, starlette, express, fastify or @nestjs/core, or for a Node app whose own source files import `node:http` or call `http.createServer` (listed in `frameworks` as `node:http`); else `docs` for mkdocs, sphinx or @docusaurus/core; else `other`; only runtime dependencies count: a framework found only in a dev, test, peer, lint, typing or docs group does not (a `"private": true` package.json still counts its devDependencies), and a library is `other`: a package whose own name is a matched framework (it publishes it) or a Python project with a `Framework ::` classifier; `frameworks` lists the matched runtime names with resolved versions; `stack.md` shows both; the backend pilot fixture is `backend-api` (fastapi) and the website fixture is `frontend-web` (next) (D0026)

## Constraints and non-goals

- Clarifications (2026-12-01, from building the D0022 fixtures):
  - Pipfile projects are supported (D0022): runtime from `[requires] python_version`, checked after the Poetry source; dependencies from `[packages]` (group `main`) and `[dev-packages]` (group `dev`); resolved versions from `Pipfile.lock`.
  - Warning codes: `runtime_missing`, `runtime_conflict`, `manifest_invalid`, `no_apps`, `no_test_command`.
  - A runtime written as a range (`>=3.12`, `^3.12`) is kept as written, with `exact: false`. Only exact versions (`3.12`, `3.12.8`, no operator) are compared for `runtime_conflict`, by major.minor. In a Dockerfile with several `FROM` lines for the same runtime, the first one wins and a different version in a later line gives `runtime_conflict`.
  - `runtime.txt` in the form `python-3.13.1` gives `3.13.1`.
  - Groups: `requirements.txt` is `main`, `requirements-<x>.txt` is `<x>`, `[dependency-groups].<g>` and Poetry groups use their name, `[project.optional-dependencies].<e>` is `extra:<e>`.
  - Suggested Node commands are `<package manager> run <script>`, except `npm test` for the npm test script.
  - A version resolved from a lockfile has `line: null` and `resolved_from: <lockfile name>`.
  - `frameworks` lists every matched name across kinds, from direct dependencies only; `kind` follows the rule order in AC06.
  - A folder with both `pyproject.toml` and `package.json` is one app with both ecosystems; its kind uses all direct dependencies.
- Standard library only: TOML through `tomllib`, JSON through `json`, and pnpm's YAML lockfile through a small line parser.
- The secret denylist and file walker come from CLI-PROJECT (CLI-PROJECT-AC03); this spec does not keep its own copy.
- The pilot-shaped fixture (pilot backend) is checked inside CLI-STACK-AC01 and CLI-STACK-AC02.
- Non-goal: marking "key" libraries; plans and reviews read the full dependency list in `stack-deps.md`.
- Go, Java, .NET, PHP, Ruby and Rust are Phase 2.
- Test fixtures are made up for the tests. No code is copied from the pilot project.

## Glossary

- **Manifest**: the file where a project declares what it needs, such as `pyproject.toml`, `requirements.txt` or `package.json`.
- **Lockfile**: a file a package manager writes with the exact version it installed, such as `poetry.lock` or `package-lock.json`.
- **Direct dependency**: a package the project lists itself, not one pulled in by another package.
- **Resolved version**: the exact version in use, as opposed to the declared constraint (for example `>=2.0`).
- **Group**: the dependency set a package belongs to, such as main, dev or an optional extra.
- **PEP 503 normalization**: lowercase the name and turn runs of `-`, `_` and `.` into a single `-`, so `Flask_Login` and `flask-login` match.
- **Secret denylist**: the file name patterns specone never opens, defined once in CLI-PROJECT.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [2], [3], [20], [52]).
- 2026-11-30: Fixed cross-spec issues and trimmed (7 -> 5 ACs: pilot fixture folded into AC01/AC02, commands folded into the Python and Node ACs, "key library" marking dropped; depends on CLI-PROJECT and cites CLI-PROJECT-AC03 for the denylist).
- 2026-11-30: Final consistency pass (AC04 also returns `changed` without `--write`, so the done step can show the diff before writing (SKILL-DONE-AC03)).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Amended after the pilot website check and D0026: Node runtime from Dockerfile, app kind (AC06). Re-approved by the product owner.
- 2026-12-01: Clarifications from the fixture build added to Constraints (no change to approved intent; Pipfile support follows D0022).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 12 and 23): AC04 splits the dependency list into `stack-deps.md`; new AC07 `--test-command` (with `--replace`, used after a yes for `test_command_not_found`).
- 2026-12-01: Changed by owner-accepted recommendation (specs/features/skill-init/design.md open question 1): new AC07 `specone stack detect --test-command`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md items 2, 3, 4 and 12): AC02 `interpreter` and `<interpreter> -m unittest`; AC03 `npm` when nothing names another manager; AC06 `node:http` server signal; AC07 `command` is the command in use, `requested` the request.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section D2)): AC06 a library (framework only in dev, test or peer groups, or the package publishes it) is `other`.
- 2026-12-06: Changed after the v0.7 security review (CWE-59): AC04 never writes through a symlink.
- 2026-12-07: Changed by FRONTEND-READY (owner-approved): the warning codes add `ui_test_runner_missing` for a `frontend-web` app with no UI test runner.
- 2026-12-15: STACK-DRIFT-AC05 and AC06 amend CLI-STACK-AC04: `stack detect --write` without --app adds [[apps]] blocks for new folders, and keeps a confirmed date when only dependencies changed.
- 2026-12-23: MORE-LOCKFILES (draft) changes AC02 and AC03: versions also come from `pylock.toml`, `npm-shrinkwrap.json` and `bun.lock`, and `bun.lock` names the `bun` manager; the AC text here changes only through `specone amend` and the owner's approval once MORE-LOCKFILES is approved.
- 2026-12-23: CLI-STACK-AC02 and AC03 amended by MORE-LOCKFILES (built): versions also come from `pylock.toml`, `npm-shrinkwrap.json` and `bun.lock`, and `bun.lock` names the `bun` manager.
