---
id: AUDIT-NO-FIX
title: Clear next steps for advisories with no fixed version
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-SECURE, SECURITY-NEXT, AUDIT-TRANSITIVE, SECURE-VIA-SPEC, SECURITY-CLARITY, CLEAR-QUESTIONS, AUDIT-GO-STDLIB]
last_reviewed: 2026-12-24
---

# Clear next steps for advisories with no fixed version

## Purpose

Some vulnerable packages have no fixed version yet. Today `/specone:security` only says "no fixed version published", lists the item as "watch <advisory ID>" with no command, and its `Next:` line just runs the same scan again. So a critical advisory with no fix stays open run after run, and the user gets no way to act on it. This spec gives such an advisory three choices: replace or remove the package through `/specone:fix`, fix the code around it (a mitigation, with the advisory as the bug), or waive it with the user's own reason. Every open item then has one fix command, and the `Next:` line is that command, not a rerun.

## Users and scenarios

- A developer picks a critical advisory that has no fixed version. The skill asks one question: replace or remove, mitigate, or waive. The developer picks "mitigate", and the fix flow writes a spec, a failing test and the code change.
- A developer stops before choosing. The summary lists the advisory with a `/specone:fix` command, and the `Next:` line is that command.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Open advisories with no fixed version that the security result leaves without a choice | all | 0 |
| Choices offered for each such advisory (replace, mitigate, waive with a reason) | 0 | 3 |

## Requirements

- When a picked advisory has `upgrade_to` null, the system shall ask one question with three choices: replace or remove the package, mitigate it in code, or waive it.
- When the user picks replace-or-remove or mitigate, the system shall run the fix flow with the advisory as the bug.
- When the user picks waive, the system shall ask for the reason and record the user's words as the waiver.
- When an advisory with no fixed version stays open, the system shall list it with one `/specone:fix` command, and the `Next:` line shall be the fix command of the most severe open item.

## Acceptance criteria

### AUDIT-NO-FIX-AC01: A picked advisory with no fixed version gets three choices

- **Given** `plugin/skills/security/SKILL.md` step 6 ("Dependency advisory") and its portable copy `specone-security`, and a picked `packages[]` row (one package version) where every picked advisory has `upgrade_to: null`
- **When** step 6 reaches that row
- **Then** the skill says "no fixed version published" for each such advisory and asks one question for the row, naming its advisory IDs and every app in `apps[].app`.
- **And** the choices are plain words, with no option letters (CLEAR-QUESTIONS uses letters for questions): `replace` "Replace or remove <package>", `mitigate` "Mitigate in code" and `waive` "Waive"; there is no recommended answer.
- **And** in Claude Code it is one picker question with those 3 options, none marked "(Recommended)"; elsewhere it is a lettered question with the replies `replace`, `mitigate` and `waive` and "No recommended answer" (CLEAR-QUESTIONS-AC01, AC02).
- **And** a bare `yes` never answers it; an unclear reply gets the CLEAR-QUESTIONS-AC03 re-ask, and after a second one the row stays `Not fixed: waiting for your choice`.
- **And** these questions are asked after the clean-tree check and before the first fix-flow run, up to 4 per message; when the clean-tree answer is no, the question is not asked and each such advisory becomes an open item with its AC03 command.
- **And** the `replace` choice for a row with `transitive: true` and a non-empty `via` reads "Replace or remove the parent that pulls it in (<via>)" (with `via: []` it names the package itself); for a Go `stdlib` row (AUDIT-GO-STDLIB) the skill says "no fixed Go version published", `replace` is not offered, and the question has `mitigate` and `waive` only.
- **And** a row where some picked advisories have an `upgrade_to` keeps today's upgrade or "which advisory" question (SECURITY-CLARITY-AC04) and gets no three-choice question; each of its picked advisories that stays unfixed, including those with `upgrade_to: null`, becomes an open item (AC03).
- **And** an advisory with `upgrade_to: null` is never in the upgrade plan, and nothing is installed for it in step 6.

### AUDIT-NO-FIX-AC02: Each choice is carried out safely

- **Given** the question of AC01
- **When** the user picks a choice
- **Then** on `replace` the skill loads `specone:fix` (in other tools `specone-fix`; without a Skill tool, read that skill file and follow it) with the bug "Replace or remove <package> <version>: <advisory IDs> have no fixed version", every app's `apps[].source` and `line`, and the advisory summaries, secrets masked.
- **And** on `mitigate` it loads the fix flow the same way with the bug "Mitigate <advisory IDs> in <package> <version>: no fixed version", the advisory summaries and `url`s, and the rule "change only the code that uses this package; the package stays installed".
- **And** both runs keep the code-finding rules of step 6 (SECURE-VIA-SPEC-AC01): test locally only, change only what this item needs, skip the fix flow's Finish, show `<advisory ID>: <status>` after each row.
- **And** they run after the picked code findings and before the audit branch; rows of the same package name with the same choice go in one fix-flow run.
- **And** a replacement package is a new dependency: the fix flow names it and asks the owner before adding it, and the 14-day release-age rule applies to it with no exception; when the owner declines it, that row stays `Not fixed: replacement not approved` and becomes an open item.
- **And** when the fix flow cannot write a failing test for a mitigation, the row stays `Not fixed: no local test reproduces <advisory ID>` and becomes an open item; no untested mitigation is made.
- **And** on `waive` the skill asks "Why not fix <advisory ID>? Type the reason." (CLEAR-QUESTIONS-AC05) and records one waiver per advisory ID on the row with the user's words, `by` from `git config user.name`; when that is empty, the name asked once in step 5 (asked here when not yet asked); that waiver is kept in this run's report only; it is stored for 30 days, so later runs do not ask about it until it expires, only when the owner types the command the step 9 summary shows (`/specone:waive <advisory ID> <reason>`, WAIVER-HUMAN-AC05).
- **And** a fix-flow run that fails or is stopped ends only that row, which stays `Not fixed: <reason>` (with its spec ID when it has one) and becomes an open item.
- **And** a mitigated advisory is shown in the step 9 summary as "Mitigated by <SPEC-ID>-ACnn (still open in the report)", counted apart from fixed items and from open items, and is not the `Next:` command; the SARIF report keeps it `open`, because the vulnerable version is still installed and the CLI cannot mark an advisory fixed.

### AUDIT-NO-FIX-AC03: Every open item has a fix command, and Next is that command

- **Given** step 9 ("Summary") and "## Finish" in both copies
- **When** an advisory with `upgrade_to: null` is open: not picked and not waived, or picked but left unanswered, failed or stopped
- **Then** it is listed, most severe first with the other open items, as `/specone:fix <advisory ID> in <package> <version> has no fixed version: replace, remove or mitigate (<apps[0].source>:<line>)`; with no line, the source alone.
- **And** for a Go `stdlib` row the command ends `has no fixed version: mitigate (...)`; for a row with `transitive: true` and a non-empty `via` it ends `has no fixed version: replace or remove the parent that pulls it in (<via>), or mitigate (...)`.
- **And** `<version>` is the version installed after step 6 (for a mixed row whose upgrade ran), or the original version when no upgrade ran.
- **And** the line "no fixed version yet: watch <advisory ID>" and its "no command" rule are gone.
- **And** the `Next:` line is the fix command of the most severe open item, which may be this command.
- **And** the Finish branch "When no open item has a fix command ... `/specone:security` reviews them; no fixed version yet" is gone, because every open item now has one.
- **And** with no open item, the Finish stays as it is (SECURITY-NEXT-AC01).

### AUDIT-NO-FIX-AC04: Both copies say the same

- **Given** the plugin skill and the portable copy under `plugin/cli/src/specone/templates/skills/specone-security/`
- **When** `make skills` renders the copy
- **Then** the copy equals the rendered plugin skill, with the security and fix commands named as each tool names them (`/specone:fix` in the plugin, the rendered fix skill name in the copy).
- **And** a test checks the AC01 to AC03 text in both copies, with line endings and line wrapping normalized, so a CRLF checkout on Windows passes the same test.

## Constraints and non-goals

- Skill wording only: security steps 6, 8 and 9 and "## Finish" in `plugin/skills/security/SKILL.md` and its portable copy. No CLI change, no new dependency, no schema change.
- Code facts this spec relies on (checked 2026-12-22):
  - `upgrade_to` is None when no fixed version is above the installed one, or a version cannot be compared (`plugin/cli/src/specone/audit.py:841-852`); `upgrade_to` is a required field (`docs/schemas/audit-1.schema.json:158`), so the skill never has to guess a missing value.
  - Step 6 today says "no fixed version published" and offers nothing (`plugin/skills/security/SKILL.md:224-225`); step 9 lists "no fixed version yet: watch <advisory ID>" with no command (`SKILL.md:296-298`); the Finish falls back to "`/specone:security` reviews them; no fixed version yet" (`SKILL.md:339-341`); the portable copy has the same text (`plugin/cli/src/specone/templates/skills/specone-security/SKILL.md:227`, `:300`, `:343-344`).
  - The 14-day release-age exception is only for a version that fixes the listed advisory (`SKILL.md:209-210`), so it never covers a replacement package.
  - A waiver names `F<n>` or a listed advisory ID, and one ID may be waived only once (`audit.py:1157-1162`); waivers are written only into the SARIF report (`audit.py:1283-1300`).
  - The CLI's own `next` text keeps "reviews them; no fixed version yet" (`audit.py:1572-1573`, SECURITY-NEXT-AC02, `docs/cli-json.md:431`), and a stored advisory finding keeps the fix text "no fixed version published" (`audit.py:1255`).
- Amends SECURITY-NEXT-AC01 (an advisory with no fixed version now has a fix command; the "no fix command" `Next:` fallback is removed) and SKILL-SECURE-AC05 (a picked advisory may now be waived with `waive`, not only an item that was not picked). Each gets a History line through `specone amend` and the owner's approval. The tests that pin the old text change with them: `plugin/cli/tests/test_security_next.py:290-295` (Finish fallback). `plugin/cli/tests/test_skill_secure.py:763` still finds "no fixed version published" in step 6.
- Amends AUDIT-GO-STDLIB-AC04 (draft, same batch): its "as for any package" for a stdlib row with `upgrade_to: null` now means the AC01 question with `mitigate` and `waive` only; the wording "no fixed Go version published" is kept.
- README-SECURITY-AC02 (draft, same batch) changes with this spec: an advisory with no fixed version also gets a `/specone:fix` command (replace, remove or mitigate), not "listed to watch". Its text is updated before either spec is approved.
- A mixed row (some advisories with an `upgrade_to`, some null) gets only the upgrade question, because one question per row keeps the run short; after the upgrade a re-run sees a row whose advisories all have no fix, which gets the AC01 question. Its null advisories become open items with the AC03 command.
- A mitigation is not followed by a waiver question: the advisory stays `open` in the report on purpose, because the vulnerable version is still installed; the user may waive it on a later run.
- Clarifies, does not amend, AUDIT-TRANSITIVE-AC03: its override pins `upgrade_to`, which a transitive row with `upgrade_to: null` does not have, so such a row gets the AC01 question instead.
- Fits SECURITY-CLARITY: the step 5 "Fix:" line stays "No fixed version published" (SECURITY-CLARITY-AC03), the recommended set stays every critical, high and unknown item plus every advisory with an `upgrade_to` (SECURITY-CLARITY-AC02), and such an advisory stays out of the upgrade plan (SECURITY-CLARITY-AC04). Fits CLEAR-QUESTIONS: picker or lettered form, no `Suggested:`, typed waiver reasons word for word.
- Settled unless the owner says otherwise: the three-choice question has no recommended answer, because the right choice depends on how the code uses the package, which only the owner and the fix flow can judge.
- Not changed: the CLI's `next` text, the `--issue` "How to fix" section (SECURITY-NEXT-AC02, AC03), the SARIF format and the stored finding text. They point to `/specone:security`, which now offers the choices; changing them would change the CLI output and schema.
- Corner cases:
  - Offline: when `specone audit` exits 1 in step 4, there are no advisories and no question; the existing error path applies (SECURITY-CLARITY-AC01). When OSV cannot be reached in step 8, the report is not written, so a `waive` waiver is not kept; the summary says so, as today ("The report needs the network").
  - Re-runs: a re-run asks again, unless the owner stored the waiver with the shown command (WAIVER-HUMAN); a stored waiver lasts 30 days in `.specone/audit-waivers.toml` (WAIVER-STORE), so a re-run lists it as waived and asks again only after it expires. A mitigated advisory stays listed because the vulnerable version is still installed; the user may waive it on the next run.
  - After `replace` removes the package, the step 8 audit no longer lists the advisory; a waiver that names it gets the existing "no longer lists" re-run rule (`SKILL.md:284-285`).
  - Several apps (monorepo): one question per package version, naming every app; the fix flow gets every app's source and line. Two versions of one package in two apps are two rows and two questions.
  - A package with several advisories, all with no fix: one question and one choice for the row; `waive` asks one reason per advisory ID, and one typed reason may cover the named group (CLEAR-QUESTIONS-AC05).
  - Empty input: with no picked advisory that has `upgrade_to: null`, nothing in this spec runs. An empty or bare `yes` waiver reason gets the CLEAR-QUESTIONS-AC05 re-ask.
  - Headless (`claude -p`) with no user to reply: the run ends at the first question, as CLEAR-QUESTIONS says; the row is `Not fixed: waiting for your choice`.
  - Windows: the command text has no shell syntax and shows `apps[].source` as the CLI gives it, never rebuilt; the test normalizes line endings (AC04).
- Non-goal: checking whether the vulnerable code is reachable (no data source; the mitigation fix flow reads the code), suggesting a specific replacement package, or watching for a fixed version.

## Glossary

- **No fixed version**: an advisory whose `upgrade_to` is null: no listed fixed version is above the installed one, or a version cannot be compared.
- **Mitigation**: a code change that keeps the vulnerable package but stops the project from reaching the vulnerable behavior, fixed through the fix flow with the advisory as the bug.
- **Waiver**: a recorded decision not to fix an item, with the user's typed reason, written into the SARIF report.
- **Open item**: a found item not fixed or waived in this run, listed in step 9 with its fix command.
- **Fix flow**: the `/specone:fix` skill (`specone-fix` in other tools): spec, failing test, code change.
- **SARIF report**: the `.specone/reports/secure-*.sarif` file step 8 writes.
- **Portable copy**: the rendered skill for other tools under `plugin/cli/src/specone/templates/skills/`.
- **Row**: one `packages[]` entry of `specone audit`, one package version with its advisories.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 security gap 2: advisory with no fixed version).
- 2026-12-22: Amended (owner decision 2026-12-22): AC01's three choices are the plain words `replace`, `mitigate` and `waive`, with no option letters, because CLEAR-QUESTIONS uses letters for questions.
- 2026-12-22: AUDIT-NO-FIX-AC01, AUDIT-NO-FIX-AC02 amended: Owner decision 2026-12-22: choices are the words replace, mitigate, waive
- 2026-12-23: To be changed by WAIVER-STORE (draft): AC02 (the `waive` choice is stored for 30 days, so the "Re-runs ... asks again" corner case no longer holds). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: AUDIT-NO-FIX-AC02 amended by WAIVER-STORE (built): advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days; the `waive` choice is stored, and the Re-runs corner case now says a re-run asks again only after expiry.
- 2026-12-23: AUDIT-NO-FIX-AC02 amended: WAIVER-STORE: advisory waivers stored for 30 days in .specone/audit-waivers.toml
- 2026-12-23: Expected outcome section added with its measures (release audit); no AC text changed.
- 2026-12-23: To be amended by WAIVER-HUMAN (draft): AUDIT-NO-FIX-AC02's `waive` choice is kept in the report only; it is stored for 30 days only when the owner types the shown `/specone:waive` command. Its "Re-runs" corner case changes with it. AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: AUDIT-NO-FIX-AC02 amended: WAIVER-HUMAN: the waive choice is kept in the report only; it is stored for 30 days only when the owner types the shown command (AC02, Re-runs corner case)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-audit-no-fix.md.
