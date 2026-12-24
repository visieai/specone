---
id: AUDIT-GO-STDLIB
title: Check the Go standard library version for advisories
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-AUDIT, GO-AUDIT, GO-STACK, SKILL-SECURE, AUDIT-TRANSITIVE, PRIVATE-REGISTRY]
last_reviewed: 2026-12-24
---

# Check the Go standard library version for advisories

## Purpose

`specone audit` checks the Go modules a `go.mod` requires, but never the Go standard library itself. Many Go advisories are in the standard library (`net/http`, `crypto/tls`, ...), so a Go project with a vulnerable Go version gets a clean result. This spec adds one OSV query for the package `stdlib` per Go app, with the Go version from the app's `toolchain` line, or else its `go` line, and says which version and which line were used. This closes a gap found in the v0.32 security review.

## Users and scenarios

- A developer runs `/specone:security` on a Go service whose `go.mod` says `toolchain go1.22.3`; the Go standard-library advisories fixed after 1.22.3 are listed, with the fix "use Go 1.22.5 or later".
- A monorepo has three Go apps on different Go versions; each version is checked once and each advisory names the apps that use it.
- An old `go.mod` with no `go` line still audits its modules and says the Go version could not be checked.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Go apps whose toolchain or `go` version has a Go standard library advisory, with that advisory listed by `specone audit` | 0 | all |
| Go apps with no readable Go version given a stdlib `not_checkable` row instead of a silent pass | 0 | all |

## Requirements

- When `specone audit` runs on a Go app, the system shall send one OSV query with the ecosystem `Go`, the package `stdlib` and the app's Go version.
- When the `toolchain` line is a release version and the `go` line is missing, unusable or not higher, the system shall use the `toolchain` version; otherwise the `go` version.
- When neither line gives a usable Go version, the system shall list the app's standard library as not checkable with the reason, and audit the rest as today.
- When the audit result is shown, the system shall say, per Go app, which Go version was checked and from which line.
- When the security skill fixes a standard-library advisory, the system shall propose raising the app's `toolchain` line, never `go get stdlib`.

## Acceptance criteria

### AUDIT-GO-STDLIB-AC01: One stdlib query per Go app, and it says which version

- **Given** a project with Go apps, each with a readable `go.mod`
- **When** `specone audit --json` runs
- **Then** each Go app adds one query `{"ecosystem": "Go", "name": "stdlib", "version": <v>}`, sent through the same `lookup` call as the module queries (no extra request beyond today's batching).
- **And** `<v>` comes from `toolchain go<X>` when `<X>` is a release version and not lower than the `go` line; otherwise from `go <Y>`; when `[audit] go_version` is set, that value replaces the go.mod version for every Go app, with one query and `go_stdlib` items of directive `config` and `line: null` (GO-VERSION-OVERRIDE-AC01).
- **And** a release version is `<major>.<minor>` or `<major>.<minor>.<patch>` in digits only; `<major>.<minor>` is sent as `<major>.<minor>.0` (`go 1.22` sends `1.22.0`, `toolchain go1.22.3` sends `1.22.3`, `go 1.16` sends `1.16.0`).
- **And** versions compare by number (`1.22.10` is higher than `1.22.9`; `1.22` equals `1.22.0`).
- **And** the result has a new list `go_stdlib`, one item per Go app sorted by app: `{"app", "version" (as sent), "directive" ("toolchain" or "go"), "written" (the value as in go.mod), "source" (root-relative go.mod), "line"}`; an app whose version could not be read has no item there (AC02).
- **And** the text output has one line per item: "Go standard library <version> for <app> (from the <directive> line, <source>:<line>)".
- **And** an advisory on `stdlib` has `package` `stdlib`, the sent `version`, `transitive: false`, `via: []`, and `apps[]` with each app's go.mod and the line used, so the SARIF location is that line.
- **And** two apps on the same version give one query and one advisory whose `apps[]` lists both; apps on different versions give one query each.
- **And** `checked` and the "sent <n> package name(s) and version(s)" line count each distinct stdlib query once; `packages[]`, `upgrade_to`, `upgrade_major`, `next` and the `--issue` text treat it like any Go row.
- **And** a Go app whose go.mod has no `require` line still sends its stdlib query.
- **And** a project with no Go app sends no stdlib query and its output has `go_stdlib: []` and no stdlib text line.

### AUDIT-GO-STDLIB-AC02: Missing, odd or unreadable Go versions

- **Given** a Go app whose `go.mod` has no usable version line, or an odd one
- **When** `specone audit --json` runs
- **Then** with no `toolchain` line, or one that is not `go` followed by a release version (`toolchain go1.21rc2`, `toolchain default`, `toolchain go1.22.3-custom`, `toolchain 1.22.3`), the `go` line is used.
- **And** a `toolchain` version lower than the `go` line is not used; the `go` line is used, because the go command never builds with a toolchain older than the `go` line.
- **And** a usable `toolchain` line is used when the `go` line is missing or not a release version (`go 1.21rc2` with `toolchain go1.22.3` sends `1.22.3` with directive `toolchain`).
- **And** with no usable `toolchain` line and no `go` line, a `go` value GO-STACK rejects (several values or over 64 characters, CLI-HARDENING-AC11), or a `go` value that is not a release version (`1.21rc2`, `go1.22`, `1`), no stdlib query is sent for that app.
- **And** that app gets one `not_checkable` row `{"app", "name": "stdlib", "ecosystem": "go", "constraint": null, "source": <go.mod>, "line": null, "reason": "no released Go version in the go or toolchain line"}`, and its modules are still checked as today; with `[audit] go_version` set, no app gets that row (GO-VERSION-OVERRIDE-AC01).
- **And** a go.mod that cannot be read (too large, not UTF-8, no read permission or another OS error) gives that row too, next to today's `manifest_invalid` warning; the audit still exits 0.
- **And** only the first `go` and `toolchain` lines count, and lines inside a `require`, `replace` or `exclude` block never do (`directives()`, as today).
- **And** a `go.work` file in the project is not read; each app's version still comes from its own go.mod.
- **And** a go.mod with CRLF line ends gives the same query and line numbers as with LF.

### AUDIT-GO-STDLIB-AC03: Offline, private settings and re-runs

- **Given** a Go app with a usable Go version
- **When** `specone audit` runs offline, with `GOPRIVATE` set, without Go installed, or twice on the same files
- **Then** offline, it exits 1 with today's OSV error and writes nothing (no SARIF report, no partial result), as for module queries.
- **And** no `GOPRIVATE` pattern ever moves the stdlib query to `not_checkable` (also `GOPRIVATE=*`), because `stdlib` is not a module path and the query sends only the public name `stdlib` and a Go version.
- **And** no Go command is run to find the version; the version is read from go.mod as text.
- **And** a second run on the same files sends the same queries and gives the same `go_stdlib` list.
- **And** when `go mod graph` fails for the app (`go_graph_unavailable`), the stdlib query is still sent.

### AUDIT-GO-STDLIB-AC04: The security skill shows and fixes a stdlib advisory

- **Given** `plugin/skills/security/SKILL.md` steps 4 to 6 and its portable copy `specone-security`, and an audit result with a `stdlib` advisory
- **When** the skill shows and fixes it
- **Then** step 4 says "For Go, every go.mod `require` is checked, and the Go standard library at the version in `go_stdlib`", and shows each `go_stdlib` item ("Go standard library <version> for <app>, from the <directive> line") and each stdlib `not_checkable` row with its reason, also when there is no advisory.
- **And** the item names the package "Go standard library (stdlib)" and its fix is "use Go <upgrade_to> or later".
- **And** after a yes, the only command is `go get toolchain@go<upgrade_to>` run in the app's folder (from `apps[].source`), once per app in `apps[]`; never `go get stdlib@...` and never `go mod tidy` for this row; a stdlib row whose `go_stdlib` items have directive `config` gets no command and follows GO-VERSION-OVERRIDE-AC03.
- **And** the skill then says that CI, Docker images and deploys must also build with Go <upgrade_to> or later, because go.mod alone does not change the Go they use.
- **And** a stdlib row is one row of the SECURITY-CLARITY-AC04 upgrade plan per app, with package "Go standard library (stdlib)" and the command `go get toolchain@go<upgrade_to>`; the 14-day release-age note does not apply to it.
- **And** when `upgrade_to` is lower than 1.21.0, the skill offers no `go get toolchain` command; the fix line is "use Go <upgrade_to> or later" and the advisory stays an open item with that text, because Go before 1.21 ignores the `toolchain` line.
- **And** with `upgrade_to: null` the skill says "no fixed Go version published", offers no upgrade, and follows AUDIT-NO-FIX-AC01 with the choices `mitigate` and `waive` only; its open item is the AUDIT-NO-FIX-AC03 stdlib text ("has no fixed version: mitigate").
- **And** a failed `go get toolchain@...` (for example offline) shows its error and leaves the advisory an open item with its fix command, as for other failed installs.
- **And** the portable copy equals the rendered plugin skill, and a test checks the AC04 text in both copies, with line endings normalized.

## Constraints and non-goals

- Verified in code (2026-12-22): queries come only from dependencies and lockfile trees (`plugin/cli/src/specone/audit.py:616-697`, `_dep_query` at `:526-530`); there is no `stdlib` in `audit.py` or `stack/go.py`; the `go` and `toolchain` lines are read only for the stack (`plugin/cli/src/specone/stack/go.py:68-87`, `:244-255`); `toolchain` is kept as written (`stack/go.py:208-226`, `stack/model.py:205,219`).
- `transitive_marks` builds marks only from dependencies and trees (`audit.py:572-612`) and `run` reads `marks[query]` for every query (`audit.py:1697`), so the stdlib query must get a `transitive: false`, `via: []` mark or the run fails with a KeyError.
- `go.mod` is split with `str.splitlines()` (`stack/go.py:53`), so CRLF is read like LF; a file over 5 MiB, not UTF-8 or failing with an OS error is not read (`stack/files.py:15,50-57`). A UTF-8 BOM is read as today (stack detection, not this spec).
- `GOPRIVATE` is matched against module paths only (`audit.py:249-279`, used at `:642`); this spec keeps `stdlib` out of that check (AC03). It sends only `stdlib` and a Go version, which name no private code. AUDIT-PRIVATE (v0.32) also changes how `GOPRIVATE` is read; it must not filter `stdlib` either.
- Offline handling is today's: `lookup` sends all queries or raises `OsvError`, and `run` turns it into exit 1 before any report is written (`audit.py:1690-1693`, report written only after it at `:1713`). Nothing is partly written.
- The `toolchain` and `go` lines are minimums: the Go that really builds the app (local, CI, Docker image) can be newer, so a stdlib advisory can be already fixed there. The `go_stdlib` line says which version was checked so the user can tell. Reading Dockerfiles, CI files or `go version` is not covered (no reliable source; running Go is avoided as in GO-AUDIT).
- `go.work` is not read (AC02): it is usually not committed (the Go docs advise against it), and the workspace `go` line is never lower than its modules' lines, so each module's own line is the safe minimum.
- Pre-release and custom toolchains (`go1.21rc2`, `go1.22.3-custom`) are not sent: OSV's Go versions are plain SemVer and the mapping of these names is not certain; the `go` line is used, or the row is not checkable.
- Settled in this spec: `<major>.<minor>` is sent as `.0`; a `toolchain` lower than `go` is ignored; one query per distinct version, each app listed in `apps[]`.
- `upgrade_major` uses today's rule (`audit.py:855-868`): `1.22.3` to `1.23.0` is not major, so a stdlib upgrade never gets the major-upgrade question.
- A real module named `stdlib` is not expected: Go module paths need a dot in the first element; if one appears, its advisories share the row (named, not handled).
- Schema and docs: `go_stdlib` is a new top-level field of `specone.audit/1` (`docs/schemas/audit-1.schema.json` has `additionalProperties: false` at `:399`, so the schema and `docs/cli-json.md` change); the `not_checkable` row shape does not change.
- Amends GO-AUDIT (active): its Constraint "The modules checked are the go.mod `require` lines" gains the stdlib query; and SKILL-SECURE-AC05 for the Go install command of a stdlib row (`go get toolchain@go<v>`, not `go get <module>@<v>` and `go mod tidy`, `plugin/skills/security/SKILL.md:221-223`). Each gets a History line through `specone amend` and the owner's approval. Clarifies SECURITY-CLARITY (v0.32 draft): AC03's fix line "Upgrade <package> to <upgrade_to>" reads "use Go <upgrade_to> or later" for a stdlib row, and AC04's "install commands per manager do not change" gains `go get toolchain@go<v>` for a stdlib row (AUDIT-GO-STDLIB-AC04).
- The no-fix flow for a stdlib row is owned by AUDIT-NO-FIX (AC01 choices `mitigate` and `waive`, AC03 open-item text "has no fixed version: mitigate"); this spec only gives the message "no fixed Go version published". AUDIT-NO-FIX already depends on this spec, so it is not added to `depends_on` here (no cycle).
- Go before 1.21 ignores the `toolchain` line, so an `upgrade_to` below 1.21.0 gets no command and stays an open item (AC04); raising the `go` line for very old apps is left to the user.
- `packages[].upgrade_to` for stdlib uses today's rule (highest of each advisory's `upgrade_to`, `audit.py:1408-1430`); with per-branch fixes (A fixed in 1.21.12 and 1.22.5, B only in 1.22.2) it can leave an advisory open, which the step 8 re-run lists again. A range-checked upgrade for all ecosystems is a later spec.
- An old Go version can match many stdlib advisories (100 or more for 1.16); each is fetched (`GET /vulns/<id>`, `audit.py:1095-1098`) and listed as today, with no cap. The one stdlib row in `packages[]` gets one upgrade question.
- Non-goals: checking the Go version of a binary or container; govulncheck-style reachability (which stdlib function is called); auto-raising the `go` line.
- No new dependency.

## Glossary

- **stdlib**: the name OSV uses for the Go standard library in the `Go` ecosystem.
- **`go` line**: the go.mod directive with the minimum Go language version (`go 1.22`).
- **`toolchain` line**: the go.mod directive naming the minimum Go toolchain to build with (`toolchain go1.22.3`).
- **Release version**: a Go version of digits only, `1.22` or `1.22.3`; not `1.21rc2`.
- **OSV**: the public open-source vulnerability database at api.osv.dev that `specone audit` queries.
- **Advisory**: one OSV vulnerability record (for example `GO-2024-2687`) with affected version ranges.
- **`not_checkable`**: the audit list of packages that could not be checked, each with a reason.
- **`GOPRIVATE`**: the Go environment variable naming private module path patterns; the audit does not send those to OSV.
- **SARIF**: the standard JSON format for static-analysis results that the audit report is written in.
- **`go.work`**: a Go workspace file that groups several modules for local development.
- **Go app**: an app whose folder has a `go.mod` (GO-STACK-AC01).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Which version when both lines exist?: the `toolchain` line, unless it is not a release version or is lower than the `go` line (AC01, AC02).
- [x] Read `go.work`?: no; each app's own go.mod (AC02, Constraints).
- [x] What to offer when a stdlib `upgrade_to` is below Go 1.21?: no command; "use Go <upgrade_to> or later" as an open item (AC04).
- [x] Who owns the no-fix wording for a stdlib row?: AUDIT-NO-FIX's `mitigate`/`waive` question; this spec gives the message (AC04, Constraints).
- [x] Check stdlib `packages[].upgrade_to` against every advisory's ranges?: not here; named as a known gap, fixed for all ecosystems in a later spec (Constraints).

## History

- 2026-12-22: Created (v0.32 plan, security gap 4a).
- 2026-12-22: Amended (owner decision 2026-12-22): AC04 names the AUDIT-NO-FIX choices by their words `mitigate` and `waive`, not letters B and C.
- 2026-12-22: AUDIT-GO-STDLIB-AC04 amended: Owner decision 2026-12-22: AUDIT-NO-FIX choices named by words mitigate and waive
- 2026-12-23: To be amended by GO-VERSION-OVERRIDE (AC01, AC02, AC04): `[audit] go_version` in `.specone/config.toml` replaces the go.mod version for every Go app (`go_stdlib` directive `config`, `line: null`, no stdlib `not_checkable` row), and the security skill runs no `go get toolchain` for such a row. The AC text changes through `specone amend` after the owner approves GO-VERSION-OVERRIDE.
- 2026-12-23: AUDIT-GO-STDLIB-AC01, AC02 and AC04 amended by GO-VERSION-OVERRIDE (built): `[audit] go_version` replaces the go.mod version for every Go app (directive `config`, `line: null`, no stdlib `not_checkable` row), and the security skill runs no `go get toolchain` for such a row.
- 2026-12-23: AUDIT-GO-STDLIB-AC01, AUDIT-GO-STDLIB-AC02, AUDIT-GO-STDLIB-AC04 amended: amended by GO-VERSION-OVERRIDE: [audit] go_version replaces the go.mod Go version
- 2026-12-23: Expected outcome section added with its measures (release audit); no AC text changed.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-audit-go-stdlib.md.
