# Design: Show which later specs amend each AC (AMENDED-BY)

## Host plan

None.

## Approach

- `spec.py`: `amend_lines(spec, spec_ids)` reads the first `## History`
  section of the parsed spec (fenced code is already left out). Items start
  at `- `; following lines join the item with one space. An item matching
  `- YYYY-MM-DD: (Amended|Changed) by ` gives its sources: tokens joined by
  `, ` or ` and `; a token `X-ACnn[/ACmm...]` keeps its AC parts; a source
  counts only when `X` is a spec ID of the project and not the spec itself.
  The rest of the item is searched for full (`<root>-ACnn`) and short
  (`ACnn`) IDs with the boundary rules of the Constraints, kept only when
  the spec has that heading; it also notes `no AC changed` (any case).
  `amended_by(spec, spec_ids)` folds the lines into AC ID -> sources, in
  History order, each source once (AC01).
- `context.py`: `spec.acs[].amended_by`; the text form adds one
  `  <AC> amended by ...` line per amended AC; `--brief` untouched (AC02).
- `trace.py`: `specs[].acs[].amended_by`; the text line ends with
  ` (amended by ...)` (AC03).
- `validate.py`: `_check_amend_lines` warns `amend_line_no_ac` for a line
  naming no AC and not saying `no AC changed`, when one source spec has a
  `state.json` whose state is not done or cancelled (AC04).
- Schemas require `amended_by` (array of strings); `docs/spec-format.md`
  and `docs/cli-json.md` describe the form, the field and the warning.

## Tasks

1. Tests in `test_amended_by.py` (AMENDED-BY-AC01, AMENDED-BY-AC02,
   AMENDED-BY-AC03, AMENDED-BY-AC04); red run.
2. Code and schemas as above (AMENDED-BY-AC01, AMENDED-BY-AC02,
   AMENDED-BY-AC03, AMENDED-BY-AC04); green run.
3. Docs; fix the History lines that warn; amends of CLI-CONTEXT-AC01 and
   CLI-TRACE-AC04.

## Files

- `plugin/cli/src/specone/spec.py`: the parse (AMENDED-BY-AC01).
- `plugin/cli/src/specone/context.py`: the field and text (AMENDED-BY-AC02).
- `plugin/cli/src/specone/trace.py`: the field and text (AMENDED-BY-AC03).
- `plugin/cli/src/specone/validate.py`: the warning (AMENDED-BY-AC04).
- `docs/schemas/context-1.schema.json`, `docs/schemas/trace-1.schema.json`:
  `amended_by` (AMENDED-BY-AC02, AMENDED-BY-AC03).
- `plugin/cli/tests/test_amended_by.py`: the tests.

## Risks

- Fixture AC IDs in the test file are built from parts, so tracing this
  repository does not count them as mentions of real ACs.
