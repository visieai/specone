# Change note: Show which later specs amend each AC (AMENDED-BY)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/amended-by/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

`specone context` and `specone trace` list, for each AC, the later specs that amend it (`amended_by`). They read it from the spec's History lines in a fixed amend-line form, so a reader of a frozen AC can see that its behavior was changed elsewhere. `specone validate` warns `amend_line_no_ac` when a spec still in progress has an amend line that names no AC of the amended spec and does not say "no AC changed".

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AMENDED-BY-AC01: Amend lines are read from History | new | plugin/cli/tests/test_amended_by.py |
| AMENDED-BY-AC02: `specone context` lists the amending specs per AC | new | plugin/cli/tests/test_amended_by.py |
| AMENDED-BY-AC03: `specone trace` lists the amending specs per AC | new | plugin/cli/tests/test_amended_by.py |
| AMENDED-BY-AC04: validate warns about an amend line it cannot read | new | plugin/cli/tests/test_amended_by.py |

## Decisions made during the work

- Redundancy pass before the build: the docs and schema text AC (AC05) became a Constraint; AC02 and AC03 check the schemas, and this spec is the one owner of the amend-line form.
- Final review fix: after a join, the own AC is the named AC, and the ID map is built once per validate (commit 6dca31d6).
- Amends CLI-TRACE-AC04 for `amended_by` through a History line.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
