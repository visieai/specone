---
id: DRIFT-CHECK
title: Review flags drift in other specs' ACs
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/cli/src/specone/map.py, docs/schemas/findings-scope-1.schema.json, docs/schemas/findings-1.schema.json, docs/cli-json.md, plugin/agents/reviewer-spec-compliance.md, plugin/skills/review/SKILL.md, plugin/skills/review/findings.md, plugin/cli/src/specone/templates/skills/]
test: make -C ../.. test-spec SPEC=DRIFT-CHECK
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, CLI-MAP, SKILL-REVIEW, REVIEW-SCOPE, SPEC-AMEND, FINDINGS-CLOSE]
last_reviewed: 2026-12-24
---

# Review flags drift in other specs' ACs

## Purpose

A change for one spec often edits files that other specs own. The change can make another spec's approved AC text untrue, while that spec's tests still pass or were updated alongside. Today nobody looks for this until a release or end review: in v0.32 the end review found several AC texts that no longer matched the code, and each needed an amend late in the batch. This spec makes the review step list the other specs whose files the change touches, with their ACs, and has the spec-compliance reviewer record a finding for each AC whose text no longer matches. The finding does not block; the owner decides to amend that AC or revert the change (owner decision: review finding). Expected outcome: AC drift is found in the review of the commit that caused it. Measure: AC-text mismatches first found at the end or release review of the next batch (v0.32: several, amended late); target 0, with each drift found as a `drift_ac` finding in the review of the causing spec.

## Users and scenarios

- Spec B's change edits `findings.py`, which spec X owns: B's review lists X and its ACs, and the reviewer records "X-AC03 no longer matches: it says ..., the code now ...".
- The owner picks "amend X-AC03" (a later `specone amend` after approval) or "revert" (fix mode in B).
- B's change touches no other spec's files: nothing new is listed, and the review runs as today.

## Requirements

- When `findings scope` lists kept files that other specs own, the system shall list those specs, the files and their ACs.
- When the spec-compliance reviewer finds another spec's AC text no longer true for the change, the system shall record it as a non-blocking finding that names that AC.

## Acceptance criteria

### DRIFT-CHECK-AC01: The scope lists other specs whose files the change touches

- **Given** spec B and kept files (REVIEW-SCOPE-AC02) that another spec X owns: X's `code` or `tests` entries match the file (as `specone map` matches), or the file's current content names one of X's AC IDs
- **When** `specone findings scope B --json` runs without `--task` and `--full`
- **Then** the new list `other_specs` holds one entry per such X, sorted by ID: `{"id", "file", "files", "acs"}`, where `file` is X's `spec.md`, `files` the matched kept files, and `acs` the AC IDs and titles of X
- **And** `acs` holds X's ACs named in the diff hunks of the matched files (changed and context lines); when the hunks name none, those named anywhere in the matched files; when the files name none, all of X's ACs
- **And** files in the specs folder (`spec.md`, `design.md` and other spec files) are never matched, so an amend's History line in X's `spec.md` lists nothing
- **And** only specs with approved ACs are listed (an `approval` in their state, or `status: active`); B, cancelled, `deprecated`, draft and `spec_review` specs are never listed
- **And** with no such X, `other_specs` is empty and the text is as today; else the text adds the line `other specs touched: <IDs>`
- **And** secret files are never opened and never matched by content

### DRIFT-CHECK-AC02: The reviewer records drift as a non-blocking finding

- **Given** a scope with a non-empty `other_specs`
- **When** the review step runs the spec-compliance lens
- **Then** the review skill gives the reviewer `other_specs`, and the reviewer agent (`plugin/agents/reviewer-spec-compliance.md` and its placed copy) checks the diff against each listed AC, reading the text of only those ACs
- **And** for each AC whose text the change makes untrue, it reports a finding with `drift_ac` set to that AC ID, severity `minor`, a summary that quotes what the AC says and what the code now does, and the slug `drift-<ac-id-lower>`
- **And** `specone findings add` accepts `drift_ac` only with lens `spec-compliance`, severity `minor` or `nit`, and an AC ID of another spec of the project (not B); anything else is rejected with exit 1 and an error naming `drift_ac`
- **And** a `drift_ac` finding never blocks a move: it is never a blocker or major (CLI-FINDINGS-AC03)

### DRIFT-CHECK-AC03: The owner decides amend or revert

- **Given** an open finding with `drift_ac`
- **When** the review step's **Decide** part runs
- **Then** it is never fixed without asking: the owner is asked "<id>: <drift_ac> no longer matches. Amend <drift_ac>, or revert the change? Recommended: <one, with a reason>"
- **And** on "amend", the skill edits that AC's text to match the code and runs `specone amend <other ID> --note -` (SPEC-AMEND-AC01), which sends the other spec to the owner for approval; on "revert", the finding goes to fix mode as any fix
- **And** a later spec-compliance run of B that does not report it marks it fixed when its file changed (FINDINGS-CLOSE-AC02) or when the text of its `drift_ac` changed since it was last reported (the AC hash, stored with the finding); otherwise it stays open with the reason `file unchanged` (FINDINGS-CLOSE-AC01)

## Constraints and non-goals

- Proofs stay at least as strong: this spec only adds a list and a finding; no guard, test run or review is removed. A `drift_ac` finding cannot block, by the owner's decision; the owner still sees each one.
- `other_specs` lists IDs and titles only, to keep tokens low; the reviewer reads the full text of the listed ACs only.
- A shared file owned by many specs lists them all; the `acs` filter by citation keeps each list short.
- Amends CLI-FINDINGS-AC01 (a finding may carry the optional field `drift_ac`, checked as AC02 says) and FINDINGS-CLOSE-AC01 (a `drift_ac` finding also closes when that AC's text changed, AC03). Each gets a History line; the amend applies only through `specone amend` after approval (D0034).
- Similar tools: git and GitHub CODEOWNERS ask an owner to review changes to owned paths; Spec Kit's analyze step and Kiro's steering check spec-to-code consistency; OpenSpec keeps change deltas against current specs. specone reuses its own `map` ownership and AC citations.
- Non-goal: blocking on drift, or changing the other spec automatically.
- Non-goal: checking specs a change does not touch.
- No new dependency.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **Drift**: an approved AC whose text no longer matches the code after another spec's change.
- **Other spec**: a spec, other than the one under review, whose files the change touches.
- **`drift_ac`**: an optional finding field naming the other spec's AC that drifted.

## Open questions

## History

- 2026-12-23: Created (owner: all 8 improvements in v0.32).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-drift-check.md.
