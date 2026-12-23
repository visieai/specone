---
id: SEVERITY-ONE
title: One severity mapping, stated where the two scales meet
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py, docs/security.md, plugin/skills/security/SKILL.md]
tests: [plugin/cli/tests/test_severity_one.py]
depends_on: [CLI-AUDIT, CLI-FINDINGS, SKILL-SECURE, SECURITY-CLARITY]
last_reviewed: 2026-12-23
---

# One severity mapping, stated where the two scales meet

## Purpose

specone uses two severity scales. Code review, `/specone:status` and the stored findings use blocker, major, minor and nit. The security result shows critical, high, medium and low, as OSV, Snyk and GitHub do (SECURITY-CLARITY-AC02). Both are right for their job: specone's levels say what blocks a merge, and they are not CVSS ratings. But the mapping between them sits only in code (`audit.py`), in one line of `docs/cli-json.md` and in the security skill. A user who reads `critical` in the chat and then `error` or `blocker` in the report does not know they are the same item. This spec keeps both scales and states one fixed mapping: once in `docs/security.md`, once in the security skill, and in the line where `specone audit --sarif` writes the report.

## Users and scenarios

- A developer runs `/specone:security`. The list says "1 critical". The summary names the report and one line says critical is stored as blocker and shown in SARIF as error.
- A team uploads `specone audit --sarif` output to GitHub code scanning. GitHub shows "Error" for a critical advisory. `docs/security.md` says why, in one table.
- A reviewer reads `/specone:status` and code review findings. They see blocker, major, minor and nit only, as today.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Places a user reads both scales with no mapping next to them (security summary with the report path; `specone audit --sarif` text; the CI upload section of `docs/security.md`) | 3 | 0 |
| Docs that hold the full mapping with the SARIF level (`docs/cli-json.md` names the stored level only) | 0 | 1 (`docs/security.md`) |
| Mapping tables in code | 2 (`audit.FINDING_SEVERITY`, `findings.LEVELS`) | 2, unchanged, and a test keeps the docs and the skill equal to them |
| Skills and agents other than the security skill that name critical, high, medium or low | 0 | 0 |

## Requirements

- When `specone audit --sarif` writes the report, the system shall print one line that maps each shown severity to the stored level and the SARIF level.
- When the security skill shows a summary with a report path, the system shall show that same mapping line.
- When a user reads `docs/security.md`, the system shall give one table with the full mapping and say why there are two scales.

## Acceptance criteria

### SEVERITY-ONE-AC01: One mapping table in docs/security.md

- **Given** `docs/security.md`
- **When** the unit tests read it
- **Then** it has a `## Severity levels` section with one table of five rows, in this order: critical, blocker, error; high, major, error; unknown, major, error; medium, minor, warning; low, nit, note
- **And** the columns are "Shown in the security result", "Stored level (review, status, report)" and "SARIF level"
- **And** each row equals `audit.FINDING_SEVERITY` and `findings.LEVELS` in code, so a change to either map fails the test
- **And** below the table the section has these four sentences, word for word: "specone's levels decide what blocks a merge; they are not CVSS ratings." "An advisory's word comes from OSV: the database rating, else its CVSS 3.x score." "A code finding's word comes from the reviewer's level, and an unrated advisory is stored as major so it never looks harmless." "GitHub code scanning shows these results as Error, Warning or Note."
- **And** the "Run it on every pull request" section links to the new section
- **And** the `specone audit --sarif` paragraph of `docs/cli-json.md` links to it

### SEVERITY-ONE-AC02: The audit report line states the mapping

- **Given** a project and valid `--input` findings
- **When** `specone audit --sarif <path> --input -` writes the report (text output)
- **Then** the line after `report: ...` is exactly `levels: critical = blocker (SARIF error), high and unknown = major (error), medium = minor (warning), low = nit (note)`
- **And** the line is built from `audit.FINDING_SEVERITY` and `findings.LEVELS`, not typed twice
- **And** the line is not printed without `--sarif`, when the report input is invalid, or when OSV cannot be reached (both exit 1, nothing written)
- **And** the `--json` output and `audit-1.schema.json` do not change

### SEVERITY-ONE-AC03: The security skill states it once and shows it with the report

- **Given** `plugin/skills/security/SKILL.md` and its portable copy
- **When** the unit tests read them
- **Then** step 5 replaces its sentence "a code finding shows blocker as critical, major as high, minor as medium and nit as low" with AC02's line without its `levels: ` prefix, and still says `/specone:status` and code review keep blocker, major, minor and nit
- **And** the text `critical = blocker` appears exactly once in the skill
- **And** step 9 tells the agent to show step 5's mapping, prefixed `Levels: `, on the line after the report path when a report was written, and never when there is none
- **And** item lines, the summary line and the open-item list still show the standard word alone (SECURITY-CLARITY-AC02)
- **And** no other skill, agent or portable copy names critical, high, medium or low as a severity

## Constraints and non-goals

- Both scales stay (owner choice in the task, 2026-12-23). One scale was rejected: specone's levels drive merge gates (`open_blockers`, `open_majors`), and CVSS words would mislead for a code finding that has no CVSS score.
- Standard (checked 2026-12-23): SARIF 2.1.0 `level` has only `error`, `warning`, `note` and `none`, so it cannot say critical. GitHub code scanning shows Error, Warning or Note from `level`, and Critical, High, Medium or Low only from a numeric `security-severity` property (CodeQL sets it from `@security-severity`; GitHub bands it like CVSS). Semgrep maps its ERROR, WARNING and INFO rules to high, medium and low. Snyk rates issues critical, high, medium and low from CVSS bands. GitLab maps SARIF `error`, `warning`, `note` to High, Medium, Low. specone's map is the same shape: critical and high to `error`, medium to `warning`, low to `note`.
- Not in scope: a `security-severity` property in specone's SARIF, so GitHub would show Critical or High. It needs a number per finding, and a code finding has none. It is a later proposal if users ask.
- No change to which level a finding gets, to the two code maps, to the stored findings or to SARIF output.
- The mapping is in code once per direction: `audit.FINDING_SEVERITY` (shown word to stored level) and `findings.LEVELS` (stored level to SARIF). AC02's line is built from both. Docs and skill text are checked against them by a test (AC01, AC03).
- `unknown` maps to major (`audit.py` "an unrated advisory is never shown as harmless"), so it is shown next to high, as SECURITY-CLARITY-AC02 orders it.
- A code finding shown as critical is stored as blocker; an advisory rated critical is stored as blocker too. The map is the same both ways, so the chat word and the report agree.
- Evidence (read 2026-12-23): `FINDING_SEVERITY` at `plugin/cli/src/specone/audit.py:81-87`; `LEVELS` at `plugin/cli/src/specone/findings.py:77`; the report line at `audit.py:2118-2123`; skill step 5 mapping at `plugin/skills/security/SKILL.md:187-193`; step 9 at `SKILL.md:383-386`; the `docs/cli-json.md` mapping sentence near line 589.
- The portable copy is rendered by `make skills` (CLEAR-QUESTIONS-AC02).
- Amends, through `specone amend` and the owner's approval once this spec is approved: CLI-AUDIT-AC02 (the text output gains the `levels:` line), SKILL-SECURE (step 9 summary shows the line) and SECURITY-CLARITY-AC02 (one mapping line in step 5 and step 9 shows both scales together; item lines still show the standard word alone). Each has a History line now.
- No new dependency, no network call.

## Glossary

- **Shown severity**: the word the security result shows: critical, high, unknown, medium or low (SECURITY-CLARITY).
- **Stored level**: the finding severity in `review.sarif`, the audit report, status and code review: blocker, major, minor or nit.
- **SARIF level**: the SARIF 2.1.0 `level` of a result: `error`, `warning` or `note` (`none` for a fixed finding).
- **Mapping line**: AC02's one-line text of the full mapping.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (proposal S5 in `docs/proposals/2026-12-22-standards-followups.md`; owner put it into v0.32 on 2026-12-23).
- 2026-12-23: Spec review applied: exact docs sentences, line absent on OSV failure, step 5 sentence replaced, mapping counted once in the skill, item lines unchanged.
