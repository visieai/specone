# Change note: One paid eval run per release on the built dist, compared with the previous release (RELEASE-EVAL)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/release-eval/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: no findings.

## What changed

- `make release-eval` builds the dist and runs the six release scenarios once each with the main model, `evals/build/13-go-quick-lane.toml` last.
- It writes the result table, with the previous release's results beside it, into the current version's `CHANGELOG.md` section; a scenario that passed before and fails now is a regression (exit 1); a skipped scenario is neither.
- A run that cannot start or is stopped leaves `CHANGELOG.md` unchanged.
- `make release-check` fails while the current version has no fresh eval table or an unaccepted regression; the release rules name the eval run.
- The eval runner takes `--plugin-dir` and counts agent calls per scenario, also on `runner_error`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| RELEASE-EVAL-AC01 | new | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC02 | new | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC03 | new | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC04 | new | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC05 | new | plugin/cli/tests/test_release_check.py, plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC06 | new | plugin/cli/tests/test_release_eval.py |

## Decisions made during the work

- Written from plan item H1 (docs/proposals/2026-12-22-harness-measure.md), moved into v0.32 by the owner.
- GO-FIXTURE amended AC01, AC02, AC03 and AC05 (sixth scenario, result `skipped`).
- No waivers and no forced moves.

## Follow-ups

- None.
