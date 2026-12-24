# Change note: The release tries the built package before it publishes it (DIST-SMOKE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/dist-smoke/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 3 findings; by severity: blocker 0, major 0, minor 2, nit 1; by lens: spec-compliance 3; open 0, fixed 3, waived 0.

## What changed

- `scripts/dist_smoke.py` runs the CLI of the local `dist` branch tip in a new empty project, with its own HOME and a fixed 60 s limit (AC01). On Windows the launcher runs with `sys.executable`.
- Any failed smoke command exits non-zero and names the step (AC02).
- The release workflow runs the smoke script after `make dist` and stops before the dist push and `gh release create` when it fails (AC03). A maintainer may run it by hand with `--repo` and `--version`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| DIST-SMOKE-AC01 | new | plugin/cli/tests/test_dist_smoke.py |
| DIST-SMOKE-AC02 | new | plugin/cli/tests/test_dist_smoke.py |
| DIST-SMOKE-AC03 | new | plugin/cli/tests/test_dist.py, plugin/cli/tests/test_dist_smoke.py |

## Decisions made during the work

- Owner decision 2026-12-22: no `make dist-smoke` target; `--timeout` and `--ref` dropped (fixed 60 s limit, always the `dist` branch).
- Review F1, F2 and F3 were fixed (F3 through FINISH-TOUCHES-AC05).
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
