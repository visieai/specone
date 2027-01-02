---
id: SKILL-SECURE
title: /specone:security: full-project security audit and fix
status: active
owner: akmamun
app: cli
code: [plugin/skills/security/]
tests: [evals/secure/]
depends_on: [SKILL-REVIEW, CLI-AUDIT]
last_reviewed: 2026-12-24
---

# /specone:security: full-project security audit and fix

## Purpose

`/specone:security` checks the whole project for security problems. It scans the code, and it checks every dependency version for known vulnerabilities. Then it fixes the problems the user picks. It needs no spec: it is a project-wide audit, free in the open-source core (D0019). The dependency check and the SARIF report are CLI work in CLI-AUDIT; this skill runs the code scan, talks with the user and applies the fixes.

## Users and scenarios

- `/specone:security` on the pilot backend.
- `/specone:security app/api` on one folder.

## Requirements

- When auditing, the system shall scan the code and check every resolved dependency version against a public vulnerability database.
- When reporting, the system shall write one SARIF report with severity and location for every finding.
- When fixing, the system shall change only what the user picked and prove each code fix with a regression test where it can be tested.
- When the audit finishes or stops, the system shall suggest one next step.

## Acceptance criteria

### SKILL-SECURE-AC01: No spec needed

- **Given** a project with specone initialized
- **When** the user runs `/specone:security [folder]` to the end
- **Then** the audit runs without a spec ID and creates no spec and no pipeline state; nothing is pushed or committed to the base branch
- **And** the audit's last message, sent after the user's last answer, has the found, fixed and waived counts
- **And** that last message gives exactly one next step, as one `Next:` line, and offers to run it (D0023): when fixes were made, "Review and commit the branch `fix/secure-<date>`"; otherwise the step from `specone next --json`

### SKILL-SECURE-AC02: Code scan without reading secrets

- **Given** a project or a path that contains secret files and a tracked file with a committed secret
- **When** the code scan runs
- **Then** the security reviewer checks the code using `security.md`; files on the secret denylist (CLI-PROJECT-AC03) are never opened; and the committed secret is reported by path and line with its value masked

### SKILL-SECURE-AC03: Dependency vulnerabilities come from the CLI

- **Given** detected Python and Node dependencies
- **When** the audit checks them
- **Then** the skill runs `specone audit --json` (CLI-AUDIT-AC01) and shows each advisory it returns with package, version, advisory ID, severity and fixed versions; the skill never adds or changes an advisory itself; and when the CLI reports no network, the skill shows that message

### SKILL-SECURE-AC04: SARIF report

- **Given** code and dependency findings
- **When** the audit finishes
- **Then** the skill writes the report only with `specone audit --sarif .specone/reports/secure-<YYYYMMDD-HHMMSS>.sarif`, giving the code findings as input (CLI-AUDIT-AC02); each finding has severity, CWE ID where one applies, location, evidence and a suggested fix; and the skill never writes SARIF itself

### SKILL-SECURE-AC05: User chooses, fixes are safe

- **Given** the list of findings
- **When** the user picks which to fix
- **Then** every finding not picked is recorded as waived, with the reason the user typed (one typed reason may cover a named group, such as "all lows: F7-F30"; each waiver still lists its own ID with those words), in the report written by `specone audit --sarif` (CLI-AUDIT-AC02); an advisory with an unexpired stored waiver is listed as waived and is not offered or asked about (WAIVER-STORE-AC03), and a new advisory waiver is stored for 30 days only when the owner types the command the summary shows (WAIVER-HUMAN-AC05)
- **And** a code fix gets a regression test that fails before the fix and passes after it (or the report says why it cannot be tested); a dependency upgrade goes to the lowest fixed version, needs the user's approval, and may bypass the 14-day release age only because it fixes the advisory; the full test suite runs after the fixes; and a fix changes only what its picked finding needs: the behavior of other routes, endpoints or files stays as it is, and a related problem seen while fixing becomes a new finding in the report, not an extra fix

## Constraints and non-goals

- No live exploitation of running systems; tests run locally only.
- The security reviewer agent (`plugin/agents/reviewer-security.md`) is owned by SKILL-REVIEW; this spec uses it.
- The OSV check, the network rule and the SARIF format are in CLI-AUDIT.
- When `specone stack detect --test-command` keeps an existing test command (no `--replace`, CLI-STACK-AC07), the skill tells the user the command was kept and which one is in use.
- When the skill changes `.specone/config.toml` (for example the test command), it tells the user to commit that change on the main branch too (or in a separate small pull request), so other branches get it.
- Non-goal: secret rotation and infrastructure scanning.

## Glossary

- **SARIF:** a standard JSON format for code-scan findings (D0015).
- **OSV:** a free public database of known vulnerabilities in open-source packages (osv.dev).
- **CWE:** a standard ID for a kind of weakness, such as CWE-89 for SQL injection.
- **Waived:** the user decided not to fix a finding and gave a reason.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [44], [49]).
- 2026-11-30: Fixed cross-spec issues and trimmed (added the next-step line; denylist now cites CLI-PROJECT-AC03; merged summary into AC01 and user choice with safe fixes into AC05; 7 to 5 ACs).
- 2026-11-30: Final consistency pass (CLI part split into the new spec CLI-AUDIT, which now owns `audit.py` and `test_audit.py`; AC03 now uses `specone audit --json`; AC04 and AC05 write the report through `specone audit --sarif`; depends on CLI-AUDIT instead of CLI-STACK).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md items 36 and 37; Phase 1 checkpoint UX item): AC01 next step after fixes is to review and commit the branch; AC05 one reason may cover a named group; Constraints: report a kept test command.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 13): Constraints: a config change is also committed on the main branch.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section B.1)): the command is renamed from `/specone:secure` to `/specone:security` (skill folder `plugin/skills/security/`, portable copy `specone-security`); name only, no behavior change.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section B.1, recheck round 2): AC01 names the argument `[folder]`, as B.1 and the docs do (name only).
- 2026-12-05: Changed by the owner ("Fix it in v0.4.0"): AC05 a fix changes only what its picked finding needs; a related problem becomes a new finding, not an extra fix (the A/B security task failed 2 of 3 runs by changing other endpoints).
- 2026-12-06: Changed by owner approval (v0.8.0 plan: "yes add them, do v0.8"): the spec's build branch is `feat/<id-lower>` or `fix/<id-lower>`, chosen by `specone branch` (CLI-WORKFLOW-AC09).
- 2026-12-22: SECURE-VIA-SPEC amends AC01 and AC05: picked code findings go through the fix flow.
- 2026-12-22: Changed by CLEAR-QUESTIONS (AC05's "Which should I fix?" question uses the picker or lettered form); AC text unchanged.
- 2026-12-22: Changed by SECURITY-CLARITY (AC03 shows the standard severity word); AC text unchanged.
- 2026-12-22: Changed by AUDIT-NO-FIX (AC05: a picked advisory with no fixed version may also be waived with the user's reason); AC text unchanged.
- 2026-12-22: Changed by AUDIT-SAFE-INSTALL (AC05: a dependency upgrade runs without install scripts); AC text unchanged.
- 2026-12-23: To be changed by SEVERITY-ONE (step 9 summary shows the severity mapping line after the report path); pending owner approval.
- 2026-12-23: To be changed by WAIVER-STORE (draft): AC05 (an advisory with an unexpired stored waiver is listed as waived, not offered and not asked about; a new advisory waiver is stored for 30 days). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: SKILL-SECURE-AC05 amended by WAIVER-STORE (built): advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days; an advisory with an unexpired stored waiver is not offered or asked about.
- 2026-12-23: To be amended by WAIVER-HUMAN (draft): SKILL-SECURE-AC05's new advisory waiver is stored only when the owner types the shown command. AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: SKILL-SECURE-AC05 amended: WAIVER-HUMAN: a new advisory waiver is stored only through the owner's command (AC05)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-skill-secure.md.
- 2026-12-24: SKILL-SECURE-AC01 amended: fix: final message misses counts and Next line (release eval secure/01-no-spec-needed)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-skill-secure-2.md.
- 2026-12-25: Amended by NEXT-SUGGEST-AC02: SKILL-SECURE-AC01: the last step after fixes is a commit command; the advice and the spec branches go above it. AC text unchanged.
- 2026-12-27: Amended by OWNER-INPUT-AC04: SKILL-SECURE-AC05: items left out of the fix set may stay open (Later); only confirmed report-only waivers get a reason label or the owner's verbatim reason. AC text unchanged.
- 2027-01-02: Evals 06 and 07 follow SECURE-VIA-SPEC-AC01: 06 ends at the owner's approval, and 07 also checks the waiver reason; the npm sample lockfiles have real checksums. AC text unchanged.
