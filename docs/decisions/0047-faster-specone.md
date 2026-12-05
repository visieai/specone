# 0047: A faster specone: leaner specs, smaller context, a model per agent, one quick-lane reviewer

- Status: accepted
- Date: 2026-12-05
- Decided by: product owner (accepted
  `docs/proposals/2026-12-05-fewer-agent-calls.md`, items 0, 1, 4 and 5,
  for v0.5.0; "go ahead, finish v0.5")
- Changes: D0040 items 3 (C.2) and the 0017 change it lists; SKILL-SPEC-AC04,
  SKILL-SPEC-REVIEW-AC01, SKILL-REVIEW-AC01, SKILL-DONE-AC02,
  SKILL-INIT-AC02 and the new CLI-CONTEXT-AC08

## Problem
In the first valid A/B pilot (`docs/research/ab-pilot-2026-12-05.md`)
specone passed slightly more hidden tests than plain use (89% against 85%)
but used about 33 times the tokens and 19 times the time. The steps are
right (D0040); the cost is in the number of agent calls and in what each
one is given.

## Decision
1. **Leaner specs.** A spec has one AC per behaviour; differences between
   channels, variants or edge cases go under that AC or into Constraints.
   The spec reviewer suggests folding before it suggests a new AC.
2. **A model per agent.** `[models] light` (default `sonnet`) runs the
   simple jobs: the spec review and the knowledge step. `[models] default`
   (`inherit`) runs the rest. `light = "inherit"` keeps one model. The
   unused `reviewer` key is removed (no compatibility layer before 1.0).
3. **Smaller context for reviewers.** `specone context <ID> --role review`
   keeps only `stack.md`, `conventions.md` and the matching module notes.
   The security lens still gets `stack-deps.md` and `secret_files`. The
   `[agents] max_context_tokens` default stays until it is measured.
4. **One reviewer in the quick lane.** For a quick-lane change (at most 2
   ACs and 3 files, D0017) one fresh, read-only reviewer checks both
   lenses and returns findings per lens. Only its blockers and majors get
   the second, independent pass (D0034 item 2). Verify stays a separate
   step. The full lane keeps two reviewers.

## Changes to earlier decisions
- 0040 item 3 (C.2): the quick lane's review is one fresh reviewer for
  both lenses, not two; the 0017 change in D0040 reads the same.

## Consequences
- Ships in v0.5.0, measured first against v0.4.0 on the six A/B tasks
  (side B, 1 run each; the gates are in the proposal).
- Items 2, 3 and 6 of the proposal (skipping the end review, skipping the
  curator, parallel tasks) are deferred.
