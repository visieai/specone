feat(GO-FIXTURE): Go end to end: a Go fixture in the matrix and one live Go scenario

## What changed

- Two Go fixtures (a module and a workspace) run in the fixture matrix with the Python and Node ones.
- init, validate, a spec-scoped Go test run (naming the right packages) and an offline audit are checked on the Go fixtures; checks that need Go are skipped, not failed, when Go is missing.
- `make release-eval` runs one live Go quick-lane scenario after the existing ones.
- The docs name Go as covered.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GO-FIXTURE-AC01 | Two Go fixtures in the fixture matrix | evals/mass/tests/test_go_fixture.py |
| GO-FIXTURE-AC02 | init and validate work on the Go fixture | evals/mass/tests/test_go_fixture.py |
| GO-FIXTURE-AC03 | A spec-scoped Go test run names the right packages | evals/mass/tests/test_go_fixture.py |
| GO-FIXTURE-AC04 | audit reads the Go fixtures offline | evals/mass/tests/test_go_fixture.py |
| GO-FIXTURE-AC05 | One live Go scenario in the release eval | evals/build/13-go-quick-lane.toml, plugin/cli/tests/test_release_eval.py, plugin/cli/tests/test_skill_build.py |
| GO-FIXTURE-AC06 | The docs name Go as covered | plugin/cli/tests/test_go_fixture_docs.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=GO-FIXTURE` | 2 | 2026-12-23T09:53:34Z |
| green (last) | `make -C ../.. test-spec SPEC=GO-FIXTURE && cd ../.. && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -q evals.mass.tests.test_go_fixture` | 0 | 2026-12-23T11:36:20Z |

Verify: `make -C ../.. test-spec SPEC=GO-FIXTURE && cd ../.. && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -q evals.mass.tests.test_go_fixture` passed (exit 0).

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-go-fixture.md](changes/2026-12-24-go-fixture.md)
