feat(RELEASE-EVAL): One paid eval run per release on the built dist, compared with the previous release

## What changed

- RELEASE-EVAL-AC05 (amended): files under `plugin/cli/tests/` alone no longer make the Evals table stale; any other change under `plugin/` still does.
- Earlier: `make release-eval` runs the six release scenarios on the built dist, writes the table into the version's `CHANGELOG.md` section, and `make release-check` reads it.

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
| red | `make -C ../.. test-spec SPEC=RELEASE-EVAL` | 2 | 2026-12-24T12:06:20Z |
| green | `make -C ../.. test-spec SPEC=RELEASE-EVAL` | 0 | 2026-12-24T12:06:37Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T12:28:20Z.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-release-eval-2.md](changes/2026-12-24-release-eval-2.md)
