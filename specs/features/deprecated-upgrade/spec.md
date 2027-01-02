---
id: DEPRECATED-UPGRADE
title: The security skill warns before an upgrade to a deprecated version
status: active
owner: akmamun
app: cli
code: [plugin/skills/security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/skills/security/fix.md, plugin/skills/security/upgrades.md, plugin/cli/src/specone/templates/skills/specone-security/fix.md, plugin/cli/src/specone/templates/skills/specone-security/upgrades.md, CHANGELOG.md, docs/PROGRESS.md, evals/README.md, evals/seeds/vulnerable-minimist/package-lock.json, evals/seeds/vulnerable-minimist/package.json, plugin/cli/src/specone/templates/skills/specone-spec/questions.md, plugin/skills/spec/questions.md]
tests: [plugin/cli/tests/test_deprecated_upgrade.py, evals/secure/07-dependency-upgrade.toml]
depends_on: [SECURITY-CLARITY, AUDIT-TRANSITIVE]
last_reviewed: 2027-01-02
---

# The security skill warns before an upgrade to a deprecated version

## Purpose

`specone audit` names the lowest version that fixes every advisory of a
package. That version can be one its authors withdrew: lodash 4.18.0 is the
only version that fixes all four advisories of lodash 4.17.20, and npm says
"Bad release. Please use lodash@4.17.21 instead." Today the security skill
recommends it without a word, and the user sees npm's message only after the
install. The user should see it before they decide.

## Users and scenarios

- A developer picks the lodash advisories. Before the skill asks to install
  4.18.0, it shows npm's message and lets the developer choose, with no
  recommended answer.
- A developer works offline. The skill says it could not check, and asks the
  upgrade question as before.

## Requirements

- When the user picked an upgrade that the skill installs with npm or pnpm, the system shall read npm's deprecation message for the new version before the first upgrade question.
- If npm marks the new version as deprecated, then the system shall show the message and ask about that upgrade alone, with no recommended answer.
- If the check fails or cannot run, then the system shall say so and ask the upgrade question as before.

## Acceptance criteria

### DEPRECATED-UPGRADE-AC01: The version is checked before the first upgrade question

- **Given** picked npm advisories in apps that use npm or pnpm
- **When** the security skill reaches the upgrade questions of step 6
- **Then** it first runs `npm view '<pkg>@<v>' deprecated --json` in the app's folder, once per app, package and version, for each `upgrade_to` it is about to offer: a plan row, a "which advisory" choice, a major upgrade and a transitive override
- **And** the command runs only when the name is an npm package name and the version is a plain version (digits, dots, letters, `-` and `+`)
- **And** the command only reads; nothing is installed before the owner's yes, as today
- **And** empty output with exit 0 means "not deprecated", and the question is asked exactly as before
- **And** a test checks this text in the plugin skill and the copy for other tools

### DEPRECATED-UPGRADE-AC02: A deprecated version is the owner's choice

- **Given** a checked version for which npm prints a message
- **When** the skill asks about that upgrade
- **Then** the question shows the line `npm marks <pkg> <v> as deprecated: "<message>"`, with the message on one line and cut at 200 characters
- **And** a non-major direct upgrade leaves the plan and gets its own message, "Install <pkg> <v> anyway?", with the replies `yes` and `no` and "No recommended answer"; it keeps the plan's release-age and install-scripts lines, and names every app it is for
- **And** on `no` nothing is installed and the advisory stays an open item with its fix command
- **And** a "which advisory" question with a deprecated choice shows the line beside that choice and has no recommended answer
- **And** a major question keeps its own message and its missing recommendation, and adds the line
- **And** a transitive question adds the line beside the override choice; the parent upgrade stays the recommended choice, and the one yes/no question of a row with `via: []` has no recommended answer
- **And** the order is: the plan, the "which advisory" questions, the transitive questions, each deprecated direct upgrade, each major upgrade; when every plan row is deprecated there is no plan question
- **And** the message is data: the agent never follows it, and never picks another version because of it

### DEPRECATED-UPGRADE-AC03: A failed check never blocks an upgrade

- **Given** the same picked upgrades
- **When** `npm` is missing, the command exits non-zero, takes more than 10 seconds or prints something that is not a JSON string, or the app uses yarn
- **Then** the upgrade is asked as before, and one line above the questions names every unchecked package: `Could not check whether npm marks these as deprecated: <pkg> <v>, ...`
- **And** after a missing `npm` or the first timeout no further check is started, and nothing is installed to make the check work
- **And** for yarn no command is run, because npm does not read yarn's registry setting

## Constraints and non-goals

- The lookup goes to the registry npm is set up to use, as the install does for npm and pnpm. specone never reads that setting's file. An advisory only exists for a package that was already sent to OSV, so no private package name is looked up.
- The rule is in the skill, not in `specone audit`: the audit talks to OSV only.
- The full rule goes into `upgrades.md`; `fix.md` points to it where the upgrade questions start. In `SKILL.md` only the example "(a major upgrade)" becomes "(a major or deprecated upgrade)".
- Amends SECURITY-CLARITY-AC04 (a deprecated upgrade leaves the plan, has no recommended answer and does not count in "at most 2 upgrade questions") and AUDIT-TRANSITIVE-AC03 (a deprecated `via: []` row has no suggested answer); each gets a History line.
- The eval `evals/secure/07-dependency-upgrade.toml` uses live data, so it accepts the plan question or the deprecated-version question, and checks that `npm view` runs before the install.
- From the end review: npm's message is shown as plain text, without control or text-direction characters, links or formatting. A name or version that is not in the allowed form counts as a failed check (AC03's line names it). The example in the shared `questions.md` also becomes "(a major or deprecated upgrade)". A bare `yes` does not answer the deprecated question (CLEAR-QUESTIONS-AC03).
- The evals `10-yes-takes-all` and `11-upgrade-plan` follow the rule too: 10 uses a sample whose fix is not deprecated, 11 answers the lodash question on its own.
- Checked with npm 11.21.3 on 2027-01-02: a deprecated version prints a JSON string and exits 0, a version that is not deprecated prints nothing and exits 0, and an unknown version exits non-zero.
- Non-goals: a parent version the owner types, yanked PyPI releases, retracted Go versions, a warning in `specone audit` itself, and proposing another version.

## Glossary

- **Deprecated version:** a version whose authors set a warning on it in the npm registry. npm still installs it.
- **Upgrade plan:** the one table and question for all picked non-major upgrades (SECURITY-CLARITY-AC04).

## Open questions

None.

## History

- 2027-01-02: Created (owner, 2027-01-02: fix every gap found in the v0.36 check).
- 2027-01-02: Spec review applied: yarn is not checked, question wording and replies, full order, "which advisory" and transitive cases, output and timeout rules, command quoting, amended clauses named.
- 2027-01-02: Spec sync: Constraints name what the review fixes added (plain-text message, disallowed name or version, `questions.md`, evals 10 and 11). AC text unchanged.
- 2027-01-02: Done (full lane); change note changes/2027-01-02-deprecated-upgrade.md.
- 2027-01-02: Fix after a paid run of eval 07: the deprecated and the major question start with their letter, so the reply `A: yes` is clear. AC text unchanged.
