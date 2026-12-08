---
id: FILL-KEEPS-APPROVAL
title: map --fill never makes an approval stale
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/map.py, docs/schemas/map-1.schema.json, plugin/cli/src/specone/templates/skills/specone-done/SKILL.md, plugin/skills/done/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-08
---

# map --fill never makes an approval stale

## Purpose

At the done step, `specone map --fill <ID>` adds the files the spec's branch
changed to the spec's `code` and `tests` lists. The owner's approval covers
the `tests` list (PROOF-INPUTS), so adding a test file after the approval
makes the approval stale, and `done` is then refused with `approval_stale`.
In a pilot on 2026-12-08 the done step's own fill blocked `done` this way.
This change keeps an approved spec's `tests` list as it was approved.

## Users and scenarios

- The done step runs `map --fill` on an approved spec whose branch added a
  test file that `tests` does not cover: the approval stays valid, and the
  file is named so the owner can add it with a re-approval if wanted.
- A spec that is not approved yet is filled as before.

## Requirements

- When `map --fill` runs on a spec with an approval, the system shall add no
  entry to `tests` and shall list the test files it left out.

## Acceptance criteria

### FILL-KEEPS-APPROVAL-AC01: An approved spec's tests list is kept

- **Given** an approved spec whose branch added a test file that its `tests`
  list does not cover
- **When** `specone map --fill <ID> --json` runs
- **Then** the spec's `tests` list is unchanged, the file is reported in
  `fill.tests_left_out`, `specone validate <ID>` reports no
  `approval_stale`, and `code` entries are still added as before; a spec
  with no approval gets new test files in `tests` as before

## Constraints and non-goals

- `code` is not covered by the approval and is filled as before.
- The done step shows `tests_left_out` to the user; it never edits `tests`
  by hand.
- No new dependency.

## Open questions

## History

- 2026-12-08: Created (pilot friction, `docs/research/pilot-website-2026-12-08.md`).
- 2026-12-08: Moved to the full lane (5 files); done (full lane); change note changes/2026-12-08-fill-keeps-approval.md.
