# 0031: fspec is the proof layer for spec-driven development, plus a lite flow

- Status: accepted; partly superseded by 0040 (owner plan 2026-12-02, B and C)
- Date: 2026-12-01
- Decided by: product owner (chose "Proof layer + lite flow" after the
  coverage comparison in `docs/research/alongside.md`)

## Decision
1. fspec focuses on what no popular spec-driven tool checks by code:
   AC-to-test traceability, red-then-green evidence, the verify gate,
   approval hashes and re-approval, drift, stack detection with exact
   versions, SARIF findings with blockers, security and dependency audit,
   grounded knowledge, metrics and the A/B proof.
2. `fspec adopt` reads specs from other tools (Spec Kit, OpenSpec, BMAD,
   Spec Kitty, Superpowers) and maps them to fspec's AC model, never
   rewriting their files without approval. Thin integrations plug fspec's
   gates into those tools. Which hosts come first is decided at Step 1.4.
3. A lite standalone flow (`/fspec:spec`, `/fspec:build`) stays for teams
   with no host tool; plan and implement defer to the host's plan when one
   exists. Parallel worktrees and spec splitting are dropped (Spec Kitty
   covers them).
4. Steps 1.1 to 1.3 are unchanged. Specs for 1.4 to 1.6 are revised at those
   steps (adopt, integrations, thinner plan/implement), with owner approval.
