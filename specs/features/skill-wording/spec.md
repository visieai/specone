---
id: SKILL-WORDING
title: Skill wording: portable references, stdin rule, verify and done text, requirement check
status: active
owner: akmamun
app: cli
code: [plugin/agents/spec-reviewer.md, plugin/cli/src/specone/templates/skills/specone-done/SKILL.md, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-fix/references/test-writer.md, plugin/cli/src/specone/templates/skills/specone-implement/SKILL.md, plugin/cli/src/specone/templates/skills/specone-init/SKILL.md, plugin/cli/src/specone/templates/skills/specone-plan/SKILL.md, plugin/cli/src/specone/templates/skills/specone-review/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/references/spec-reviewer.md, plugin/cli/src/specone/templates/skills/specone-verify/SKILL.md, plugin/cli/src/specone/templates/skills/specone-verify/failures.md, plugin/skills/done/SKILL.md, plugin/skills/fix/SKILL.md, plugin/skills/implement/SKILL.md, plugin/skills/init/SKILL.md, plugin/skills/plan/SKILL.md, plugin/skills/review/SKILL.md, plugin/skills/security/SKILL.md, plugin/skills/spec/SKILL.md, plugin/skills/verify/SKILL.md, plugin/skills/verify/failures.md, specs/features/skill-done/spec.md, specs/features/skill-spec-review/spec.md]
tests: []
depends_on: [SKILL-SPEC-REVIEW, SKILL-DONE, SKILL-VERIFY, SKILL-FIX, PLUGIN-BASE]
last_reviewed: 2026-12-24
---

# Skill wording: portable references, stdin rule, verify and done text, requirement check

## Purpose

Several skill texts disagree with each other or with the CLI. The portable
`fix` skill names a reference file it never ships. The rule for free text
says everything quoted goes on stdin, while the skills put fixed notes like
`"start"` on the command line. Verify says "Both are null" without naming the
two commands. Done checks open blockers early but not open majors, which the
done guard also refuses. The spec reviewer never checks that every
Requirement has an AC. This spec fixes those texts. It changes no CLI
behaviour and adds no dependency.

## Users and scenarios

- A user of another AI tool runs the portable `specone-*` skill copies.
- An agent follows the verify and done skills.
- A spec reviewer checks a new draft.

## Requirements

- When a skill copy names a reference file, the copy shall contain it.
- When a skill tells the agent where free text goes, the rule shall match
  the commands the skills show.
- When verify finds no test command, it shall name both commands it looked
  for.
- When done starts, it shall stop on open major findings before it writes
  anything.
- When the spec reviewer checks a draft, it shall check that every
  Requirement is covered by an AC.

## Acceptance criteria

### SKILL-WORDING-AC01: Portable references exist

- **Given** each portable `specone-*` skill copy
- **When** its `.md` files name `references/<file>`
- **Then** that file exists in the same copy, including
  `specone-fix/references/test-writer.md`

### SKILL-WORDING-AC02: One stdin rule

- **Given** the shared free-text block in every skill
- **When** it says what goes on stdin
- **Then** it says a fixed literal note (such as `"start"`) may stay on the
  command line, and text from a user, a file, an agent or a `<placeholder>`
  goes on stdin
- **And** no skill shows a `<placeholder>` inside a quoted option value

### SKILL-WORDING-AC03: Verify names both test commands

- **Given** verify step 1 and `plugin/skills/verify/failures.md`
- **When** neither test command is set
- **Then** the text names both: the spec's front matter `test` and the app's
  `test`, in place of "Both are null"

### SKILL-WORDING-AC04: Done stops early on open majors

- **Given** a spec in `verifying` with an open major finding
- **When** done step 0 runs
- **Then** it reads `specone findings list <ID> --json`, writes nothing,
  names each open major's ID, says to fix it in the review step or close it
  with `findings waive`, and returns `refused`
- **And** accepted and waived majors, and a spec with no `review.sarif`, do
  not stop it

### SKILL-WORDING-AC05: Requirements covered

- **Given** `plugin/agents/spec-reviewer.md`
- **When** it lists its checks
- **Then** one check says every Requirement must be covered by at least one
  AC (its trigger in the Given or When, its result in the Then)
- **And** a Requirement with no AC is a finding with `ac: null` and check
  `scope`, whose suggestion is the missing AC or the Requirement to drop

## Constraints and non-goals

- No CLI behaviour change. AC01 is fixed by naming the file in the `fix`
  skill the same way the other skills do, so the generator copies it; the
  copies are regenerated with `make skills`.
- The spec reviewer's return format stays the same (no new `check` value).
- Tests check the text only (`plugin/cli/tests/test_skill_*.py`,
  `test_tools.py`); no paid evals.
- Not done: stripping `argument-hint` from portable copies (an approved
  PLUGIN-BASE constraint defers it until a tool is seen rejecting it).
- Changes approved ACs: SKILL-SPEC-REVIEW-AC01 (one more check) and
  SKILL-DONE-AC01 (done stops earlier on open majors). They need the owner's
  re-approval (D0034); each gets a History line.

## Glossary

- **Portable copy:** the `specone-*` skill folders generated for AI tools
  other than Claude Code.
- **Quoted option value (AC02):** the value of one of the six free-text
  options (`--note`, `--question`, `--spec-finding`, `--title`, `--reason`,
  `--summary`) in a command the agent runs (owner, 2026-12-12).
- **Open major:** a review finding of severity `major` that is not fixed,
  accepted or waived; the done guard refuses while one exists.

## Open questions

## History

- 2026-12-12: Created from the v0.21.0 plan (owner: "all fixes go into 21");
  the implementer items moved to IMPLEMENTER-WORDING after spec review.
- 2026-12-12: Done (full lane); change note changes/2026-12-12-skill-wording.md.
- 2026-12-23: SKILL-WORDING-AC04 amended: WAIVE-ONE: findings accept removed
- 2026-12-24: Done (full lane); change note changes/2026-12-24-skill-wording.md.
