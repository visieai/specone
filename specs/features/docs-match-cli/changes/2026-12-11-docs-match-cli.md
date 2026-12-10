# Change note: The docs name every flag and refusal code the CLI has (DOCS-MATCH-CLI)

- Type: feature
- Date: 2026-12-11
- Spec: `specs/features/docs-match-cli/spec.md`
- Commit range: 27486e8..HEAD

## What changed

The test suite now fails when `docs/cli-json.md` leaves out a long flag of
any command, or a refusal, issue or warning code the CLI source defines
(codes are read from the source with the `ast` module, not a hand list).
The doc gained the missing `metrics add --tokens` and `--step`, the
`validate` issue codes and a new "Warning codes" section.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| DOCS-MATCH-CLI-AC01 | new | plugin/cli/tests/test_cli_core.py |
| DOCS-MATCH-CLI-AC02 | new | plugin/cli/tests/test_cli_core.py |

## Decisions made during the work

- No waivers and no forced moves. Both review lenses found nothing.

## Follow-ups

- None.
