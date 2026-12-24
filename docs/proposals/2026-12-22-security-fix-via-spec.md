# Proposal: security audit fixes go through the spec flow (v0.31)

Status: done in v0.31.0 (SECURE-VIA-SPEC; accepted by the owner 2026-12-22).

Owner, 2026-12-22: "do which is simple for the user ... specone-based fix preferred ... do what is standard."

## Problem

`/specone:security` fixes the findings the owner picks directly on a `fix/secure-<date>` branch: a regression test, then the fix, left uncommitted. There is no spec, no approved AC, no recorded red and green runs, no review and no verify, so a security fix has less proof than an ordinary bug fix.

## Proposal (the standard flow, nothing extra to type)

1. The audit and the pick stay as they are: one list, "Which should I fix?", reasons for the rest.
2. Each picked code finding is then fixed through the `specone:fix` flow, one after the other, in the same run: the owning spec (or a new `SECURE-<slug>` spec), the correct behavior as an AC, the owner's approval (`Next: ! <approve command>`, one per reply), red run, fix, green run, review, verify, done.
3. Dependency advisories stay on the current path: the CLI's `upgrade_to`, the release-age and major-upgrade questions, one SARIF report.
4. The SARIF report names, per fixed finding, the spec and AC that now prove it.

The owner says "fix" once; the only new stops are the AC approvals the spec flow always has.

## Open for the spec

- One spec per finding, or one `SECURE-<date>` spec with one AC per finding (recommended: the owning spec when one exists, else one spec per audit run).
- The quick lane for a one-file fix (D0017 limits apply).
