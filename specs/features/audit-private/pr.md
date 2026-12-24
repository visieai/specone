feat(AUDIT-PRIVATE): never send possibly private packages to OSV

## What changed

- `[audit] private_packages` in `.specone/config.toml` keeps the named packages (patterns such as `@acme/*`) out of every OSV query (AC01).
- When a private registry is set for an app, every package whose lockfile records no source is withheld, with one warning that says why (AC02). In v0.32, MORE-LOCKFILES amended AC02: `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml` join the lockfiles whose recorded source is read.
- A `GOPRIVATE` set with `go env -w` is read from `go env`, so those modules are not sent (AC03).
- The docs say what is read and what is still sent (AC04).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AUDIT-PRIVATE-AC01 | `[audit] private_packages` keeps named packages out | plugin/cli/tests/test_audit_private.py |
| AUDIT-PRIVATE-AC02 | A private registry setting withholds packages with no recorded source | plugin/cli/tests/test_audit_inputs.py, plugin/cli/tests/test_audit_private.py |
| AUDIT-PRIVATE-AC03 | `GOPRIVATE` from `go env` | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_audit_private.py |
| AUDIT-PRIVATE-AC04 | The docs say what is read and what is still sent | plugin/cli/tests/test_audit_private.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T19:29:53Z |
| green | `make -C ../.. test-spec SPEC=AUDIT-PRIVATE` | 0 | 2026-12-23T17:56:21Z |

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-audit-private.md](changes/2026-12-24-audit-private.md)
