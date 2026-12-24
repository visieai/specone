---
id: FIX-DEPS-INIT
title: Dependency audit, init and validate fixes from the v0.30.0 audit
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/stack/python.py, plugin/cli/src/specone/stack/locks.py, plugin/cli/src/specone/stack/detect.py, plugin/cli/src/specone/stack/cmd.py, plugin/cli/src/specone/stack/apps.py, plugin/cli/src/specone/audit.py, plugin/cli/src/specone/init.py, plugin/cli/src/specone/validate.py, plugin/cli/src/specone/templates/launcher.tmpl, plugin/cli/src/specone/stack/node.py, plugin/cli/src/specone/project.py, plugin/cli/src/specone/workflow.py]
test: make -C ../.. test
tests: [plugin/cli/tests/test_fix_deps_init.py]
depends_on: [AUDIT-TRANSITIVE, CLI-AUDIT, CLI-INIT, CLI-VALIDATE, CLI-STACK]
last_reviewed: 2026-12-24
---

# Dependency audit, init and validate fixes from the v0.30.0 audit

## Purpose

The v0.30.0 audit of the CLI found these defects, each reproduced before
it was listed:

- **Requirements files:** `pip-compile --generate-hashes` output reads as
  versions such as `2024.2.2\` and `3.6--hash=sha256:...`, so those
  packages are never checked against OSV, and `stack.md` records the junk.
- **Private dependencies:** a direct dependency from git, a folder, a file
  or a URL goes to the public OSV database, which leaks private package
  names and can raise false alerts.
- **Odd input:** `specone init` writes an invalid `config.toml` for a
  folder name with an emoji, writes a launcher that cannot find a CLI whose
  path has one, and crashes on a deeply nested `.claude/settings.json`. A
  cut-off OSV reply shows as an "internal error". On Windows, an app name
  with `\` can make `init` write outside the project.

D0056 item 6 adds two small behaviors: a warning for a spec that names two
apps, and `reports/` in `.specone/.gitignore`.

## Users and scenarios

- A team with hash-pinned requirements files gets them audited, and their
  private packages are never sent to OSV.
- A developer whose folder name has an emoji can run `specone init`.
- A developer who writes a spec for two apps learns that only the first
  app's tests run.

## Requirements

- When a requirements file pins versions with hashes or line
  continuations, the system shall read the pinned version.
- When a locked direct dependency is not a registry entry, the system shall
  not send it to OSV.
- When a spec in progress names two or more apps and sets no spec-level
  `test`, the system shall warn.
- When `specone init` writes `.specone/.gitignore`, the system shall ignore
  `reports/`.

## Glossary

- **OSV**: the public vulnerability database at osv.dev (CLI-AUDIT).
- **Registry entry**: a locked dependency resolved from a package registry
  (PyPI, npm), not from git, a folder, a file or a URL (AUDIT-TRANSITIVE).
- **Hash-pinned requirements**: a requirements file whose lines carry
  `--hash=` options, as `pip-compile --generate-hashes` writes them.
- **Non-BMP character**: a Unicode character outside the Basic
  Multilingual Plane, such as an emoji.

## Acceptance criteria

### FIX-DEPS-INIT-AC01: Hash-pinned requirements files are read

- **Given** a requirements file with `certifi==2024.2.2 \` followed by two
  `    --hash=sha256:<hex>` lines, `idna==3.6 --hash=sha256:<hex>`, CRLF line
  ends, and a last line ending in `\`
- **When** `specone stack detect` or `specone audit` reads it
- **Then** `certifi` resolves to `2024.2.2` and `idna` to `3.6`; both are
  checked against OSV; `stack.md` records those versions; each dependency
  reports the line number of its first line; nothing crashes
- **And** a `-r` include is read, or named in a `requirements_include_unread`
  warning (AUDIT-INPUTS-AC02)

### FIX-DEPS-INIT-AC02: Direct non-registry dependencies stay private

- **Given** a lockfile that AUDIT-TRANSITIVE reads (`package-lock.json`,
  `pnpm-lock.yaml`, `yarn.lock`, `uv.lock`, `poetry.lock`, `pdm.lock` or
  `Pipfile.lock`) with a direct dependency that is not a registry entry
- **When** `specone audit` runs
- **Then** that dependency is listed in `not_checkable` by name only (no
  URL, path or version text), is never sent to OSV, and `stack.md` records
  no version for it; registry entries are sent as today

### FIX-DEPS-INIT-AC03: init handles non-BMP names and deep settings JSON

- **Given** an app folder named `web😀`, a CLI path with a non-BMP
  character, and a `.claude/settings.json` nested 100,000 levels deep
- **When** `specone init` runs
- **Then** `config.toml` parses with `tomllib` and its `[[apps]]` entry has
  `path = "web😀"`; running `.specone/bin/specone --version` exits 0; for
  the deep settings file, init exits 0, reports the
  `claude_settings_invalid` warning, leaves the file byte-identical and
  prints no traceback

### FIX-DEPS-INIT-AC04: A cut-off OSV reply reads as "cannot reach"

- **Given** an OSV reply that ends early or has a bad status line
- **When** `specone audit` runs
- **Then** it prints a message starting `cannot reach the OSV database`,
  exits 1 as CLI-AUDIT-AC01 says, and prints no traceback and no "internal
  error"

### FIX-DEPS-INIT-AC05: App names and paths cannot leave the project

- **Given** a config `[[apps]]` entry whose name contains `/`, `\` or `:`,
  or is `.` or `..`, or whose path is absolute, starts with a drive letter
  (`C:\x`, `C:/x`), contains `\` or has a `..` part
- **When** `specone init`, `specone validate` or `specone stack detect` runs
- **Then** it exits 1 with `config: [[apps]] entry <n> has an invalid name
  or path`, and no file is created or changed; a name such as `a..b` stays
  valid

### FIX-DEPS-INIT-AC06: A spec that names two apps gets a warning

- **Given** a spec not in `done` or `cancelled` whose `app` lists two or
  more apps and that sets no spec-level `test`
- **When** `specone validate <ID>` runs
- **Then** it warns `multi_app_tests: tests run for app <first> only; not
  for <others>; set a spec-level test`, and when the first app has no
  `test`, the message says no app's tests run
- **And** the warning does not change the exit code; a spec with a
  spec-level `test`, or in `done` or `cancelled`, gets no such warning

### FIX-DEPS-INIT-AC07: Generated reports are not committed

- **Given** a project
- **When** `specone init` creates `.specone/.gitignore`, or runs again in a
  project whose file lacks the line
- **Then** the file has the line `reports/`; the user's lines are kept; a
  file that already has it is unchanged

## Constraints and non-goals

- Amends, with the owner's approval of this spec (D0034): the
  AUDIT-TRANSITIVE constraint now covers direct entries too (AC02), and the
  CLI-INIT `.gitignore` constraint gains `reports/` (AC07). Each gets a
  History line.
- Report files already committed stay tracked; the user removes them with
  `git rm --cached`.
- The Windows `.cmd` launcher gets the same non-BMP fix as the shell
  launcher.
- No new dependency.

## Spec review

- 2026-12-20: Split from FIX-BATCH-FOUR after its spec review, with that
  review's findings for these items applied (every lockfile, name-only
  listing, exact init outputs, exact app-name rule, warning scope and
  shape, `init` re-run only).

## History

- 2026-12-20: Draft.
- 2026-12-21: Done (full lane); change note changes/2026-12-21-fix-deps-init.md.
- 2026-12-21: AC02's rule (never sent to OSV) widened by PRIVATE-REGISTRY: entries from a private registry host and `GOPRIVATE` modules are not sent either, with the reason `private registry`; git, path, file and URL entries keep `not a registry entry`. AC text unchanged.
- 2026-12-23: To be amended by AUDIT-INPUTS (fix, v0.32): AC01 (`-r` includes are read or named in a warning). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: FIX-DEPS-INIT-AC01 amended: amended by AUDIT-INPUTS (v0.32 audit input fixes)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-fix-deps-init.md.
