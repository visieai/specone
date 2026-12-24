# Change note: Small v0.32 finishing touches (FINISH-TOUCHES)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/finish-touches/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: no findings.

## What changed

- Every specone command keeps compiled Python code in the user cache folder, so the guard hook no longer recompiles on each call. A relative `HOME` or `LOCALAPPDATA`, or a cache folder inside the current folder or the plugin folder, gives no cache, so no `.pyc` file lands in the project; a cache on another Windows drive works.
- The plugin ships only the two templates a skill reads (`design.md`, `change-note.md`); the decision template moves to the docs.
- `specone --help` lists `next` with the commands the skills use.
- A `--skip-proven` run that cannot reuse another spec's run because of uncommitted feature files says why.
- DIST-SMOKE review nit F3: the Windows launcher form is consistent.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FINISH-TOUCHES-AC01 The guard hook keeps compiled code in the user cache | new | `plugin/cli/tests/test_finish_touches.py` |
| FINISH-TOUCHES-AC02 The plugin ships only the templates a skill reads | new | `plugin/cli/tests/test_finish_touches.py`, `plugin/cli/tests/test_init.py`, `plugin/cli/tests/test_init_nudge.py` |
| FINISH-TOUCHES-AC03 `next` is listed with the commands the skills use | new | `plugin/cli/tests/test_cli_core.py`, `plugin/cli/tests/test_finish_touches.py` |
| FINISH-TOUCHES-AC04 A refused reuse for uncommitted feature files says why | new | `plugin/cli/tests/test_finish_touches.py` |
| FINISH-TOUCHES-AC05 DIST-SMOKE's Windows launcher form is consistent (review F3) | new | `plugin/cli/tests/test_finish_touches.py` |

## Decisions made during the work

- AC01 amended twice (v0.32 final and speed audits): owner decision 2026-12-23 "Cache for all commands", and the no-cache cases; owner re-approval.
- AC02 amended: the removed-path scan leaves out the bodies of D0013, D0029 and D0035, which stay unchanged as records; owner re-approval.
- AC03 amended in the v0.32 consistency pass; owner re-approval.
- No waived findings and no forced moves.

## Follow-ups

- None.
