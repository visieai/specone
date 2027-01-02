# Design: A finished spec shows no stalled build (CLAIM-DONE)

## Host plan

None.

## Approach

- The folder named in the build record decides whether the spec is finished (`done` or `cancelled`).
- When that folder or its state file is missing, the current project decides.
- An unreadable state counts as not finished, so the record is still shown.
- `record` writes nothing for a spec finished in the current folder, also with `--takeover`.
- `read` marks an open record of a finished spec as finished, without rewriting the file.
- Risk: the folder comes from a record. Only the spec's state file is read there, and a path that resolves outside the folder is not read.
- Rejected: only the local state decides. It hides a build reopened in another worktree (AC02).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/claims.py` | `_finished` check, used by `read` and `record` | CLAIM-DONE-AC01, CLAIM-DONE-AC02 |
| `plugin/cli/tests/test_claims.py` | Tests for both ACs | CLAIM-DONE-AC01, CLAIM-DONE-AC02 |
| `CHANGELOG.md` | Fixed entry | CLAIM-DONE-AC01 |
| `docs/cli-json.md` | A test run or takeover of a finished spec records no activity | CLAIM-DONE-AC01 |
| `specs/features/spec-claim/spec.md` | History lines "Amended by CLAIM-DONE" for SPEC-CLAIM-AC01 and AC04 (owner, 2027-01-01) | CLAIM-DONE-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`os.lstat`, `dataclasses.replace`, `Path.is_relative_to`) | Python >=3.11 | `stack.md`; code in `plugin/cli/src/specone/claims.py` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for both ACs; reuse: `write_state` (plugin/cli/tests/flow_support.py:157) (covers: CLAIM-DONE-AC01, CLAIM-DONE-AC02)
- [x] 1.2 Add the finished check to `read` and `record`; update the changelog, `docs/cli-json.md` and the SPEC-CLAIM History; reuse: `load_state` (plugin/cli/src/specone/state.py:576) (covers: CLAIM-DONE-AC01, CLAIM-DONE-AC02)
