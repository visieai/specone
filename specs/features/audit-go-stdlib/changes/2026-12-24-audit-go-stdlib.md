# Change note: Check the Go standard library version for advisories (AUDIT-GO-STDLIB)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/audit-go-stdlib/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: no findings.

## What changed

- `specone audit` sends one OSV query per Go app for the Go standard library (`stdlib`) at the app's Go version, taken from the `toolchain` line when it is higher, else the `go` line.
- A missing or unusable Go version lists the standard library as not checkable with the reason; the rest of the audit runs as before.
- The audit result says which Go version was checked per app and from which line.
- The security skill fixes a standard-library advisory by raising the `toolchain` line, never `go get stdlib`.
- Final audit fix: the stdlib fix text names the Go version.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AUDIT-GO-STDLIB-AC01 | new | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_audit_go_stdlib.py |
| AUDIT-GO-STDLIB-AC02 | new | plugin/cli/tests/test_audit_go_stdlib.py |
| AUDIT-GO-STDLIB-AC03 | new | plugin/cli/tests/test_audit_go_stdlib.py |
| AUDIT-GO-STDLIB-AC04 | new | plugin/cli/tests/test_audit_go_stdlib.py |

## Decisions made during the work

- Owner decision 2026-12-22: AC04 names the AUDIT-NO-FIX choices by the words `mitigate` and `waive`.
- GO-VERSION-OVERRIDE amended AC01, AC02 and AC04: `[audit] go_version` replaces the go.mod Go version (owner approval).
- No waivers and no forced moves.

## Follow-ups

- None.
