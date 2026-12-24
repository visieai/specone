# Design: The release tries the built package before it publishes it (DIST-SMOKE)

## Host plan

None.

## Approach

A new standard-library script `scripts/dist_smoke.py` (dev tooling, like
`scripts/dist.py`, same exit codes: 0 ok, 1 smoke failure, 2 setup error)
extracts the local `dist` tip with `git archive` into its own
`tempfile.mkdtemp` folder, makes an empty committed project beside it, and
runs the copy's root launcher there with an isolated environment: `--version`
(plus the copy's `__init__.py`), `init --tools claude,codex --json`, `next`,
`validate --json`, then parses the two manifests. It stops at the first
failure with one line plus the last 200 output lines, and removes its temp
folder in a `finally`. It has only `--repo` and `--version`: it always tests
the `dist` branch, with a fixed 60-second limit per command (owner decision
2026-12-22: no `--ref`, no `--timeout`, no `make dist-smoke` target; CI runs
the script and a maintainer may run it by hand). `make dist` is unchanged. `release.yml` gains the step `Smoke-test the built
package` between `make dist` and `Push the dist branch`.

Rejected: smoking `build/dist/` (owner: the `dist` commit is what ships);
running the smoke inside `make dist` (owner: keep local builds fast);
`claude plugin install` (no `claude` CLI on runners).

Risk: the real-tree test runs `init` from a copy of this checkout, a few
seconds; the broken-tip cases use tiny fake launchers so they stay fast.

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/dist_smoke.py | new smoke script | DIST-SMOKE-AC01, DIST-SMOKE-AC02 |
| Makefile | no `dist-smoke` target (`make dist` unchanged) | DIST-SMOKE-AC01 |
| .github/workflows/release.yml | new `Smoke-test the built package` step | DIST-SMOKE-AC03 |
| plugin/cli/tests/test_dist_smoke.py | new tests | DIST-SMOKE-AC01, DIST-SMOKE-AC02, DIST-SMOKE-AC03 |
| plugin/cli/tests/test_dist.py | release step list gains the new step | DIST-SMOKE-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `tarfile` (`extractall(filter=...)`), `tempfile.mkdtemp`, `subprocess.run(timeout=)` | Python 3.11+ | Python docs; `filter` used only when `tarfile.data_filter` exists |
| `git archive` | git 2.x | `git archive --help` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for DIST-SMOKE-AC01, DIST-SMOKE-AC02, DIST-SMOKE-AC03 (covers: DIST-SMOKE-AC01, DIST-SMOKE-AC02, DIST-SMOKE-AC03)
- [x] 1.2 `scripts/dist_smoke.py`: extract the `dist` tip, isolated project and env, the five checks, time limit, cleanup (covers: DIST-SMOKE-AC01; reuse: exit-code and one-line error style of `scripts/dist.py` (scripts/dist.py:96))
- [x] 1.3 Failure report: one line naming the command or file and exit code or reason, last 200 lines, stop at first failure, exit 2 setup errors (covers: DIST-SMOKE-AC02; reuse: `DistError` exit-code pattern (scripts/dist.py:96))
- [x] 1.4 `make dist-smoke VERSION=X.Y.Z` target, `make dist` unchanged (covers: DIST-SMOKE-AC01; reuse: `dist:` target pattern (Makefile:72))
- [x] 1.5 release.yml `Smoke-test the built package` step after `make dist`, before the dist push and the release (covers: DIST-SMOKE-AC03; reuse: `make dist` step (.github/workflows/release.yml:98))
- [x] 2.1 Tests for the amended ACs: only `--repo` and `--version`, the `dist` branch always, a fixed 60-second limit, no `dist-smoke` Makefile target, the workflow step runs `python scripts/dist_smoke.py --version "${TAG#v}"` (covers: DIST-SMOKE-AC01, DIST-SMOKE-AC03)
- [x] 2.2 Drop `--ref` and `--timeout` from `scripts/dist_smoke.py`, remove the `dist-smoke` Makefile target, update the release.yml step (covers: DIST-SMOKE-AC01, DIST-SMOKE-AC03; reuse: `DEFAULT_TIMEOUT` (scripts/dist_smoke.py:41))
