# Patterns (cli)

## How we read refusal and warning codes from the source

- Use: `test_DOCS_MATCH_CLI_AC02_every_refusal_code_listed_in_cli_json_doc` in `plugin/cli/tests/test_cli_core.py`
- Walk each module with `ast`: the code is the first string argument of `Refusal`, `_refuse` and `AdoptWarning`, the second of `_error` and `Issue`, a `"code"` dict value, or a `code=` keyword; never keep a hand list.
- Paths: `plugin/cli/tests/test_cli_core.py`

<!-- source: plugin/cli/tests/test_cli_core.py:431, updated: 2026-12-11 -->
