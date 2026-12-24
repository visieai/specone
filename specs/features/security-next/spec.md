---
id: SECURITY-NEXT
title: Security results end with how to fix them
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-AUDIT, SECURE-VIA-SPEC, SCHEDULED-AUDIT]
last_reviewed: 2026-12-24
---

# Security results end with how to fix them

## Purpose

A security review or a dependency audit lists problems but does not say how to fix them with specone. The user should see, for every problem still open, one ready command that fixes it the spec-driven way, and one `Next:` step.

## Requirements

- When a security review ends with open items, the system shall list one ready fix command per open item and end with one next step.
- When `specone audit` finds advisories, the system shall name the command that fixes them.
- When the weekly audit issue lists advisories, the system shall say how to fix them with specone.

## Glossary

- **Open item**: a code finding or advisory from `/specone:security` that was not fixed or waived in the run.
- **Fix command**: the fix skill with a one-line bug text, such as `/specone:fix upgrade requests to 2.32.4 (GHSA-9hjg-9r4m-mvj7)`; in other tools the skill `specone-fix` with the same text.
- **Advisory**: a known vulnerability that OSV lists for a dependency version.

## Acceptance criteria

### SECURITY-NEXT-AC01: The security skill gives a fix command per open item

- **Given** `/specone:security` ends with open items
- **When** it writes its summary
- **Then** it lists each open item, most severe first, with one fix command: a code finding as `/specone:fix <summary> (<file>:<line>)`, an advisory with a fixed version as `/specone:fix upgrade <package> to <upgrade_to> (<advisory ID>)`, and an advisory with none as the AUDIT-NO-FIX-AC03 command (replace, remove or mitigate)
- **And** its last line is one `Next:` line with the fix command of the most severe open item; with no open item, the next step is as before (FLOW-SHIP's push and PR question when it made fixes, else `specone next`)

### SECURITY-NEXT-AC02: `specone audit` names the fix command

- **Given** `specone audit` (text output) with at least one advisory
- **When** it prints its report
- **Then** its last line is `next: <security command> fixes them with tests, or <fix command> for one`, where `<security command>` and `<fix command>` are named the way `specone next` names skills for this project (`/specone:security`, `/specone-security` or the skill `specone-security`), and `<fix command>` is the fix command of the most severe advisory with a fixed version; only advisories with no stored waiver (`waiver: null`, WAIVER-STORE-AC02) count
- **And** with advisories but none with a fixed version, the last line is `next: <security command> reviews them; no fixed version yet`; with no advisory (or every advisory waived) there is no such line; `--json` gains `next` with that text, or null

### SECURITY-NEXT-AC03: The weekly issue says how to fix

- **Given** `specone audit --issue` with at least one advisory
- **When** it prints the issue Markdown
- **Then** after the table it has a "How to fix" section: run `/specone:security` in Claude Code (or the skill `specone-security` in other tools), which fixes each pick with a test on its own branch; or one fix command per shown advisory row with a fixed version; these commands count toward the 60,000-character cap (AUDIT-INPUTS-AC06)

## Constraints and non-goals

- No new dependency; commands are text only, never run by the CLI.
- Every fix still goes through the fix flow (spec, AC approval, failing test, fix).
- Non-goal: changing which items the security skill fixes in the run.

## History

- 2026-12-22: Created (owner: after a security review or audit, say what next and how to fix it with specone).
- 2026-12-22: AC02 amended (owner): with advisories but no fixed version, the next line still names the security command.
- 2026-12-22: SECURITY-NEXT-AC01 amended: verify spec sync: the AC now names behavior the code already has (owner, v0.31)
- 2026-12-22: Done (full lane); change note changes/2026-12-22-security-next.md.
- 2026-12-22: Changed by AUDIT-NO-FIX (owner decision 2026-12-22): AC01 gives an advisory with no fixed version a fix command (AUDIT-NO-FIX-AC03); the "watch" line and the no-command `Next:` fallback are gone.
- 2026-12-22: SECURITY-NEXT-AC01 amended: Owner decision 2026-12-22: AUDIT-NO-FIX: advisory with no fixed version gets a fix command
- 2026-12-23: To be amended by AUDIT-INPUTS (fix, v0.32): AC03 (the fix commands count toward the 60,000-character cap). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: SECURITY-NEXT-AC03 amended: amended by AUDIT-INPUTS (v0.32 audit input fixes)
- 2026-12-23: SECURITY-NEXT-AC02 amended by WAIVER-STORE (built): advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days; `next` counts only advisories with no stored waiver.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-security-next.md.
