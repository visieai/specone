feat(GO-VERSION-OVERRIDE): set the Go version the stdlib check uses

## What changed

- `[audit] go_version` in `.specone/config.toml` replaces the go.mod version for the Go standard-library check of every Go app; the JSON and text output say which version was used (AC01).
- A bad value (for example unquoted, or not ASCII digits) stops the audit before anything is sent; the error shows the quoted form (AC02).
- For a stdlib advisory the security skill says to build with a newer Go and then update the setting; it never edits go.mod (AC03).
- AUDIT-GO-STDLIB AC01, AC02 and AC04 were amended for the new setting.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GO-VERSION-OVERRIDE-AC01 | The setting replaces the go.mod version for every Go app | plugin/cli/tests/test_go_version_override.py |
| GO-VERSION-OVERRIDE-AC02 | A bad value stops the audit before anything is sent | plugin/cli/tests/test_go_version_override.py |
| GO-VERSION-OVERRIDE-AC03 | The security skill fixes a stdlib advisory from the setting without touching go.mod | plugin/cli/tests/test_go_version_override.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=GO-VERSION-OVERRIDE` | 2 | 2026-12-23T07:24:11Z |
| green | `make -C ../.. test-spec SPEC=GO-VERSION-OVERRIDE` | 0 | 2026-12-23T18:14:46Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-go-version-override.md](changes/2026-12-24-go-version-override.md)
