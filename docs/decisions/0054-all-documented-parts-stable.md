# 0054: Every documented part is stable

- Status: accepted
- Date: 2026-12-07
- Decided by: product owner ("why some part are beta, fix those")
- Changes: D0053 item 3 (maturity levels); `docs/contract.md`, README

## Problem
D0053 marked four parts beta: the review Action, AI tools other than
Claude Code, the Spec Kit and Superpowers integration and lean-flow
behaviour. A stable release with beta parts confused readers.

## Decision
1. No beta level. Every part listed in `docs/contract.md` is stable since
   v0.10.0: a breaking change needs a deprecation note in one minor release
   first.
2. The review Action, the Spec Kit and Superpowers integration and the
   build lanes and review rules (D0050) join the stable parts. `specone pr`
   is not built, so it is not listed (superseded: built in v0.31.0, D0058).
3. AI tools: Claude Code, OpenAI Codex and GitHub Copilot are verified. How
   a tool marked compatible behaves is not covered by the contract; its
   skills and commands are the same stable ones.
4. D0053 items 1, 2, 4 and 5 stay.

## Consequences
- A breaking change to the review Action or the integrations now needs a
  deprecation note first.
