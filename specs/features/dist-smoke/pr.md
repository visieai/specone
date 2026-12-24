feat(DIST-SMOKE): the release tries the built package before it publishes it

## What changed

- `scripts/dist_smoke.py` runs the CLI of the local `dist` branch tip in a new empty project, with its own HOME and a fixed 60 s limit (AC01). On Windows the launcher runs with `sys.executable`.
- Any failed smoke command exits non-zero and names the step (AC02).
- The release workflow runs the smoke script after `make dist` and stops before the dist push and `gh release create` when it fails (AC03). A maintainer may run it by hand with `--repo` and `--version`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DIST-SMOKE-AC01 | The smoke script runs the built CLI in an empty project | plugin/cli/tests/test_dist_smoke.py |
| DIST-SMOKE-AC02 | Any failure exits non-zero and names the step | plugin/cli/tests/test_dist_smoke.py |
| DIST-SMOKE-AC03 | The release workflow stops before publishing | plugin/cli/tests/test_dist.py, plugin/cli/tests/test_dist_smoke.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T18:02:01Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T06:56:39Z |

## Review

Review: 3 findings; by severity: blocker 0, major 0, minor 2, nit 1; by lens: spec-compliance 3; open 0, fixed 3, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-dist-smoke.md](changes/2026-12-24-dist-smoke.md)
