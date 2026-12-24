feat(RELEASE-EVAL): One paid eval run per release on the built dist, compared with the previous release

## What changed

- `make release-eval` builds the dist and runs the six release scenarios once each with the main model, `evals/build/13-go-quick-lane.toml` last.
- It writes the result table, with the previous release's results beside it, into the current version's `CHANGELOG.md` section; a scenario that passed before and fails now is a regression (exit 1); a skipped scenario is neither.
- A run that cannot start or is stopped leaves `CHANGELOG.md` unchanged.
- `make release-check` fails while the current version has no fresh eval table or an unaccepted regression; the release rules name the eval run.
- The eval runner takes `--plugin-dir` and counts agent calls per scenario, also on `runner_error`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| RELEASE-EVAL-AC01 | One target runs the release scenarios on the built dist | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC02 | The result table goes into the release notes | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC03 | A scenario that passed before and fails now is a regression | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC04 | A run that cannot finish writes nothing | plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC05 | The release check reads the table | plugin/cli/tests/test_release_check.py, plugin/cli/tests/test_release_eval.py |
| RELEASE-EVAL-AC06 | The release rules name the eval run | plugin/cli/tests/test_release_eval.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=RELEASE-EVAL` | 2 | 2026-12-23T06:42:54Z |
| green (last) | `make -C ../.. test-spec SPEC=RELEASE-EVAL` | 0 | 2026-12-23T11:38:16Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-release-eval.md](changes/2026-12-24-release-eval.md)
