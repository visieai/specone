# Change note: Keep private-registry packages out of OSV (PRIVATE-REGISTRY)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/private-registry/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 25 findings; by severity: blocker 0, major 3, minor 14, nit 8; by lens: security 10, spec-compliance 15; open 1, fixed 24, waived 0.

## What changed

AC text amended in v0.32 only; the behavior was built and proven by MORE-LOCKFILES. PRIVATE-REGISTRY-AC01 and AC02: `npm-shrinkwrap.json`, `bun.lock`'s registry item and `pylock.toml`'s `index` and file URLs are read as recorded sources, so private entries in them are not sent to OSV. The earlier change note `changes/2026-12-21-private-registry.md` covers v0.30.
- Review F25 closed: new test `test_PRIVATE_REGISTRY_AC02_pylock_private_file_urls_not_sent` (a `pylock.toml` entry with no index and private-host sdist or wheels URLs is not sent and is listed as "private registry"); test only, no behavior change.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| PRIVATE-REGISTRY-AC01 | changed | plugin/cli/tests/test_more_lockfiles.py, plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC02 | changed | plugin/cli/tests/test_more_lockfiles.py, plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC03 | unchanged | plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC04 | unchanged | plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC05 | unchanged | plugin/cli/tests/test_private_registry.py |

## Decisions made during the work

- PRIVATE-REGISTRY-AC01 and AC02 amended by MORE-LOCKFILES; re-approved by the owner 2026-12-23.
- Rebuilt with `--no-behavior-change`: full suite green.
- Review F25 (minor, open): the amended clauses had no test citing PRIVATE-REGISTRY-AC01 or AC02. Commit 560ab01f cites them on the lockfile tests (the trace now lists `test_more_lockfiles.py` for both); the finding stays open in `review.sarif`. The other 24 findings are from v0.30 and fixed. No waivers, no forced moves.

## Follow-ups

- Close PRIVATE-REGISTRY F25 in `review.sarif` (tests cite AC01 and AC02 since 560ab01f).
