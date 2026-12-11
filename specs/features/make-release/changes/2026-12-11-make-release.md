# Change note: make release prepares a release commit (MAKE-RELEASE)

- Type: feature
- Date: 2026-12-11
- Spec: `specs/features/make-release/spec.md`
- Commit range: <!-- 4926647..HEAD -->

## What changed

`make release VERSION=X.Y.Z` prepares a release in one step. It refuses a dirty
tree, a version that is not a higher `X.Y.Z` and an empty `## [Unreleased]`,
and then changes no file. Otherwise it updates the six version places, refreshes
`skill-releases.json`, moves the CHANGELOG's Unreleased section under
`## [X.Y.Z] - <today>` and replaces the previous release tag in the docs. It
never commits, tags or pushes. CONTRIBUTING's release steps now say to run it.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| MAKE-RELEASE-AC01 | new | plugin/cli/tests/test_make_release.py |
| MAKE-RELEASE-AC02 | new | plugin/cli/tests/test_make_release.py |

## Decisions made during the work

- The quick lane was outgrown (quick.max_files 3, actual 6); the build moved to the full lane per the skill (coordinator instruction).

## Follow-ups

- The release-guard tests are not run by the script itself; run `make check` after it.
