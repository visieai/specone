# Change note: Never send possibly private packages to OSV (AUDIT-PRIVATE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/audit-private/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

- `[audit] private_packages` in `.specone/config.toml` keeps the named packages (patterns such as `@acme/*`) out of every OSV query (AC01).
- When a private registry is set for an app, every package whose lockfile records no source is withheld, with one warning that says why (AC02). In v0.32, MORE-LOCKFILES amended AC02: `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` join the lockfiles whose recorded source is read.
- A `GOPRIVATE` set with `go env -w` is read from `go env`, so those modules are not sent (AC03).
- The docs say what is read and what is still sent (AC04).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AUDIT-PRIVATE-AC01 | new | plugin/cli/tests/test_audit_private.py |
| AUDIT-PRIVATE-AC02 | new | plugin/cli/tests/test_audit_inputs.py, plugin/cli/tests/test_audit_private.py |
| AUDIT-PRIVATE-AC03 | new | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_audit_private.py |
| AUDIT-PRIVATE-AC04 | new | plugin/cli/tests/test_audit_private.py |

## Decisions made during the work

- Owner decision 2026-12-22: AC02 is one rule (a private setting withholds every package with no recorded source); no per-format source cases, no `--find-links` or `[tool.uv]` index keys, no cross-app rule.
- Review F1 (docs list of recorded sources) and F2 (amended lockfiles untested under AC02) were fixed.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
