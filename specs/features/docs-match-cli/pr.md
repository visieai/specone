feat(DOCS-MATCH-CLI): the docs name every flag and refusal code the CLI has

## What changed

The test suite fails when `docs/cli-json.md` omits a long flag of any command or a refusal, issue or warning code defined in the CLI source (read with `ast`, no hand list). The doc gained the missing `metrics add --tokens` / `--step`, the `validate` issue codes and a "Warning codes" section.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DOCS-MATCH-CLI-AC01 | Every long flag is documented | plugin/cli/tests/test_cli_core.py |
| DOCS-MATCH-CLI-AC02 | Every refusal code is documented | plugin/cli/tests/test_cli_core.py |

## Red and green

- red: `make -C ../.. test`, exit 2 (docs reverted to before the change)
- green: `make -C ../.. test`, exit 0
- verify: `make -C ../.. check` and `make -C ../.. test`, exit 0

## Review

Review: no findings (spec-compliance and security).

## Waivers

Waivers: none

## Change note

[changes/2026-12-11-docs-match-cli.md](changes/2026-12-11-docs-match-cli.md)
