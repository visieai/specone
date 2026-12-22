# 0032: fspec is defined by six specific use cases

- Status: accepted; amended 2026-12-01 (see Amendment); partly superseded by 0040 (the commands of owner plan 2026-12-02, B); amended: use case 7 (review Action, D0038)
- Date: 2026-12-01
- Decided by: product owner ("make it simple and specific use cases")

## Decision
fspec does exactly the six jobs in `docs/USE_CASES.md`:
1. Set up an AI agent with real facts about my project (`/fspec:init`).
2. Add a small feature safely (`/fspec:spec`, `/fspec:build`).
3. Prove my existing spec workflow's output (`fspec adopt`, `fspec verify`).
4. Fix a bug so it stays fixed (`/fspec:fix`).
5. Check my project's security, code and dependencies (`/fspec:secure`).
6. Block untested work in CI (`fspec validate --require-tests`, `fspec verify`).

Anything outside them is "Not for" unless a new decision adds it. The
README leads with these, and the pilots and the A/B benchmark test them.

## Amendment (2026-12-01, product owner, owner-accepted recommendation)

Changed by owner-accepted recommendation (Phase 1 checkpoint Q3;
`docs/proposals/2026-12-01-step-1-6-followups.md` item 34): `fspec verify`
does not exist in Phase 1. Use cases 3 and 6 use the commands that work
today: `fspec adopt` (with `fspec adopt --check` in CI), then
`fspec validate --require-tests` and `fspec trace`, or the host checks
`/speckit.fspec.verify` and `/fspec:superpowers-check`. A single
`fspec verify` command is a Phase 2 spec (CLI-VERIFY); the two use-case
lines above name it as that later command.
