feat(CLEAN-RUN): Verify runs in a clean checkout of HEAD

## What changed

- New `[[apps]] clean_run = true`: verify runs and `--skip-proven` green runs use a temporary clean checkout of HEAD (`checkout: "clean"`), removed after the run.
- Falls back to the work tree with a reason when the checkout cannot be made; off by default.
- Linked dependency folders (also links to folders) work; such a run keeps the work tree's `dirty`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLEAN-RUN-AC01 | A verify run uses a clean checkout of HEAD | plugin/cli/tests/test_clean_run.py |
| CLEAN-RUN-AC02 | The work tree is the fallback | plugin/cli/tests/test_clean_run.py |
| CLEAN-RUN-AC03 | The setting is checked and off by default | plugin/cli/tests/test_clean_run.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=CLEAN-RUN` (in `plugin/cli`) | 2 | 2026-12-23T13:17:22Z |
| green | `make -C ../.. test-spec SPEC=CLEAN-RUN` (in `plugin/cli`) | 0 | 2026-12-23T17:57:02Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: security 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-clean-run.md](changes/2026-12-24-clean-run.md)
