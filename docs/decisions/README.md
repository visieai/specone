# Decisions

One file per decision, ADR format (`docs/decisions/TEMPLATE.md`). A
newer decision overrides older text. Each file's Status line has the
details; this table is the index. Number 0052 is unused (withdrawn); the
review Action's own early decisions are in [review/](review/). Decisions
before D0037 say "fspec", specone's old name. The latest is D0060.

| No. | Title | Status | Changed or superseded by |
|---|---|---|---|
| [D0001](0001-cli-language-python.md) | The CLI is written in Python, standard library only | accepted, changed | D0049 |
| [D0002](0002-license-mit.md) | License is MIT | accepted | - |
| [D0003](0003-no-runtime-dependencies.md) | No package manager and no runtime dependencies for the CLI | accepted | - |
| [D0004](0004-developer-review-markdown.md) | Developer review requests are Markdown files in v1 | accepted | - |
| [D0005](0005-default-autonomy-balanced.md) | Default autonomy is balanced; conflicts always ask | accepted | - |
| [D0006](0006-minimal-command-surface.md) | A minimal set of commands; fspec runs the internal steps | accepted, partly superseded | D0019, D0031, D0040 |
| [D0007](0007-distribution-submodule-first.md) | Distribute as a git submodule first, a package later | accepted, partly superseded | D0020, D0039, D0049 |
| [D0008](0008-config-toml.md) | Configuration is `.fspec/config.toml` | accepted | - |
| [D0009](0009-local-remotes-for-now.md) | Local repositories until GitHub URLs are provided | accepted, partly superseded | D0035 |
| [D0010](0010-spec-and-ac-ids.md) | Spec ID and acceptance-criterion ID format | accepted, partly superseded | D0031 |
| [D0011](0011-open-core-and-stable-contracts.md) | Open core, with stable contracts for future products | accepted, changed | D0045 |
| [D0012](0012-dev-tools-ruff-mypy.md) | Development tools are ruff and mypy | accepted | - |
| [D0013](0013-engineering-standards.md) | Engineering standards | accepted, partly superseded | D0060 |
| [D0014](0014-portable-affordable-framework.md) | A portable, affordable framework first; paid plugins on top | accepted | - |
| [D0015](0015-open-standards.md) | Use open standards everywhere one exists | accepted, changed | D0019 |
| [D0016](0016-ideas-from-google-conductor.md) | Ideas adopted from Google's Conductor | accepted, partly superseded | D0031 |
| [D0017](0017-quick-lane.md) | A quick lane for small changes | accepted, partly superseded | D0040, D0047 |
| [D0018](0018-early-pilot.md) | Pilot on a real backend early, step by step | accepted | - |
| [D0019](0019-fix-and-secure-commands.md) | `/fspec:fix` and `/fspec:secure`, free in the open-source core | accepted | - |
| [D0020](0020-zero-friction-install.md) | Zero-friction install: one plugin install, or pull it into the repo | accepted, partly superseded | D0029 |
| [D0021](0021-principles-simple-grounded-spec-anchored.md) | Principles: spec-anchored, simple, grounded in the real code | accepted, partly superseded | D0031 |
| [D0022](0022-mass-testing.md) | Test at scale: many fixtures, real public repos, repeated runs | accepted | - |
| [D0023](0023-guided-flow-help-and-speed.md) | Guided next steps, a context-aware help, and speed by batching | accepted, partly superseded | D0032, D0040 |
| [D0024](0024-readable-specs-and-brainstorm.md) | Specs anyone can read, and a brainstorm mode | accepted | - |
| [D0025](0025-definition-of-done.md) | Definition of done for every step (world-class quality gates) | accepted | - |
| [D0026](0026-detect-first.md) | Detect the project first, then adapt everything to it | accepted | - |
| [D0027](0027-bounded-agents-and-handoff.md) | Bounded agents, handoff thresholds and file-based sync | accepted, partly superseded | D0031 |
| [D0028](0028-plugin-layout-and-portable-names.md) | The CLI lives inside the plugin; portable skill copies get an `fspec-` prefix | accepted | - |
| [D0029](0029-slim-dist-branch.md) | Projects track a slim `dist` branch when using fspec as a submodule | accepted, partly superseded | D0060 |
| [D0030](0030-ab-benchmark.md) | Prove it: A/B benchmark of fspec versus plain prompting | accepted, partly superseded | D0040 |
| [D0031](0031-proof-layer.md) | fspec is the proof layer for spec-driven development, plus a lite flow | accepted, partly superseded | D0040 |
| [D0032](0032-six-use-cases.md) | fspec is defined by six specific use cases | accepted, partly superseded | D0040 |
| [D0033](0033-code-review-product-next.md) | The spec-aware code review product is the next focus | accepted, changed | D0038 |
| [D0034](0034-stability-humans-change-ai-proposes.md) | Stability: approved things are frozen; AI proposes, humans change | accepted, partly superseded | D0056 |
| [D0035](0035-common-knowledge-ships-inside-fspec.md) | Common knowledge ships inside fspec | accepted, partly superseded | D0060 |
| [D0036](0036-knowledge-mode-common-or-app-based.md) | Knowledge mode, common or app-based | accepted | - |
| [D0037](0037-rename-to-specone.md) | Rename fspec to specone | accepted | - |
| [D0038](0038-review-is-free-and-in-specone.md) | The review Action is free and lives in the specone repo | accepted | - |
| [D0039](0039-install-with-uv-from-git.md) | Install with uv (or pipx) from git; setuptools builds the package | accepted, changed | D0049 |
| [D0040](0040-owner-plan-2026-12-02.md) | Owner plan 2026-12-02: commands, the agentic flow and the mass test | accepted, changed | D0047, D0059 |
| [D0041](0041-windows-ci-not-required-for-v0-1.md) | Windows CI not required for v0.1.0 | accepted | - |
| [D0042](0042-remove-root-windows-launcher.md) | Remove the repository-root Windows launcher | accepted | - |
| [D0043](0043-skip-eval-gate-for-v0-1.md) | Skip the paid eval gate (H.2) for v0.1.0 | accepted | - |
| [D0044](0044-node-26-in-ci.md) | Node 26 in CI through actions/setup-node | accepted | - |
| [D0045](0045-per-spec-files-live-in-the-spec-folder.md) | Per-spec files live in the spec folder | accepted | - |
| [D0046](0046-spec-reviewer-agent.md) | The product-owner agent is renamed spec-reviewer | accepted | - |
| [D0047](0047-faster-specone.md) | A faster specone: leaner specs, smaller context, a model per agent, one quick-lane reviewer | accepted | - |
| [D0048](0048-incremental-releases.md) | Incremental releases | accepted, changed | D0053 |
| [D0049](0049-no-pypi.md) | specone is not published on PyPI | accepted | - |
| [D0050](0050-lean-build-flow.md) | A leaner build flow with the same proof | accepted | - |
| [D0051](0051-proof-integrity.md) | Close the proof-integrity gaps (project review group A) | accepted | - |
| [D0053](0053-stable-releases-and-maturity.md) | Stable releases and maturity levels | accepted, changed | D0054 |
| [D0054](0054-all-documented-parts-stable.md) | Every documented part is stable | accepted, changed | D0055, D0058 |
| [D0055](0055-integration-files-verified-label.md) | Codex and Copilot are "integration files verified" | accepted | - |
| [D0056](0056-v030-owner-choices.md) | v0.30.0 choices: simpler human commands, leaner context, cheaper reviews | accepted | - |
| [D0057](0057-v030-leftovers-in-batch.md) | The v0.30.0 leftovers ship in the same batch | accepted | - |
| [D0058](0058-push-with-consent.md) | specone pushes only after the user's yes | accepted | - |
| [D0059](0059-owner-slash-commands.md) | The owner's steps are user commands | accepted | - |
| [D0060](0060-plugin-ships-only-read-templates.md) | The plugin ships only the templates a skill reads | accepted | - |
