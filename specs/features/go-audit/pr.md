feat(GO-AUDIT): specone audit checks Go modules

## What changed

Amended in v0.32 only. AC01 changed by AUDIT-INPUTS: a Go module's `upgrade_to` keeps its `v` prefix. AUDIT-GO-STDLIB adds a standard-library check from the go.mod `go`/`toolchain` line; the checked modules stay the `require` lines (Constraints, AC text unchanged).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GO-AUDIT-AC01 | Go module versions are checked | plugin/cli/tests/test_go_audit.py |
| GO-AUDIT-AC02 | Missing or odd versions do not fail the audit | plugin/cli/tests/test_go_audit.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-13T03:45:08Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T10:12:49Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-go-audit.md](changes/2026-12-24-go-audit.md)
