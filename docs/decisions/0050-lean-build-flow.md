# 0050: A leaner build flow with the same proof

- Status: accepted
- Date: 2026-12-06
- Decided by: product owner ("Yes, approve the lean-flow proposal and start
  item 5"; A/B sample "3 runs per side per task: 12 runs total")
- Source: `docs/proposals/2026-12-06-leaner-standard-flow.md`

## Problem
The self-build proof (SKILL-TICKET, `docs/research/proof-skill-ticket-2026-12-06.md`)
took 16 agent runs and 332k subagent tokens for 2 ACs. The same change was
reviewed 5 times, and verify missed a lint error that CI would have caught.
The spec review, the red/green proof and the first review of each lens found
every real defect.

## Decision
1. Users see four steps (Spec, Approve, Build, Ship) as a presentation
   layer. The CLI states and guards stay as internal checkpoints.
2. The proposal's items are built in its order, each through
   `/specone:spec` with its own AC approval: first item 5 (verify runs the
   project's required check, also after the last fix) and item 7 (squash
   merge), then item 4 (risk-based reviews) and item 1, then item 6
   (`specone pr`), then items 2, 3 and 8.
3. Item 4's reductions become the default only after the acceptance gate:
   the existing A/B tasks, 3 runs per side per task (12 runs), matched
   conditions, all outcomes and ranges recorded. Mixed or noisy results:
   keep v0.8's flow. A pass is screening, not proof of equivalence.
4. Kept as they are: the spec review, the red/green proof, the security
   reviewer, and the owner's AC approval.

## Consequences
- Each item still changes frozen ACs only through its own approved spec.
- The A/B gate is a paid run (12 runs), approved here.
- Token budgets wait for baselines from at least 5 comparable builds per
  lane.
