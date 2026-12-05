# 0003: No package manager and no runtime dependencies for the CLI

- Status: accepted
- Date: 2026-11-30
- Decided by: product owner (accepted recommendation)

## Decision
The CLI has zero runtime dependencies. Tests use the standard library
`unittest`. Packaging metadata lives in `plugin/cli/pyproject.toml` so the
CLI can be published later without restructuring.

Development-only tools (linter, type checker) are dependencies too and need
approval before they are added (rule 5). See later decisions.

## Consequences
Anyone with Python 3.11+ can run and test fspec without installing anything.
