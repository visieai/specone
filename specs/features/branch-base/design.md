# Design: Measure a spec's branch from where it started (BRANCH-BASE)

## Host plan

None.

## Approach

- One helper in `branch.py`, `branch_start(project, spec_id, tip="HEAD") -> tuple[str, str] | None`, returns `(commit, source)`:
  1. `state.json` `branch_base` when valid, source `branch_base`. Valid: it matches `secrets.COMMIT_RE`; `git merge-base --is-ancestor <base> <tip>` passes; and there is no merge base with main/master, or that merge base is an ancestor of `<base>` or equal to it.
  2. Else the merge base of `<tip>` with `refs/heads/main`, then `refs/heads/master`, source `merge_base:<name>`.
  3. Else None.
  A `SpeconeError` from `load_state` or a git failure falls back to step 2; `branch_base` is validated before git sees it.
- `specone branch` reads HEAD (`git rev-parse --verify -q HEAD`) before the switch and stores it as `branch_base` through `update_state`: only for `create` and `reset`, only after git succeeds, never with `--dry-run`, and nothing when HEAD has no commit. The output always carries `branch_base` (the stored value, or null).
- Callers keep their own tips and fallbacks:
  - `workflow.branch_files` (quick-lane count): the spec's branch ref when it is not checked out, else HEAD.
  - `workflow.committed_tasks` without `since`: HEAD; with `since`, unchanged.
  - `findings._branch_merge_base`: still None off the spec's branch; on it, the helper's start, so `_base`, `--full` and the REVIEW-BASE `_strictly_older` check all use it.
  - `map._branch_files`: the branch ref; the "no merge base" error stays for when the helper returns None.
- Rejected: validating in each caller (rules in four places); guessing a base for old specs (the spec forbids it); a new module (`branch.py` already owns branch naming and is imported by all callers).
- Risk: a command run from another branch reads that branch's `state.json`, which may lack `branch_base`; it then measures from main (the AC03 behaviour).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/branch.py | `branch_start` helper; record `branch_base` on create/reset; `branch_base` in output | BRANCH-BASE-AC01, BRANCH-BASE-AC02, BRANCH-BASE-AC03 |
| plugin/cli/src/specone/workflow.py | `branch_files` and `committed_tasks` (no `since`) use `branch_start` | BRANCH-BASE-AC02, BRANCH-BASE-AC03 |
| plugin/cli/src/specone/findings.py | `_branch_merge_base` returns `branch_start` on the spec's branch | BRANCH-BASE-AC02, BRANCH-BASE-AC03 |
| plugin/cli/src/specone/map.py | `_branch_files` uses `branch_start` | BRANCH-BASE-AC02, BRANCH-BASE-AC03 |
| docs/schemas/branch-1.schema.json | `branch_base` (string or null) | BRANCH-BASE-AC01 |
| docs/schemas/state-1.schema.json, docs/schemas/state-list-1.schema.json, docs/schemas/move-1.schema.json | optional `branch_base` in the state object | BRANCH-BASE-AC01 |
| docs/cli-json.md | `specone.branch/1` names `branch_base` | BRANCH-BASE-AC01 |
| plugin/cli/tests/test_branch.py | AC01 tests | BRANCH-BASE-AC01 |
| plugin/cli/tests/test_branch_base.py | AC02 and AC03 tests | BRANCH-BASE-AC02, BRANCH-BASE-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib | >=3.11 | stack.md |
| git `merge-base --is-ancestor`, `merge-base`, `rev-parse --verify -q` | system git, already used | plugin/cli/src/specone/branch.py:116, plugin/cli/src/specone/findings.py:1531 |

## New dependencies

None.

## Tasks

### Phase 1: tests first

- [x] 1.1 Write failing tests for BRANCH-BASE-AC01 in test_branch.py: create and reset record the full HEAD hash in state.json and the output; `--dry-run` records nothing; switch and stay keep the stored value, a missing value stays missing; an unborn HEAD records nothing and the step still works; output matches branch-1.schema.json and `state get` matches state-1 (covers: BRANCH-BASE-AC01; reuse: existing test_branch.py fixtures (plugin/cli/tests/test_branch.py:1))
- [x] 1.2 Write failing tests for BRANCH-BASE-AC02 in a new test_branch_base.py: a spec branch made by `specone branch` on top of an unmerged setup branch; `lane --check` quick.max_files, `findings scope`, `findings scope --full`, `committed_tasks` (no `since`) and `map --fill` see only the spec's own changes; `findings scope` reports `base_from` `branch_base`; `map --fill` works after `main` is deleted (covers: BRANCH-BASE-AC02; reuse: test_review_base.py helpers (plugin/cli/tests/test_review_base.py:14), FillProject (plugin/cli/tests/test_map.py:564))
- [x] 1.3 Write tests for BRANCH-BASE-AC03 in test_branch_base.py: no `branch_base`, a malformed value, a non-ancestor commit, and a value older than the merge base after `main` is merged into the branch: all five measures equal the merge-base results (covers: BRANCH-BASE-AC03; new pattern: extends the 1.2 fixtures in the same new file)

### Phase 2: code (2.1 first; then 2.2 to 2.6, each in its own file except 2.2)

- [ ] 2.1 Add `branch_start(project, spec_id, tip="HEAD")` to branch.py with the validity rules and the main/master fallback (covers: BRANCH-BASE-AC02, BRANCH-BASE-AC03; reuse: secrets.COMMIT_RE (plugin/cli/src/specone/secrets.py:53), load_state (plugin/cli/src/specone/state.py:389), _strictly_older (plugin/cli/src/specone/findings.py:1519))
- [ ] 2.2 In `branch.run`, read HEAD before the switch; on create/reset (not dry-run, HEAD exists) store `branch_base` with `update_state`; add `branch_base` to the result data (covers: BRANCH-BASE-AC01; reuse: update_state (plugin/cli/src/specone/state.py:578))
- [ ] 2.3 Add `branch_base` (string or null) to branch-1, state-1, state-list-1 and move-1 schemas and to `specone.branch/1` in docs/cli-json.md (covers: BRANCH-BASE-AC01; reuse: schema property style (docs/schemas/state-1.schema.json:1))
- [ ] 2.4 workflow.py: `branch_files` (tip = `other or "HEAD"`) and `committed_tasks` without `since` use `branch_start` (covers: BRANCH-BASE-AC02, BRANCH-BASE-AC03; reuse: branch_files (plugin/cli/src/specone/workflow.py:1354), committed_tasks (plugin/cli/src/specone/workflow.py:297))
- [ ] 2.5 findings.py: `_branch_merge_base` takes the project and returns `branch_start(project, spec_id, "HEAD")` on the spec's branch (None off it); `_base` and `--full` pass `project`; order and `_strictly_older` unchanged (covers: BRANCH-BASE-AC02, BRANCH-BASE-AC03; reuse: _base (plugin/cli/src/specone/findings.py:1447))
- [ ] 2.6 map.py: `_branch_files` takes `spec_id` and gets its base from `branch_start(project, spec_id, f"refs/heads/{branch}")`; keep the "no merge base" error for None (covers: BRANCH-BASE-AC02, BRANCH-BASE-AC03; reuse: _branch_files (plugin/cli/src/specone/map.py:150))
