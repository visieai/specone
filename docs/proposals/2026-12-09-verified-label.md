# Narrow "verified" for Codex and Copilot in D0054

**Status: proposed 2026-12-09 (release v0.16.0).** Owner decision at the
next checkpoint (D0034). D0054 is accepted and frozen; this proposal does
not edit it.

## Problem

D0054 item 3 says: "AI tools: Claude Code, OpenAI Codex and GitHub Copilot
are verified." The repo has a recorded full run only for Claude Code. For
Codex and Copilot, the skills and `AGENTS.md` were checked against each
tool's docs (2026-12-07), but no full run (surface and version) is
recorded.

On 2026-12-09 the owner chose three labels for the user-facing docs:

- **verified**: a full run is recorded (Claude Code);
- **integration files verified**: the skills and `AGENTS.md` are checked
  against the tool's docs (Codex, Copilot);
- **compatible**: the rest.

The v0.16.0 docs use these labels, so the docs and D0054 now say different
things about Codex and Copilot.

## Proposal

A new decision that changes D0054 item 3 to: "Claude Code is verified;
OpenAI Codex and GitHub Copilot are integration files verified. How a tool
marked integration files verified or compatible behaves is not covered by
the contract; its skills and commands are the same stable ones."

A tool moves up to **verified** only when a full run (tool version, surface,
spec through done) is recorded in `docs/research/`.

## Evidence

- `docs/research/compat-matrix-v0.16.0.md`: file-level and CLI checks for
  all 10 tools, plus skill discovery by the installed Codex and Copilot
  clients; no full model run.
- The docs re-check of 2026-12-09 found no recorded Codex or Copilot run.

## Impact

Docs only: no code or contract change for users. Until the owner decides,
D0054's text stays as it is.
