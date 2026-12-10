# Patterns from STALE-MAIN

## How we pick the base branch a spec is measured from

- Use: `plugin/cli/src/specone/branch.py` (`branch_start`: the loop over `main`, `master`); every measure (lane count, review scope, verify diff, task count, `map --fill`) goes through `branch_start`, never its own merge-base call.
- Rule: a local `main`/`master` that is a strict ancestor of `refs/remotes/origin/<name>` is replaced by the remote ref (source `merge_base:origin/<name>`); specone only reads refs, never fetches.
- Paths: `plugin/cli/src/specone/branch.py`, `plugin/cli/tests/test_stale_main.py`
