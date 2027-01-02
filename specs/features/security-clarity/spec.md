---
id: SECURITY-CLARITY
title: A security result anyone can read and act on
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-SECURE, AUDIT-MAJOR, AUDIT-TRANSITIVE, SECURITY-NEXT, CLEAR-QUESTIONS]
last_reviewed: 2026-12-24
---

# A security result anyone can read and act on

## Purpose

`/specone:security` finds the right things, but the result is hard to act on for someone who is not a security engineer. Its list uses specone's own levels (blocker, major, minor, nit), while the advisories it links to say critical, high, medium and low. Each item is one line that says what is wrong but not why it matters or what the fix does. The user sees the whole list before knowing how bad it is, and step 6 asks one upgrade question per package. This spec changes only what the user sees and how upgrades are asked, as Snyk, Dependabot, Semgrep and Trivy do: a summary first, standard severity words, a "why it matters" and a "fix" line per item, and one upgrade plan for all non-major upgrades.

## Users and scenarios

- A developer runs `/specone:security` and knows from the first line how bad it is.
- With 4 vulnerable packages, one of them a major upgrade, the user answers at most 2 upgrade questions: one `yes` for the plan, and the major upgrade alone.

## Requirements

- When the security skill shows its list, the system shall first show one summary line with counts by severity for code findings and for vulnerable packages.
- When the security skill shows a finding or advisory, the system shall use the severity words critical, high, medium and low, and add one "why it matters" line and one "fix" line.
- When the dependency check could not run, the system shall say so in the summary line and never report "no vulnerable packages".
- When several non-major upgrades are picked, the system shall show them as one plan that one `yes` accepts.
- When an upgrade is a major-version upgrade, the system shall ask it alone, with its release-notes warning and no recommended answer.

## Acceptance criteria

### SECURITY-CLARITY-AC01: A summary line comes first

- **Given** `plugin/skills/security/SKILL.md` steps 4 ("Dependencies") and 5 ("One list, user picks") and its portable copy `specone-security`
- **When** the skill shows the result
- **Then** step 4 shows no advisory line; it only collects the audit result, and every advisory is first shown in the step 5 list after the summary line.
- **And** the first line of the list counts code findings and vulnerable packages by shown severity, in the form "3 code issues (1 critical, 2 high) and 4 vulnerable packages (2 high, 2 medium)."
- **And** the vulnerable-package count is the number of `packages[]` rows (one per package version).
- **And** each row is counted at the highest shown severity of its advisories, in the order critical, high, unknown, medium, low.
- **And** a severity with count 0 is left out of the brackets.
- **And** with none of one kind it says "no code issues" or "no vulnerable packages (<checked> dependencies checked)".
- **And** with nothing found it says "No code issues and no vulnerable packages found (<checked> dependencies checked)." and asks no "Which should I fix?" question.
- **And** with `checked` 0 and no code issue the line is "No code issues found. No dependency manifest was checked."; with code issues, "No dependency manifest was checked." replaces the package count.
- **And** when `not_checkable[]` or `warnings` is not empty, the summary line ends with "; <k> dependencies not checked, <w> warnings (listed below)", and those items are listed, also when nothing was found.
- **And** when `specone audit` exits 1 for any reason (offline, a bad `[audit] public_registries` or `GOPRIVATE` value, an unexpected OSV answer), the step 4 error path first shows "<n> code issues (<counts>); the dependency check could not run: <the CLI's error>".
- **And** with no code issue that line is "No code issues; the dependency check could not run: <the CLI's error>"; it never says "no vulnerable packages".
- **And** on that path the skill then lists the code findings, asks no "Which should I fix?" question, fixes nothing and goes to step 9, as today.

### SECURITY-CLARITY-AC02: Standard severity words in what the user sees

- **Given** the same steps
- **When** an item is shown, in the list, the summary line or the step 9 open-item list
- **Then** a code finding shows blocker as critical, major as high, minor as medium and nit as low, by the one mapping that step 5 states once (SEVERITY-ONE-AC03).
- **And** an advisory shows its own `severity.level` (critical, high, medium, low); a missing or `unknown` level shows as "unknown", ordered and counted next to high.
- **And** specone's level is not shown next to the word on an item line, the summary line or an open-item line; only the mapping line of step 5, and the `Levels: ` line step 9 shows after the report path, show both scales together (SEVERITY-ONE).
- **And** the list is ordered critical, high, unknown, medium, low.
- **And** the recommended set of "Which should I fix?" is every critical, high and unknown item plus every advisory with an `upgrade_to`.
- **And** the picker set CLEAR-QUESTIONS-AC01 calls "Only blockers and majors" is shown as "Only critical, high and unknown" and holds those items (unknown counted as major before).
- **And** the findings sent to `specone audit --sarif`, the SARIF levels and the levels that `/specone:status` and code review show stay as they are.

### SECURITY-CLARITY-AC03: Each item says why it matters and what the fix does

- **Given** the same steps
- **When** an item is shown
- **Then** it keeps its first line `<F-number or advisory ID> <severity> <file>:<line> <summary>`, secrets masked, with `(via <names>)` for a transitive advisory.
- **And** it adds one line "Why it matters: <plain words>" and one line "Fix: <what the fix changes>".
- **And** the words come only from the finding and the advisory summary, never a new claim, and never quote a secret value.
- **And** when the advisory has no summary, the line is "Why it matters: see <url>" with the advisory's `url`.
- **And** for a direct advisory with an `upgrade_to` the fix line is "Upgrade <package> to <upgrade_to>", marked "(major)" when `upgrade_major` is `true`.
- **And** for a package with several advisories the fix line uses `packages[].upgrade_to`; when that is null it says "No single version fixes all; each advisory's own fix is asked in step 6".
- **And** for a transitive row with a non-empty `via` it is "Upgrade a parent (<via>) or pin <package> to <upgrade_to> with an override"; with `via: []` it is "Pin <package> to <upgrade_to> with an override".
- **And** with `upgrade_to: null` it is "No fixed version published".
- **And** `not_checkable[]` items, `warnings` and the project-wide note for a path scan are shown as today.

### SECURITY-CLARITY-AC04: One upgrade plan for non-major upgrades; each major alone

- **Given** step 6 ("Dependency advisory") with picked advisories on direct packages
- **When** the skill asks about the upgrades
- **Then** it shows one plan: a table with app, package, from, to and advisory IDs, one row per `packages[]` row (package version) per app, the app taken from the advisories' `apps[].app`.
- **And** the plan holds every picked upgrade whose `upgrade_major` is not `true`, using `packages[].upgrade_to` for a package with several advisories; an unknown-severity upgrade is in it like a high one.
- **And** it says once that these may skip the 14-day release-age rule only because they fix the listed advisories.
- **And** it asks one question with the replies `yes` (recommended), `no` and `yes except <package> ...`.
- **And** in Claude Code the picker offers "Install all (Recommended)", "Skip some" (followed by one text question listing the packages) and "None".
- **And** an excepted name not in the plan gets the CLEAR-QUESTIONS-AC03 re-ask; excepting every row counts as `no`.
- **And** on `no`, or for an excepted package, nothing is installed and its advisory stays an open item with its fix command (SECURITY-NEXT-AC01).
- **And** the plan's installs run one by one in table order; when one fails, its error is shown and the remaining rows still run.
- **And** a failed install's advisory stays an open item with "Not fixed: install failed" and its fix command.
- **And** a transitive row keeps its own question (two choices with a non-empty `via`, yes/no with `via: []`, AUDIT-TRANSITIVE-AC03) in the CLEAR-QUESTIONS format and is not in the plan.
- **And** each upgrade with `upgrade_major` `true` is asked after the plan and after every transitive question, in its own message, with its major-version and release-notes warning and no recommended answer, as today.
- **And** with only major upgrades there is no plan question; with one non-major upgrade the plan has one row.
- **And** an advisory with `upgrade_to: null` is not in the plan and keeps today's handling.
- **And** a package whose `packages[].upgrade_to` is null is not in the plan; it keeps today's "which advisory" question, asked after the plan.
- **And** with 4 picked direct packages, one major and none with a null `packages[].upgrade_to`, the user is asked at most 2 upgrade questions.
- **And** `upgrade_to` and `upgrade_major` come only from the CLI, and the install commands per manager do not change.

## Constraints and non-goals

- Skill wording only (security steps 4, 5, 6 "Dependency advisory" and 9, and the portable copy); no CLI change; the SARIF report, the stored finding levels, the upgrade commands, the 14-day release-age exception and `upgrade_to` stay as they are. No new dependency.
- Questions use the CLEAR-QUESTIONS format (picker in Claude Code, lettered text elsewhere).
- The portable copy equals the plugin skill as `make skills` renders it (CLEAR-QUESTIONS-AC02); waiver reasons stay the user's own words (CLEAR-QUESTIONS-AC05, SKILL-SECURE-AC05).
- Settled at approval unless the owner says otherwise (v0.32 plan, Open choices): the standard word alone, no specone level next to it; `/specone:status` and code review findings keep specone's levels.
- Settled in the v0.32 spec review: the plan has one row per package version per app, because the same package can sit in two apps with different managers and versions; a non-major upgrade with unknown severity is in the plan by default, like high, because an unknown rating is treated as serious.
- Not covered: transitive rows in the plan (each needs the owner's choice of parent or override, so it cannot be accepted with one `yes`); a per-finding risk score (no data source for it).
- Amends AUDIT-MAJOR-AC02 (an upgrade with `upgrade_major` `false` or `null` is no longer asked one question per package but in one plan), SKILL-SECURE-AC03 (the shown severity is the standard word) and the CLEAR-QUESTIONS-AC01 set label "Only blockers and majors" (AC02); each gets a History line through `specone amend` and the owner's approval.
- Non-goal: changing which findings are reported or how advisories are checked.

## Glossary

- **Shown severity**: the word the user sees (critical, high, medium, low, unknown); the stored finding level (blocker, major, minor, nit) does not change.
- **Upgrade plan**: one table of every picked non-major direct upgrade, accepted with one `yes`.
- **Code issue (code finding)**: a finding from the code scan, numbered `F1`, `F2`, ...
- **Advisory**: one OSV record in `specone audit`'s `advisories[]` for a package version.
- **Direct package**: a dependency the project's manifest names itself.
- **Transitive row**: an advisory or package with `transitive: true`, pulled in by another package.
- **Non-major upgrade**: an upgrade whose `upgrade_major` is `false` or `null`.
- **Open item**: a found item not fixed or waived in this run, listed in step 9 with its fix command.
- **14-day release-age rule**: the rule to install only package versions released at least 14 days ago (D0013, D0019).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Show specone's level next to the standard word?: no, the standard word alone (v0.32 plan, Open choices).
- [x] Does `/specone:status` use the same words for code review findings?: no, review findings keep specone's levels (proposal 2026-12-22-security-report-clarity.md).
- [x] One plan row per app or per package version across apps?: one row per package version per app, with an app column (AC04).
- [x] A non-major upgrade with unknown severity: in the plan or asked alone?: in the plan by default, like high (AC04).

## History

- 2026-12-22: Created (v0.32 plan item A2).
- 2026-12-22: Spec review applied: step 4 in scope; offline, `checked` 0 and warning summaries; package count by `packages[]` row; unknown in the fix sets; fix lines for transitive and multi-advisory packages; plan picker, failures and order; AC05 dropped (moved to AC04 and Constraints).
- 2026-12-23: To be changed by SEVERITY-ONE (AC02: step 5 states the full mapping once; step 9 shows it after the report path; item lines keep the standard word alone); pending owner approval.
- 2026-12-23: Amended by AUDIT-SAFE-INSTALL-AC04: AC04's "the install commands per manager do not change" no longer holds for Node; npm, pnpm and yarn installs add `--ignore-scripts` (yarn 2 or later `--mode=skip-build`). AC text unchanged.
- 2026-12-23: SECURITY-CLARITY-AC02 amended: SEVERITY-ONE: step 5 states the one severity mapping line and step 9 shows it after the report path; item lines keep the standard word alone
- 2026-12-24: Done (full lane); change note changes/2026-12-24-security-clarity.md.
- 2026-12-25: Amended by SECURITY-HARDEN-AC07: SECURITY-CLARITY-AC01: `Top fix:` comes last on the summary line, after the not-checked suffix or after the CLI's error. AC text unchanged.
- 2026-12-27: Amended by OWNER-INPUT-AC04: SECURITY-CLARITY-AC02: the recommended set is shown as the Fix rows of one triage plan, with the same members; every upgrade-specific question stays separate. AC text unchanged.
- 2027-01-02: Amended by DEPRECATED-UPGRADE-AC02: SECURITY-CLARITY-AC04: an upgrade to a version npm marks as deprecated leaves the plan, is asked alone with no recommended answer, and does not count in "at most 2 upgrade questions". AC text unchanged.
