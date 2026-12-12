# Patterns from APPROVE-NO-ID

## How a command picks its target when the ID is left out

- Use: `plugin/cli/src/specone/approve.py:746` (the canonical example): list the candidates from state (`waiting_specs`), take the one, else read git only when several remain (`secrets.git branch --show-current` against `branch.spec_branches`), else refuse with a data refusal (`no_spec_waiting`, `several_waiting` with `candidates`), exit 1. The picked spec then goes through the same `_prechecked` and `record` as an explicit ID, so no check is skipped.
- Paths: `plugin/cli/src/specone/approve.py`

<!-- source: plugin/cli/src/specone/approve.py:746, updated: 2026-12-12 -->

