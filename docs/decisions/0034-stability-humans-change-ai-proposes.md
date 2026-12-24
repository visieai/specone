# 0034: Stability: approved things are frozen; AI proposes, humans change

- Status: accepted; partly superseded by D0056 (item 2: only blocker and
  major findings need the second pass, D0056 item 3)
- Date: 2026-12-01
- Decided by: product owner ("the LLM gives a new decision every day; our
  spec should cover everything and give a stable solution; humans decide")

## Problem
LLMs are not deterministic and always find something new when asked again.
Without rules, each session reopens settled decisions, re-flags accepted
findings and changes approved work, so the project never converges. This
happened in fspec's own Phase 0 (many decision and spec revisions).

## Decision (applies to fspec users and to fspec's own development)
1. **Frozen once approved.** Approved ACs (protected by their hash, CLI-APPROVE)
   and accepted decisions are frozen. Agents never edit them. An agent that
   believes one is wrong writes a change proposal
   (`changes/proposals/<date>-<slug>.md` next to the spec, or
   `docs/proposals/` for decisions) with the reason and evidence; only a
   human accepts it, which reopens the item.
2. **Reviews converge.**
   - Every finding has a stable fingerprint (lens, rule, file, the code it
     points at and the AC, not line numbers alone).
   - Findings that were fixed, accepted or waived are never raised again for
     unchanged code.
   - A review covers only what changed since the last approved review.
   - With unchanged code and an unchanged spec, the previous result is
     reused and no agent runs.
   - A finding is reported only when it reproduces: by default a second
     independent pass must find it too.
3. **Scope lock.** Implementation changes only the files the plan lists
   (plus their tests). Other changes are out of scope and need a new spec or
   a plan change approved by a human.
4. **Measure churn.** Metrics count reopened items, re-raised findings and
   out-of-scope changes. The A/B benchmark (D0030) reports them.
5. **For fspec's own development (effective now):** Phase 1 scope is frozen
   (D0031, D0032). New ideas from agents or the lead go to
   `docs/proposals/` and are raised with the owner at checkpoints in one
   batch, not mid-step. Only failing tests, pilot findings and security
   problems change approved work between checkpoints, and each still needs
   the owner's approval.

## Where it is built
- CLI-FINDINGS: fingerprints, a persistent finding store, no re-raise (added
  as a follow-up AC after Step 1.2 lands, owner-approved through this decision).
- SKILL-REVIEW (Step 1.6): review only the diff since the last approved
  review; reuse results; two-pass reproduction.
- The code review product (D0033): the same rules are its main selling point.
