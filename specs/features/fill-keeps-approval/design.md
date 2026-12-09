# Design: map --fill never makes an approval stale (FILL-KEEPS-APPROVAL)

## Host plan

None.

## Approach

- `map.fill` (plugin/cli/src/specone/map.py:265) reads the spec's state with
  `load_state`; when it has an `approval`, the test files it found go to a new
  `tests_left_out` list and nothing is added to `tests` (the approval covers
  the test fields, PROOF-INPUTS). `code` is filled as before.
- `docs/schemas/map-1.schema.json`: `fill.tests_left_out` (array of strings,
  required, additive).
- The done skill (`plugin/skills/done/SKILL.md` step 1) shows
  `fill.tests_left_out` and says a new approval is needed to add them; the
  portable copy is regenerated with `make skills`.
- The quick lane was outgrown (5 files); the tests and the change were
  already written test-first.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/map.py | keep `tests` of an approved spec; `tests_left_out` | FILL-KEEPS-APPROVAL-AC01 |
| docs/schemas/map-1.schema.json | `fill.tests_left_out` | FILL-KEEPS-APPROVAL-AC01 |
| plugin/skills/done/SKILL.md | show `tests_left_out` | FILL-KEEPS-APPROVAL-AC01 |
| plugin/cli/src/specone/templates/skills/specone-done/SKILL.md | regenerated (`make skills`) | FILL-KEEPS-APPROVAL-AC01 |
| plugin/cli/tests/test_fill_keeps_approval.py | tests | FILL-KEEPS-APPROVAL-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib | >=3.11 | stack.md |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for FILL-KEEPS-APPROVAL-AC01 (covers: FILL-KEEPS-APPROVAL-AC01; reuse: FillAC05Test.branch_project (plugin/cli/tests/test_map.py:567))
- [x] 1.2 Keep an approved spec's tests in map.fill, add tests_left_out to the schema and the done skill (covers: FILL-KEEPS-APPROVAL-AC01; reuse: load_state (plugin/cli/src/specone/state.py))
