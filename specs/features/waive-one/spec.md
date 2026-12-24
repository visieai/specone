---
id: WAIVE-ONE
title: One waive command with a reason type; help lists commands only
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/cli/src/specone/owner.py, plugin/cli/src/specone/guard.py, plugin/cli/src/specone/metrics.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/cli.py, plugin/skills/waive/SKILL.md, plugin/skills/help/SKILL.md, plugin/skills/done/SKILL.md, plugin/skills/spec/SKILL.md, plugin/skills/fix/SKILL.md, plugin/skills/review/SKILL.md, plugin/cli/src/specone/templates/skills/, docs/schemas/findings-1.schema.json, docs/schemas/metrics-1.schema.json, docs/cli-json.md, README.md, docs/guide.md]
test: make -C ../.. test-spec SPEC=WAIVE-ONE
tests: [plugin/cli/tests/test_waive_one.py]
depends_on: [OWNER-COMMANDS, WAIVER-HUMAN, HUMAN-ONLY, HUMAN-COMMANDS, CLI-FINDINGS, SKILL-HELP, GUARD-GAPS, METRICS-BASELINE, PR-TEXT-FROM-METRICS]
last_reviewed: 2026-12-24
---

# One waive command with a reason type; help lists commands only

## Purpose

Today the owner has two commands to close a review finding without fixing
it: `/specone:waive` (with a reason) and `/specone:accept` (no reason). The
difference is hard to explain, and the record does not say why a finding
was set aside. GitHub code scanning, Dependabot, Semgrep and SonarQube all
use one "dismiss" action with a short list of reason types plus a comment.
specone does the same: one owner command, `/specone:waive`, with one of three
reason types (`false-positive`, `accepted-risk`, `wont-fix`) and the owner's
own words. `/specone:accept` goes away. Separately, `/specone:help` only
lists the commands; the one next step is shown by `/specone:status`.

## Outcome

- One owner command closes a review finding: the plugin has 2 owner skills
  (`approve`, `waive`), down from 3, and the CLI has no `findings accept`.
- Every waived finding records one of the 3 reason types: 100% of waivers
  written after this change have `waiver.type`, and every old accepted
  finding reads as `accepted-risk`, with no finding lost.
- `/specone:help` shows 0 `Next:` lines; `/specone:status` keeps exactly 1.

## Users and scenarios

- The owner sees an open blocker that is a false alarm and types
  `/specone:waive SIGNIN F2 false-positive the token is a test fixture`.
  The finding is waived, and the PR text shows "false-positive" with the
  reason.
- The owner types the old `specone findings accept SIGNIN F3`: it fails and
  names `specone findings waive SIGNIN F3 --type accepted-risk --reason <text>`.
- The owner sets aside two minor findings at once:
  `/specone:waive SIGNIN F4 F5 wont-fix the old page is removed next month`.
- A project made with an older specone has findings stored as accepted:
  they still load, count as waived and show the type `accepted-risk`.
- A user types `/specone:help` and gets the list of commands; to see what to
  do next they type `/specone:status`.

## Requirements

- When the owner waives one or more review findings, the system shall require one of
  the reason types `false-positive`, `accepted-risk` or `wont-fix` and a
  text reason, and shall store the type with the waiver.
- When a waiver is shown (findings list, `review.sarif`, pr.md, metrics),
  the system shall show its type.
- When anyone runs `specone findings accept` or `/specone:accept`, the
  system shall fail and name the waive command to use instead.
- When a stored finding has the old status `accepted`, the system shall read
  it as waived with the type `accepted-risk`.
- When the user asks for help, the system shall list the commands and no
  next step; the status command keeps the one next step.

## Acceptance criteria

### WAIVE-ONE-AC01: A waiver has a reason type and may cover several findings

- **Given** a spec with open findings of any severity
- **When** `specone findings waive <ID> <finding>... --type <type> --reason <text>`
  runs, or the owner types `/specone:waive <ID> <finding>... <type> <reason...>`
  (`specone owner waive`: the findings are the words between the spec ID and
  the first word that is a type)
- **Then** with `<type>` exactly `false-positive`, `accepted-risk` or
  `wont-fix`, each named finding is waived as today with the same type,
  reason, name and time, and its `waiver` record holds
  `type` next to `by`, `reason` and `at`; in `review.sarif` the result's
  suppression has `properties.type` with the same value and its
  `justification` is the reason as today; the `--json` output,
  `docs/schemas/findings-1.schema.json` and `docs/cli-json.md` name the field
- **And** a missing `--type`, or any other value (a different letter case
  included), exits 2, writes nothing and names the three types; owner words
  with no type word, no finding before it, or no reason after it exit 2
  with the usage `/specone:waive <ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason>`
  and write nothing
- **And** when any named finding is unknown, fixed or already waived (an old
  accepted one included, AC04), the command exits 1 naming it and waives
  none of them; a finding named twice is waived once
- **And** the advisory form `/specone:waive <advisory ID> <reason>` and
  `specone audit waive` take no type and are unchanged (30 days)

### WAIVE-ONE-AC02: The type is shown wherever a waiver is shown

- **Given** a spec with one waived finding of each type
- **When** `specone findings list <ID>` (text and `--json`) and
  `specone metrics record <ID> --json` run, and the done skill writes pr.md
- **Then** the text list shows each waived finding's type next to its
  reason; the metrics summary has `findings.by_status` with `open`, `fixed`
  and `waived`, and a new `findings.waived_by_type` with `false-positive`,
  `accepted-risk`, `wont-fix` and `untyped`, each 0 when there are none
  (`untyped` counts old waivers stored without a type, so the four add up
  to `waived`); the text list shows `untyped` as the type of such a waiver
- **And** `review_text` ends `open <o>, fixed <f>, waived <w>.`, followed,
  when `<w>` is above 0, by
  ` Waived: false-positive <a>, accepted-risk <b>, wont-fix <c>.`, with
  `, untyped <d>` before the final `.` only when `<d>` is above 0
- **And** the done skill's `## Waivers` section lists each waiver's type
  with its ID, slug, reason and who waived it;
  `docs/schemas/metrics-1.schema.json` names `waived_by_type` and keeps
  `accepted` only as an optional key for old files

### WAIVE-ONE-AC03: accept is removed with a clear message

- **Given** a project with an open finding
- **When** `specone findings accept <ID> <finding>...` runs, or the owner's
  words reach `specone owner accept`
- **Then** it exits 2, changes nothing and says the command was removed,
  naming `specone findings waive <ID> <finding>... --type accepted-risk --reason <text>`
  (for `owner accept`: `/specone:waive <ID> <finding>... accepted-risk <reason>`)
  with the typed spec ID and findings filled in
- **And** `specone findings --help` and `specone --help` no longer list
  `accept`; no refusal, `cli_command`, `owner_command` or hint the CLI
  prints names `findings accept` or `/specone:accept` (the `open_majors`
  refusal names only the waive command)

### WAIVE-ONE-AC04: Old accepted findings load as accepted-risk waivers

- **Given** a `review.sarif` written by an older specone with a finding whose
  status is `accepted` and whose `acceptance` is `{"by", "at"}`
- **When** any command reads it (`findings list`, `findings add`,
  `findings waive`, `metrics record`, the move guards)
- **Then** the finding counts as `waived`, with `waiver`
  `{"by", "at", "type": "accepted-risk", "reason": "accepted in review"}`
  taken from its `acceptance`; it never blocks a move and is never reopened,
  as before
- **And** the next write of `review.sarif` stores it in that waived form;
  nothing else in the file changes; a broken `acceptance` still gives the
  clean error of CLI-HARDENING-AC02

### WAIVE-ONE-AC05: Skills and docs name one waive command with three types

- **Given** the plugin skills, their portable copies, README.md,
  docs/guide.md and docs/cli-json.md
- **When** they are read
- **Then** `plugin/skills/accept/` does not exist and the plugin has
  exactly two owner skills, `approve` and `waive`; no skill, portable copy
  or user doc names `/specone:accept`, `findings accept` or `owner accept`
  as a command to run (saying it was removed is allowed in the CHANGELOG
  only)
- **And** the waive skill's `argument-hint` is
  `<ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason> | <advisory ID> <reason>`,
  and its body names the three types in plain words: `false-positive` (the
  finding is wrong), `accepted-risk` (it is real, and we accept the risk),
  `wont-fix` (it is real, and we will not fix it)
- **And** when a skill asks the user why a finding is not fixed, it asks for
  the type and the reason in one question, and shows the waive command with
  the type the user chose
- **And** a test checks both copies with line endings and wrapping normalized

### WAIVE-ONE-AC06: help lists commands; status keeps the next step

- **Given** the help skill and its portable copy, in a set-up project and in
  one without specone
- **When** the user runs `/specone:help` or `/specone:help all`
- **Then** it does not run `specone next`, and its reply has no `Next:`
  line and names no step to take now: it lists the main commands as
  SKILL-HELP-AC02 says (in a project without specone, after the
  explanation of SKILL-HELP-AC01), and its last line is exactly
  `` See what to do next: `/specone:status` `` (`specone-status` in the
  portable copy)
- **And** the `description` of both copies is exactly `List Specone's main
  commands. Use when the user asks what Specone can do or asks to see all
  CLI commands.`
- **And** `/specone:status` still ends with exactly one `Next:` line, as today

### WAIVE-ONE-AC07: The guard still refuses the old command

- **Given** a Claude Code session with the specone plugin
- **When** an agent's Bash call runs `specone findings accept ...` or
  `specone owner accept ...` in any form HUMAN-ONLY-AC01 matches
- **Then** the guard still denies it, and its reason names
  `/specone:waive <ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason>`
  instead of `/specone:accept`
- **And** every other guard rule is unchanged

## Constraints and non-goals

- Owner decisions 2026-12-23 (final): three reason types, as GitHub code
  scanning, Dependabot, Semgrep and SonarQube do; `accept` removed now with
  no alias; review findings never expire, only advisory waivers keep their
  30 days; help lists commands, status shows the next step.
- `--type` takes only the type; `--reason` stays the free text (`-` reads
  stdin, CLI-CORE-AC04). One waive may name several findings of one spec;
  they all get the same type and reason (owner decision 2026-12-23).
- The help skill has no next-step block: it does not run `specone next`
  and writes no `Next:` line (AC06). NEXT-ONE-STEP-AC03 and
  SIMPLE-NEXT-AC02 still say help keeps that block; they need an amend.
- Old `review.sarif` files keep loading (AC04); old `metrics.json` files with
  `by_status.accepted` stay valid; a re-run of `metrics record` on an old
  spec may rewrite its summary once.
- Not changed: the review GitHub Action's own `accepted` status for a
  resolved PR thread (FINDINGS-STORE, REVIEW-HARDEN), advisory waivers
  (WAIVER-STORE, and WAIVER-HUMAN apart from the usage text), and the shared
  next-step block in the other skills.
- Amends (each with a History line): OWNER-COMMANDS-AC01 to AC04,
  WAIVER-HUMAN-AC03, OWNER-NEXT-AC01, FLOW-TRIM-AC01, FLOW-SHIP-AC01,
  INSTALL-ANY-TOOL-AC06, CLEAR-QUESTIONS-AC05, CLI-FINDINGS-AC03,
  CLI-HARDENING-AC02, CLI-HARDENING-AC06, FINDINGS-CLOSE-AC04,
  HUMAN-COMMANDS-AC01, HUMAN-COMMANDS-AC02, HUMAN-ONLY-AC05,
  SKILL-REVIEW-AC04, SKILL-WORDING-AC04, METRICS-BASELINE-AC02,
  PR-TEXT-FROM-METRICS-AC01, SKILL-HELP-AC01, COMMAND-CONSISTENCY-AC01,
  GUARD-GAPS-AC03.
- No new dependency.

## Glossary

- **Reason type**: why a finding is set aside: `false-positive` (the
  finding is wrong), `accepted-risk` (real, risk accepted), `wont-fix`
  (real, not worth fixing).
- **Waiver**: the record of a finding set aside by the owner: who, when,
  the reason type and the reason.
- **Owner skill**: a skill only a person can start
  (`disable-model-invocation: true`, OWNER-COMMANDS-AC02).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created from the owner decisions of 2026-12-23 (one waive
  command with three reason types, accept removed, no expiry for findings,
  help lists commands only).
- 2026-12-23: Owner answers: the option is `--type`; one waive takes several
  findings with the same type and reason. Spec review: all-or-nothing for
  several findings, owner-word errors, the exact last line of help, the
  shared next-step block.
- 2026-12-23: WAIVE-ONE-AC02 amended: old waivers without a type count as `untyped` (owner, review F2).
- 2026-12-23: WAIVE-ONE-AC02 amended: review and build findings (2026-12-23): AC wording follows the owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-waive-one.md.
