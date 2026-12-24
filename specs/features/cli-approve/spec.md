---
id: CLI-APPROVE
title: Approval and state-aware guards
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py]
tests: [plugin/cli/tests/test_approve.py]
depends_on: [CLI-STATE, CLI-VALIDATE, CLI-TRACE]
last_reviewed: 2026-12-24
---

# Approval and state-aware guards

## Purpose

A person must approve a spec's acceptance criteria (ACs) before any code is written. `specone approve` records who approved and a fingerprint (hash) of the ACs. If someone edits the ACs later, the fingerprint no longer matches. specone then stops the work until the spec is approved again. Some checks also get stricter as a spec moves forward: once code review starts, every AC must have a test. Finally, a person can override a refused move, but only with a written reason that is logged. This spec covers these three rules. The state machine itself is in CLI-STATE.

## Users and scenarios

- The product owner reads a spec and runs `specone approve PWRESET --by anna`.
- A developer edits an AC after approval. `specone validate` reports that the approval is stale, and the spec goes back to `spec_review`.
- A spec reaches `reviewing` while one AC has no test. `specone validate` now reports an error instead of a warning.
- After review, a developer fixes a typo in a message. No failing test can show a typo fix, so the red-before-green guard refuses the move. The skill uses `--force` with a note.

## Requirements

- When `specone approve` runs on a spec that is ready, the system shall move it to `approved` and record who, when, the overall AC hash and one hash per AC.
- When a spec is not ready for approval, the system shall refuse and name the reason.
- When the ACs of an approved spec change, the system shall report the approval as stale and refuse forward moves.
- When a spec is in `reviewing`, `verifying` or `done`, the system shall treat untested ACs as errors.
- When a refused move is retried with `--force` and a note, the system shall allow it and log it as forced.

## Acceptance criteria

### CLI-APPROVE-AC01: Approve a spec

- **Given** a spec in `spec_review` with no validation errors and no `- [ ]` lines under Open questions
- **When** `specone approve <id> --by <name>` runs
- **Then** the spec moves to `approved`, and the state file's `approval` has `by`, `at` (UTC ISO 8601), `hash` (the AC hash of the whole Acceptance criteria section) and `ac_hashes` (one AC hash per AC ID), `hash_version: 2` (the AC hash rule used) and `git` (`{name, email}` from `git config user.name` and `user.email`, each null when not set or outside git); for a spec not in `spec_review`, or with a validation error or an open question, it exits 1, names each reason and leaves the state file unchanged; missing or empty `--by` exits 2 and gives the example `--by "Your Name"`; and `specone state set <id> approved`, with or without `--force`, exits 1 with a hint to use `specone approve`, except a spec returning from `blocked` to `approved` whose approval is not stale: that move is an unblock, not an approval
- **And** `specone approve --baseline [<id>...]` records the same `approval` fields plus `baseline: true` for legacy specs, without moving them (LEGACY-BASELINE)

### CLI-APPROVE-AC02: ACs changed after approval

- **Given** an approved spec whose AC headings or clauses changed after approval: with `hash_version: 2`, any line of a Given/When/Then/And/But clause, its wrapped continuation lines included; with no `hash_version`, only the Given/When/Then/And/But lines
- **When** `specone validate` runs, or a move is requested
- **Then** validate reports the error `approval_stale`; every move except to `spec_review`, `blocked` or `cancelled`, and to `draft` from `done` or from `blocked` when `blocked_from` is `draft`, exits 1; and any move to `spec_review` clears the approval and keeps its `ac_hashes` as `previous_ac_hashes` and its `hash_version`, when set, as `previous_hash_version` (used by the quick-lane check, CLI-WORKFLOW-AC02), so the spec must be approved again

### CLI-APPROVE-AC03: Untested ACs in late states

- **Given** a spec in `reviewing`, `verifying` or `done` with an AC that no test mentions
- **When** `specone validate` runs without `--require-tests`
- **Then** that AC is reported as an error and the exit code is 1; for the same spec in `implementing` it is a warning and the exit code is 0

### CLI-APPROVE-AC04: Forced override

- **Given** a move refused by a guard
- **When** it is retried with `--force --note <reason>`
- **Then** it succeeds and the history entry has `forced: true` and the note; and `--force` without `--note` is a usage error (exit 2); and `specone validate` warns `forced_move` for each forced history entry since the last approval

### CLI-APPROVE-AC05: Developer review request closed on approval

- **Given** a spec in `spec_review` with `review-request.md` next to `spec.md` (SKILL-SPEC-REVIEW-AC02)
- **When** `specone approve <id> --by <name>` succeeds
- **Then** `review-request.md` is renamed to `review-request.done.md` (replacing an older one), so the reviewer's notes are kept and a later reopen does not show `developer_review` in `specone status`; a refused approve leaves the file in place

### CLI-APPROVE-AC06: Several specs in one command

- **Given** two or more spec IDs, such as `specone approve A B C`
- **When** the command runs
- **Then** each spec is approved or refused on its own, by exactly the rules of AC01 and the human-only guard, in the order given; the text prints one line per ID (`<ID>: approved by <name>`, or `<ID>: refused` with its reasons); it exits 0 when every ID was approved and 1 when any was refused, and a refused ID never stops the others
- **And** `--json` prints one object with `results`, the single-ID result of each ID in order; an unknown ID is refused like any other (exit 1, the others go on); a repeated ID, or an empty `--by`, is a usage error (exit 2) before anything is approved; `--pr` with more than one ID is a usage error (exit 2); one ID or none behaves as before

## Constraints and non-goals

- The AC hash is SHA-256 of the AC heading line and each whole Given/When/Then/And/But clause (its lines joined by one space, wrapped lines included; `hash_version: 2`, AC-HASH-FULL), with each run of whitespace collapsed to one space. An approval without `hash_version` keeps the old rule: the heading and only the Given/When/Then/And/But lines. Blank lines and comments do not change it. One AC's hash uses only that AC's lines.
- Besides `specone approve`, the only way into `approved` is the lane switch in CLI-WORKFLOW-AC02. It keeps the existing approval.
- `approval_stale` (AC02) and the untested-AC errors (AC03) are reported by `specone validate` through a check that `approve.py` registers with validate, because CLI-VALIDATE cannot depend on this spec.
- The forced override is meant for rare cases: a review fix that changes no behavior (SKILL-REVIEW-AC04) or a verify fix that changes no behavior (SKILL-VERIFY-AC03). Every use is in the history and is counted by `specone metrics record` (CLI-METRICS-AC02).
- The recorded `git` identity is not compared with anything in Phase 1; comparing it with a list of approvers in config (for CI) is Phase 2.
- Non-goal: approval by more than one person.

## Glossary

- **Approval**: the record that a named person accepted the spec's ACs.
- **Hash**: a short fingerprint of a text. If the text changes, the fingerprint changes.
- **Stale approval**: the ACs changed after approval, so the approval no longer matches them.
- **Guard**: a rule that refuses a move, for example moving to `done` while an AC has no test.
- **Untested AC**: an AC whose ID no test file mentions (CLI-TRACE).

## Open questions

## History

- 2026-11-30: Created by splitting CLI-STATE after product-owner review (findings [6], [13], [14], [39], [5]). Holds the former CLI-STATE-AC04 (approve), AC05 (stale approval) and AC06 (forced override), plus state-aware validation.
- 2026-11-30: Fixed cross-spec issues and trimmed (5 to 4 ACs: approval refused merged into AC01; old AC03 to AC05 renumbered to AC02 to AC04; this spec now owns clearing the approval on `po_review`; forced-override note cites SKILL-REVIEW-AC06).
- 2026-11-30: Final consistency pass (forced-override note now cites SKILL-REVIEW-AC04 and SKILL-VERIFY-AC03).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 11, 13, 18 and 19): AC01 records the git identity; AC02 allows `done`/`blocked` to `draft` with a stale approval and keeps `previous_ac_hashes`; AC04 adds the `forced_move` warning.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-5-followups.md items 7 and 17): new AC05 renames `review-request.md` on approval; AC01 allows the unblock from `blocked` back to `approved`.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-04: AC01 missing-`--by` errors include an example approval command (accepted follow-up item 6).
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-07: Amended by PROOF-INPUTS (D0051 item 3): the approval also records `test_hash` and `test_field_hashes`; a changed `test` or `tests` makes it stale.
- 2026-12-07: Amended by NO-BEHAVIOR-CHANGE (D0051 item 4): CLI-APPROVE-AC04: a review or verify fix with no behavior change uses `--no-behavior-change`, not the forced override.
- 2026-12-07: Changed by HUMAN-ONLY (owner-approved, D0051 item 5): CLI-APPROVE-AC04: the skills never use `--force`; in Claude Code the hook refuses `approve` and `--force` from agents; `specone validate` also warns `waived_blocker`.
- 2026-12-22: AC06 added (owner, v0.31): approve several specs in one command.
- 2026-12-22: Done (full lane); change note changes/2026-12-22-cli-approve.md.
- 2026-12-23: To be amended by LEGACY-BASELINE (AC01 to AC04): `specone approve --baseline [<ID>...]` records a baseline approval for legacy specs without a move; AC01 changes through `specone amend` after the owner approves LEGACY-BASELINE.
- 2026-12-23: To be amended by AC-HASH-FULL (AC01, AC02, Constraints): new approvals record `hash_version: 2` and hash each whole clause, wrapped lines included; older approvals keep the old check until approved again. AC01 and AC02 change through `specone amend` after the owner approves AC-HASH-FULL.
- 2026-12-23: CLI-APPROVE-AC01 amended: LEGACY-BASELINE covers specs whose only record is a baseline approval
- 2026-12-23: CLI-APPROVE-AC01, CLI-APPROVE-AC02 amended: AC-HASH-FULL: AC01 records hash_version 2; AC02 a changed wrapped clause line of a version 2 approval makes it stale, and previous_hash_version is kept; Constraints name both hash rules
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-approve.md.
