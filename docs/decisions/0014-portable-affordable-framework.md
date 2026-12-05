# 0014: A portable, affordable framework first; paid plugins on top

- Status: accepted (direction); tool support list to be verified in Step 1.4
- Date: 2026-11-30
- Decided by: product owner (direction); approach proposed by the lead engineer

## Context
The product owner's plan: people use fspec as a framework or set of skills
that is affordable and works with any AI coding tool. Paid plugins come on
top of it, starting with a code-review product (in the style of Greptile),
then more.

## Decision
1. **Portable core.** fspec's skills are written in the open Agent Skills
   format (`skills/<name>/SKILL.md`), and every project gets an `AGENTS.md`.
   Skill instructions use only portable features: plain instructions plus
   calls to the `fspec` CLI. Claude Code is the first tool we test on.
2. **Tool-specific extras are optional layers.** Claude Code subagents,
   hooks and the plugin marketplace improve quality and safety, but the core
   flow must still work without them (for example, a review runs inline when
   subagents are not available). Every skill states what it does when the
   extra is missing.
3. **Affordable by design.**
   - Everything computable runs in the CLI, which costs no tokens.
   - Agents load only the knowledge files relevant to the task; every
     knowledge file has a token budget.
   - Each agent role can use a different model, with cheaper models where
     they are good enough.
   - Token use per spec is recorded in metrics from Phase 1, so cost is
     visible and can be reduced.
4. **Paid plugins are separate products** (D0011). They build on fspec's
   public contracts. The code-review product consumes specs, AC
   traceability and the review finding format.

## Consequences
- Phase 1.4 starts by checking the current official docs for which tools
  support Agent Skills and `AGENTS.md`, and records the result.
- Phase 4 shrinks to tool-specific adapters (equivalents of subagents and
  hooks, command formats) instead of rewriting the skills.
- Skill text must avoid Claude-only syntax in the portable part.
