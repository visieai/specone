# Architecture (cli)

- An app may set `check` (its CI command, e.g. `make check`) in its `[[apps]]` entry. When set, verify runs it once with `--phase verify` in place of the app's test, lint and typecheck runs, and the done guard (`_check_problems`) needs a passing verify run of `check` at HEAD plus a passing verify run of the spec's own front matter `test` when one is set. Red and green runs never use `check`; without `check` the old rules hold. <!-- source: plugin/cli/src/specone/workflow.py:634, updated: 2026-12-06 -->
- `specone testrun` runs commands from the app folder, so commands in `.specone/config.toml` are relative to it; specone's `cli` app uses `check = "make -C ../.. check"`. <!-- source: .specone/config.toml:9, updated: 2026-12-06 -->
