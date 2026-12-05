# 0004: Developer review requests are Markdown files in v1

- Status: accepted
- Date: 2026-11-30
- Decided by: product owner (accepted recommendation)

## Context
A GitHub pull request or issue needs a push or network access, and fspec
never pushes in v1.

## Decision
When the user routes a spec or code review to a developer, fspec writes
`specs/features/<name>/review-request.md` and keeps the spec in its waiting
state until the reviewer's decision is recorded with the CLI. GitHub routing
moves to Phase 3.
