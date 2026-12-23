# specone: instructions for Claude

specone is a feature-spec driven development framework for AI coding agents:
a Python CLI (`plugin/cli`), a Claude Code plugin (`plugin/`) and a free
spec-aware PR review GitHub Action (`review/`, D0038). Repo:
`https://github.com/visieai/specone.git` (public, remote `origin`).

**Start every session by reading `docs/PROGRESS.md`.** It says which phase
and step we are in, what is done, and what is next. Details:
`docs/PROJECT_BRIEF.md` (what specone is), `docs/ROADMAP.md` (phases),
[docs/decisions/README.md](docs/decisions/README.md) (index of decisions;
they override older text).

## How we work

1. Work on the current batch in `docs/PROGRESS.md`; the phases of
   `docs/ROADMAP.md` are the long-term order. Never build ahead of the
   batch the owner picked.
2. Start every step with a plan. Agreed rhythm (2026-11-30): work through a
   phase without stopping, except for new dependencies, unclear product
   decisions and AC approval. Stop at the end of each phase. New ideas go to
   `docs/proposals/` and are raised in one batch at checkpoints (D0034).
   Use multi-agent workflows for parallel, independent work with disjoint
   file ownership; use a single agent for cross-file consistency passes.
3. At every checkpoint, stop and wait for the product owner.
4. Ask when anything is unclear, with a recommended answer. Batch
   independent questions (up to 4); ask dependent ones after (D0023). Never
   guess product decisions.
5. No new dependency without approval: see
   [CONTRIBUTING.md](CONTRIBUTING.md) ("How changes are made", item 4).
6. Tests first; every test names its AC ID: see
   [CONTRIBUTING.md](CONTRIBUTING.md) ("How changes are made", item 2).
7. Deterministic logic goes in the CLI; prompts only reason: see
   `docs/PROJECT_BRIEF.md` section 4.
8. Before writing any plugin file (skills, agents, hooks, plugin.json,
   marketplace.json), read the current official docs at
   https://code.claude.com/docs and follow them, not memory.
9. Never push, merge or install packages without approval. Commits and
   pull requests carry no AI-attribution lines (no `Co-Authored-By`
   trailer, no "Generated with" footer).
10. Update `docs/PROGRESS.md` after every step: phase, done, next, open
    questions, decisions. A new session must be able to continue from it
    alone.
11. Record decisions as described in [CONTRIBUTING.md](CONTRIBUTING.md)
    ("How changes are made", item 3).
12. Agent models: Opus by default; Fable for the release audit and the
    final batch review; Sonnet or Haiku for lookups.
13. **Stability:** accepted decisions and approved ACs are frozen; propose
    changes in `docs/proposals/<date>-<slug>.md`. Rules:
    [D0034](docs/decisions/0034-stability-humans-change-ai-proposes.md).

Batch rules (integration branch, worktrees, one push per batch, lean tests)
and the owner-only commands: [CONTRIBUTING.md](CONTRIBUTING.md)
("Maintainer workflow (batches)").

## Standards and commands

Engineering standards (D0013) and dev commands (`make setup`, `make check`,
`make test`, `make format`) are in [CONTRIBUTING.md](CONTRIBUTING.md).
`make check` is what CI runs, including the branch-coverage floor (D0025).

## Layout

See [CONTRIBUTING.md](CONTRIBUTING.md) ("Layout") and
`docs/PROJECT_BRIEF.md` section 15. Design notes: `plugin/cli/ARCHITECTURE.md`
(CLI) and `review/ARCHITECTURE.md` (review Action). Index of all docs:
[docs/README.md](docs/README.md).
