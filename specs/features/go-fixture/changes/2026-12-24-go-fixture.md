# Change note: Go end to end: a Go fixture in the matrix and one live Go scenario (GO-FIXTURE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/go-fixture/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- Two Go fixtures (a module and a workspace) run in the fixture matrix with the Python and Node ones.
- init, validate, a spec-scoped Go test run (naming the right packages) and an offline audit are checked on the Go fixtures; checks that need Go are skipped, not failed, when Go is missing.
- `make release-eval` runs one live Go quick-lane scenario after the existing ones.
- The docs name Go as covered.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GO-FIXTURE-AC01 Two Go fixtures in the fixture matrix | new | `evals/mass/tests/test_go_fixture.py` |
| GO-FIXTURE-AC02 init and validate work on the Go fixture | new | `evals/mass/tests/test_go_fixture.py` |
| GO-FIXTURE-AC03 A spec-scoped Go test run names the right packages | new | `evals/mass/tests/test_go_fixture.py` |
| GO-FIXTURE-AC04 audit reads the Go fixtures offline | new | `evals/mass/tests/test_go_fixture.py` |
| GO-FIXTURE-AC05 One live Go scenario in the release eval | new | `evals/build/13-go-quick-lane.toml`, `plugin/cli/tests/test_release_eval.py`, `plugin/cli/tests/test_skill_build.py` |
| GO-FIXTURE-AC06 The docs name Go as covered | new | `plugin/cli/tests/test_go_fixture_docs.py` |

## Decisions made during the work

- Owner (2026-12-23): Go is installed locally later; until then the local Go row is skipped and CI runs it.
- AC02 and AC03 amended to match the code after the v0.32 integration (modules named in `stack-deps.md`; the stored fixture test names no AC); owner re-approval.
- QA-MASS-AC01 and RELEASE-EVAL-AC01, AC02, AC03, AC05 amended for the Go fixtures and scenario.
- End review F1 (minor) fixed. No waived findings and no forced moves.

## Follow-ups

- None.
