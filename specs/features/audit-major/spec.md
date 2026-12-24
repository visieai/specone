---
id: AUDIT-MAJOR
title: Flag major-version security upgrades
status: active
owner: akmamun
app: cli
code:
  - plugin/cli/src/specone/audit.py
  - docs/schemas/audit-1.schema.json
  - docs/cli-json.md
  - plugin/skills/security/SKILL.md
  - plugin/cli/src/specone/templates/skills/specone-security/SKILL.md
  - docs/security.md
  - docs/README.md
tests: []
depends_on: [CLI-AUDIT, SKILL-SECURE]
last_reviewed: 2026-12-24
---

# Flag major-version security upgrades

## Purpose

`specone audit` proposes `upgrade_to`, the lowest version that fixes a known vulnerability, and `/specone:security` offers to install it. Today a fix that needs a new major version is offered like a small patch, although it may break the project. This spec marks such upgrades as major. The security skill asks about them separately, with a warning. A new page explains how to run the audit on every pull request in CI.

## Users and scenarios

- A developer runs `/specone:security`; a fix that needs a new major version is asked about on its own, with a note to check the breaking changes first.
- A team wants the audit on every pull request; they copy the CI recipe from `docs/security.md`.

## Requirements

- When an advisory or a package row has an `upgrade_to`, the system shall say whether it is a major-version jump from the installed version.
- When the security skill offers a major-version upgrade, the system shall ask about it separately and warn about breaking changes.
- When a reader opens the security docs, the system shall give a CI recipe that runs the audit on every pull request and uploads the report.

## Acceptance criteria

### AUDIT-MAJOR-AC01: Major jumps are marked

- **Given** installed versions with advisories whose `upgrade_to` is `1.4.2` → `1.4.3`, `1.4.2` → `2.0.0`, `0.4.2` → `0.5.0`, `0.4.2` → `0.4.3`, a Go `v1.2.0` → `v1.3.0`, an advisory with `upgrade_to: null`, and a package with two advisories fixed in `1.4.3` and `2.0.0`
- **When** `specone audit --json` runs
- **Then** the advisories have `upgrade_major` `false`, `true`, `true`, `false`, `false` and `null` in that order, the two-advisory package's `packages[]` row has `true`, and the text output adds `(major)` to each upgrade line whose `upgrade_major` is `true`

### AUDIT-MAJOR-AC02: The security skill asks major upgrades separately

- **Given** the `/specone:security` skill text and its portable copy `specone-security`
- **When** it proposes a dependency fix whose `upgrade_major` is `true`
- **Then** it asks about that upgrade in its own message, after the other upgrade questions and never in a batch with another question; the question says it is a major-version upgrade that may break the project and tells the owner to check the package's release notes or changelog first, and has no recommended answer; the upgrade stays in the recommended set of the "Which should I fix?" question; it uses the `upgrade_major` of the `upgrade_to` it proposes (the `packages[]` row's for a package question, the advisory's for a single advisory) and never works out a major jump itself; a fix with `upgrade_major` `false` or `null` is asked in the one upgrade plan (SECURITY-CLARITY-AC04); both copies have the same text

### AUDIT-MAJOR-AC03: CI recipe in docs/security.md

- **Given** the docs
- **When** a reader opens `docs/security.md`
- **Then** it says what `specone audit` checks against OSV (for npm and Python, every locked package with a lockfile whose dependencies the audit reads, each named on the page, starting with an npm v2 or v3 `package-lock.json`; with any other lockfile, or none, only the direct dependencies; for Go, every `go.mod` `require` line) and what `upgrade_major` means; it gives a GitHub Actions recipe that installs specone pinned to a release tag, runs `specone audit --sarif <path> --input -` with an empty findings list (`[]`) on stdin on each pull request, and uploads the SARIF report with the permission the upload needs; it says the job does not fail when advisories are found (the audit exits 0; results show in the Security tab) and fails when OSV cannot be reached (exit 1); `docs/README.md` links the page

### AUDIT-MAJOR-AC04: The recipe skips the upload on Dependabot pull requests

- **Given** the CI recipe in `docs/security.md`
- **When** a reader reads its upload step and the "When the job fails" notes
- **Then** the upload step's `if:` also requires `github.actor != 'dependabot[bot]'` (pull requests opened by Dependabot get a read-only token, so the upload would fail); the audit step still runs on those pull requests; and the notes say so in one line

## Constraints and non-goals

- Major jump rule: the first version number differs, or both versions start with `0` and the second number differs (`0.4.x` → `0.5.0`). `0.0.x` → `0.0.y` is not marked. A missing version number counts as 0 (`1` → `2.0` is major; `0` → `0.1` is major). Versions that cannot be compared give `null`.
- A `packages[]` row's `upgrade_major` is worked out from the row's own `version` and `upgrade_to`, and is `null` when that `upgrade_to` is null.
- `upgrade_major` is a required field (boolean or null) on every advisory and every `packages[]` row in `docs/schemas/audit-1.schema.json`; the change is additive and the schema name stays `specone.audit/1`. `docs/cli-json.md` describes it. The SARIF report is unchanged.
- The recipe sends no code findings; its report holds only dependency advisories. It installs specone with `pip install "git+https://github.com/visieai/specone.git@<tag>#subdirectory=plugin/cli"` on a `actions/setup-python` runner (the install path the README documents, without `uv`, which runners do not have by default).
- The recipe is hardened (owner, 2026-12-19, review): checkout keeps no git token (`persist-credentials: false`); the audit runs on every pull request, but the SARIF upload is skipped on pull requests from forks, whose token is read-only; every action is pinned to a full commit SHA, with a note to keep it that way; the page notes the install tag can be replaced by the release's full commit SHA and warns never to use `pull_request_target`.
- Owner decision 2026-12-19: only items 1 and 3 of `docs/proposals/2026-12-14-security-package-updates.md`.
- Rejected option: transitive dependencies (item 2) in this spec; they came later as AUDIT-TRANSITIVE (same release), which AC03's wording describes.
- No routine (non-security) version updates; Dependabot and Renovate do that.
- No new dependency. The CI recipe is documentation only; specone adds no workflow to the user's project.

## Glossary

- **Advisory:** one published vulnerability for a package, with the versions that fix it.
- **Direct dependency:** a package the project's own manifest names, not one pulled in by another package.
- **Major jump:** an upgrade that may break the project under semantic versioning (see the rule above).
- **OSV:** a free public database of known vulnerabilities in open-source packages (osv.dev).
- **SARIF:** the standard JSON format for code-scanning results that GitHub shows in its Security tab.

## Open questions

- [x] In the "Which should I fix?" question, does a major upgrade stay in the suggested set, and does its own question get a suggested answer?: it stays in the suggested set; its own question has no suggested answer (owner, 2026-12-19).
- [x] Should the recipe's job fail a pull request when advisories are found?: no, documentation only; a failing mode would be a separate proposal (owner, 2026-12-19).

## History

- 2026-12-19: Created.
- 2026-12-19: Done (full lane); change note changes/2026-12-19-audit-major.md.
- 2026-12-19: Reopened (fix): AC04, the recipe skips the SARIF upload on Dependabot pull requests (owner).
- 2026-12-19: AC03 reworded for AUDIT-TRANSITIVE (what the audit checks), with AC04 in the same reopen (owner).
- 2026-12-19: Done (quick lane, fix); change note changes/2026-12-19-audit-major-dependabot.md.
- 2026-12-19: AC03 reworded again for the extended AUDIT-TRANSITIVE lockfile list (owner).
- 2026-12-19: Done (quick lane); change note changes/2026-12-19-audit-major-lockfiles.md.
- 2026-12-22: Changed by CLEAR-QUESTIONS and SECURITY-CLARITY (owner decision 2026-12-22): AC02 says "recommended" for "suggested", and a non-major upgrade is asked in the one upgrade plan, not one question per package.
- 2026-12-22: AUDIT-MAJOR-AC02 amended: Owner decision 2026-12-22: CLEAR-QUESTIONS and SECURITY-CLARITY: recommended wording, non-major upgrades in one plan
- 2026-12-24: Done (quick lane); change note changes/2026-12-24-audit-major.md.
