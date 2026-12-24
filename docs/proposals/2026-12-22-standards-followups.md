# Proposal: standards follow-ups after v0.32

Status: accepted into v0.32 (owner, 2026-12-23): S1 GO-VERSION-OVERRIDE, S2 WAIVER-STORE, S3 MORE-LOCKFILES, S4 METRICS-SINCE, S5-S7 as below. Proposed 2026-12-22, for the batch after v0.32. From the v0.32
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

## Added after the v0.32 redundancy check (2026-12-22)

- Status: accepted into v0.32 (spec SEVERITY-ONE).
  **S5: one severity scale.** The security skill shows critical/high/medium/low
  (SECURITY-CLARITY-AC02); status, SARIF and code review use
  blocker/major/minor/nit. Outcome: users see one scale, or a stated mapping
  in one place. Measure: no screen shows both scales without the mapping.
- Status: accepted into v0.32 (spec BACKUP-LIGHT).
  **S6: lighter `--replace-skills` backup.** INIT-CONFLICT-HELP added about
  550 lines to `tools.py` (backup class, swap checks). Common tools use a
  plain rename to `.bak`. Outcome: the same safety with less code. Measure:
  `tools.py` line count, with every INIT-CONFLICT-HELP and SKILL-CLEANUP
  test still passing.
- Status: accepted into v0.32 (spec CI-FETCH-TAGS).
  **S7: fetch only tags in CI.** UPGRADE-TEST uses `fetch-depth: 0` in two
  jobs; fetching tags only is lighter. Measure: checkout time in those jobs.
