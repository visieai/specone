---
id: AC-HASH-FULL
title: Hash every line of an AC clause
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/workflow.py, docs/cli-json.md, docs/schemas/state-1.schema.json, docs/schemas/approve-1.schema.json]
tests: [plugin/cli/tests/]
test: make -C ../.. test-spec SPEC=AC-HASH-FULL
depends_on: [CLI-APPROVE, SPEC-AMEND, LEGACY-BASELINE, CLI-WORKFLOW]
last_reviewed: 2026-12-24
---

# Hash every line of an AC clause

## Purpose

When the owner approves a spec, specone stores a hash (a fingerprint) of each acceptance criterion (AC). If an AC changes later, the hash no longer matches, and specone stops the work until the owner approves again. Today the hash covers only an AC's heading and the lines that start with Given, When, Then, And or But. Many clauses wrap onto a second or third line, and those lines are not hashed. So an agent can change the end of a clause, and nobody is asked to approve it. This spec makes new approvals hash each whole clause. Approvals that already exist keep the old check until their spec is next approved, so nothing turns stale on upgrade.

## Users and scenarios

- The owner approves a spec. Later an agent edits the wrapped second line of a Then clause. `specone validate` reports `approval_stale` for that AC, and the change needs the owner's approval.
- A project upgrades specone. Its approved specs keep their approvals; none turns stale because of the new hash.
- The owner approves an amended spec again. From then on its approval uses the new hash.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| ACs in this repo whose wrapped lines a new approval hashes (counted 2026-12-23: 302 ACs in 92 of 186 specs) | 0 of 302 | 302 of 302 |
| Existing approvals that turn stale only because specone was upgraded | not applicable | 0 |
| ACs without wrapped lines whose hash changes on re-approval | not applicable | 0 |
| New commands added | 0 | 0 |

## Requirements

- When the owner approves a spec, the system shall hash each whole clause of each AC and record hash version 2.
- When a line of a clause in an AC approved with version 2 changes, the system shall report the approval as stale.
- While an approval has no hash version, the system shall check it with the old rule.
- If an approval's hash version is unknown, the system shall report the approval as stale.
- When a move to `spec_review` clears an approval, the system shall keep its hash version with its per-AC hashes.

## Acceptance criteria

### AC-HASH-FULL-AC01: New approvals record hash version 2

- **Given** a spec in `spec_review` with an AC that has a Then line followed by an indented continuation line
- **When** `specone approve <ID> --by <name> --json` runs
- **Then** the state file's `approval` has `hash_version: 2`, and its `hash` and `ac_hashes` are computed with the clause rule (Glossary), so they differ from the version 1 hashes of the same text
- **And** `specone approve --pr` and `specone approve --baseline` write `hash_version: 2` in the same way, and the approval in the `--json` output shows it

### AC-HASH-FULL-AC02: Any edit inside a clause makes a version 2 approval stale

- **Given** an approved spec with `hash_version: 2` whose AC has a Then clause wrapped onto two more lines, the last one a nested list item (`  - a fixed message`)
- **When** one word of the first continuation line, or of the nested list item, is changed, and `specone validate <ID> --json` runs
- **Then** validate reports the error `approval_stale` naming that AC, and `specone amend <ID> --note -` lists that AC as changed
- **And** these edits leave the approval valid (no `approval_stale`): adding or removing blank lines between or inside clauses, changing the indent or the spaces inside a line, and saving the file with CRLF line ends instead of LF
- **And** an edited AC heading still makes it stale, as today; and an AC whose body has only blank lines and keyword lines (or only a heading) has the same hash in versions 1 and 2
- **And** a changed line of a fenced code block inside a clause (markers included), or changed visible text after `-->` on an HTML comment line, also makes it stale; a change inside the comment does not

### AC-HASH-FULL-AC03: Older approvals keep the old check

- **Given** an approved spec whose `approval` has no `hash_version` (made before this spec), with hashes computed by the version 1 rule
- **When** `specone validate <ID> --json` runs with no AC edited
- **Then** it reports no `approval_stale`; after a continuation line is edited it still reports none, and after a Given/When/Then/And/But line or a heading is edited it reports `approval_stale` naming that AC, as today
- **And** `specone amend <ID>` compares with the version 1 rule: a changed keyword line is listed, and a change only in continuation lines exits 1 with "no AC changed since approval"
- **And** an approval whose `hash_version` is any value other than absent, 1 or 2 is reported as `approval_stale` with the message "unknown hash_version <value>; approve again"

### AC-HASH-FULL-AC04: The lane check uses the cleared approval's version

- **Given** a spec whose approval is cleared by a move to `spec_review` (CLI-APPROVE-AC02)
- **When** the move is made, and then `specone lane <ID> quick --json` runs before the next approval
- **Then** the state file keeps `previous_hash_version` next to `previous_ac_hashes`: 2 for a version 2 approval, and no `previous_hash_version` key for a version 1 approval
- **And** the lane check counts changed ACs with that version's rule, so after a version 1 approval is cleared, an AC with continuation lines that were not edited is not counted as changed; after the spec is approved again (version 2) and cleared again, `previous_hash_version` is 2

## Constraints and non-goals

- Owner decision (2026-12-23): new approvals hash whole clauses; existing approvals keep the old check until their spec is next approved. No migration command and no re-hashing of existing approvals.
- Accepted gap: until a spec is approved again, an edit to only a wrapped line of an older (version 1) approval is not detected, by validate or by amend. This is the price of not making existing approvals stale on upgrade.
- Every other place that hashes ACs uses the version of the approval it compares with: `approval_stale`, `stale_text`, `specone amend`, the lane check and LEGACY-BASELINE's "unchanged" check on a second run. Places that compare two current texts, not a stored approval, use version 2: the head-commit check of `specone approve --pr` and the check that `spec.md` is unchanged between run commits.
- Text in an AC body before its first keyword line is hashed as one clause in version 2 (no AC in this repo has such text today). HTML comment lines (`<!--` to `-->`) are not hashed, as today.
- Line ends: the spec is read with universal line ends, so CRLF and LF give the same hash in both versions.
- `hash_version` (integer) is added to `approval` in `state-1.schema.json` and `approve-1.schema.json`, and `previous_hash_version` to `state-1.schema.json`; nothing is removed or renamed (D0011). `docs/cli-json.md` names both fields.
- `previous_hash_version` is written, or removed, only together with `previous_ac_hashes`, so the pair always comes from the same approval; an approval without `ac_hashes` leaves both as they are.
- The spec-level `hash` uses the same version as the per-AC hashes of the same approval.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: CLI-APPROVE-AC01 (the approval records `hash_version`), CLI-APPROVE-AC02 (a changed continuation line of a version 2 approval makes it stale) and its Constraints line on what the hash covers, LEGACY-BASELINE-AC01 (the baseline approval records `hash_version: 2`). SPEC-AMEND-AC01 and CLI-WORKFLOW-AC02 keep their text; they gain a History line naming the versioned comparison.
- Not in scope: other front matter hashes (`test_hash`, `test_field_hashes`), and hashing text outside the Acceptance criteria section.
- No new dependency, no network call.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **Clause**: one Given, When, Then, And or But line of an AC, plus every following non-blank line up to the next such line or the next heading (its continuation lines, including nested list items and fenced code lines; HTML comments are left out, the visible text after `-->` is kept).
- **Continuation line**: a line of a clause after its keyword line, such as the wrapped end of a long Then.
- **Clause rule (version 2)**: the AC hash covers the heading, then each clause as one line: its lines stripped, joined by one space, each whitespace run collapsed to one space (list marker and bold kept).
- **Version 1 rule**: the old hash: the heading and only the keyword lines (CLI-APPROVE).
- **Hash version**: `approval.hash_version`; absent means version 1.

## Open questions

## History

- 2026-12-23: Created (owner decision 2026-12-23: new hash, old kept; bug: wrapped AC lines not hashed).
- 2026-12-23: Spec review applied: AC02 equal-hash case excludes text before the first keyword; AC02 names the first continuation line; AC03 needs no upgrade step; Requirement for an unknown hash version; `previous_hash_version` kept paired with `previous_ac_hashes`.
- 2026-12-23: AC-HASH-FULL-AC02 amended: Owner decision 2026-12-23 (audit): AC02 - hash version 2 (not shipped) also covers fenced code blocks inside a clause and visible text after --> on a comment line.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-ac-hash-full.md.
