# Change note: map --fill never makes an approval stale (FILL-KEEPS-APPROVAL)

- Type: fix
- Date: 2026-12-08
- Spec: `specs/features/fill-keeps-approval/spec.md`
- Commit range: 9305231..HEAD

## What changed

`specone map --fill <ID>` no longer adds test files to the `tests` list of an
approved spec, because the approval covers that list; it reports them in a new
`fill.tests_left_out` field instead, and the done step shows them and says a
new approval is needed to add them. `code` is filled as before, and a spec
without an approval is filled as before.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FILL-KEEPS-APPROVAL-AC01 | new | `plugin/cli/tests/test_fill_keeps_approval.py` |

## Decisions made during the work

- The quick lane was outgrown (5 files: CLI, schema, done skill, its portable
  copy, tests), so the spec moved to the full lane; red and green were
  recorded again (LANE-KEEPS-PROOF will make this unnecessary).
- Review F1 (minor): the new test class re-ran the old fill tests; fixed with
  a shared `FillProject` base (refactor, `--no-behavior-change`).
- No waivers and no forced moves.

## Follow-ups

- None.
