---
id: AUDIT-PRIVATE
title: Never send possibly private packages to OSV
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [PRIVATE-REGISTRY, CLI-AUDIT, GO-AUDIT, AUDIT-TRANSITIVE, FIX-DEPS-INIT]
last_reviewed: 2026-12-22
---

# Never send possibly private packages to OSV

## Purpose

`specone audit` sends package names and versions to OSV, a public service. Today it keeps a company's own packages out only when the lockfile records the registry host. A `pnpm-lock.yaml`, a yarn berry lock, a `pdm.lock` and `requirements.txt` pins do not record it, so internal package names can leave the machine. A `GOPRIVATE` set with `go env -w` (the usual way) is not seen either. This spec closes those gaps. specone reads the registry and index settings that live in non-secret project files. It asks `go env` for `GOPRIVATE`. It adds an `[audit] private_packages` list for everything else. When a project file names a private index but the lockfile does not say where each package came from, those packages are not sent (fail closed).

## Users and scenarios

- A pnpm monorepo whose `pnpm-workspace.yaml` maps `@acme` to the company registry runs `specone audit`: no `@acme/*` package is sent.
- A PDM project with a `[[tool.pdm.source]]` on the company index runs `specone audit`: packages whose `pdm.lock` entry does not show a public host are not sent, and one warning says why.
- A Go developer who ran `go env -w GOPRIVATE=github.com/acme/*` runs `specone audit`: `github.com/acme/billing` is not sent.
- A yarn berry team adds `private_packages = ["@acme/*"]` to `.specone/config.toml`: those packages are not sent.

## Requirements

- When a package name matches an `[audit] private_packages` entry, the system shall leave every version of it out of every OSV query.
- When an app's non-secret project config names a registry or index host that is not public, the system shall leave out of every OSV query each package of that app whose lockfile entry records no public source.
- When `GOPRIVATE` is unset or empty in the environment and the project has a Go app, the system shall read it with `go env GOPRIVATE`.
- When `go` is on `PATH` but `go env GOPRIVATE` fails, the system shall send no Go module of the run and add a `goprivate_unread` warning.
- When `go` is not on `PATH`, the system shall use only the environment's `GOPRIVATE` and add a `goprivate_unread` warning.
- When `[audit] private_packages` is not a valid list, the system shall exit 1 before any OSV call.

## Acceptance criteria

### AUDIT-PRIVATE-AC01: `[audit] private_packages` keeps named packages out

- **Given** `.specone/config.toml` with `[audit] private_packages = ["@acme/*", "Acme_Core", "github.com/acme/*", "left-pad"]`
- **When** the developer runs `specone audit --json` on apps whose dependencies include `@acme/ui`, `acme-core`, `github.com/acme/billing/v2`, `left-pad` and `left-pad-x`
- **Then** `@acme/ui`, `acme-core`, `github.com/acme/billing/v2` and `left-pad` are in no OSV query, and `left-pad-x` is checked.
- **And** an entry ending in `*` matches every name that starts with the text before the `*`; any other entry matches one exact name.
- **And** npm and Go names match as written; Python names match after PEP 503 normalization of both sides, so `Acme_Core` matches `acme-core`.
- **And** an entry applies to every ecosystem and every version, direct, transitive and Go `// indirect` alike.
- **And** a matching direct dependency is listed in `not_checkable` by name only, with `"reason": "private registry"` and `"constraint": null`. A matching tree package is skipped without a row, and the walk does not go on below it.
- **And** a match wins over every other `not_checkable` reason: an unlocked or non-registry dependency that matches is listed with `"reason": "private registry"` and `"constraint": null`, not with `no resolved version` or `not a registry entry`.
- **And** a missing `[audit]` table, a missing key or `[]` changes nothing.
- **And** a value that is not a list of strings, or holds an empty string, whitespace, a `,`, a `*` that is not the last character, or `*` alone, makes `audit` exit 1 before any OSV call. The `specone.error/1` message names `[audit] private_packages`.
- **And** a bad `[audit] public_registries` and a bad `[audit] private_packages` are both checked before detection, as today (`audit.py:1682`).

### AUDIT-PRIVATE-AC02: Project registry and index settings fail closed

- **Given** an app whose non-secret project config names a registry or index:
  - `pnpm-workspace.yaml`: top-level `registry`, or `registries` (`default` and `@scope` keys);
  - a requirements file the stack reads: `--index-url` / `-i`, `--extra-index-url` or `--find-links` / `-f`, in the space or `=` form;
  - `pyproject.toml`: `[[tool.uv.index]]` `url`, `[tool.uv]` `index-url` / `extra-index-url`, or `[[tool.pdm.source]]` `url`.
- **When** the developer runs `specone audit --json`
- **Then** a setting is private when its URL host is not a public host (the built-in hosts plus `[audit] public_registries`), when it has no `http`/`https` host (a path, or `${VAR}` in the host), or, for `--find-links`, when it is a local path.
- **And** a private setting withholds every package of that app and ecosystem whose resolved version has no recorded source: a `pnpm-lock.yaml` entry with no host, a `pdm.lock` entry with no `files[].url`, or an exact pin from `package.json`, `pyproject.toml`, `Pipfile` or a requirements file. For npm, a private `registry` or `registries.default` covers every package; a private `registries."@acme"` covers only `@acme/` packages.
- **And** a `pdm.lock` entry whose `files[].url` hosts are all public is sent; one with any non-public host is withheld, as PRIVATE-REGISTRY-AC02 does for `uv.lock`.
- **And** a `pnpm-lock.yaml` entry with `resolution.tarball` is judged by that URL's host, as `resolved` is: a public host is sent, any other host is withheld, with or without a `pnpm-workspace.yaml` setting.
- **And** entries that record their source (`package-lock.json` `resolved`, yarn v1, pnpm `resolution.tarball`, `uv.lock`, `poetry.lock`, `Pipfile.lock`) are judged only by that source, as today.
- **And** a withheld direct dependency is listed by name only, with `"reason": "private registry"`. A withheld tree package is skipped without a row, and the walk does not go on below it.
- **And** each app and ecosystem with at least one withheld package adds one `registry_unrecorded` warning. Its `app` is the app, and its `files` are the config files that named the private setting. Its message is `<files>: a private registry or index is set and <lockfile or "the pins"> does not record each package's source; <n> packages not sent`.
- **And** neither the warning nor any output shows a URL, host, user info or token from these files.
- **And** an app reads its own folder's `pyproject.toml` and requirements files. It also reads the `pyproject.toml` and the `pnpm-workspace.yaml` in the folder of the lockfile it uses, which in a workspace is a parent folder. An app with no lockfile reads its own folder, and the project root for `pnpm-workspace.yaml`.
- **And** an `(ecosystem, name, version)` withheld for any reason in one app (a recorded private host, a `private_packages` match, `GOPRIVATE`, or a private setting) is sent for no app, unless another app's lockfile records that version from a public host. Example: app A's `uv.lock` records `x 1.0` from a private host, and app B pins `x==1.0` in a requirements file with no index setting: `x 1.0` is in no OSV query.
- **And** a config file that exists but cannot be read, decoded or parsed counts as naming a private setting (fail closed). Examples: TOML that does not parse, or a `registry`/`registries` value that is not a plain scalar or block map. Its warning message ends `; <file> could not be read`.
- **And** only the top-level `registry` and `registries` keys of `pnpm-workspace.yaml` are parsed; other keys (`packages:` flow lists, `catalog:`, anchors) are skipped and never make the file unreadable. An unreadable `pnpm-workspace.yaml` withholds that app's npm packages only; an unreadable `pyproject.toml` or requirements file withholds that app's Python packages only.
- **And** CRLF line ends, `\` continuation lines and comments in requirements files are read as the stack reads them (`stack/python.py:152-175`).
- **And** with no such setting, or only public hosts, nothing changes.

### AUDIT-PRIVATE-AC03: `GOPRIVATE` from `go env`

- **Given** a project with at least one Go app, and `GOPRIVATE` unset or empty in the environment
- **When** the developer runs `specone audit --json` after `go env -w GOPRIVATE=github.com/acme/*`
- **Then** `audit` runs `go env GOPRIVATE` once per run and matches its value as PRIVATE-REGISTRY-AC04 does, so `github.com/acme/billing` is in no OSV query and is listed with `"reason": "private registry"`.
- **And** the `go` program comes from `find_program` (`go.exe` on Windows), with list arguments and no shell.
- **And** it runs in the system temp folder, so no `go.mod` toolchain line applies. Its environment is the process environment plus `GOTOOLCHAIN=local` and `GOFLAGS=` (`GOENV` kept, so the `go env -w` file is read).
- **And** stdin is closed, stderr is discarded, stdout is capped at 64 KiB, and the run has a 10-second limit. The output is decoded as UTF-8 and trimmed of trailing `\r\n` or `\n`.
- **And** a non-empty `GOPRIVATE` in the environment wins and `go` is not run, as Go itself does. With no Go app, `go` is not run.
- **And** an empty answer changes nothing. A malformed pattern from `go env` exits 1 before any OSV call, with a `specone.error/1` message naming `GOPRIVATE` and `go env`.
- **And** when `go` is found but the run fails (non-zero exit, time limit, output too large or not UTF-8), no Go module of the run is sent. Each Go app's direct and `// indirect` modules are listed with `"reason": "private registry"`. One `goprivate_unread` warning (`files`: each Go app's `go.mod`) says `GOPRIVATE could not be read from go env; no Go module was sent; set GOPRIVATE in the environment`.
- **And** when `go` is not on `PATH`, only the environment is used. One `goprivate_unread` warning says `go not found; GOPRIVATE set with go env -w was not read`.
- **And** `goprivate_unread` has `"app": null`, since there is one warning per run.
- **And** npm and Python checks go on in both failure cases.

### AUDIT-PRIVATE-AC04: The docs say what is read and what is still sent

- **Given** the docs
- **When** a developer reads them
- **Then** `docs/cli-json.md` (the `not_checkable` paragraph near `docs/cli-json.md:440-444` and the `warnings` paragraph near `:496-505`) names `[audit] private_packages`, the config settings of AC02 and their fail-closed rule, `go env GOPRIVATE`, and the `registry_unrecorded` and `goprivate_unread` warnings.
- **And** `docs/security.md` "Limits" (`docs/security.md:39-46`) no longer says `pnpm-lock.yaml`, `pdm.lock`, `requirements.txt` and `go env -w` are always sent or unread. It names what is still sent: a yarn berry lock or a `pnpm-lock.yaml` with no `pnpm-workspace.yaml` registry, an npm entry with no `resolved`, and a pin with no index setting, each unless `[audit] private_packages` names it. It also names the files never read.
- **And** `docs/guide.md` has an `[audit] private_packages` row with an example next to the `public_registries` row (`docs/guide.md:256`).
- **And** `docs/troubleshooting.md` says, for `private registry` and `registry_unrecorded`, to add a trusted public index host (example: `download.pytorch.org`) or a company proxy to `[audit] public_registries`, and to use `private_packages` for packages that are truly private.
- **And** `docs/install.md` "Network use" (`docs/install.md:323-324`) names `[audit] private_packages` and says that `GOPRIVATE` is also read from `go env`.
- **And** `docs/schemas/audit-1.schema.json` stays valid, because it lists no reason or warning code.

## Constraints and non-goals

- Code facts this spec relies on:
  - `private_entries` reads hosts only from npm and yarn v1 `resolved`, uv `source.registry`, a Poetry `legacy` `url` and Pipfile `index`. Other lockfiles give no keys, and an entry with no URL is public (`plugin/cli/src/specone/stack/locks.py:371-444`, the berry case at `:427`, npm no-`resolved` at `:405`).
  - The public hosts are `PUBLIC_HOSTS` (`stack/locks.py:332-334`), extended by `public_hosts` (`audit.py:166-182`).
  - `GOPRIVATE` is read only from `os.environ` (`audit.py:249-269`, called at `audit.py:1683`).
  - Withheld rows are built in `collect` (`audit.py:616-700`); private keys are per app (`audit.py:305-324`).
  - Requirements option lines are skipped by the stack reader (`stack/python.py:189-190`), and pins become resolved versions (`stack/python.py:403-405`).
  - pnpm reads `registry` and `registries` from `pnpm-workspace.yaml` (pnpm.io/settings).
- Fail-safe rule: a package is withheld whenever something specone may read says it may be private. That covers a recorded private host, a `private_packages` match, `GOPRIVATE`, a private project setting with no recorded source, an unreadable setting file, and a failed `go env`. `go` not on `PATH` still sends the Go modules (judged by the environment's `GOPRIVATE` only): with no Go toolchain, `go env -w` cannot have been run in this environment, and withholding would turn off the Go audit on every CI runner without Go. With no such sign, an unrecorded package is still sent, for two reasons. Its registry could only be told from `.npmrc`, `.yarnrc.yml`, `pip.conf` or the environment, which specone never reads. And withholding every unrecorded package would turn the audit off for every pnpm, yarn berry, PDM and requirements project. `[audit] private_packages` closes that gap, and the docs say so (AC04).
- Secret files are never opened: `.npmrc`, `.yarnrc.yml`, `pip.conf`, `uv.toml` user files, `.netrc`, `.env*` and the `go env` file itself. They can hold tokens; the `go env` value comes only from `go env GOPRIVATE`, which prints that one value. Of the files read, only hosts are kept in memory, and no URL, user info or `${VAR}` text is shown or stored.
- Not read, with reasons:
  - pip and uv environment variables (`PIP_INDEX_URL`, `UV_INDEX`, ...): they describe the auditing machine, not the project.
  - A project `uv.toml`: rare; `private_packages` covers it.
  - `-r` / `-c` included requirements files: the stack does not read them today (`stack/python.py:189-190`).
  - `.pnpmfile.cjs`: code, not config.
  - `@scope:registry` in `pnpm-workspace.yaml`: pnpm documents only `registry` and `registries` there.
  - `GONOPROXY` and `GONOSUMDB`: they default to `GOPRIVATE`; the task scope is `GOPRIVATE` only, and `private_packages` covers the rest.
- `go_graph` keeps its empty `GOPRIVATE` and `GOENV=off` (`audit.py:99-110`, AUDIT-TRANSITIVE-AC06). The new `go env` run is separate and never fetches anything: `GOTOOLCHAIN=local`, no module folder.
- Failure part-way: every setting, `private_packages` and `go env` is read before the first OSV call. A bad `private_packages` or a malformed `GOPRIVATE` pattern exits 1 with nothing sent. An unreadable setting or a failed `go env` withholds and warns, and does not stop the run. An OSV failure keeps today's exit 1 with no partial report.
- Offline: config reading and `go env` (with `GOTOOLCHAIN=local`) need no network; the OSV error path is unchanged.
- Windows: `go.exe` via `find_program` (`secrets.py:250`), CRLF output trimmed, CRLF config files read as on POSIX.
- Re-runs: no cache or state. Each run reads the files and runs `go env` again, so the same inputs give the same queries, rows and warnings.
- Monorepo and several apps: settings are per app (AC02). `private_packages` and `GOPRIVATE` are project-wide. A version withheld for any reason in one app is not sent for another, unless that app records it from a public host (AC02).
- Go-style globs inside a name (`*.corp.example.com/*`) cannot be written in `private_packages`, which allows `*` only as the last character. Those Go cases rely on `GOPRIVATE` (environment or `go env`), which uses Go's own pattern rules; this keeps one simple prefix rule for all ecosystems.
- Empty input: an empty requirements file, `pnpm-workspace.yaml` with no registry keys, `private_packages = []` and an empty `GOPRIVATE` change nothing.
- The reason stays `private registry` for every withheld package, so the skill, the SARIF and the docs keep one word. The new warnings use the existing `warnings` shape `{code, app, files, message}`.
- Warning order: detection warnings, `lock_tree_unreadable`, `registry_unrecorded` (by app, then ecosystem), `goprivate_unread`, `go_graph_unavailable`, so output is stable across runs.
- Amends approved ACs, each to get a History line through `specone amend` and the owner's approval:
  - PRIVATE-REGISTRY-AC01 and AC02 ("an entry with no `resolved` / no source ... is checked as before" now holds only without a `private_packages` match or a private project setting);
  - PRIVATE-REGISTRY-AC04 ("with `GOPRIVATE` unset or empty nothing changes" now reads `go env`);
  - PRIVATE-REGISTRY-AC05 (the `docs/security.md` limits list changes);
  - the PRIVATE-REGISTRY constraint "Each `(name, version)` is judged by its own entry" (a version withheld in one app is now withheld for every app without a public record of it, AC02).
- The PRIVATE-REGISTRY constraints "Only the environment variable is read" and "Not in scope, still sent: `pnpm-lock.yaml` ... `pdm.lock`, `requirements.txt`" are replaced by this spec.
- No SKILL-SECURE-* or other AUDIT-* AC changes; the skill already shows `not_checkable` and `warnings` as they come.
- CLI and docs only. No new dependency: TOML via `tomllib`, `pnpm-workspace.yaml` via a small line parser like `read_pnpm_lock`.
- Non-goal: telling which registry a yarn berry or npm no-`resolved` package came from without `private_packages`.

## Glossary

- **OSV**: the public vulnerability database at api.osv.dev that `specone audit` queries.
- **Private setting**: a registry or index URL in project config whose host is not a public host, or that has no readable host.
- **Recorded source**: the registry host a lockfile entry itself stores (`resolved`, `source.registry`, `files[].url`, ...).
- **Withheld**: left out of every OSV query; a direct one is listed in `not_checkable` with `private registry`.
- **Fail closed**: when specone cannot tell, it withholds instead of sending.
- **Pin**: an exact `==` / exact-version requirement with no lockfile entry; the stack uses it as the resolved version.
- **Lockfile**: the file a package manager writes with the exact installed versions (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `uv.lock`, `pdm.lock`, ...).
- **Yarn berry**: yarn 2 and later, whose `yarn.lock` records no registry host.
- **PEP 503 normalization**: lower-case, with runs of `-`, `_` and `.` turned into one `-`.
- **Public host**: a built-in public registry host (`PUBLIC_HOSTS`) or one listed in `[audit] public_registries`.
- **Tree package / walk**: a package reached only through a lockfile's dependency lists, not named by the app; the walk follows those lists.
- **GOPRIVATE**: Go's list of module path patterns that are not public.
- **`not_checkable`**: the `audit` output list of dependencies that were not sent to OSV, each with a reason.
- **`go env -w`**: the Go command that saves a setting in the user's Go env file instead of the shell environment.

## Open questions

- [x] When the source is unknown, send or withhold?: withhold only when a readable project sign says private, or a sign could not be read; otherwise send, with `private_packages` as the fix (Constraints, fail-safe rule).
- [x] `go` found but `go env` fails: exit 1 or withhold?: withhold every Go module and warn, so npm and Python are still checked (AC03).
- [x] Cross-app rule: which withholding does it cover?: any reason, listed as an amendment to PRIVATE-REGISTRY (AC02, Constraints).
- [x] pnpm `resolution.tarball`: judged like npm `resolved`?: yes; it records a real source and needs no config (AC02).
- [x] Go-style globs in `private_packages`?: no; those Go cases rely on `GOPRIVATE` (Constraints).

## History

- 2026-12-22: Created (v0.32 security gaps 1 and 4b).
