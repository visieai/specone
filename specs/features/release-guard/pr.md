feat(RELEASE-GUARD): Release only from main, after the full checks

## What changed

The release workflow now refuses a `v*` tag whose commit is not on `main`,
before it builds or publishes anything, and runs `make mass` (as CI does)
before it builds `dist` or creates the GitHub Release. The check is
`python scripts/dist.py check-main --tag <tag>`: it passes only when
`origin/main` contains the tag's commit and refuses when anything cannot be
resolved. `CONTRIBUTING.md` says to tag the merge commit on `main` and names
the repository settings the owner can add (a `v*` tag rule, `dist` branch
protection).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| RELEASE-GUARD-AC01 | The release script refuses a tag not on main | `plugin/cli/tests/test_dist.py` |
| RELEASE-GUARD-AC02 | The workflow checks main first and runs make mass before publishing | `plugin/cli/tests/test_dist.py` |
| RELEASE-GUARD-AC03 | The release rules say to tag main | `plugin/cli/tests/test_dist.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (14 assertion failures) | 2026-12-08T01:39:57Z |
| green | `make -C ../.. test` | 0 | 2026-12-08T01:50:07Z |

An earlier red run with `make check` (2026-12-08T01:33:23Z) could not start
(no Makefile in `plugin/cli`); the spec was reopened, the test command fixed
and re-approved by the owner before the valid red run.

## Review

Findings: 0 blockers, 0 majors, 0 minors, 2 nits (1 spec-compliance, 1
security); 2 open, 0 fixed, 0 waived. Task reviews of 1.2, 2.2 and 3.2: no
findings. Verify: `make -C ../.. check` and the spec's test passed;
`specone validate --require-tests`: 0 errors; spec sync: no mismatches.

## Waivers

Waivers: none

## Change note

[changes/2026-12-08-release-guard.md](changes/2026-12-08-release-guard.md)
