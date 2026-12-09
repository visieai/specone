# Change note: Each finished spec writes its patterns to its own file (PATTERNS-PER-SPEC)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/patterns-per-spec/spec.md`
- Commit range: 91336b8..HEAD

## What changed

The done step now writes a spec's new patterns to
`patterns/<spec-id-lower>.md` in the app's knowledge folder and never edits
`patterns.md`, so two specs built at the same time no longer conflict on
that file. `specone context` reads those per-spec files next to
`patterns.md` and lists their matching entries with their own file and line.
Like `patterns.md`, a per-spec file is never sent whole in `knowledge` or
`files`. Other `.md` files (nested folders, the common folder's `patterns/`,
non-`.md` files) are not read as patterns. Existing `patterns.md` entries stay
where they are.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| PATTERNS-PER-SPEC-AC01 | new | `plugin/cli/tests/test_patterns_per_spec.py` |
| PATTERNS-PER-SPEC-AC02 | new | `plugin/cli/tests/test_patterns_per_spec.py` |

## Decisions made during the work

- Moved from the quick to the full lane before building: the change touches
  more than 3 files (CLI, done skill, portable copy, docs, tests).
- Review F3: only the app's knowledge folder is read for `patterns/` (the
  common folder is not; the done step never writes there).
- Verify spec sync: leaving per-spec files out of `knowledge` and `files` was
  not in any AC; the owner chose to keep the code and add that clause to AC01
  (re-approved by akmamun).

## Follow-ups

- The app's `patterns.md` is over the 1,500-token file budget (existing
  `file_over_budget` warning); new entries now go to per-spec files.
