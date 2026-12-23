# Design: Hash every line of an AC clause (AC-HASH-FULL)

## Host plan

None.

## Approach

- `approve.py`: `HASH_VERSION = 2`. `hash_lines(ac, version=2)`: version 1
  is today's rule; version 2 groups the body into clauses (Glossary): a
  Given/When/Then/And/But line starts a clause, every other non-blank line
  joins the current clause (text before the first keyword line is its own
  clause), HTML comment lines (`<!--` to `-->`) are skipped, and each clause
  is its stripped lines joined by one space with whitespace runs collapsed.
  `ac_hash`, `ac_hashes`, `spec_hash` take the same `version` (default 2).
- `hash_version(record) -> int | None`: 1 when the key is absent, the value
  when it is the integer 1 or 2, else None (unknown).
- `is_stale`, `changed_acs`, `stale_text` hash with the approval's version;
  an unknown version is stale with "unknown hash_version <value>; approve
  again", and `changed_acs` then names every AC.
- `record` writes `hash_version: 2`; `--pr` goes through `record`, and its
  head-commit check and the run-commit check (`_spec_hashes`) compare two
  current texts with the default version 2.
- `state.py` (move to `spec_review`): with `previous_ac_hashes` set from the
  approval, `previous_hash_version` is set to the approval's `hash_version`
  when present, else removed; nothing changes when the approval has no
  `ac_hashes`.
- `workflow.acs_to_approve` (lane check) hashes with the version paired
  with the stored hashes (approval or `previous_hash_version`); unknown
  counts every AC as changed.
- `amend.py` needs no change: it uses `changed_acs`.
- Schemas: optional integer `hash_version` in every `approval` object
  (state-1, approve-1, move-1, context-1) and optional integer
  `previous_hash_version` next to `previous_ac_hashes` (state-1, move-1,
  state-list-1); additive (D0011). `docs/cli-json.md` names both.
- `specone approve --baseline` (LEGACY-BASELINE) is not on this branch; it
  gets version 2 when it calls `record`, and its "unchanged" check uses
  `changed_acs` versioned the same way.
- Rejected: a migration command or re-hashing old approvals (owner
  decision); a separate hash module (one caller family).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/approve.py | clause rule, versioned hashes, `hash_version` in `record`, stale checks | AC-HASH-FULL-AC01, AC-HASH-FULL-AC02, AC-HASH-FULL-AC03 |
| plugin/cli/src/specone/state.py | keep `previous_hash_version` with `previous_ac_hashes` | AC-HASH-FULL-AC04 |
| plugin/cli/src/specone/workflow.py | lane check uses the paired version | AC-HASH-FULL-AC04 |
| docs/schemas/state-1.schema.json | `hash_version`, `previous_hash_version` | AC-HASH-FULL-AC01, AC-HASH-FULL-AC04 |
| docs/schemas/approve-1.schema.json | `hash_version` | AC-HASH-FULL-AC01 |
| docs/schemas/move-1.schema.json | `hash_version`, `previous_hash_version` | AC-HASH-FULL-AC01, AC-HASH-FULL-AC04 |
| docs/schemas/context-1.schema.json | `hash_version` | AC-HASH-FULL-AC01 |
| docs/schemas/state-list-1.schema.json | `previous_hash_version` | AC-HASH-FULL-AC04 |
| docs/cli-json.md | name both fields | AC-HASH-FULL-AC01, AC-HASH-FULL-AC04 |
| specs/features/cli-approve/spec.md | amend AC01, AC02, Constraints line; History | AC-HASH-FULL-AC01, AC-HASH-FULL-AC02 |
| specs/features/spec-amend/spec.md | History line | AC-HASH-FULL-AC03 |
| specs/features/cli-workflow/spec.md | History line | AC-HASH-FULL-AC04 |
| plugin/cli/tests/test_ac_hash_full.py | New: tests | AC-HASH-FULL-AC01, AC-HASH-FULL-AC02, AC-HASH-FULL-AC03, AC-HASH-FULL-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| python `hashlib`, `re` (stdlib) | >=3.11 | already used in approve.py; no new dependency |

## New dependencies

None.

## Tasks

Phase 1: hash
- [x] 1.1 Write failing tests: approve, `--pr` record `hash_version: 2` with clause-rule hashes; continuation or nested-item edit is stale and listed by amend; blank, indent, space and CRLF edits are not; heading edit stale; keyword-only AC equal in both versions; version 1 approvals keep the old rule in validate and amend; unknown version is stale (covers: AC-HASH-FULL-AC01, AC-HASH-FULL-AC02, AC-HASH-FULL-AC03)
- [x] 1.2 Add the clause rule and versioned checks in approve.py; schemas and docs (covers: AC-HASH-FULL-AC01, AC-HASH-FULL-AC02, AC-HASH-FULL-AC03; reuse: `hash_lines` (plugin/cli/src/specone/approve.py:73), `_KEYWORD_RE` (plugin/cli/src/specone/validate.py:70))

Phase 2: lane
- [x] 2.1 Write failing tests: move to spec_review keeps `previous_hash_version` (2, or absent for version 1); lane counts with that version; re-approve and clear gives 2 (covers: AC-HASH-FULL-AC04)
- [x] 2.2 Pair `previous_hash_version` in state.py; versioned `acs_to_approve` (covers: AC-HASH-FULL-AC04; reuse: `acs_to_approve` (plugin/cli/src/specone/workflow.py:575))
