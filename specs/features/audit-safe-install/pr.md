feat(AUDIT-SAFE-INSTALL): Safer upgrade installs and unsupported-lockfile warnings

## What changed

`/specone:security` now runs every Node upgrade (npm, pnpm, yarn) without install scripts, and the upgrade question says so and names the command to run the scripts later. `specone audit` gives one warning per app whose lockfile it cannot read (`bun.lockb`, `pylock.<name>.toml`, old npm v1 or pnpm v5 locks) and per app checked only on the exact versions in its manifest (no lockfile); the security skill shows these warnings.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AUDIT-SAFE-INSTALL-AC01 | Unread lockfiles are named in `warnings` | plugin/cli/tests/test_audit_safe_install.py |
| AUDIT-SAFE-INSTALL-AC02 | Direct-only apps are named in `warnings` | plugin/cli/tests/test_audit_safe_install.py |
| AUDIT-SAFE-INSTALL-AC03 | The skill shows unread and direct-only lockfiles | plugin/cli/tests/test_audit_safe_install.py |
| AUDIT-SAFE-INSTALL-AC04 | Node installs run without install scripts | plugin/cli/tests/test_audit_safe_install.py, plugin/cli/tests/test_security_clarity.py, plugin/cli/tests/test_skill_secure.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest tests.test_audit_safe_install` (in `plugin/cli`) | 1 | 2026-12-22T16:47:56Z |
| green | `PYTHONPATH=src python3 -m unittest tests.test_audit_safe_install` (in `plugin/cli`) | 0 | 2026-12-22T16:56:35Z |
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T16:58:44Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T17:01:58Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-22T17:09:10Z |
| green | `PYTHONPATH=src python3 -m unittest tests.test_audit_safe_install` (in `plugin/cli`) | 0 | 2026-12-22T17:14:49Z |
| red | `PYTHONPATH=src python3 -m unittest tests.test_audit_safe_install` (in `plugin/cli`) | 1 | 2026-12-22T17:17:28Z |
| green | `PYTHONPATH=src python3 -m unittest tests.test_audit_safe_install` (in `plugin/cli`) | 0 | 2026-12-22T17:17:47Z |
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T17:19:02Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-22T17:21:01Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T08:50:35Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |

## Review

Review: 3 findings; by severity: blocker 0, major 1, minor 2, nit 0; by lens: spec-compliance 3; open 0, fixed 3, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-audit-safe-install.md](changes/2026-12-24-audit-safe-install.md)
