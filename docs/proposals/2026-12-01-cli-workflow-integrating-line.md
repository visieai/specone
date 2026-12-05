# Proposal: drop the `integrating` line from CLI-WORKFLOW Constraints

- Date: 2026-12-01
- Status: Accepted 2026-12-01, text changed (line deleted from CLI-WORKFLOW
  Constraints, History line added)
- Raised by: lead engineer, follow-up to item 4 of the
  [cleanup proposal](2026-12-01-cleanup-after-proof-layer.md)
- Decision asked: accept or reject (D0034 item 5).

## What
`specs/features/cli-workflow/spec.md`, section "Constraints and non-goals",
line 80 reads:

> - The `integrating` state (parallel sub-specs) is Phase 2; the red-before-green guard will apply to it too.

Change: delete this line. No replacement text is needed; if the owner
prefers a pointer, replace it with:

> - Spec splitting and parallel sub-specs are dropped (D0031 item 3); there is no `integrating` state.

## Why
D0031 item 3 drops spec splitting and parallel worktrees, and ROADMAP.md
says so. The cleanup proposal (item 4, applied 2026-12-01) removed the
`split` and `integrating` states from the brief; CLI-STATE has none. This
line still promises a Phase 2 state that will not be built.

## Impact
Text only, in one approved spec's Constraints (no AC changes, no code, no
tests). Add a Changelog line to the spec when applied.
