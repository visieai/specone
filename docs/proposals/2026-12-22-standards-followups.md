# Proposal: standards follow-ups after v0.32

Status: proposed (2026-12-22), for the batch after v0.32. From the v0.32
standards check (owner rule: every change follows the common practice of
similar tools).

| Item | Today (v0.32) | Common practice | Proposed |
|---|---|---|---|
| S1 Go stdlib version override | stdlib check uses the higher of `toolchain` and `go`, no override | OSV-Scanner has `GoVersionOverride`; Trivy uses the lower version | `[audit] go_version` to set the version the check uses |
| S2 Stored waivers | a waived no-fix advisory is asked again each run | OSV-Scanner `osv-scanner.toml` ignores with `reason` and `effectiveUntil`; Snyk `.snyk`; Dependabot dismissals persist | waivers stored with reason and expiry date, shown until they expire |
| S3 More lockfiles | `bun.lock`, `npm-shrinkwrap.json`, `pylock.toml` are warned about, not read | OSV-Scanner reads `bun.lock` and `pylock.toml`; shrinkwrap has the `package-lock.json` format | read shrinkwrap with the package-lock reader first, then `bun.lock` and `pylock.toml` |
| S4 Stale spec branches in `map --fill` | a branch behind the base is refused | GitHub diffs from the merge base | keep (squash merges need it); count how often it happens in the next batch |

Sources: https://google.github.io/osv-scanner/configuration/,
https://trivy.dev/latest/docs/coverage/language/golang/,
https://google.github.io/osv-scanner/supported-languages-and-lockfiles/,
https://docs.npmjs.com/cli/v10/configuring-npm/npm-shrinkwrap-json
