---
id: MORE-LOCKFILES
title: Read npm-shrinkwrap.json, bun.lock and pylock.toml in audit
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/stack/locks.py, plugin/cli/src/specone/stack/node.py, plugin/cli/src/specone/stack/python.py, plugin/cli/src/specone/audit.py, plugin/skills/security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, docs/cli-json.md, docs/security.md]
tests: [plugin/cli/tests/]
test: make -C ../.. test-spec SPEC=MORE-LOCKFILES
depends_on: [CLI-STACK, AUDIT-SAFE-INSTALL, AUDIT-TRANSITIVE, PRIVATE-REGISTRY, AUDIT-PRIVATE, AUDIT-INPUTS, FIX-DEPS-INIT]
last_reviewed: 2026-12-24
---

# Read npm-shrinkwrap.json, bun.lock and pylock.toml in audit

## Purpose

`specone audit` checks the exact versions a lockfile records. Today it reads `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `uv.lock`, `poetry.lock`, `pdm.lock` and `Pipfile.lock`. Three common lockfiles are only named in a `lock_unsupported` warning (AUDIT-SAFE-INSTALL-AC01): `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml`. An app that uses one of them gets only its exact manifest pins checked, and its indirect packages are not checked at all. OSV-Scanner and Trivy read all three. This spec reads them: `npm-shrinkwrap.json` with the `package-lock.json` reader (npm documents the same format), `bun.lock` (Bun's text lockfile, JSON with trailing commas) and `pylock.toml` (PEP 751). Private-package rules (PRIVATE-REGISTRY, AUDIT-PRIVATE) and npm alias handling (AUDIT-INPUTS-AC01) apply to each.

## Users and scenarios

- A team that publishes a CLI with `npm-shrinkwrap.json` runs `specone audit`: every locked package is checked, as with `package-lock.json`.
- A Bun monorepo with a root `bun.lock` runs `specone audit`: each workspace app's direct and indirect packages are checked with their parents named.
- A Python app exported with `uv export --format pylock.toml` (or written by `pip lock`) runs `specone audit`: every locked package is checked.
- A company package in `bun.lock` that came from the company registry is never sent to OSV.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Lockfile formats `specone audit` reads (Node + Python) | 7 | 10 |
| Lockfiles still named in `lock_unsupported` | 5 (`bun.lock`, `bun.lockb`, `npm-shrinkwrap.json`, `pylock.toml`, `pylock.<name>.toml`) | 2 (`bun.lockb`, `pylock.<name>.toml`) |
| Indirect packages checked for an app whose only lockfile is one of the three | 0 | every locked registry package the app reaches (all for `pylock.toml`) |
| New flags, config keys or output fields | 0 | 0 |

## Requirements

- When an npm app's lockfile is `npm-shrinkwrap.json`, the system shall read it as it reads `package-lock.json`.
- When an app folder holds both `npm-shrinkwrap.json` and `package-lock.json`, the system shall use `npm-shrinkwrap.json`.
- When a Node app's lockfile is `bun.lock`, the system shall take the direct versions, the package tree, the recorded registry and the npm aliases from it.
- When a Python app's lockfile is `pylock.toml`, the system shall take the direct versions, the packages to check and the recorded index from it.
- If one of these lockfiles cannot be parsed or has an unknown format version, the system shall handle it as an unparsable supported lockfile is handled today.

## Acceptance criteria

### MORE-LOCKFILES-AC01: `npm-shrinkwrap.json` is read as `package-lock.json`

- **Given** a Node app whose folder holds an `npm-shrinkwrap.json` (v3) and no `package-lock.json`, with direct dependency `minimist`, an indirect package, an `npm:` alias and one entry whose `resolved` host is a private registry
- **When** `specone audit --json` runs with a fake OSV that records every query
- **Then** the direct versions, the indirect packages with their parents, the private entry (withheld, PRIVATE-REGISTRY-AC01) and the alias (queried by its real name, AUDIT-INPUTS-AC01) come out exactly as the same file named `package-lock.json` gives, and no `lock_unsupported` warning names it
- **And** when one folder holds both files, `npm-shrinkwrap.json` is used and `package-lock.json` is neither read nor warned about, as npm itself ignores it; the nearest folder still wins, as `find_up` does today (a `package-lock.json` in the app folder beats a root `npm-shrinkwrap.json`)
- **And** a v1 `npm-shrinkwrap.json` gives the direct-only check and the `lock_direct_only` message of AUDIT-SAFE-INSTALL-AC02 with its own file name; `packageManager: npm@...` finds it too, and `stack detect` names `npm` as the manager

### MORE-LOCKFILES-AC02: `bun.lock` gives direct versions, the tree and the manager

- **Given** a Bun monorepo whose root `bun.lock` (`lockfileVersion` 1, trailing commas) has workspaces `""` and `packages/web` (named `web`), and `packages` entries for registry packages (`["lodash@4.17.21", "", {...}, "sha512-..."]`), a nested key `web/lodash` with another version, a `workspace:`, a `file:`, a `link:` and a `github:` entry
- **When** `specone stack detect --json` and `specone audit --json` run for the app `packages/web`
- **Then** the manager is `bun` (from `bun.lock` or from `packageManager: bun@...`), and each direct dependency's version comes from the key `<workspace name>/<name>` when it exists, else from the key `<name>`; `web`'s `lodash` uses the version of `web/lodash`
- **And** the tree walk starts at those entries and follows each entry's `dependencies`, `optionalDependencies` and `peerDependencies` (the lists the `package-lock.json` walk follows), resolving a child `c` of key `a/b` at `a/b/c`, then `a/c`, then `c` (a scoped name such as `@x/y` is one step), and lists each reached registry package with the direct dependencies that reach it (AUDIT-TRANSITIVE-AC01)
- **And** an entry is a registry entry only when its first item is `<name>@<version>` with no protocol (`workspace:`, `file:`, `link:`, `github:`, `git+`, a URL); other entries are neither queried nor walked through, and a direct dependency locked to one is marked as not a registry entry (FIX-DEPS-INIT-AC02)
- **And** an alias key whose first item names another package (`"aliased": ["minimist@0.0.8", ...]`) is queried by its real name under AUDIT-INPUTS-AC01
- **And** the second item is the recorded registry: a URL whose host is not public withholds that entry as PRIVATE-REGISTRY-AC01 does for `resolved`; `""` (the default registry) records no source, so AUDIT-PRIVATE-AC01 and AC02 rules decide
- **And** `bun.lockb` is never opened and still gives `lock_unsupported`; when it sits next to `bun.lock`, its message says versions come from `bun.lock` (AUDIT-SAFE-INSTALL-AC01)

### MORE-LOCKFILES-AC03: `pylock.toml` gives direct versions and every locked package

- **Given** a Python app with `pylock.toml` (`lock-version = "1.0"`) holding `[[packages]]` with `name` and `version`, one with a `vcs` table, one with `directory`, one with `archive`, two entries of one name with different versions and markers, and one whose `index` host is private
- **When** `specone stack detect --json` and `specone audit --json` run
- **Then** each direct dependency's version is that of the first registry entry of its PEP 503 name in file order (a name with only non-registry entries is marked as not a registry entry), and every registry entry the app does not name is checked with no parents, as `Pipfile.lock` packages are (AUDIT-TRANSITIVE-AC05); both versions of the doubled name are queried, whatever their markers
- **And** an entry with `vcs`, `directory` or `archive`, with no `index` and an `sdist` or `wheels` file given by local `path`, or with no `version`, is not a registry entry: it is not queried, and a direct dependency locked to it is marked as not a registry entry (FIX-DEPS-INIT-AC02)
- **And** the recorded source is `index`, else the `url` of `sdist` and of each `wheels` item; an entry with a private host there is withheld (PRIVATE-REGISTRY-AC02), and one with no such URL records no source, so AUDIT-PRIVATE-AC02 decides
- **And** `uv.lock`, `poetry.lock`, `pdm.lock` and `Pipfile.lock` in the same folder win over `pylock.toml`, which is then not read and not warned about; `pylock.<name>.toml` files are not read and keep their `lock_unsupported` warning

### MORE-LOCKFILES-AC04: A broken or newer lockfile fails as today

- **Given** a `bun.lock` that is not JSON even after trailing commas are allowed, whose `packages` or `workspaces` is not an object, or whose `lockfileVersion` is not 0 or 1; a `pylock.toml` that is not TOML, has no `lock-version`, or whose major `lock-version` is not 1; and an empty or CRLF copy of each of the three files
- **When** `specone stack detect --json` and `specone audit --json` run
- **Then** each unreadable file gives the detection warning naming it and the exact-pin fallback, as an unparsable `package-lock.json` does today (CLI-STACK-AC05), with exit code 0 for `stack detect`; an empty file is unreadable in this way
- **And** a file read during detection that fails only in the tree walk gives `lock_tree_unreadable` (AUDIT-TRANSITIVE-AC01); an over-large tree gives the same warning at the existing edge limit
- **And** CRLF files are read the same as LF files, and a `pylock.toml` with `lock-version = "1.1"` is read (PEP 751: only the major version must match)

### MORE-LOCKFILES-AC05: Skill and docs name what is read

- **Given** `plugin/skills/security/SKILL.md` step 4, its copy `specone-security`, `docs/cli-json.md` and `docs/security.md`
- **When** a user reads them
- **Then** they say `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` are read, and only `bun.lockb` and `pylock.<name>.toml` are not; each `lock_unsupported` warning is still shown with its CLI message, unchanged (AUDIT-SAFE-INSTALL-AC03)
- **And** `docs/security.md` says `bun.lock`'s registry field and `pylock.toml`'s `index` and file URLs are where private hosts are read, and that `bunfig.toml` is never read (it can hold tokens)

## Constraints and non-goals

- Common practice: OSV-Scanner reads `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` (google.github.io/osv-scanner/supported-languages-and-lockfiles/); npm documents `npm-shrinkwrap.json` as the `package-lock.json` format that wins when both exist (docs.npmjs.com/cli/v10/configuring-npm/npm-shrinkwrap-json); Bun documents `bun.lock` as its text lockfile; PEP 751 defines `pylock.toml`.
- Code facts (read 2026-12-23): lockfile names are `NODE_LOCKS`, `UNREAD_NODE_LOCKS` and `PYTHON_LOCKS` (`plugin/cli/src/specone/stack/locks.py:27-31`); tree lockfiles are `TREE_LOCKS` (`audit.py:104-112`); the manager is found in `package_manager` (`stack/node.py:141-173`); unread names give warnings in `_lock_warnings` (`audit.py:820-886`); `find_up` checks names in priority order per folder, nearest folder first (`stack/files.py:175-194`).
- Lookup order per folder: `npm-shrinkwrap.json`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`; Python: `uv.lock`, `poetry.lock`, `pdm.lock`, `Pipfile.lock`, `pylock.toml` (a tool's own lock wins over an exported one). `packageManager` keeps its rule: it picks its manager's lockfile only (`npm`: shrinkwrap then package-lock; `bun`: `bun.lock`).
- A `bun` manager now shows in `stack detect` for an app with `bun.lock`, so its suggested commands become `bun run <script>` (CLI-STACK-AC03 rule). The security skill already gives no install command for `bun` (AUDIT-SAFE-INSTALL-AC04); unchanged.
- `bun.lock` is parsed with `json` after removing trailing commas and `//` and `/* */` comments outside strings; no new dependency. `pylock.toml` uses `tomllib`.
- `pylock.toml` dependency links (`packages[].dependencies`) are not read, so no parents are named, as for `Pipfile.lock`; the skill then offers the override path it offers there. Markers are not evaluated: every listed version is checked, as OSV-Scanner does.
- Secret files stay unread: `bunfig.toml`, `.npmrc`, `pip.conf`. A private Bun registry set only there and recorded as `""` relies on `[audit] private_packages` (AUDIT-PRIVATE), as yarn berry does.
- Monorepo: a root `bun.lock` serves each workspace app below it; an app folder missing from `workspaces` uses the top-level keys only. A `pylock.toml` serves every app that finds it (it has no per-app part), like `Pipfile.lock`.
- Re-runs give the same queries, rows and warnings; no cache, no network call besides OSV.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: AUDIT-SAFE-INSTALL-AC01 (shrinkwrap, `bun.lock` and `pylock.toml` are no longer warned about) and AC03 (the skill's not-read list); CLI-STACK-AC02 and AC03 (the lockfiles read and the `bun` manager); AUDIT-TRANSITIVE-AC01 (three more tree lockfiles); PRIVATE-REGISTRY-AC01 and AC02 and AUDIT-PRIVATE-AC02 (recorded sources of the new files); AUDIT-INPUTS-AC01 (aliases from shrinkwrap and `bun.lock`).
- Non-goals: `bun.lockb` (binary), `pylock.<name>.toml`, `npm-shrinkwrap.json` written by npm 6 with no `packages` tree beyond the direct-only check, and Bun's install command in the skill.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **Lockfile**: a file a package manager writes with the exact installed versions.
- **`npm-shrinkwrap.json`**: npm's publishable lockfile; same format as `package-lock.json`, and it wins when both exist.
- **`bun.lock`**: Bun's text lockfile (Bun 1.2 and later): JSON with trailing commas; `bun.lockb` is the older binary one.
- **`pylock.toml`**: the standard Python lockfile of PEP 751; `pylock.<name>.toml` is a named variant.
- **Registry entry**: a lock entry for a package version from a package registry, not a git, path, link, workspace or URL entry.
- **Recorded source**: the registry or index URL a lock entry itself stores (AUDIT-PRIVATE).
- **Tree walk**: following a lockfile's own dependency lists from each direct dependency (AUDIT-TRANSITIVE).
- **Alias**: an npm dependency installed under another name (`npm:<real>@<version>`).
- **OSV**: the public vulnerability database `specone audit` queries.

## Open questions

- [x] Decided (recommended, owner to confirm): `pylock.toml` lists every registry package with no parents, like `Pipfile.lock`, instead of walking `packages[].dependencies` (optional in PEP 751).
- [x] Decided (recommended, owner to confirm): only `pylock.toml` is read; `pylock.<name>.toml` keeps `lock_unsupported`.
- [x] Decided (recommended, owner to confirm): an app with `bun.lock` shows `bun` as its manager in `stack detect`.
- [x] Decided (recommended, owner to confirm): a tool's own lockfile wins over `pylock.toml` and `package-lock.json` over `bun.lock` in one folder; `npm-shrinkwrap.json` wins over `package-lock.json` (npm's rule).

## History

- 2026-12-23: Created (v0.32 proposal S3, owner moved all proposals into v0.32 on 2026-12-23).
- 2026-12-23: Spec review applied: bun walk lists named as the npm walk; pylock name with only non-registry entries; unknown `bun.lock` version; empty file case; vague OSV clause removed.
- 2026-12-23: MORE-LOCKFILES-AC03 amended: v0.32 final audit: an entry with no `index` whose `sdist` or `wheels` file is a local `path` was sent to OSV as a PyPI package; it is now not a registry entry.
- 2026-12-23: MORE-LOCKFILES-AC03 amended: v0.32 final audit (2026-12-23): AC text follows the audit fixes and owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-more-lockfiles.md.
