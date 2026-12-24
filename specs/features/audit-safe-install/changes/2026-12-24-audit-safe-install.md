# Change note: Safer upgrade installs and unsupported-lockfile warnings (AUDIT-SAFE-INSTALL)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/audit-safe-install/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 3 findings; by severity: blocker 0, major 1, minor 2, nit 0; by lens: spec-compliance 3; open 0, fixed 3, waived 0.

## What changed

`/specone:security` now runs every Node upgrade (npm, pnpm, yarn) without install scripts, and the upgrade question says so and names the command to run the scripts later. `specone audit` gives one warning per app whose lockfile it cannot read (`bun.lockb`, `pylock.<name>.toml`, old npm v1 or pnpm v5 locks) and per app checked only on the exact versions in its manifest (no lockfile); the security skill shows these warnings.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AUDIT-SAFE-INSTALL-AC01 | new | plugin/cli/tests/test_audit_safe_install.py |
| AUDIT-SAFE-INSTALL-AC02 | new | plugin/cli/tests/test_audit_safe_install.py |
| AUDIT-SAFE-INSTALL-AC03 | new | plugin/cli/tests/test_audit_safe_install.py |
| AUDIT-SAFE-INSTALL-AC04 | new | plugin/cli/tests/test_audit_safe_install.py, plugin/cli/tests/test_security_clarity.py, plugin/cli/tests/test_skill_secure.py |

## Decisions made during the work

- AC01 and AC03 amended by MORE-LOCKFILES (owner approval 2026-12-23): `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` are read, so only `bun.lockb` and `pylock.<name>.toml` stay unread. Rebuilt with no behavior change in this spec.
- Expected outcome section with measures added in the release audit; no AC text changed.
- Review F1 (major, pnpm lockfileVersion scanned twice), F2 (minor, an unread lock hid an unused supported lock) and F3 (minor, security skill over 500 lines) fixed test-first (08cd97d4, a4ee915e). No waivers, no forced moves.

## Follow-ups

- None.
