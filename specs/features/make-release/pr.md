feat(MAKE-RELEASE): make release prepares a release commit

## What changed

`make release VERSION=X.Y.Z` (`scripts/release.py`, standard library only) checks a clean tree, a higher `X.Y.Z` and a non-empty Unreleased section, then updates the six version places, `skill-releases.json`, the CHANGELOG and the release tags in the docs. Bad input changes no file. It never commits, tags or pushes.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| MAKE-RELEASE-AC01 | One command prepares the release files | plugin/cli/tests/test_make_release.py |
| MAKE-RELEASE-AC02 | Bad input changes nothing | plugin/cli/tests/test_make_release.py |

## Red and green

- red: `make -C ../.. test`, exit 2 (script missing)
- green: `make -C ../.. test`, exit 0
- verify: `make -C ../.. check` exit 0

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[changes/2026-12-11-make-release.md](changes/2026-12-11-make-release.md)
