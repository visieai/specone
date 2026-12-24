feat(FINISH-TOUCHES): Small v0.32 finishing touches

## What changed

- Every specone command keeps compiled Python code in the user cache folder, so the guard hook no longer recompiles on each call. A relative `HOME` or `LOCALAPPDATA`, or a cache folder inside the current folder or the plugin folder, gives no cache, so no `.pyc` file lands in the project; a cache on another Windows drive works.
- The plugin ships only the two templates a skill reads (`design.md`, `change-note.md`); the decision template moves to the docs.
- `specone --help` lists `next` with the commands the skills use.
- A `--skip-proven` run that cannot reuse another spec's run because of uncommitted feature files says why.
- DIST-SMOKE review nit F3: the Windows launcher form is consistent.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FINISH-TOUCHES-AC01 | The guard hook keeps compiled code in the user cache | plugin/cli/tests/test_finish_touches.py |
| FINISH-TOUCHES-AC02 | The plugin ships only the templates a skill reads | plugin/cli/tests/test_finish_touches.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py |
| FINISH-TOUCHES-AC03 | `next` is listed with the commands the skills use | plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_finish_touches.py |
| FINISH-TOUCHES-AC04 | A refused reuse for uncommitted feature files says why | plugin/cli/tests/test_finish_touches.py |
| FINISH-TOUCHES-AC05 | DIST-SMOKE's Windows launcher form is consistent (review F3) | plugin/cli/tests/test_finish_touches.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=FINISH-TOUCHES` | 2 | 2026-12-23T16:33:28Z |
| green (last) | `make -C ../.. test-spec SPEC=FINISH-TOUCHES` | 0 | 2026-12-23T18:14:26Z |

Verify: `make -C ../.. test-spec SPEC=FINISH-TOUCHES` passed (exit 0).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-finish-touches.md](changes/2026-12-24-finish-touches.md)
