---
id: AUDIT-TRANSITIVE
title: Audit transitive dependencies from lockfiles
status: active
owner: akmamun
app: cli
code:
  - plugin/cli/src/specone/stack/locks.py
  - plugin/cli/src/specone/audit.py
  - docs/schemas/audit-1.schema.json
  - docs/cli-json.md
  - plugin/skills/security/SKILL.md
  - plugin/cli/src/specone/templates/skills/specone-security/SKILL.md
  - docs/security.md
  - plugin/cli/src/specone/stack/python.py
tests: []
depends_on: [CLI-AUDIT, AUDIT-MAJOR, SKILL-SECURE, GO-AUDIT]
last_reviewed: 2026-12-24
---

# Audit transitive dependencies from lockfiles

## Purpose

`specone audit` checked only the packages a project names itself. A vulnerable package that one of them pulls in was never checked. This spec reads the dependency tree from npm, pnpm, yarn and Python lockfiles and checks every locked package. It names the direct dependency that pulls each one in, and for Go it names the parents of indirect modules with the Go tool when it is installed. `/specone:security` then offers the standard fixes: upgrade that parent first, or pin the fixed version with the package manager's override.

## Users and scenarios

- A developer runs `/specone:security` on a Node project. A vulnerable package deep in `package-lock.json` is reported as "pulled in by `express`". The developer can upgrade `express` or pin the fixed version in `overrides`.
- A Python project locked with `uv.lock` or `poetry.lock` gets the same for its locked packages.

## Requirements

- When an app has a `package-lock.json` (v2 or v3), `pnpm-lock.yaml`, `yarn.lock`, `uv.lock`, `poetry.lock` or `pdm.lock`, the system shall check every locked registry package its direct dependencies pull in, and name those direct dependencies.
- When an app has a `Pipfile.lock`, the system shall check every locked registry package, marking the ones its Pipfile does not name as transitive.
- When a Go app's `go.mod` has `// indirect` modules and the `go` tool can list the module graph offline, the system shall name the direct requirements that pull each one in.
- When the security skill proposes a fix for a transitive package, the system shall offer upgrading a parent first and the package manager's override second.

## Acceptance criteria

### AUDIT-TRANSITIVE-AC01: Locked packages are checked and their parents named

- **Given** an app whose `package-lock.json` or `npm-shrinkwrap.json` (v2 or v3), `bun.lock`, `uv.lock` or `poetry.lock` locks a registry package that none of its manifests names, reached through one or more of its direct dependencies, and also locks a non-registry entry (a git, path or URL source)
- **When** `specone audit --json` runs
- **Then** the registry package's version is sent to OSV with the direct ones, and the non-registry entry is not sent
- **And** each advisory and each `packages[]` row has `transitive` (`true` for such a package, `false` for a direct dependency) and `via` (the sorted names of the direct dependencies whose locked tree contains it; `[]` for a direct dependency)
- **And** for a transitive package, `apps[].source` is the lockfile's path from the project root and `apps[].line` is null
- **And** `checked` counts the transitive versions too
- **And** the text output adds `(via <names>)` to the advisory line of a transitive package
- **And** the line "checked direct dependencies only" is left out when every npm and Python app has one of these lockfiles (or a `pylock.toml`, whose registry entries the app does not name are sent with `via: []`, as AC05 does for `Pipfile.lock`)

### AUDIT-TRANSITIVE-AC02: npm v1 and pnpm v5 locks, no lockfile, and Go without its graph

- **Given** an npm app with only an npm v1 `package-lock.json` or a pnpm `lockfileVersion` below 6, a Python or npm app with no lockfile, and a Go app whose `go.mod` has a `// indirect` `require` line whose module graph cannot be listed (the `go` tool is missing, fails or times out)
- **When** `specone audit --json` runs
- **Then** only the npm or Python app's direct dependencies are checked, as before, and their rows have `transitive: false` and `via: []`
- **And** the Go app's `require` lines are all checked, as before; a `// indirect` module's rows have `transitive: true` and `via: []`, the others `transitive: false` and `via: []`; and `warnings` gets one `go_graph_unavailable` entry naming the Go app
- **And** with only the npm or Python app, the line "checked direct dependencies only" is printed; with a checked Go `// indirect` module it is left out, as GO-AUDIT does today

### AUDIT-TRANSITIVE-AC03: The security skill offers parent upgrade, then override

- **Given** the `/specone:security` skill text and its portable copy `specone-security` (both the same)
- **When** it reports advisories and proposes a fix for a row with `transitive: true`
- **Then** its report step names the lockfiles whose transitive packages are checked (npm v2/v3 `package-lock.json`, `pnpm-lock.yaml` v6 or later, `yarn.lock`, `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock`), says only direct dependencies are checked with an npm v1 or pnpm v5 lock or none, says Go names parents when the `go` tool is installed, and shows `(via <names>)` on each transitive advisory
- **And** for a row with a non-empty `via`, it says the package is pulled in by those names, and never installs it as a new direct dependency except as the Poetry or Pipfile choice in Constraints
- **And** for such a row it asks one question with two choices. First: upgrade a parent in `via` to a version the owner picks after checking that parent's release notes; the owner types the parent and version (the parent must be in `via` and the version a plain version, else ask again), and it runs the same upgrade command as for a direct package. Second: pin `upgrade_to` with the detected manager's override, as Constraints lists, then run that manager's command
- **And** for a row with `transitive: true` and `via: []` it asks one yes/no question with the second choice only
- **And** the 14-day release-age exception applies to every choice; the suggested answer is the first choice (yes for a yes/no question), and with `upgrade_major: true` the AUDIT-MAJOR rules apply (own message, no suggested answer)
- **And** after the owner's choice it changes only that and runs only that command

### AUDIT-TRANSITIVE-AC04: pnpm, yarn and PDM lockfiles name their parents

- **Given** an app whose `pnpm-lock.yaml` (v6 or v9), `yarn.lock` (v1 or berry) or `pdm.lock` (including an entry locked for a requested extra) locks a registry package that none of its manifests names, reached through one or more of its direct dependencies, and also locks a non-registry or workspace entry
- **When** `specone audit --json` runs
- **Then** the registry package is checked and reported exactly as AC01 says (`transitive`, `via`, `apps[].source` the lockfile, `line` null, `checked`, `(via <names>)`), and the non-registry or workspace entry is not sent
- **And** the line "checked direct dependencies only" is left out when every npm and Python app has a lockfile this spec reads

### AUDIT-TRANSITIVE-AC05: Pipfile.lock packages are checked without parents

- **Given** a Python app with a `Pipfile` and a `Pipfile.lock` whose `default` or `develop` section locks a registry package the `Pipfile` does not name, and also a git, path or file entry
- **When** `specone audit --json` runs
- **Then** that package's version is sent to OSV, and its rows have `transitive: true` and `via: []` (`Pipfile.lock` records no dependency links); the git, path or file entry is not sent
- **And** `apps[].source` is the `Pipfile.lock` path and `line` is null, and the text output adds no `(via ...)` for it

### AUDIT-TRANSITIVE-AC06: Go names the parents of indirect modules

- **Given** a Go app whose `go.mod` has a `// indirect` `require` line, and a `go` tool that lists the module graph offline
- **When** `specone audit --json` runs
- **Then** the Go modules checked are still exactly the `go.mod` `require` lines (no new module versions are sent)
- **And** each `// indirect` module's `via` lists the sorted direct module paths D whose node `D@<go.mod version>` reaches, by following `go mod graph` edges node by node (`path@version`), a node with that module's path; an indirect module that no direct node reaches keeps `via: []` with no warning
- **And** `go.mod` and `go.sum` are byte-identical after the audit

### AUDIT-TRANSITIVE-AC07: The Go graph output is read with a byte limit

- **Given** a Go app with a checked `// indirect` module whose `go mod graph` prints more than 16 MiB, or more than `LOCK_TREE_MAX_EDGES` lines
- **When** `specone audit --json` runs
- **Then** specone stops reading at that limit, ends the `go` process, and keeps no more than the limit in memory
- **And** the app gets one `go_graph_unavailable` warning, its indirect modules keep `via: []`, and the Go modules checked are unchanged

### AUDIT-TRANSITIVE-AC08: The Go graph run has one time limit and leaves no process behind

- **Given** a Go app with a checked `// indirect` module whose `go mod graph` writes its output slowly, or does not exit after its output ends
- **When** `specone audit --json` runs
- **Then** reading the output and waiting for `go` to exit share one 30-second limit, so the audit waits for `go` at most 30 seconds in all
- **And** a `go` process that specone ends is waited for after the kill, so no finished process is left behind
- **And** a line that ends in `\r` counts toward the `LOCK_TREE_MAX_EDGES` line limit of AC07 as a line that ends in `\n` does
- **And** when the limit is reached, the app gets one `go_graph_unavailable` warning and its indirect modules keep `via: []`

## Constraints and non-goals

- Owner decisions 2026-12-19: npm `package-lock.json` v2/v3 and Python `uv.lock` / `poetry.lock` first; then (owner, 2026-12-19, extension for v0.28.0) `pnpm-lock.yaml`, `yarn.lock`, `pdm.lock` with parents, `Pipfile.lock` without parents, and Go parents from `go mod graph`. Only npm v1 locks and apps without a lockfile stay direct-only. The skill names the parent and the override; no registry lookups to compute a parent version.
- Go checks the same modules as today (GO-AUDIT): every `go.mod` `require` line, also `// indirect`. The Go toolchain stays optional (GO-AUDIT): without it the audit checks the same modules and only `via` is empty. `go mod graph` runs only for a Go app with at least one checked `// indirect` module, in the app's module folder, with `GOPROXY=off`, `GOWORK=off`, `GOFLAGS=` (empty), `GOTOOLCHAIN=local`, no shell and a 30-second limit, so it never downloads modules or toolchains and never reads another workspace module. The graph only names parents; the version checked is always the `go.mod` one.
- pnpm, yarn and PDM lockfiles are read with small line or TOML parsers (no YAML library), under the same `LOCK_TREE_MAX_EDGES` limit and `lock_tree_unreadable` warning as the other lockfiles. A pnpm `lockfileVersion` below 6 stays direct-only (like npm v1).
- `pdm.lock` `dependencies` are PEP 508 strings: the name is the text before the first `[`, space, version operator, `;` or `@`, PEP 503 normalized; a requested extra `[x]` also follows the entry with the same name whose `extras` contain `x`.
- Override per manager (AC03 second choice), written in the manifest beside the lockfile and merged into an existing key: npm, `"overrides": {"<package>": "<upgrade_to>"}` in `package.json`, then `npm install`; pnpm, `overrides:` in `pnpm-workspace.yaml` when that file exists, else `"pnpm": {"overrides": {...}}` in `package.json`, then `pnpm install`; yarn, `"resolutions": {"<package>": "<upgrade_to>"}` in `package.json`, then `yarn install`; uv, `constraint-dependencies = ["<package>>=<upgrade_to>"]` under `[tool.uv]` in `pyproject.toml`, then `uv lock`; PDM, `<package> = ">=<upgrade_to>"` under `[tool.pdm.resolution.overrides]` in `pyproject.toml`, then `pdm lock`; Poetry has no override, so `poetry add "<package>>=<upgrade_to>"`; Pipfile has no override, so `pipenv install "<package>>=<upgrade_to>"`; Go, `go get <module>@<upgrade_to>`, then `go mod tidy`.
- `via` comes from the lockfile's own dependency lists: `packages[*].dependencies`, `optionalDependencies` and `peerDependencies` in `package-lock.json`; the `packages`/`snapshots` entries' `dependencies` and `optionalDependencies` in `pnpm-lock.yaml`; each entry's `dependencies` and `optionalDependencies` in `yarn.lock`; `[[package]].dependencies` in `uv.lock` and `pdm.lock`; `[package.dependencies]` in `poetry.lock`. Development and optional dependencies are included, as in the direct audit. Names are compared as the direct audit does (PEP 503 for Python).
- Each app checks only the locked packages reachable from its own direct dependencies, so a shared root lockfile or a workspace never gives an app another app's packages. A locked package whose parent cannot be traced in a broken or partial lockfile is left out. Except `Pipfile.lock`: it records no links, so every registry entry in its `default` and `develop` sections is checked (AC05).
- Across apps, one package version has `transitive: false` when any app has it as a direct dependency; `via` is the sorted union of every app's parents.
- uv extras (owner, 2026-12-19, review): a dependency that asks for extras (`fastapi[standard]`) is also followed into that package's `[package.optional-dependencies]` lists for those extras only. The extras of an app's direct dependencies come from that app's own project or workspace entry in `uv.lock`, so one member's extras never reach another member's tree.
- Unreadable tree (owner, 2026-12-19, review): when an app's supported lockfile cannot be read, parsed or walked, that app is checked direct-only and `warnings` gets one `lock_tree_unreadable` entry naming the lockfile; the "checked direct dependencies only" line is printed.
- Work limit (owner, 2026-12-19, review): one lockfile walk visits at most 200,000 dependency edges (`LOCK_TREE_MAX_EDGES`); a larger walk is treated as an unreadable tree, so a crafted lockfile cannot hang the audit.
- npm may lock several versions of one package (nested `node_modules`); each version is its own query.
- Never sent to OSV: the project itself, a workspace member, and non-registry entries (uv `source` without `registry`; Poetry `[package.source]` of type git, directory, file or url; npm `link: true`, or a `resolved` value that is not a registry tarball; pnpm `link:`, `file:` or git versions; yarn `workspace:`, `file:`, `link:`, `portal:`, `exec:` or git resolutions (a `patch:` entry is walked into its `npm:` package, which is sent once); PDM entries with `git`, `path`, `url` or `editable`; Pipfile.lock entries with `git`, `path`, `file` or `editable`). A non-registry transitive entry is not listed in `not_checkable` (that list is for direct dependencies).
- `transitive` and `via` are required fields on every advisory and `packages[]` row in `docs/schemas/audit-1.schema.json`. The change is additive; the schema name stays `specone.audit/1`. `docs/cli-json.md` describes them. The SARIF format is unchanged; a transitive advisory's location is its lockfile.
- `docs/security.md` says what the audit checks, now including transitive packages for these lockfiles.
- No new dependency (`json` and `tomllib` from the standard library). Only more package names and versions go to OSV, as the audit's privacy line already says.
- Source: item 2 of `docs/proposals/2026-12-14-security-package-updates.md`.
- PDM: `pdm.lock` does not record which extras an app asks for, so the requested extras of a direct dependency (`httpx[socks]`) come from that app's own `pyproject.toml`.
- Go: a `go mod graph` output over `LOCK_TREE_MAX_EDGES` edges counts as a graph that cannot be listed: one `go_graph_unavailable` warning and `via: []`.
- Go hardening: besides the four settings above, `go mod graph` also runs with `GOENV=off`, `GOVCS=*:off` and empty `GOPRIVATE`, `GONOPROXY`, `GONOSUMDB` and `GOINSECURE`, and its error output is discarded, so no user Go setting can make it fetch. A `lock_tree_unreadable` reason is cut to 200 characters. A `pyproject.toml` that cannot be read requests no extras; the `pdm.lock` tree is still walked.

## Glossary

- **Direct dependency:** a package the app's own manifest names.
- **Transitive dependency:** a package that is locked only because another package needs it.
- **Lockfile:** the file a package manager writes with the exact version of every installed package.
- **Parent:** a direct dependency named in `via`.
- **Override:** a package manager setting that forces one version of a transitive package (npm `overrides`, uv `constraint-dependencies`).
- **OSV:** the public database of known vulnerabilities at osv.dev that the audit queries.
- **`// indirect`:** a `go.mod` comment marking a module that no package of the app imports directly.
- **Module graph:** the list of which Go module version requires which, printed by `go mod graph`.
- **Workspace entry:** a lockfile entry for one of the project's own packages, not a published one.
- **Non-registry entry:** a locked package that comes from git, a local path, a URL or a link, not from a package registry.

## Open questions

## History

- 2026-12-19: Created; spec review applied (10 findings); owner answers: Go `// indirect` is transitive, parent upgrade is the suggested choice.
- 2026-12-19: Constraints record the uv extras rule, the `lock_tree_unreadable` warning and the work limit (owner, review fixes; ACs unchanged).
- 2026-12-19: Done (full lane); change note changes/2026-12-19-audit-transitive.md.
- 2026-12-19: Reopened (owner): extended to pnpm, yarn, PDM (parents), Pipfile.lock (no parents) and Go parents from `go mod graph`; AC02 and AC03 changed, AC04-AC06 new.
- 2026-12-19: Spec review applied (12 findings); owner: pnpm pin goes to `pnpm-workspace.yaml` when present, and a missing `go` tool also gives `go_graph_unavailable`.
- 2026-12-19: Extension done (full lane); change note changes/2026-12-19-audit-transitive-lockfiles.md.
- 2026-12-20: Fix done (quick lane, F21); change note changes/2026-12-20-audit-transitive-go-graph-limit.md.
- 2026-12-20: Fix done (quick lane, F28, F31-F33, AC08); change note changes/2026-12-20-audit-transitive-go-graph-time-limit.md.
- 2026-12-20: Fix done (quick lane, F34, F36, F37); change note changes/2026-12-20-audit-transitive-go-reap-in-limit.md.
- 2026-12-20: Constraints ("Never sent to OSV") amended by FIX-DEPS-INIT-AC02: a direct non-registry entry is not sent either and is listed in `not_checkable` by name only (owner approval of FIX-DEPS-INIT, D0034).
- 2026-12-21: A uv.lock entry with no `source` table now counts as a registry entry in the walk, as the direct reader already did (FIX-DEPS-INIT review F3/F10; uv always writes `source`, so only a hand-made lock is affected). ACs unchanged.
- 2026-12-21: The walk also stops at entries from a private registry host (PRIVATE-REGISTRY-AC01, AC02), as it does at non-registry entries. AC text unchanged.
- 2026-12-22: Changed by AUDIT-SAFE-INSTALL (AC02: `warnings` also gets `lock_direct_only` for direct-only npm and Python apps; AC03: step 4 also names unread lockfiles, and npm, pnpm and yarn installs run without install scripts); AC text unchanged.
- 2026-12-23: MORE-LOCKFILES (draft) changes AC01: `npm-shrinkwrap.json` and `bun.lock` trees are walked and `pylock.toml` packages are listed without parents; the AC text here changes only through `specone amend` and the owner's approval once MORE-LOCKFILES is approved.
- 2026-12-23: AUDIT-TRANSITIVE-AC01 amended by MORE-LOCKFILES (built): `npm-shrinkwrap.json` and `bun.lock` trees are walked, and `pylock.toml` packages are listed without parents.
- 2026-12-23: AUDIT-TRANSITIVE-AC01 amended: amended by MORE-LOCKFILES (npm-shrinkwrap.json, bun.lock and pylock.toml are read)
- 2026-12-24: Done (quick lane); change note changes/2026-12-24-audit-transitive.md.
- 2027-01-02: Amended by DEPRECATED-UPGRADE-AC02: AUDIT-TRANSITIVE-AC03: the yes/no question of a row with `via: []` has no suggested answer when npm marks the version as deprecated. AC text unchanged.
