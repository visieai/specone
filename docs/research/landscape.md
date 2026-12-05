# Landscape: similar tools (checked 2026-12-01)

Star counts and prices change often; figures are from secondary sources and
are approximate.

## Spec-driven development tools

Spec Kit, OpenSpec, BMAD, Superpowers and Spec Kitty, with current versions,
star counts and a feature-by-feature comparison, are in
[alongside.md](alongside.md). Other tools seen:

| Tool | What it is | Notes |
|---|---|---|
| Kiro (AWS) | IDE (VS Code fork) with requirements → design → tasks built in | Uses EARS requirements; its own tool, not a plugin |
| Google Conductor | Gemini CLI extension, now cross-tool: context → spec + plan → implement | Tracks, revert by task, automated reviews (D0016) |
| Tessl | Spec-as-source platform | Closed beta, enterprise |
| Task Master AI, Agent OS, GSD | Task planning or workflow skill packs for coding agents | Popular Claude Code add-ons |

## AI code review (relevant to the paid product, D0011)

| Tool | Positioning | Price (2026 sources) |
|---|---|---|
| CodeRabbit | Most installed review app on GitHub/GitLab; high recall | About $24 per developer per month; free for public repos |
| Greptile | Indexes the whole codebase; high precision | About $30 per seat per month incl. 50 reviews, then $1 per review |
| GitHub Copilot code review | Built into GitHub | Usage-based (AI credits + Actions minutes) |
| Qodo, Graphite, Sourcery, others | Various | Various |

## Where fspec is different

See [alongside.md](alongside.md) ("What the table says" and the proof-layer
proposal, accepted as [D0031](../decisions/0031-proof-layer.md)). The code
review product's differentiator, review against the spec's ACs, is in
[D0033](../decisions/0033-code-review-product-next.md).
