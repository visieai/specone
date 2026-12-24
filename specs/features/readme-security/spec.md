---
id: README-SECURITY
title: The README shows what the security check does
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-SECURE, SECURE-VIA-SPEC, SECURITY-NEXT, SCHEDULED-AUDIT, SECURITY-CLARITY, COMMAND-CONSISTENCY, AUDIT-NO-FIX, AUDIT-PRIVATE]
last_reviewed: 2026-12-24
---

# The README shows what the security check does

## Purpose

The README names `/specone:security` in one row of the command table only, and readers sent there from the security post find nothing about what it checks, what a result looks like or how a fix is proven. This spec adds a short "Security check" section after the Commands, at most 30 lines, so a reader learns what the check does, in which tools, and where the details are.

## Users and scenarios

- A reader from the security post opens the README and finds, in the table of contents and after the Commands, what the security check does and an example result.
- A Codex or Copilot user sees how to start the same check in their tool.

## Requirements

- When a reader opens the README, the system shall show a "Security check" section after the Commands.
- When the section names the check, the system shall say how to start it in Claude Code, in Codex and in other tools.
- When the section shows an example result, the system shall use the same format the security skill shows (SECURITY-CLARITY).
- When the section names a fact, the system shall state only what the skill and CLI do, and link to `docs/security.md` for the details.

## Acceptance criteria

### README-SECURITY-AC01: A short section after Commands

- **Given** `README.md`
- **When** it is read
- **Then** it has a `## Security check` heading after `## Quick start` and `## Commands`.
- **And** the section, from its heading up to the next `## ` heading, is at most 30 source lines, the text block and blank lines included.
- **And** the section links to `docs/security.md`.
- **And** the `/specone:security` row of the command table stays.

### README-SECURITY-AC02: It says what the check does, accurately

- **Given** the section
- **When** it is read
- **Then** it says the code gets an AI security review (a separate read-only reviewer where the tool has subagents), checked by a second pass that keeps only findings it can reproduce.
- **And** it says the dependency versions in your Python, Node and Go manifests are checked against OSV (osv.dev); with a supported lockfile, the packages it pulls in are checked too (list in docs/security.md).
- **And** it says a package a lockfile resolves from a private registry is not sent to OSV and is listed by name only; when the project sets a private registry or index, packages whose lockfile does not record their source are not sent either.
- **And** it says the check needs the network; offline it shows the code findings, writes no report and fixes nothing.
- **And** it says you pick what to fix, and each item not picked needs your reason.
- **And** it says a code finding a local test can reproduce is fixed through `/specone:fix` with a test that fails first.
- **And** it says other picked items and upgrades (each after your yes) are changed on a `fix/secure-<date>` branch and left uncommitted for you to review.
- **And** it says each open item gets one `/specone:fix` command; an advisory with no fixed version can be replaced (or removed), mitigated in code, or waived with a reason.
- **And** it says a SARIF report is written to `.specone/reports/`.
- **And** it says `specone init --audit-schedule` adds an optional weekly dependency check in GitHub Actions, with a link to `#check-every-pull-request` instead of restating its details.
- **And** it has one short limits line: an AI review can miss problems, and a package whose lockfile does not record its registry is sent to OSV unless a private setting or `[audit] private_packages` covers it; the line links to `docs/security.md`.
- **And** the section contains the strings "OSV", "osv.dev", "/specone:fix", ".specone/reports/", "specone init --audit-schedule" and "docs/security.md".
- **And** it contains none of "every vulnerability", "all vulnerabilities" and "fully secure".

### README-SECURITY-AC03: How to start it in each tool

- **Given** the section
- **When** it names the command
- **Then** it shows `/specone:security [folder]` for Claude Code, `$specone-security` for Codex and "ask for the skill `specone-security`" for Copilot and other tools, as in the README's "Where you type what" table.
- **And** it says the check works on the whole project or one folder, and that the dependency check is always project-wide.

### README-SECURITY-AC04: An example result in the shown format

- **Given** the section
- **When** it shows an example
- **Then** it has one fenced `text` block of at most 12 lines that starts with a SECURITY-CLARITY summary line.
- **And** it shows one code finding and one advisory, each with its "Why it matters" and "Fix" lines and standard severity words.
- **And** after a line `...`, it ends with the step 9 open-item list line and the `Next:` line in the SECURITY-NEXT-AC01 form.
- **And** the example uses the package name `example-lib`, the advisory ID `GHSA-0000-0000-0000`, a secret shown only as `sk_live_****`, and no project name.

## Constraints and non-goals

- README text only; no change to the skill, the CLI or `docs/security.md`. No new dependency.
- This change does not edit the `**Status:**` line or the badges (every release edits the Status line, so a lasting test of it would break).
- A docs test checks the heading order, the length limit, the link, the required and forbidden strings and the example's placeholders (AC01 to AC04), with layout normalized (no exact line wrapping). The 30-line count is the one check not affected by layout normalization.
- That every fact matches the security skill, `docs/security.md` or `docs/install.md` is checked by review, not by the test; a test cannot judge meaning.
- Settled in the v0.32 spec review: the honest limits get one short line plus the link to `docs/security.md`, so the section stays short and the details live in one place.
- Built after SECURITY-CLARITY, AUDIT-NO-FIX and AUDIT-PRIVATE are done; until then the example would not match the skill's output. If that spec's shown format changes before done, the example changes with it.
- The released README on the `dist` branch keeps only links to files that ship (INSTALL-ANY-TOOL-AC04), so there the `docs/security.md` link becomes plain text like the README's other `docs/` links; this is accepted.
- Not covered: a separate page or post on the security check; screenshots (the README uses text blocks only).
- Never names a private pilot project.

## Glossary

- **Open item**: a found item not fixed or waived in a run, listed at the end with its fix command (SECURITY-NEXT).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Name the honest limits in the section or only link to docs/security.md?: one short limits line plus the link (AC02).

## History

- 2026-12-22: Created (v0.32 plan item F3).
- 2026-12-22: Spec review applied: AC02 claims match the skill and docs (private registries, fix commands, coverage, reviewer, offline, fix branch); exact test strings; example ends at the step 9 list; placeholders; Status line moved to Constraints; "first screen" renamed.
- 2026-12-22: Amended (owner decision 2026-12-22): AC02 matches AUDIT-NO-FIX (every open item has a fix command; no "listed to watch") and AUDIT-PRIVATE (packages with no recorded source are withheld when a private setting exists).
- 2026-12-23: README-SECURITY-AC01, README-SECURITY-AC02 amended: README-SECURITY-AC01, README-SECURITY-AC02 amended (v0.32 docs pass, owner plan): the Security check section moves after Commands so Quick start follows How it works (Standard Readme order); the no-fix advisory wording is 'replaced (or removed), mitigated in code, or waived with a reason' (AUDIT-NO-FIX, WAIVER-HUMAN).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-readme-security.md.
