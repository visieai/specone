---
id: GO-VERSION-OVERRIDE
title: Set the Go version the stdlib check uses
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py, plugin/skills/security/SKILL.md, plugin/skills/security/upgrades.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/upgrades.md, docs/cli-json.md, docs/schemas/audit-1.schema.json, docs/guide.md]
tests: [plugin/cli/tests/]
test: make -C ../.. test-spec SPEC=GO-VERSION-OVERRIDE
depends_on: [AUDIT-GO-STDLIB, CLI-AUDIT, GO-AUDIT, AUDIT-NO-FIX]
last_reviewed: 2026-12-24
---

# Set the Go version the stdlib check uses

## Purpose

`specone audit` checks the Go standard library at the version read from each app's go.mod (AUDIT-GO-STDLIB). That version is only a minimum. The Go that really builds the app (in CI or a Docker image) is often newer, so the check can list advisories that are already fixed there, or miss that the build uses an older Go. This spec adds one setting, `[audit] go_version`, that names the Go version to check instead. It follows OSV-Scanner's `GoVersionOverride` setting, which does the same for its stdlib check. This closes item S1 of the 2026-12-22 standards follow-ups.

## Users and scenarios

- A team builds its Go service in a Docker image with Go 1.23.4, while go.mod says `go 1.22`. They set `go_version = "1.23.4"`, and the audit checks the standard library at 1.23.4 and says so.
- A monorepo with three Go apps builds them all with one CI Go version. One setting covers every app.
- A developer writes `go_version = 1.23` without quotes. The audit stops with an error that shows the quoted form, and sends nothing.
- A stdlib advisory is found with the setting in place. The security skill says to build with a newer Go and then update the setting; it does not edit go.mod.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Go apps whose stdlib check can use the Go version that builds them, when it differs from go.mod | 0 | every Go app, by one setting |
| New config keys | 0 | 1 (`[audit] go_version`) |
| New commands or flags | 0 | 0 |
| OSV queries for the standard library when the setting is set | one per distinct go.mod version | 1 |
| Projects without the setting whose audit result changes | not applicable | 0 |

## Requirements

- Where `[audit] go_version` is set to a Go release version, when `specone audit` runs, the system shall send one stdlib query with that version for all Go apps instead of the go.mod versions.
- If `[audit] go_version` is set to anything but a quoted Go release version, the system shall stop with an error that shows a valid example, before any detection or OSV call.
- When the setting is used, the system shall say in `go_stdlib` and the text output that the version came from `[audit] go_version`.
- When the security skill shows a stdlib advisory whose version came from the setting, the system shall propose building with the fixed Go and updating the setting, never a go.mod change.

## Acceptance criteria

### GO-VERSION-OVERRIDE-AC01: The setting replaces the go.mod version for every Go app

- **Given** a project with one or more Go apps and `[audit] go_version` set in `.specone/config.toml` to a Go release version (`"1.23.4"` or `"1.23"`)
- **When** `specone audit` runs, with and without `--json`
- **Then** exactly one stdlib query is sent, `{"ecosystem": "Go", "name": "stdlib", "version": <v>}`, where `<v>` is the setting read by the AUDIT-GO-STDLIB-AC01 release-version rule (`"1.23"` sends `1.23.0`); the go.mod `go` and `toolchain` lines are not used for it.
- **And** each Go app has one `go_stdlib` item `{"app", "version": <v>, "directive": "config", "written": <the value as in the config>, "source": ".specone/config.toml", "line": null}`, sorted by app.
- **And** the text output has one line per item: "Go standard library <v> for <app> (from [audit] go_version, .specone/config.toml)".
- **And** a stdlib advisory lists every Go app in `apps[]`, each with its own go.mod as `source` and `line: null`, so its SARIF result points at that go.mod with no line.
- **And** a Go app whose go.mod has no usable `go` or `toolchain` line, or cannot be read, still gets its item and is in that query; it gets no stdlib `not_checkable` row (today's `manifest_invalid` warning for an unreadable go.mod stays).
- **And** a setting lower than an app's go.mod version is still used as written, with no warning.
- **And** module queries from go.mod `require` lines, `GOPRIVATE` handling and offline handling do not change (AUDIT-GO-STDLIB-AC03).
- **And** with the key absent, or no `[audit]` table, the result is the same as today, byte for byte.
- **And** in a project with no Go app, a valid setting sends no stdlib query and the output has `go_stdlib: []`.

### GO-VERSION-OVERRIDE-AC02: A bad value stops the audit before anything is sent

- **Given** `[audit] go_version` set to a value that is not a quoted Go release version: a TOML number (`1.23`), a list, a boolean, an empty string, `"go1.23.4"`, `"v1.23.4"`, `"1.23rc1"`, `"1"`, `"1.23.4.1"`, `" 1.23.4"` (any space), or a string over 64 characters
- **When** `specone audit` runs, with or without `--json`, in a project with or without a Go app
- **Then** it exits 1 with a `specone.error/1` whose message is `[audit] go_version must be a Go release version in quotes, such as "1.23.4" (digits only: <major>.<minor> or <major>.<minor>.<patch>)`.
- **And** the check runs where `[audit] public_registries` is checked, before stack detection and any OSV call, so no query is sent and no report is written.

### GO-VERSION-OVERRIDE-AC03: The security skill fixes a stdlib advisory from the setting without touching go.mod

- **Given** `plugin/skills/security/SKILL.md`, its `upgrades.md` "Go standard library" section, their portable copies under `specone-security`, and an audit result whose `go_stdlib` items have `directive: "config"` and a `stdlib` advisory
- **When** the skill shows and fixes that advisory
- **Then** step 4 shows each such item as "Go standard library <version> for <app>, from [audit] go_version".
- **And** with an `upgrade_to`, the fix line is "build with Go <upgrade_to> or later, then set [audit] go_version to <upgrade_to>"; the row is not in the upgrade plan and no command is run (no `go get toolchain@...`, no go.mod edit, no config edit by the skill).
- **And** the advisory stays an open item whose fix command is `/specone:fix build with Go <upgrade_to> or later, then set [audit] go_version to <upgrade_to> (<advisory ID>)`, not the `upgrade <package>` text; with `upgrade_to: null` the AUDIT-NO-FIX flow for a stdlib row is unchanged.
- **And** a stdlib advisory whose `go_stdlib` items have directive `toolchain` or `go` keeps the AUDIT-GO-STDLIB-AC04 handling.
- **And** each portable copy equals its rendered plugin file, and a test checks the AC03 text in both, with line endings normalized.

## Constraints and non-goals

- Common practice: OSV-Scanner's `GoVersionOverride` (in `osv-scanner.toml`) sets one Go version for its stdlib check across the scan; this spec copies that: one key, one version, every Go app (https://google.github.io/osv-scanner/configuration/). govulncheck uses the installed Go and Trivy reads go.mod; neither has a setting for this.
- Verified in code (2026-12-23): the stdlib version comes only from go.mod (`go_stdlib`, `plugin/cli/src/specone/audit.py:1089-1157`); `[audit]` keys are checked before detection (`audit.py:2450-2451`, `public_hosts` raising `SpeconeError` at `:198`, exit 1); a release version is read by `_go_release` (`audit.py:1080-1086`, 64-character cap `GO_VERSION_MAX`, `stack/go.py:36`).
- One project-wide value only; a per-app version is a non-goal (OSV-Scanner has none either). A monorepo whose apps build with different Go versions leaves the key unset.
- The value is the user's statement of the Go that builds the app; specone does not check it against Dockerfiles, CI files or an installed Go, and runs no Go command (as AUDIT-GO-STDLIB).
- The key is written by hand; `specone init` does not write or ask about it, and no command sets it.
- Schema (D0011, additive, `specone.audit/1` stays): `go_stdlib[].directive` gains `config`, and `go_stdlib[].line` may be `null` (only for `config`). `docs/cli-json.md` and `docs/guide.md` (the config table) describe the key and the new value.
- Amends AUDIT-GO-STDLIB (once this spec is built, through `specone amend` and the owner's approval): AC01 (the version source and the `go_stdlib` item when the setting is set), AC02 (no stdlib `not_checkable` row when the setting is set) and AC04 (no `go get toolchain` for a stdlib row from the setting).
- Non-goals: reading the Go version from a binary, image or `go version`; a CLI flag for the version; a per-ecosystem override for npm or Python.
- No new dependency, no network call beyond today's OSV queries.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **stdlib query**: the OSV query for the package `stdlib` in the `Go` ecosystem, which checks the Go standard library (AUDIT-GO-STDLIB).
- **Go release version**: digits only, `<major>.<minor>` or `<major>.<minor>.<patch>` (`1.23`, `1.23.4`); not `1.23rc1` or `go1.23.4`.
- **`go_stdlib`**: the audit result list that says, per Go app, which Go version was checked and where it came from.
- **OSV-Scanner `GoVersionOverride`**: OSV-Scanner's config setting that names the Go version for its standard-library check.
- **Go app**: an app whose folder has a `go.mod` (GO-STACK-AC01).
- **SARIF**: the standard JSON format for static-analysis results that the audit report is written in.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Decided (recommended, owner to confirm): one project-wide `[audit] go_version`, no per-app value, as OSV-Scanner (Constraints).
- [x] Decided (recommended, owner to confirm): a bad value is an error (exit 1) before any query, like `[audit] public_registries`, not a warning (AC02).
- [x] Decided (recommended, owner to confirm): a setting lower than go.mod is used as written, with no warning (AC01).
- [x] Decided (recommended, owner to confirm): with the setting, the skill runs no fix command and never edits go.mod or the config; it says to build with the fixed Go and update the setting (AC03).
- [x] Decided (recommended, owner to confirm): `go_stdlib[].line` may be `null` for a `config` item (additive schema change, D0011).

## History

- 2026-12-23: Created (v0.32, owner moved proposal S1 into v0.32 on 2026-12-23).
- 2026-12-23: Spec review applied: AC01 covers the text output run; AC03 names the open-item fix command so it never points to a go.mod upgrade.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-go-version-override.md.
