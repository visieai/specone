---
id: AUDIT-SAFE-INSTALL
title: Safer upgrade installs and unsupported-lockfile warnings
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-SECURE, CLI-AUDIT, AUDIT-TRANSITIVE, AUDIT-MAJOR, SECURITY-CLARITY, CLEAR-QUESTIONS]
last_reviewed: 2026-12-24
---

# Safer upgrade installs and unsupported-lockfile warnings

## Purpose

`/specone:security` installs a fixed version of a vulnerable npm package with `npm install`, `pnpm add` or `yarn add`. Those commands run the new package's install scripts on the developer's machine, and the fix version may skip the 14-day release-age rule. So a brand-new release runs code with no waiting time. This spec adds the manager's "no install scripts" flag to every Node upgrade command the skill runs, and the upgrade question says so and names the command to run the scripts later. It also closes a quiet gap: `specone audit` reads only some lockfiles. Some apps are checked only on the exact versions in their manifest. Examples: an app with `bun.lock`, `npm-shrinkwrap.json` or `pylock.toml`, an npm v1 or pnpm v5 lock, or no lockfile. Today no warning says so. The audit now gives one warning per such app, and the skill shows it.

## Users and scenarios

- A developer accepts an npm upgrade; it installs without running any package's install script, and the developer is told how to run them after checking.
- A developer with a bun app runs `/specone:security`; the result says the `bun.lock` is not read and only exact versions in `package.json` were checked, instead of a quiet short list.
- A Python app with only `requirements.txt` gets a warning that only its pinned direct dependencies were checked.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Node upgrade commands that `/specone:security` runs without `--ignore-scripts` (or the package manager's no-scripts flag) | all | 0 |
| Apps with an unsupported or missing lockfile that get no warning | all | 0 |

## Requirements

- When the security skill runs an npm, pnpm or yarn command to upgrade or override a package, the system shall run it with that manager's flag that skips install scripts.
- When the security skill asks a Node upgrade question, the system shall say that install scripts will not run and name the command that runs them later.
- When an npm or Python app has a lockfile that `specone audit` does not read, the system shall add one `lock_unsupported` warning naming that file.
- When an npm or Python app is checked direct-only because of an npm lock with no v2 tree, a pnpm lock below v6 or unknown, or no lockfile used, the system shall add one `lock_direct_only` warning for that app.
- When the security skill shows the audit result, the system shall show these warnings and say which lockfiles are not read.

## Acceptance criteria

### AUDIT-SAFE-INSTALL-AC01: Unread lockfiles are named in `warnings`

- **Given** a project with these apps, each with npm or Python dependencies: a Node app with `bun.lockb`, one with both `bun.lockb` and `package-lock.json` in its folder, and a Python app with `pylock.dev.toml` (PEP 751 named lockfile), each with no `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock` or `pylock.toml` (`npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` are read: MORE-LOCKFILES)
- **When** `specone audit --json` runs
- **Then** `warnings` holds one `lock_unsupported` entry per such app and file, with `app` the app name and `files` `[<unread file>]` (root-relative, one entry); a supported lockfile used too is named only in the message.
- **And** the file is found as a supported lockfile is found today: in the app folder, then each parent folder up to the project root (`find_up`), so a root `bun.lockb` of a monorepo warns once for each Node app below it.
- **And** with no supported lockfile used for that app, the message is "<file>: this lockfile is not read; only exact versions in <manifest> are checked".
- **And** when a supported lockfile is also used for that app, the message is "<file>: this lockfile is not read; versions come from <supported lockfile> and may differ".
- **And** every `pylock.<name>.toml` matches (PEP 751) and `pylock.toml` does not; the file is matched by name only and never opened, so an empty, binary (`bun.lockb`), malformed or CRLF file gives the same warning and no error.
- **And** checked packages, `not_checkable[]`, `advisories[]`, `packages[]` and the exit code stay as they are today.
- **And** an app with no npm or Python dependencies gets no such warning, and a Go app is never given one.

### AUDIT-SAFE-INSTALL-AC02: Direct-only apps are named in `warnings`

- **Given** npm apps whose `package-lock.json` has `lockfileVersion` 1, missing, not an integer, or 2 or 3 with no `packages` object; a pnpm app whose `pnpm-lock.yaml` `lockfileVersion` is below 6 and one where it is missing; a Node app with only `package.json`; a Python app with only `requirements.txt`; a Python app with `pyproject.toml`, `requirements.txt` and no lockfile; a pnpm app (`packageManager` names pnpm) with only `package-lock.json`; and a Node app whose `package-lock.json` lists none of its declared packages
- **When** `specone audit --json` runs
- **Then** `warnings` holds one `lock_direct_only` entry per such app and ecosystem, with `app` the app name and `files` `[<lockfile>]`, or, when no lockfile is used, every manifest the app's dependencies of that ecosystem came from, in path order (root-relative).
- **And** the message is one of:
  - npm lock with `lockfileVersion` 1, missing, not an integer, or with no `packages` object: "<lockfile>: npm lockfile has no v2 packages tree; checked direct dependencies only";
  - pnpm lock below v6: "<lockfile>: pnpm lockfileVersion <n> (below 6); checked direct dependencies only";
  - pnpm lock with `lockfileVersion` missing: "<lockfile>: pnpm lockfileVersion unknown; checked direct dependencies only";
  - no version resolved from any lockfile, with `<manifest>` the first entry of `files`: "<manifest>: no lockfile used; only exact versions in <manifest> are checked".
- **And** "no lockfile used" means no supported lockfile that any version was resolved from, so a supported lockfile that is present but unused (for example `package-lock.json` while `packageManager` names pnpm, or a stale lock that lists no declared package) gives the "no lockfile used" message and no other warning for that file.
- **And** an app that already has a `lock_tree_unreadable` warning (AUDIT-TRANSITIVE) gets no `lock_direct_only` warning for that lockfile.
- **And** an app whose supported lockfile already has a detection warning (it could not be parsed during stack detection) gets no `lock_direct_only` warning for that ecosystem.
- **And** an app with a `lock_unsupported` warning and no supported lockfile gets that warning only, not also `lock_direct_only`.
- **And** an app whose lockfile tree is read gets neither warning, and the text line "checked direct dependencies only" is printed exactly when it is today.
- **And** `lock_tree_unreadable`, `lock_unsupported` and `lock_direct_only` entries together follow the detection warnings and precede `go_graph_unavailable`, sorted by (app path, ecosystem node then python, file, code); this may reorder today's `lock_tree_unreadable` entries among themselves; the same files give the same warnings on every run.
- **And** an app with no npm or Python dependencies gets no `lock_direct_only`.

### AUDIT-SAFE-INSTALL-AC03: The skill shows unread and direct-only lockfiles

- **Given** `plugin/skills/security/SKILL.md` step 4 ("Dependencies") and its portable copy `specone-security`
- **When** the skill shows the audit result
- **Then** step 4 also says that `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` are read and only `bun.lockb` and `pylock.<name>.toml` are not read, and that an npm lock with no v2 tree, a pnpm lock below v6 and no lockfile (for example `requirements.txt` only) give the direct-only check.
- **And** every `lock_unsupported` and `lock_direct_only` warning is shown with its message as the CLI gives it, never reworded and never left out, also when nothing vulnerable was found.
- **And** the skill never reads a lockfile itself to decide this; it uses only the CLI's `warnings`.
- **And** when `specone audit` exits 1, the error path stays as it is today (the warnings are not available then).

### AUDIT-SAFE-INSTALL-AC04: Node installs run without install scripts

- **Given** step 6 ("Dependency advisory" and "Transitive package") of the same skill and its portable copy
- **When** the skill runs an npm, pnpm or yarn command after the owner's yes (direct upgrade, parent upgrade, or the install after an npm `overrides`, yarn `resolutions` or pnpm override edit)
- **Then** npm runs `npm install --ignore-scripts <pkg>@<v>` and `npm install --ignore-scripts`, pnpm runs `pnpm add --ignore-scripts <pkg>@<v>` and `pnpm install --ignore-scripts`, and yarn 1 runs `yarn add --ignore-scripts <pkg>@<v>` and `yarn install --ignore-scripts`.
- **And** yarn 2 or later runs `yarn add --mode=skip-build <pkg>@<v>` and `yarn install --mode=skip-build`; the yarn major is read from `packageManager`'s `yarn@<v>` when present, else from `yarn --version` run in the app folder with `COREPACK_ENABLE_DOWNLOAD_PROMPT=0` and a 10-second limit; when that fails or times out, the skill installs nothing for that package and keeps it an open item with "Not fixed: yarn version unknown".
- **And** every Node upgrade question, including the major-version question and the upgrade plan of SECURITY-CLARITY-AC04, says once "Install scripts will not run. To run the scripts of <pkg> after checking it: <command>", with `<command>` one of `npm rebuild <pkg>`, `pnpm rebuild <pkg>` or `yarn rebuild <pkg>` (yarn 2 or later), followed by "(new packages it pulls in need `<manager> rebuild` with no name)"; for yarn 1 the line is "To run install scripts after checking: `yarn install --force` (re-runs every package's scripts)".
- **And** the skill never runs that rebuild command itself.
- **And** a Node app whose manager is not npm, pnpm or yarn (for example `bun` from `packageManager`) gets no install: the skill says "specone has no upgrade command for <manager>; upgrade <pkg> to <v> by hand" and the advisory stays an open item with that text.
- **And** when an install fails part-way (offline, a registry error), its error is shown, the files the command changed stay as they are for the owner, no other command is run to undo them, and the advisory stays an open item with "Not fixed: install failed"; a later run proposes the same upgrade again.
- **And** in the SECURITY-CLARITY-AC04 plan, a row that stops with "Not fixed: yarn version unknown" or the no-command text is skipped like a failed install, and the remaining rows still run.
- **And** `/specone:fix` (`plugin/skills/fix/SKILL.md` and its portable copy), when it runs an npm, pnpm or yarn install for an `upgrade <package> to <version>` fix (SECURITY-NEXT-AC01), uses the same commands and the same yarn-version rule.
- **And** Python and Go commands do not change, and both skill copies have the same text.

## Constraints and non-goals

- Evidence (read 2026-12-22): supported tree lockfiles are `TREE_LOCKS` (`plugin/cli/src/specone/audit.py:87-95`); `NODE_LOCKS` and `PYTHON_LOCKS` (`plugin/cli/src/specone/stack/locks.py:27-28`) hold no bun, shrinkwrap or `pylock.toml` name; `transitive_packages` returns None for any other lockfile (`locks.py:547-559`), an npm lock below v2 (`locks.py:645-647`) and a pnpm lock below v6 (`locks.py:839-844`); the lockfile is found with `find_up` from the app folder to the root (`stack/files.py:175-194`, used at `stack/node.py:168` and `stack/python.py:372`); without a lockfile only an exact pin resolves (`stack/node.py:262-263`, `stack/python.py:403-405`), else the dependency is `not_checkable` "no resolved version" (`audit.py:673-681`); the only lockfile warning today is `lock_tree_unreadable` (`audit.py:336-345`); the "checked direct dependencies only" text line comes from `_direct_only` (`audit.py:1495-1509`, `:1535-1536`); warning order is detection, tree, Go (`audit.py:1461-1463`, `:1728`); the warnings schema has no code enum (`docs/schemas/audit-1.schema.json`). The upgrade commands without a script flag are at `plugin/skills/security/SKILL.md:219-220` and `:242-248` (template copy `plugin/cli/src/specone/templates/skills/specone-security/SKILL.md:222-223`, `:245-251`); the direct-only skill line is `SKILL.md:149-150`.
- Amends AUDIT-TRANSITIVE-AC02 (`warnings` also gets `lock_direct_only` for the npm and Python apps there) and AUDIT-TRANSITIVE-AC03 (step 4 also names the unread lockfiles; the npm, pnpm and yarn override installs get the script flag; the Constraints override commands change the same way). Amends SKILL-SECURE-AC05 (a dependency upgrade runs without install scripts) and the draft SECURITY-CLARITY-AC04 line "the install commands per manager do not change" (they change only by the script flag). Adds to SECURITY-NEXT-AC01's fix route: `/specone:fix` Node upgrade installs use the same flags. Each approved AC gets a History line through `specone amend` and the owner's approval; AUDIT-MAJOR-AC02 is not changed (its question only gains the script sentence through AC04, which it allows).
- CLI part: `specone audit` only, beside `_trees` in `audit.py`; `specone stack detect` and its `warnings` do not change, so `stack-deps.md` is not rewritten. `docs/cli-json.md` "Warning codes" and the audit section name both new codes. No new dependency, no network call, no lockfile parsing for bun, shrinkwrap or `pylock.toml` (support for them is a later proposal).
- Offline: both warnings come from file names and the lockfile read that happens today, before any OSV call; when OSV cannot be reached the audit exits 1 with `specone.error/1` as today, so the warnings are not shown on that path (AC03). Changing the error shape is out of scope.
- Monorepo and several apps: warnings are per app and ecosystem, so one root lockfile can give one warning per app below it (AC01); a Node and a Python app in the same folder each get their own.
- Windows and CRLF: names are compared as the stack scan lists them (POSIX, root-relative); `bun.lockb` and the other unread files are never opened; the npm and pnpm version checks already read CRLF text (`splitlines`, `locks.py:841`). The script flags are the same on Windows.
- Malformed input: a supported lockfile that cannot be parsed gives today's detection warning (`stack detect`, `app.fail` at `stack/node.py:241-243`, `stack/python.py:381-383`) or `lock_tree_unreadable` (tree walk), and never `lock_direct_only` (AC02); a malformed unread lockfile is never opened (AC01).
- Re-runs: the audit is stateless, so the same files give the same warnings; the skill keeps no record of them. A failed install leaves its advisory open, so the next run asks again (AC04).
- `--ignore-scripts` also skips the project's own lifecycle scripts (for example `prepare`) for that command; that is intended, and the rebuild line tells the owner how to run package scripts after checking. A package with a native build may not work until it is rebuilt; the full test suite in step 7 shows that.
- Rebuild scope: `npm rebuild <pkg>` and `pnpm rebuild <pkg>` run only that package's scripts, not those of new transitive packages; `yarn install --force` re-fetches and re-runs every package's scripts. The AC04 sentence names this scope.
- yarn version: `packageManager` is read first so no command runs when it is known; `yarn --version` runs with `COREPACK_ENABLE_DOWNLOAD_PROMPT=0` and a 10-second limit so Corepack never waits on a prompt, and a failure installs nothing (safest).
- `/specone:fix` upgrades (SECURITY-NEXT-AC01) use the same script flags, because the open item's fix command reaches the same install and would otherwise still run scripts (AC04).
- Not warned: `deno.lock` (Deno apps are not a detected stack), `pixi.lock` and `conda-lock.yml` (conda environments, not pip packages specone resolves), `requirements.lock` (no standard format; often a pinned requirements file). Covering them is a later proposal.
- Compiled requirements: a `requirements.txt` from pip-compile or `uv pip compile` pins every package and all are checked, so the no-lockfile message says "only exact versions in <manifest>" and never "direct dependencies" (AC02).
- Python apps with several manifests (`pyproject.toml`, `requirements.txt`, `Pipfile`): `files` lists all the manifests the dependencies came from, in path order, and the message names the first, so the warning stays one per app and ecosystem (AC02).
- Python installs (pip, uv, Poetry, PDM, pipenv) have no general "no build scripts" flag for source packages; they are not changed. Go has no install scripts.
- Questions keep the CLEAR-QUESTIONS format; the 14-day release-age exception stays as it is.

## Glossary

- **Install script**: a package's `preinstall`, `install` or `postinstall` script that npm, pnpm and yarn run during an install.
- **Unread lockfile**: a lockfile `specone audit` does not parse: `bun.lock`, `bun.lockb`, `npm-shrinkwrap.json`, `pylock.toml`, `pylock.<name>.toml`.
- **Release-age rule**: the 14-day wait before a new release is installed (SKILL-SECURE).
- **Open item**: an advisory the skill reports as not fixed, with its reason and fix command (SECURITY-CLARITY).
- **Package manager (manager)**: the tool that installs an app's packages: npm, pnpm, yarn or bun for Node; pip, uv, Poetry, PDM or pipenv for Python.
- **find_up**: the lockfile search from the app folder up through each parent folder to the project root.
- **Direct-only check**: only the app's own declared dependencies are checked, not the packages they pull in.
- **Supported lockfile**: one of `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan, security gaps 4c and 3).
- 2026-12-22: Spec review applied: unused or unparsable lockfiles, npm/pnpm version cases, manifest list, warning order, `pylock.<name>.toml`, yarn version source, rebuild scope, `/specone:fix` upgrades.
- 2026-12-23: MORE-LOCKFILES (draft) changes AC01 and AC03: `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` are read, so only `bun.lockb` and `pylock.<name>.toml` stay unread; the AC text here changes only through `specone amend` and the owner's approval once MORE-LOCKFILES is approved.
- 2026-12-23: AUDIT-SAFE-INSTALL-AC01 and AC03 amended by MORE-LOCKFILES (built): `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` are read, so only `bun.lockb` and `pylock.<name>.toml` stay unread.
- 2026-12-23: AUDIT-SAFE-INSTALL-AC01, AUDIT-SAFE-INSTALL-AC03 amended: amended by MORE-LOCKFILES (npm-shrinkwrap.json, bun.lock and pylock.toml are read)
- 2026-12-23: Expected outcome section added with its measures (release audit); no AC text changed.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-audit-safe-install.md.
