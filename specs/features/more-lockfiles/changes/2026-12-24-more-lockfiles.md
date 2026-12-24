# Change note: Read npm-shrinkwrap.json, bun.lock and pylock.toml in audit (MORE-LOCKFILES)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/more-lockfiles/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 2 findings; by severity: blocker 0, major 1, minor 0, nit 1; by lens: security 1, spec-compliance 1; open 0, fixed 2, waived 0.

## What changed

`specone audit` and `specone stack detect` now read `npm-shrinkwrap.json` (with the `package-lock.json` reader), `bun.lock` (Bun's text lockfile) and `pylock.toml` (PEP 751): each app's direct and indirect packages are checked, with parents named. Private-registry entries in them are never sent to OSV, and a `pylock.toml` entry with a local `sdist` or `wheels` path and no `index` is not a registry entry. A broken or newer lockfile fails as today. The security skill and docs name the three files read and the two still not read (`bun.lockb`, `pylock.<name>.toml`).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| MORE-LOCKFILES-AC01 | new | plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC02 | new | plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC03 | new | plugin/cli/tests/test_audit_safe_install.py, plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC04 | new | plugin/cli/tests/test_more_lockfiles.py |
| MORE-LOCKFILES-AC05 | new | plugin/cli/tests/test_more_lockfiles.py |

## Decisions made during the work

- v0.32 proposal S3; owner moved all proposals into v0.32 on 2026-12-23.
- Amended the ACs of AUDIT-SAFE-INSTALL, CLI-STACK, AUDIT-TRANSITIVE, PRIVATE-REGISTRY, AUDIT-PRIVATE and AUDIT-INPUTS for the three lockfiles (3d65c567).
- AC03 amended in the v0.32 final audit (owner re-approval 2026-12-23): a local-path pylock entry with no `index` is not a registry entry; fixed test-first (eb5e3d4f).
- Review F1 (major, security: quadratic `bun.lock` regex) fixed test-first (e2ff1aad then 588b424b); F2 (nit, `bun.lock` parsed repeatedly) fixed (30b47147). No waivers, no forced moves.

## Follow-ups

- None.
