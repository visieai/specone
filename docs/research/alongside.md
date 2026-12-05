# fspec next to Spec Kit, OpenSpec, BMAD, Superpowers and Spec Kitty

> **Record.** Written when specone was named fspec; read fspec as specone
> ([D0037](../decisions/0037-rename-to-specone.md)).

Researched 2026-12-01 from each project's current README, docs and latest
release (one agent per project; every claim sourced; raw data not kept in
the repo). Y = clearly covered,
P = partial (usually prompt-only, not checked by code), – = absent.

## The projects

| Project | Latest | Stars | License | Tools |
|---|---|---|---|---|
| [obra/superpowers](https://github.com/obra/superpowers) | v7.0.2 (2026-11-03) | ~330k | MIT | 16 harnesses incl. Claude Code, Codex, Cursor, Gemini CLI, Copilot CLI |
| [github/spec-kit](https://github.com/github/spec-kit) | v1.4.5 (2026-11-25) | ~153k | MIT | ~45 integrations; extensions, presets, workflows, ~200 community extensions |
| [Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec) | v2.2.0 (2026-11-24) | ~76k | MIT | 30+ tools; custom workflow schemas |
| [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | v7.1.0 (2026-11-30) | ~56k | MIT + trademark | Any Agent Skills tool; modules |
| [spec-kitty/spec-kitty](https://github.com/spec-kitty/spec-kitty) | v3.2.7 stable, 4.0 RC | ~1.7k | MIT | 14+ tools; Handoff Packet v1 intake |

## Coverage of fspec's features

| # | fspec feature | Spec Kit | OpenSpec | BMAD | Superpowers | Spec Kitty |
|---|---|---|---|---|---|---|
| F01 | Interview / brainstorm before the spec | P | P | Y | Y | Y |
| F02 | Stable AC IDs, Given/When/Then | P | P | Y | – | Y |
| **F03** | **AC → test traceability checked by code** | – | P | P | – | P |
| **F04** | **Independent PO review + human AC approval, re-approval on change** | P | P | P | P | P |
| F05 | Quick lane for small changes | P | Y | Y | Y | P |
| **F06** | **Detect stack with exact versions; plans checked against them** | – | – | – | – | – |
| F07 | Architecture design + task plan | Y | Y | Y | Y | Y |
| **F08** | **Tests first enforced (red run recorded); separate test/impl agents** | P | – | P | P | P |
| **F09** | **Review findings structured (SARIF), blockers and waivers** | P | P | P | P | P |
| **F10** | **Verify gate run by code (tests, lint, types, spec sync)** | P | P | P | P | P |
| **F11** | **Knowledge grounded in real code with sources, curated per feature** | – | P | P | – | P |
| **F12** | **Dependency gate (license, OSV, release age) + install hook** | – | – | – | – | P |
| **F13** | **Project-wide security audit and fix** | – | – | P | – | P |
| F14 | Bug fix: reproduce with a failing test first | P | – | P | P | P |
| F15 | Resumable state machine with guards | P | P | Y | P | Y |
| F16 | Split into sub-specs, parallel worktrees, contract-first | P | P | P | P | Y |
| **F17** | **Outcome metrics and evidence it beats plain prompting** | – | – | P | P | P |
| F18 | Works across many AI tools | Y | Y | Y | Y | Y |
| F19 | Next-step guidance and help | P | Y | Y | P | Y |
| **F20** | **Bounded agents with context-budget handoff** | P | – | P | P | P |
| **F21** | **Living spec kept in sync with code (drift detection)** | P | P | P | – | P |

## What the table says

1. **The workflow itself is solved.** Interviewing, AC IDs, design and task
   plans, quick paths, help, multi-tool support and parallel worktrees are
   each done well (Y) by two or more projects with far more users.
2. **Nobody proves anything by code.** Every project enforces quality by
   prompt ("Iron Law" text, LLM self-review, advisory verify). No project
   gets a Y on any of F03, F04, F06, F08, F09, F10, F11, F12, F13, F17, F20,
   F21. The documented weaknesses say the same: Spec Kit "tests OPTIONAL",
   traceability "by agent inference"; OpenSpec verify "does not block
   archive"; Superpowers "enforcement is almost entirely by prompt".
3. **They are built to be extended.** Spec Kit extensions with
   `after_implement` hooks; OpenSpec custom schemas; BMAD modules
   (`bmod.toml`); Superpowers says domain tools belong "in a standalone
   plugin"; Spec Kitty accepts a "Handoff Packet v1" with AC IDs.

## Proposal: fspec = the proof layer for spec-driven development

fspec stops competing on the workflow and becomes the **deterministic
gate-and-evidence layer** that any of these workflows can call, plus a lite
standalone flow for teams without one.

**Keep and focus on (the gaps):**
- F03 traceability, F08 red→green evidence, F10 verify gate, F04 approval
  hash and re-approval, F21 drift: the CLI gates (Steps 1.1–1.2, mostly
  built or specified already).
- F06 detect-first stack and version checks, F11 grounded knowledge (1.3).
- F09 SARIF findings with blockers and waivers, F13 security audit with OSV,
  F12 dependency gate (1.6, Phase 2).
- F17 metrics and the A/B benchmark (D0030), F20 bounded agents (D0027).

**Add: adapters, so fspec reads their specs** (`fspec adopt`): map Spec Kit
`specs/NNN-*/spec.md`, OpenSpec `openspec/specs` and changes, BMAD stories,
Spec Kitty `spec.md`, and Superpowers plans to fspec's AC model, assigning
stable AC IDs where missing (recorded in a mapping file, never rewriting
their files without approval). Then ship thin integrations:
Spec Kit extension (`after_implement` → `fspec verify`), OpenSpec schema
step, BMAD module, Superpowers companion plugin, Spec Kitty Handoff Packet
producer.

**Reduce (others do it well):** F01 interview, F07 design and tasks,
F05 quick lane, F19 help, F15 full pipeline: keep only a lite standalone
flow (`/fspec:spec`, `/fspec:build` stay, simpler) for teams with no host
tool. **Drop:** F16 split and parallel worktrees (Spec Kitty does it).

**Effect on Phase 1:** Step 1.1 (validate, trace) is the core of the proof
layer and stays as built. 1.2 and 1.3 stay. 1.4 adds `fspec adopt` and the
first two integrations. 1.5–1.6 shrink: plan and implement become thin
wrappers that defer to the host's plan when one exists. Net scope is
smaller, and the A/B benchmark then compares host-alone versus
host-plus-fspec.

**Positioning line:** "Your spec-driven workflow, proven: fspec checks by
code that every acceptance criterion is tested, tests failed first, the
stack matches, and nothing ships with open blockers."

## Risks to keep in mind

- Spec Kit's reach (~153k stars, ~45 integrations, ~200 extensions) is the
  biggest risk: fspec must interoperate with it, not compete with it (D0031).
- Spec Kit and BMAD are criticized for heavy process; fspec's quick lane and
  six narrow use cases (D0017, D0032) must stay light.
