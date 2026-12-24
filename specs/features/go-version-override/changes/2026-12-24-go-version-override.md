# Change note: Set the Go version the stdlib check uses (GO-VERSION-OVERRIDE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/go-version-override/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

- `[audit] go_version` in `.specone/config.toml` replaces the go.mod version for the Go standard-library check of every Go app; the JSON and text output say which version was used (AC01).
- A bad value (for example unquoted, or not ASCII digits) stops the audit before anything is sent; the error shows the quoted form (AC02).
- For a stdlib advisory the security skill says to build with a newer Go and then update the setting; it never edits go.mod (AC03).
- AUDIT-GO-STDLIB AC01, AC02 and AC04 were amended for the new setting.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GO-VERSION-OVERRIDE-AC01 | new | plugin/cli/tests/test_go_version_override.py |
| GO-VERSION-OVERRIDE-AC02 | new | plugin/cli/tests/test_go_version_override.py |
| GO-VERSION-OVERRIDE-AC03 | new | plugin/cli/tests/test_go_version_override.py |

## Decisions made during the work

- Owner moved proposal S1 into v0.32 on 2026-12-23.
- Review fixes F1/F2: `go_version` accepts ASCII digits only.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
