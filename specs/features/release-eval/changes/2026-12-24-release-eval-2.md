# Change note: One paid eval run per release on the built dist, compared with the previous release (RELEASE-EVAL)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/release-eval/spec.md`
- Commit range: 3eca732..HEAD (on v032-fixes)
- Review: no findings.

## What changed

- RELEASE-EVAL-AC05: the release check no longer counts the Evals table as stale when only files under `plugin/cli/tests/` changed after the eval commit (they are not shipped in the dist). Any other change under `plugin/` still makes it stale; the log now says "files under plugin/ (not plugin/cli/tests/)".

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| RELEASE-EVAL-AC05 | changed | plugin/cli/tests/test_release_eval.py, plugin/cli/tests/test_release_check.py |

## Decisions made during the work

- AC05 amended by the owner on 2026-12-24 after test-only CI fixes made the table stale.
- No waivers and no forced moves.

## Follow-ups

- None.
