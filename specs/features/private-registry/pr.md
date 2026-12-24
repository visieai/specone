feat(PRIVATE-REGISTRY): Keep private-registry packages out of OSV

## What changed

AC text amended in v0.32 only; the behavior was built and proven by MORE-LOCKFILES. PRIVATE-REGISTRY-AC01 and AC02: `npm-shrinkwrap.json`, `bun.lock`'s registry item and `pylock.toml`'s `index` and file URLs are read as recorded sources, so private entries in them are not sent to OSV. The earlier change note `changes/2026-12-21-private-registry.md` covers v0.30.
- Review F25 closed: new test `test_PRIVATE_REGISTRY_AC02_pylock_private_file_urls_not_sent` (a `pylock.toml` entry with no index and private-host sdist or wheels URLs is not sent and is listed as "private registry"); test only, no behavior change.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| PRIVATE-REGISTRY-AC01 | Private npm and yarn entries are not sent | plugin/cli/tests/test_more_lockfiles.py, plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC02 | Private Python entries are not sent | plugin/cli/tests/test_more_lockfiles.py, plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC03 | Proxy hosts can be named public | plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC04 | GOPRIVATE modules are not sent | plugin/cli/tests/test_private_registry.py |
| PRIVATE-REGISTRY-AC05 | The docs say what is and is not sent | plugin/cli/tests/test_private_registry.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T10:13:00Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-24T00:51:22Z |

## Review

Review: 25 findings; by severity: blocker 0, major 3, minor 14, nit 8; by lens: security 10, spec-compliance 15; open 1, fixed 24, waived 0.

F25 (minor) is open: lockfile tests now cite AC01 and AC02 (560ab01f). F1 to F24 are from v0.30.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-private-registry.md](changes/2026-12-24-private-registry.md)
