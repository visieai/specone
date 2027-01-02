## How a JSON answer stays small

- Use: `plugin/cli/src/specone/state.py:1254` (`state_payload`: every answer with `runs` goes through it; only a last run that did not pass keeps its log)
- Helper: `shown_run` for one run. Empty `output_tail`, never remove it (public contract); read a log from `load_state`, not from an answer. Print answers only with `compact_json` (`plugin/cli/src/specone/command.py:91`)
- Paths: `plugin/cli/src/specone/command.py`, `plugin/cli/src/specone/state.py`, `plugin/cli/src/specone/context.py`
