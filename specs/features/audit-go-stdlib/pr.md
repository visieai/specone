feat(AUDIT-GO-STDLIB): Check the Go standard library version for advisories

## What changed

- `specone audit` sends one OSV query per Go app for the Go standard library (`stdlib`) at the app's Go version, taken from the `toolchain` line when it is higher, else the `go` line.
- A missing or unusable Go version lists the standard library as not checkable with the reason; the rest of the audit runs as before.
- The audit result says which Go version was checked per app and from which line.
- The security skill fixes a standard-library advisory by raising the `toolchain` line, never `go get stdlib`.
- Final audit fix: the stdlib fix text names the Go version.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AUDIT-GO-STDLIB-AC01 | One stdlib query per Go app, and it says which version | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_audit_go_stdlib.py |
| AUDIT-GO-STDLIB-AC02 | Missing, odd or unreadable Go versions | plugin/cli/tests/test_audit_go_stdlib.py |
| AUDIT-GO-STDLIB-AC03 | Offline, private settings and re-runs | plugin/cli/tests/test_audit_go_stdlib.py |
| AUDIT-GO-STDLIB-AC04 | The security skill shows and fixes a stdlib advisory | plugin/cli/tests/test_audit_go_stdlib.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test` | 2 | 2026-12-22T19:27:55Z |
| green (last) | `make -C ../.. test-spec SPEC=AUDIT-GO-STDLIB` | 0 | 2026-12-23T17:56:53Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-audit-go-stdlib.md](changes/2026-12-24-audit-go-stdlib.md)
