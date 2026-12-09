# 0055: Codex and Copilot are "integration files verified"

- Status: accepted
- Date: 2026-12-09
- Decided by: product owner (accepted
  `docs/proposals/2026-12-09-verified-label.md`)
- Changes: D0054 item 3 (the "verified" wording for OpenAI Codex and GitHub
  Copilot only); the rest of D0054 stays

## Context

D0054 item 3 says: "AI tools: Claude Code, OpenAI Codex and GitHub Copilot
are verified." A full run is recorded only for Claude Code. For Codex and
Copilot, the skills and `AGENTS.md` were checked against each tool's docs
(2026-12-07), and their installed clients find the skills
(`docs/research/compat-matrix-v0.16.0.md`), but no full run is recorded.
Since v0.16.0 the user-facing docs use three labels, so D0054 and the docs
said different things.

## Decision

1. D0054 item 3 now reads: "Claude Code is verified; OpenAI Codex and
   GitHub Copilot are integration files verified. How a tool marked
   integration files verified or compatible behaves is not covered by the
   contract; its skills and commands are the same stable ones."
2. The labels: **verified** (a full run is recorded), **integration files
   verified** (the skills and `AGENTS.md` are checked against the tool's
   docs; a full run is not recorded) and **compatible** (the rest).
3. A tool moves up to verified only when a full run (tool version, surface,
   a spec through done) is recorded in `docs/research/`.

## Consequences

- The docs and the decisions agree; no code or contract change for users.
- D0054 is not edited; this decision overrides only its item 3 wording.
