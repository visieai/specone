# Change note: Specone's JSON answers use fewer tokens with no fact lost (LEAN-OUTPUT)

- Type: feature
- Date: 2027-01-02
- Spec: `specs/features/lean-output/spec.md`
- Commit range: 2f684dd04..HEAD
- Review: 5 findings; by severity: blocker 0, major 0, minor 5, nit 0; by lens: security 1, spec-compliance 4; open 0, fixed 5, waived 0.

## What changed

- LEAN-OUTPUT-AC01: every `--json` answer is printed without indentation, one line per top-level field and list item. It parses to the same data; files specone writes keep their layout.
- LEAN-OUTPUT-AC02: in `context`, `handoff` and the `state` commands only the last run shows its log, and only when it did not pass. Other runs have an empty `output_tail`; no field is removed, and `state.json` keeps every log.
- LEAN-OUTPUT-AC03: `specone status --open` lists the specs that are open, adopted, wait for the user or are still being built, and counts the others in `counts`. The status skill uses it.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| LEAN-OUTPUT-AC01 | new | `plugin/cli/tests/test_lean_output.py` |
| LEAN-OUTPUT-AC02 | new | `plugin/cli/tests/test_lean_output.py` |
| LEAN-OUTPUT-AC03 | new | `plugin/cli/tests/test_lean_output.py` |

## Decisions made during the work

- `output_tail` stays as an empty text (owner, 2027-01-02), because the public contract does not allow removing a field without a deprecation release.
- The final batch review led to two amendments, approved by the owner on 2027-01-02: logs of earlier runs are empty too, and `--open` lists a finished spec that is still being built.
- Kept on purpose: the repeated safety paragraphs in the skills and both reviewers.
- Measured on this project: `status --json` 98,262 to 68,998 characters; `status --open --json` 1,187; `state get LEAN-OUTPUT` about 13,450 to 5,723 after the last amendment.

## Follow-ups

- None.
