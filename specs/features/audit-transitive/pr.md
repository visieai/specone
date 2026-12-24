feat(AUDIT-TRANSITIVE): Audit transitive dependencies from lockfiles

## What changed

v0.32 changed only AUDIT-TRANSITIVE-AC01's text, amended by MORE-LOCKFILES (which built and proved it): `npm-shrinkwrap.json` and `bun.lock` trees are walked and `pylock.toml` packages are listed without parents. No code changed for this spec; earlier change notes cover the earlier work.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AUDIT-TRANSITIVE-AC01 | Locked packages are checked and their parents named | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC02 | npm v1 and pnpm v5 locks, no lockfile, and Go without its graph | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC03 | The security skill offers parent upgrade, then override | plugin/cli/tests/test_skill_secure.py |
| AUDIT-TRANSITIVE-AC04 | pnpm, yarn and PDM lockfiles name their parents | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC05 | Pipfile.lock packages are checked without parents | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC06 | Go names the parents of indirect modules | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_go_audit.py |
| AUDIT-TRANSITIVE-AC07 | The Go graph output is read with a byte limit | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_go_audit.py |
| AUDIT-TRANSITIVE-AC08 | The Go graph run has one time limit and leaves no process behind | plugin/cli/tests/test_audit.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (last, earlier build) | `make -C ../.. test` | 2 | 2026-12-20T06:53:01Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T09:05:57Z |

No new red run in v0.32: only AC text was amended; MORE-LOCKFILES built and proved the behavior.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-audit-transitive.md](changes/2026-12-24-audit-transitive.md)
