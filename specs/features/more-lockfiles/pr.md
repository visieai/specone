feat(MORE-LOCKFILES): Read npm-shrinkwrap.json, bun.lock and pylock.toml in audit

## What changed

`specone audit` and `specone stack detect` now read `npm-shrinkwrap.json` (with the `package-lock.json` reader), `bun.lock` (Bun's text lockfile) and `pylock.toml` (PEP 751): each app's direct and indirect packages are checked, with parents named. Private-registry entries in them are never sent to OSV, and a `pylock.toml` entry with a local `sdist` or `wheels` path and no `index` is not a registry entry. A broken or newer lockfile fails as today. The security skill and docs name the three files read and the two still not read (`bun.lockb`, `pylock.<name>.toml`).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| MORE-LOCKFILES-AC01 | `npm-shrinkwrap.json` is read as `package-lock.json` | plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC02 | `bun.lock` gives direct versions, the tree and the manager | plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC03 | `pylock.toml` gives direct versions and every locked package | plugin/cli/tests/test_audit_safe_install.py, plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC04 | A broken or newer lockfile fails as today | plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC05 | Skill and docs name what is read | plugin/cli/tests/test_more_lockfiles.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=MORE-LOCKFILES` (in `plugin/cli`) | 2 | 2026-12-23T07:01:20Z |
| green | `make -C ../.. test-spec SPEC=MORE-LOCKFILES` (in `plugin/cli`) | 0 | 2026-12-23T07:06:18Z |
| red | `make -C ../.. test-spec SPEC=MORE-LOCKFILES` (in `plugin/cli`) | 2 | 2026-12-23T07:08:08Z |
| green | `make -C ../.. test-spec SPEC=MORE-LOCKFILES` (in `plugin/cli`) | 0 | 2026-12-23T07:08:28Z |
| green | `make -C ../.. test-spec SPEC=MORE-LOCKFILES` (in `plugin/cli`) | 0 | 2026-12-23T18:05:24Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test-spec SPEC=MORE-LOCKFILES` (in `plugin/cli`) | 0 | 2026-12-24T00:57:32Z |

## Review

Review: 2 findings; by severity: blocker 0, major 1, minor 0, nit 1; by lens: security 1, spec-compliance 1; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-more-lockfiles.md](changes/2026-12-24-more-lockfiles.md)
