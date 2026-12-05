# 0019: `/fspec:fix` and `/fspec:secure`, free in the open-source core

- Status: accepted; amended 2026-11-30 (see Amendment)
- Date: 2026-11-30
- Decided by: product owner ("better spec-driven development, include a
  security fix command, it can be free"); command design by the lead engineer

## Decision
Two more user commands, both in the MIT core (D0002, D0011):

| Command | What it does | Phase |
|---|---|---|
| `/fspec:fix <problem>` | Bug fix, spec-driven: find the spec that owns the behavior (or create one), add or correct an AC that describes the right behavior, write a failing test that reproduces the bug, fix it, verify. Uses the quick lane (D0017) when it fits. | 1 |
| `/fspec:secure [path]` | Security audit and fix: the security reviewer scans the code (whole project or `path`), findings are reported in SARIF (D0015) with severity, the user picks which to fix, and each chosen finding goes through `/fspec:fix` with a failing test that reproduces the exploit first. | 1 (code scan), 2 (adds dependency vulnerabilities from OSV via `fspec deps check`) |

Rules:
- Security fixes always get a regression test that fails before the fix
  (for example, the injection payload is rejected), so the hole cannot
  silently come back.
- A finding the user decides not to fix is recorded as waived, with a
  reason, never silently dropped.
- Security findings and test fixtures never contain real secrets or live
  exploit targets.

User commands are now: `init`, `spec`, `build`, `fix`, `secure`, `status`
(plus `validate`, `kb`, `reverse`). This updates D0006.

## Relation to the paid review product
The free core finds and fixes issues locally, on demand. The paid product
(D0011, D0014) adds what a team needs around it, for example reviews on
every pull request, organization-wide dashboards and history. The SARIF
format keeps the two compatible.

## Amendment (2026-11-30, product owner)

`/fspec:secure` does **not** need a spec. It is a full-project audit: a code
scan plus known dependency vulnerabilities, both in Phase 1. Dependency
vulnerabilities come from `fspec audit`, which checks every resolved
version against the OSV database (stdlib HTTP to api.osv.dev). Each code
fix gets a regression test where it can be tested; no AC is required. A
dependency upgrade goes to the lowest fixed version, needs approval, and may
bypass the 14-day release age only because it fixes the advisory. This
replaces the "(code scan) / (adds OSV in Phase 2)" split above.
