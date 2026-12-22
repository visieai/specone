# 0001: The CLI is written in Python, standard library only

- Status: accepted; the npm-to-PyPI note is overridden by D0049 (specone is
  not published on PyPI)
- Date: 2026-11-30
- Decided by: product owner

## Context
The kickoff prompt recommended TypeScript. The product owner said "python
first" and plans to use fspec from another repository as a git submodule
before publishing it as a package (see 0007).

## Decision
The CLI is Python 3.11+ and uses only the standard library at runtime. It
lives in `plugin/cli` and can be run directly from a checkout or submodule
with `plugin/cli/bin/fspec`, with no install or build step.

## Consequences
- No `node_modules` or compile step for teams that use the submodule.
- YAML cannot be parsed without a dependency, so config is TOML (see 0008)
  and spec front matter uses a small, documented YAML subset that fspec
  parses itself.
- npm distribution is replaced by PyPI later (name check needed then).
- Stack detection for Node projects still works: it reads JSON and lockfiles.
