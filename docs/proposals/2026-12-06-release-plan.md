> **History:** this plan was retired by D0055 (2026-12-07): there is no
> 1.0 plan. G1 and G3 were done; the rest are optional improvements.

# Release 1.0 plan (updates path-to-1.0)

**Status: accepted 2026-12-06 (D0052).** Updates
`2026-12-05-path-to-1.0.md` (accepted with D0048) with what v0.9.0 and the
project review showed. D0048 still holds: incremental 0.x releases, and
v1.0.0 when every gate below holds; there is no date.

1.0 is a promise that the workflow reliably prevents unsupported "done"
claims, and that a user can install specone and follow the documented flow.
Only release blockers and the gates below are in scope; convenience features
(lean-flow speed work, frontend-ready) ship as 0.x releases alongside.

## Gates

| # | Gate | Status (2026-12-06) | Left to do |
|---|---|---|---|
| G1 | **Proof can't be bypassed** (D0051 and B1) | A2, A3, A6, A9, A10 done (CLI-TRACE, CLI-WORKFLOW) | A5, A1, A4, A7, A8, B1 (verify builds a secret-safe diff through the CLI), A11; decide A12-A15 |
| G2 | **One real feature on an external project** | Self-builds only (SKILL-TICKET, VERIFY-CHECK) | A small feature on the **website pilot** (owner), after its Vitest commit |
| G3 | **CI on the platforms claimed** | **Done (2026-12-07):** macOS and Windows jobs run both test suites on every pull request (CLI-WINDOWS, PR #40) | None: the macOS and Windows jobs are required checks on `main` (2026-12-07) |
| G4 | **Paid evals pass** | No valid result yet | A named **release set of about 20 scenarios, 2 runs each** (owner), one per critical gate: owner approval, dirty tree, red then green, missing test command, secret filtering, review blocker handling, successful completion; plus the corrected `done/03`. Results recorded in the release notes. "Full suite once" is dropped |
| G5 | **A/B screen** | Not run | Only if the release changes review policy or claims a cost improvement: 3 runs per side per task, 2 tasks (D0050); mixed results are inconclusive |
| G6 | **Review Action on a real PR** | Unclear: path-to-1.0 says done (#4), `review/README.md` says it has never run on a real PR, and the CI smoke job is off | Check #4; turn on and assert the smoke job (C3) |
| G7 | **No high security finding open** | Clean at v0.7 | `/specone:security` on specone after G1 |
| G8 | **Breaking changes settled** | Contract page exists (v0.6) | Trademark search (owner); review the contract page for 1.0: which interfaces 1.0 keeps stable |
| G9 | **Claims match evidence** | **Mostly done (2026-12-07):** the README says the CLI checks that tests name the ACs and records red/green, and review and the owner judge coverage (D12); tools are labeled verified or compatible (D0054); `ticket:` and `check` documented; the four stages shown (D0050); ROADMAP, USE_CASES, install and upgrade steps checked | Record the evidence for the Codex and Copilot "verified" label |
| G10 | **Release engineering** | Release workflow works (v0.9.0) | Tag ruleset for `v*`, protect `dist`, required review on `main`; decide provenance (default: GitHub artifact attestations, no SBOM) |

## Order

1. Finish G1 (each item its own spec with owner AC approval).
2. G2 on the website pilot (doubles as the honest proof run after G1).
3. Measure: G6 smoke, G4 release set, G5 only if review policy changes.
4. G3 platforms and G10 release engineering.
5. G7 security run and the G9 docs pass; then a release candidate (0.x),
   then v1.0.0.

## Evidence rules

Every gate records its command, result, commit and anything skipped. A run
on a dirty tree is never final evidence (CLI-WORKFLOW-AC03 now enforces this
for verify and review).
