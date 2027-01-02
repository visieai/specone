---
id: SECURITY-SKILL-SPLIT
title: The security skill loads fix details only for a fix
status: active
owner: akmamun
app: cli
code: [plugin/skills/security/SKILL.md, plugin/skills/security/fix.md, plugin/skills/security/triage.md, plugin/skills/security/upgrades.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/fix.md, plugin/cli/src/specone/templates/skills/specone-security/triage.md, plugin/cli/src/specone/templates/skills/specone-security/upgrades.md, plugin/cli/src/specone/templates/skill-releases.json, CHANGELOG.md]
tests: [plugin/cli/tests/test_security_skill_split.py, plugin/cli/tests/test_skill_secure.py]
depends_on: [SKILL-SECURE]
last_reviewed: 2027-01-01
---

# The security skill loads fix details only for a fix

## Purpose

The instructions of `/specone:security` are 567 lines long, far more than any
other skill. About 120 of them say how to fix a picked problem. They load on
every scan, also when nothing is found or the user wants no fix. That costs
tokens and makes the scan rules harder to follow. This change moves the fix
instructions to their own file, which loads only for a fix.

## Users and scenarios

- A user scans a clean project. The fix instructions are never loaded.
- A user picks two problems to fix. The skill reads the fix file, then works as
  today.

## Requirements

- When the user picked at least one problem to fix, the system shall read the
  fix instructions before it changes anything.
- When nothing was picked, the system shall not read the fix instructions.
- When the fix instructions move, the system shall keep every rule the security
  skill has today.

## Acceptance criteria

### SECURITY-SKILL-SPLIT-AC01: The fix instructions load only for a fix

- **Given** the security skill
- **When** its `SKILL.md` is read
- **Then** it has at most 480 lines, and its fix step says to read `fix.md` and
  follow it before any change, only when something was picked
- **And** with nothing picked it says to go on to the report or the summary, as
  today, without `fix.md`
- **And** it says that when `fix.md` cannot be read, the skill tells the user,
  fixes nothing, keeps every picked item open, and goes on to the report and
  the summary

### SECURITY-SKILL-SPLIT-AC02: No rule is lost

- **Given** the fix step and the full test suite step of v0.35.0
- **When** they are compared with the new `SKILL.md` and `fix.md`
- **Then** each of their rules is in one of the two files with the same meaning,
  and no other step changed its rules
- **And** `SKILL.md` itself still says: fix only what the user picked; start no
  fix while there are uncommitted changes; never commit or push on the fix
  branch; install nothing without the user's yes; skip install scripts and
  source builds
- **And** every pointer to a moved rule, in `SKILL.md`, `triage.md` or
  `upgrades.md`, names the file that now holds it

### SECURITY-SKILL-SPLIT-AC03: Every tool gets the new file

- **Given** the portable `specone-security` skill for other tools
- **When** a user runs `specone init --tools codex`, or init upgrades an
  unedited copy from v0.35.0
- **Then** the project has the new `SKILL.md` and `fix.md`, and every file they
  point to exists
- **And** a copy the user edited is not overwritten, as today

## Constraints and non-goals

- Text moves; no scan, question, report or waiver rule changes.
- `fix.md` follows the form of `triage.md` and `upgrades.md`.
- Existing tests that look for moved text read both files. None is removed or
  made weaker.
- Before the release the owner runs `make security-bench` once (paid). The
  targets in `docs/security.md` must still be met. The benchmark fixes nothing,
  so it does not test `fix.md`. The owner therefore also runs
  `evals/secure/06-fix-and-waive.toml` and
  `evals/secure/07-dependency-upgrade.toml` once each (paid); both must pass.
- Rejected option: move the report and summary steps too (every run with a
  finding needs them, so nothing is saved).
- No new dependency.

## Glossary

- **Portable skill**: the copy of a specone skill that `specone init` writes for
  tools other than the Claude Code plugin.
- **Waiver**: a recorded decision not to fix a problem, with the reason.
- **Install script**: code that a package runs while it is installed.
- **Source build**: building a package from its source during the install, which
  can run the package's code.

## Open questions

- [x] Does the owner also pay for one run each of the two fix evals before the
  release? Yes (owner, 2027-01-01).

## History

- 2027-01-01: Created.
- 2027-01-01: Done (full lane); change note changes/2027-01-01-security-skill-split.md.
