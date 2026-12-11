# Patterns from APPROVE-PR

## How the guard checks a non-specone command (gh approvals) in linear time

- Use: `plugin/cli/src/specone/guard.py:262` (the canonical example): `_gh_review_approves` works out the approve flags once, from the right (`approve_after`), and from each `gh` word reads at most 8 words to find the command words, skipping the values of `GH_VALUE_FLAGS`. Never rescan the rest of the command for each match: many `gh` words would push the hook past its 10 s timeout (CWE-407). Raw-text rules (`_gh_api_approves`, `plugin/cli/src/specone/guard.py:213`) run a fixed number of regex searches over the whole command. Add a timing test that compares against the short command (`plugin/cli/tests/test_approve_pr.py`).
- Paths: `plugin/cli/src/specone/guard.py`

<!-- source: plugin/cli/src/specone/guard.py:262, updated: 2026-12-10 -->

## How a check helper refuses without a command of its own

- Use: `plugin/cli/src/specone/approval.py:32` (the canonical example): `PrRefusedError` carries a `state.Refusal`. The command (`_run_pr`, `plugin/cli/src/specone/approve.py:699`) catches it and returns `_result(spec_id, [refusal], state)`, so a data refusal exits 1 with its code in `refusals`, never as a `specone.error/1` exit 2.
- Paths: `plugin/cli/src/specone/approval.py`, `plugin/cli/src/specone/approve.py`

<!-- source: plugin/cli/src/specone/approval.py:32, updated: 2026-12-10 -->
