---
id: DONE-LEAN
title: The done step needs no second review and verify runs tests once
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, plugin/skills/verify/SKILL.md, plugin/skills/done/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [VERIFY-CHECK, HARDENING, SKILL-DONE]
last_reviewed: 2026-12-12
---

# The done step needs no second review and verify runs tests once

## Purpose

Two steps repeat work on every build. The done step writes its own files (the
spec's status and History, `pr.md`, the change note, the spec's pattern file),
and the done guard then counts them as unreviewed changes, so the review has to
be recorded again (one build on 2026-12-11 spent many turns on this). And verify
runs the app's `check` and then the spec's `test` again, so a project whose
`check` already runs the tests runs them twice (VERIFY-CHECK-AC02). This change
removes both repeats without weakening the proof.

## Requirements

- When only done-step files changed since the end review, the system shall
  treat the review as current.
- When the spec's `test` already passed at the current commit, the system shall
  not run it again at verify.

## Acceptance criteria

### DONE-LEAN-AC01: Done-step files do not make the review stale

- **Given** a spec whose end review is recorded, after which only done-step
  files changed or were committed: the spec's own `spec.md` with the same AC
  hashes, its `pr.md`, its `changes/*.md`, its `state.json` and `metrics.json`,
  and its own pattern file `patterns/<id-lower>.md`
- **When** the spec is moved to `done`
- **Then** `done_review_missing` is not raised for those files; any other
  changed file, or a changed AC, still raises it as today

### DONE-LEAN-AC02: Verify runs the spec's test only when needed

- **Given** a spec in `verifying` whose app sets `check`
- **When** verify runs
- **Then** it runs `check` once, and runs the spec's front matter `test` only
  when no `green` or `verify` run of that command passed at the current commit
  with a clean tree; the done guard accepts that earlier passing run as the
  `test` proof (amends VERIFY-CHECK-AC02 and AC03)

## Constraints and non-goals

- Amends VERIFY-CHECK-AC02/AC03; the owner's approval of this spec is that
  change (D0034).
- The review still covers every code, test and doc change; only the files the
  done step itself writes are exempt.
- No new dependency.

## History

- 2026-12-12: Created (owner: "not do any redundant things that make user burn
  much token").
