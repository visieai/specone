feat(DEPENDABOT-PIP): Dependabot also watches the Python dev tools

## What changed

Dependabot now also opens update pull requests for the Python dev tools in
`requirements-dev.txt` (ruff, mypy, coverage), weekly and only for releases
at least 14 days old, the same rule as for GitHub Actions (D0013).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DEPENDABOT-PIP-AC01 | Dependabot watches the pip dev tools | `plugin/cli/tests/test_dist.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (1 assertion failure) | 2026-12-08T02:04:38Z |
| green | `make -C ../.. test` | 0 | 2026-12-08T02:09:06Z |

## Review

Findings: 0 blockers, 0 majors, 0 minors, 1 nit (spec-compliance: an old
plan line in `docs/PROGRESS.md` says "GitHub Actions only"); security: none.
Verify: `make -C ../.. check` and the spec's test passed;
`specone validate --require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-08-dependabot-pip.md](changes/2026-12-08-dependabot-pip.md)
