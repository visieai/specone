# Change note: Audit transitive dependencies from lockfiles (AUDIT-TRANSITIVE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/audit-transitive/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: no findings.

## What changed

v0.32 changed only AUDIT-TRANSITIVE-AC01's text, amended by MORE-LOCKFILES (which built and proved it): `npm-shrinkwrap.json` and `bun.lock` trees are walked and `pylock.toml` packages are listed without parents. No code changed for this spec; earlier change notes cover the earlier work.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AUDIT-TRANSITIVE-AC01 | changed | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC02 | unchanged | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC03 | unchanged | plugin/cli/tests/test_skill_secure.py |
| AUDIT-TRANSITIVE-AC04 | unchanged | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC05 | unchanged | plugin/cli/tests/test_audit.py |
| AUDIT-TRANSITIVE-AC06 | unchanged | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_go_audit.py |
| AUDIT-TRANSITIVE-AC07 | unchanged | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_go_audit.py |
| AUDIT-TRANSITIVE-AC08 | unchanged | plugin/cli/tests/test_audit.py |

## Decisions made during the work

- Amended through `specone amend` after the owner approved MORE-LOCKFILES (D0034).
- No waivers and no forced moves.

## Follow-ups

- None.
