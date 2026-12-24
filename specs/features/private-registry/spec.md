---
id: PRIVATE-REGISTRY
title: Keep private-registry packages out of OSV
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/stack/locks.py, plugin/cli/src/specone/audit.py, docs/security.md, docs/guide.md, docs/troubleshooting.md]
test: make -C ../.. test
tests: [plugin/cli/tests/test_private_registry.py]
depends_on: [FIX-DEPS-INIT, AUDIT-TRANSITIVE, CLI-AUDIT, GO-AUDIT]
last_reviewed: 2026-12-24
---

# Keep private-registry packages out of OSV

## Purpose

`specone audit` sends each locked package's name and version to OSV, a
public service. A package a lockfile resolves from a private registry or
index (a company's own packages) is sent too, so internal package names
leave the machine. This spec keeps such packages out, as FIX-DEPS-INIT-AC02
already does for git, path, file and URL entries.

## Users and scenarios

- A developer whose lockfile pulls `@acme/billing` from the company's npm
  registry runs `specone audit`: the name is not sent; the report lists it
  under `not_checkable` by name only, with the reason `private registry`.
- A team whose proxy (Artifactory, Nexus) mirrors the public registries adds
  the proxy's host to `[audit] public_registries`, so its packages are still
  checked.
- A Go developer with `GOPRIVATE=github.com/acme/*` runs `specone audit`:
  the matching modules are not sent.

## Requirements

- When a `package-lock.json`, `yarn.lock` (v1), `uv.lock`, `poetry.lock` or
  `Pipfile.lock` entry is resolved from a host outside the public hosts, the
  system shall leave it out of every OSV query.
- When `[audit] public_registries` names a host, the system shall treat that
  host as public.
- When `GOPRIVATE` matches a Go module path, the system shall leave that
  module out of every OSV query.

## Acceptance criteria

### PRIVATE-REGISTRY-AC01: Private npm and yarn entries are not sent

- **Given** an app whose `package-lock.json` or `npm-shrinkwrap.json` (v1,
  v2 or v3) or `yarn.lock` v1 has an entry whose `resolved` URL host is not
  a public host, or whose `bun.lock` entry's registry item (its second
  item; `""` records none) is a URL whose host is not a public host
- **When** the developer runs `specone audit --json`
- **Then** that entry is in no OSV query; a direct one is listed in
  `not_checkable` with `"reason": "private registry"`; an entry with no
  `resolved`, or from a public host, is checked as before

### PRIVATE-REGISTRY-AC02: Private Python entries are not sent

- **Given** an app whose `uv.lock` entry has `source.registry` (a URL or a
  path), whose `poetry.lock` entry has a `legacy` source with a `url`, or
  whose `Pipfile.lock` entry's `index` (else the first `_meta.sources` entry)
  has a `url`, or whose `pylock.toml` entry has an `index` (else `sdist` and
  `wheels` file URLs), and that host is not a public host or is a path
- **When** the developer runs `specone audit --json`
- **Then** that entry is in no OSV query; a direct one is listed in
  `not_checkable` with `"reason": "private registry"`; an entry with no
  source, or from a public host, is checked as before

### PRIVATE-REGISTRY-AC03: Proxy hosts can be named public

- **Given** `.specone/config.toml` with `[audit] public_registries =
  ["npm.acme.example", "PyPI.Acme.Example"]`
- **When** the developer runs `specone audit --json` on lockfiles that
  resolve packages from those hosts
- **Then** those packages are checked as public ones; a value that is not a
  list of strings, or a string with a scheme, `/`, `:`, `@`, `*` or
  whitespace, makes `audit` exit 1 with a `specone.error/1` message naming
  `[audit] public_registries`, before any OSV call

### PRIVATE-REGISTRY-AC04: GOPRIVATE modules are not sent

- **Given** the environment variable `GOPRIVATE=github.com/acme/*, ,example.org/x`
- **When** the developer runs `specone audit --json` on a Go app requiring
  `github.com/acme/billing`, `github.com/acme/billing/v2`,
  `example.org/x/y` and `github.com/acmeco/z`
- **Then** the first three (direct or `// indirect`) are in no OSV query and
  are listed in `not_checkable` with `"reason": "private registry"`;
  `github.com/acmeco/z` is checked; empty items are ignored; a malformed
  pattern makes `audit` exit 1 with a `specone.error/1` message naming
  `GOPRIVATE`, before any OSV call; with `GOPRIVATE` unset or empty nothing
  changes

### PRIVATE-REGISTRY-AC05: The docs say what is and is not sent

- **Given** the docs
- **When** a developer reads them
- **Then** docs/security.md contains `private registry`, names the public
  hosts, `[audit] public_registries` and `GOPRIVATE`, and names each limit
  (`pnpm-lock.yaml`, yarn berry, `pdm.lock`, `requirements.txt`, no
  lockfile, `go env -w`, the unwalked dependencies of a private package);
  docs/guide.md has an `[audit] public_registries` row with an example;
  docs/troubleshooting.md has a section for every package showing
  `private registry` that says to add the proxy host to
  `[audit] public_registries`

## Constraints and non-goals

- Public hosts: `registry.npmjs.org`, `registry.yarnpkg.com`, `pypi.org`
  and `files.pythonhosted.org`, plus `[audit] public_registries`. A host is
  read from the URL after any `user@` part, lower-cased and without a port;
  `[audit] public_registries` entries are lower-cased; an empty list or a
  missing `[audit]` table means only the built-in hosts; no wildcards.
- Each `(name, version)` is judged by its own entry: one name locked from a
  public and a private host is sent for the public version only.
- The walk does not go on below a private entry, as for a non-registry one
  (FIX-DEPS-INIT-AC02): its public dependencies are not checked unless the
  app reaches them another way. A private entry reached only through others
  is skipped without a row.
- Git, path, file and URL entries keep `"reason": "not a registry entry"`;
  only the host and `GOPRIVATE` rules use `"private registry"`. A private
  row has `"constraint": null` and no URL, host, token or version text, in
  the report and the SARIF.
- `GOPRIVATE` follows `go help private`: comma-separated `path.Match`
  patterns, each matched against the leading path elements of a module
  path. Only the environment variable is read; `go env -w`, `GONOPROXY`
  and `GONOSUMDB` are not.
- Not in scope, still sent: `pnpm-lock.yaml`, yarn berry, `pdm.lock`,
  `requirements.txt` and dependencies with no lockfile (they do not record
  the registry). No registry config file (`.npmrc`, `.yarnrc.yml`,
  `pip.conf`) is read: they can hold tokens.
- `[audit] public_registries` is optional; with no config file `audit` works
  as before. No new dependency.

## Glossary

- **Private registry**: a package registry or index whose host is not a
  public host.
- **Public host**: a built-in public registry host or one named in
  `[audit] public_registries`.
- **Proxy**: a company server that mirrors the public registries.
- **legacy source**: a Poetry package index other than PyPI.
- **GOPRIVATE**: a Go setting that lists module paths that are not public.

## Open questions

None.

## History
- 2026-12-21: Review fixes, no AC change: a Pipfile `index` that names no source with a URL counts as private unless it is `pypi` (fails closed); an npm `npm:` alias from a private host is kept out under its folder name, for direct dependencies only.
- 2026-12-21: Done (full lane); change note changes/2026-12-21-private-registry.md.
- 2026-12-23: MORE-LOCKFILES (draft) changes AC01 and AC02: `bun.lock`'s registry field and `pylock.toml`'s `index` and file URLs are read as recorded sources; the AC text here changes only through `specone amend` and the owner's approval once MORE-LOCKFILES is approved.
- 2026-12-23: PRIVATE-REGISTRY-AC01 and AC02 amended by MORE-LOCKFILES (built): `npm-shrinkwrap.json`, `bun.lock`'s registry item and `pylock.toml`'s `index` and file URLs are read as recorded sources.
- 2026-12-23: PRIVATE-REGISTRY-AC01 amended: amended by MORE-LOCKFILES (npm-shrinkwrap.json, bun.lock and pylock.toml are read)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-private-registry.md.
