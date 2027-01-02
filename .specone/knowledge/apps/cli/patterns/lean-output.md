## How a JSON answer stays small

<!-- source: plugin/cli/src/specone/state.py:1254, updated: 2027-01-02 -->
- Use: `plugin/cli/src/specone/state.py:1254` (`state_payload`: every answer that repeats `runs` goes through it; only a last run that did not pass keeps its log)
- Helper: `shown_run` (`plugin/cli/src/specone/state.py:1237`) for one run. Empty `output_tail`, never remove it there (public contract); `state.json` keeps every log, so read a log from `load_state`, not from an answer. Print answers only with `compact_json` (`plugin/cli/src/specone/command.py:91`); written files keep `indent=2`
- Paths: `plugin/cli/src/specone/command.py`, `plugin/cli/src/specone/state.py`, `plugin/cli/src/specone/context.py`
