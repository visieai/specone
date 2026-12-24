---
id: CLI-AUDIT
title: specone audit: dependency vulnerabilities and the security report
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py]
tests: [plugin/cli/tests/test_audit.py]
depends_on: [CLI-STACK, CLI-FINDINGS]
last_reviewed: 2026-12-24
---

# specone audit: dependency vulnerabilities and the security report

## Purpose

`/specone:security` needs two things that code can compute, so the CLI does them instead of the AI (brief section 4). First, it checks every dependency version the project uses against OSV, a public database of known vulnerabilities. Second, it writes the security report as one SARIF file and checks the code findings that go into it. This way the AI never makes up an advisory or writes a broken report.

## Users and scenarios

- `/specone:security` runs `specone audit --json` to list known vulnerabilities in the project's dependencies.
- At the end of the audit, `/specone:security` runs `specone audit --sarif <path>` with the reviewer's code findings and the user's waivers.

## Requirements

- When the audit runs, the system shall check every resolved dependency version against OSV.
- When a dependency has no resolved version, the system shall list it as not checkable.
- When the report is written, the system shall check every code finding given as input and refuse invalid ones.
- When the report is written, the system shall write valid SARIF 2.1.0 with the code findings, the dependency advisories and the waivers.

## Acceptance criteria

### CLI-AUDIT-AC01: Dependency vulnerabilities

- **Given** detected Python and Node dependencies (CLI-STACK)
- **When** `specone audit --json` runs
- **Then** each resolved version is checked against the OSV database and every advisory is listed with its ID, severity and fixed versions; a dependency without a resolved version is listed as not checkable; and with no network it exits 1 with a clear message instead of crashing

### CLI-AUDIT-AC02: SARIF report with the code findings

- **Given** a JSON input file with the security reviewer's code findings, each in the CLI-FINDINGS-AC01 format with lens `security`, plus `cwe` where one applies and `fix` (the suggested fix); and a list of waivers, each with a finding or advisory ID, a name and a reason
- **When** `specone audit --sarif <path> --input <file> --json` runs
- **Then** each code finding is checked as in CLI-FINDINGS-AC01, and an invalid one makes the command exit 1, name the failing field and write nothing; otherwise `<path>` is valid SARIF 2.1.0 that holds the code findings and the dependency advisories from AC01, mapped as in CLI-FINDINGS-AC02, each with severity, CWE ID where one applies, location, evidence and suggested fix; and each waived finding records the name, the reason and the date; each input waiver is kept in that report only (the owner stores an advisory waiver with `specone audit waive`, WAIVER-HUMAN-AC01, AC02), and an advisory with an unexpired stored waiver is shown as waived in the report without an input waiver (WAIVER-STORE-AC02)

### CLI-AUDIT-AC03: One upgrade per package

- **Given** a package with two advisories whose fixed versions differ
- **When** `specone audit --json` runs
- **Then** the output has a `packages` list with one entry per package that has advisories (`name`, `ecosystem`, `version`, advisory IDs and `upgrade_to`), where `upgrade_to` is the lowest listed fixed version that fixes all of that package's advisories, compared by the CLI's version order, or null when no listed version fixes all; and each advisory keeps its own fixed versions

## Constraints and non-goals

- Network access only to the OSV API (api.osv.dev), using the standard library (D0003, D0019 amendment).
- The finding checks and the SARIF mapping are the ones in CLI-FINDINGS; this spec does not keep its own copy.
- The audit never opens files on the secret denylist (CLI-PROJECT-AC03); it reads dependencies from CLI-STACK.
- Phase 1 checks the direct dependencies CLI-STACK lists; the text output says so in one line ("checked direct dependencies only").
- Findings and test fixtures never contain real secrets (D0019).
- Non-goal: upgrading dependencies. The skill proposes upgrades and the user approves them (SKILL-SECURE-AC05).
- Non-goal: the dependency gate for new packages (`specone deps check`, Phase 2).

## Glossary

- **OSV:** a free public database of known vulnerabilities in open-source packages (osv.dev).
- **Advisory:** one published vulnerability for a package, with the versions it affects and the versions that fix it.
- **SARIF:** a standard JSON format for code-scan findings (D0015).
- **CWE:** a standard ID for a kind of weakness, such as CWE-89 for SQL injection.
- **Waiver:** the user's decision not to fix a finding, with a reason.

## Open questions

## History

- 2026-11-30: Created in the final consistency pass by splitting the CLI part out of SKILL-SECURE (its old AC03 became AC01). AC02 is new: `specone audit --sarif` writes the `/specone:secure` report and checks the code findings, so the skill no longer writes SARIF itself (brief section 4).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md item 18; Phase 1 checkpoint UX item): new AC03 `packages[].upgrade_to`; Constraints: the text output says only direct dependencies were checked.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS section B.3)): names the build flow of `/specone:spec` and `/specone:security` instead of the removed `/specone:build` and the old `/specone:secure`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.3, recheck round 2): AC02's "checked as in CLI-FINDINGS-AC01" now includes the real file and line check (text unchanged).
- 2026-12-21: `not_checkable` gains the reason `private registry` and `audit` reads `[audit] public_registries` and `GOPRIVATE` (PRIVATE-REGISTRY). AC text unchanged.
- 2026-12-23: To be changed by SEVERITY-ONE (AC02: `specone audit --sarif` text output adds one `levels:` mapping line after the report line); pending owner approval.
- 2026-12-23: To be amended by AUDIT-INPUTS (fix, v0.32): AC01 (npm aliases by real name, `-r` includes, URL rows, `app_missing`, one-line text), AC02 (bad `--sarif` paths refused before OSV; only a specone SARIF report is overwritten) and AC03 (Go `upgrade_to` keeps `v`). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: To be amended by WAIVER-STORE (draft): AC02 (advisory waivers are also stored in `.specone/audit-waivers.toml` for 30 days; a stored waiver shows in the report and as `advisories[].waiver` without an input waiver). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: CLI-AUDIT-AC02 amended by WAIVER-STORE (built): advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days; a stored waiver shows the advisory as waived in the report without an input waiver.
- 2026-12-23: To be amended by WAIVER-HUMAN (draft): CLI-AUDIT-AC02's report run no longer stores advisory waivers; the owner stores them with `specone audit waive`. AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: CLI-AUDIT-AC02 amended: WAIVER-HUMAN: the report run no longer stores advisory waivers; the owner stores them with specone audit waive (AC02)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-audit.md.
